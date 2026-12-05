"""
HEBAP-FDS Integration Pipeline
================================
End-to-end fraud detection with:
  1. Behavioral feature extraction (20 meaningful signals)
  2. Input defense (sanitization)
  3. DQN RL agent for decision-making (real reinforcement learning)
  4. XAI explanations (SHAP/LIME on real features)
  5. Federated learning across institutions (actual training)
"""

import numpy as np
import time
from typing import Dict, Any, List, Optional

from behavioral_layer import BehavioralIntelligenceLayer, FEATURE_NAMES, NUM_FEATURES
from xai_module import ExplainableAIModule
from secure_aggregator import SecureAggregator
from rl_agent import DQNFraudAgent, ACTIONS, NUM_ACTIONS


# ---------------------------------------------------------------------------
# Fraud Scoring Engine (baseline + RL hybrid)
# ---------------------------------------------------------------------------
class HybridScoringEngine:
    """
    Combines a hand-tuned baseline scorer with the DQN RL agent.

    The baseline provides stable initial performance while the RL agent
    learns from experience. As the RL agent trains, its influence
    gradually increases via the `rl_weight` parameter.
    """

    # Baseline weights (calibrated for normal txns ≈ 5-15%)
    BASELINE_WEIGHTS = np.array([
        +0.6,   # 0  amount_normalized
        +0.4,   # 1  amount_log
        +0.2,   # 2  is_round_number
        +1.5,   # 3  amount_vs_user_avg
        +0.4,   # 4  amount_vs_user_max
        +0.0,   # 5  hour_sin
        +0.0,   # 6  hour_cos
        +1.2,   # 7  is_nighttime
        +0.1,   # 8  is_weekend
        +1.8,   # 9  txn_velocity_1h
        +0.5,   # 10 txn_velocity_24h
        +1.2,   # 11 amount_velocity_1h
        +2.5,   # 12 merchant_risk
        +0.2,   # 13 is_new_merchant
        -1.0,   # 14 user_tenure
        +0.1,   # 15 is_first_txn
        +0.8,   # 16 device_consistency
        +1.5,   # 17 geo_anomaly
        +2.0,   # 18 amount_spike
        +1.2,   # 19 merchant_diversity_1h
    ])

    BIAS = -3.5  # Less aggressive bias — normal features sum ~1.5, sigmoid(1.5 - 3.5) ≈ 0.12

    def __init__(self):
        self.rl_agent = DQNFraudAgent(
            state_dim=NUM_FEATURES,
            hidden1=32,
            hidden2=16,
            lr=0.002,
            gamma=0.95,
            epsilon_start=0.3,
            epsilon_end=0.01,
            epsilon_decay=0.998,
        )
        self.rl_weight = 0.3  # Start with 30% RL, 70% baseline
        self.transactions_seen = 0

    def baseline_score(self, features: np.ndarray) -> float:
        """Baseline logistic regression score."""
        logit = float(np.dot(self.BASELINE_WEIGHTS, features[:NUM_FEATURES]) + self.BIAS)
        return 1.0 / (1.0 + np.exp(-np.clip(logit, -20, 20)))

    def predict(self, features: np.ndarray) -> float:
        """
        Hybrid prediction: blend baseline + RL agent.
        As RL gets more experience, its weight increases.
        """
        baseline = self.baseline_score(features)
        rl_risk = self.rl_agent.get_risk_score(features)

        # Blend: rl_weight increases as agent trains
        score = (1.0 - self.rl_weight) * baseline + self.rl_weight * rl_risk
        return float(np.clip(score, 0.0, 1.0))

    def decide_and_learn(self, features: np.ndarray, is_fraud: Optional[bool] = None):
        """
        Use the RL agent to select an action, compute reward, and learn.
        Returns (action_name, risk_score, rl_stats).
        """
        self.transactions_seen += 1

        # RL agent selects action
        action = self.rl_agent.select_action(features, training=True)
        risk_score = self.predict(features)

        # Compute reward
        reward = self.rl_agent.compute_reward(action, features, is_fraud)

        # Store transition (next_state = same features, simplified)
        self.rl_agent.store_transition(features, action, reward, features, done=True)

        # Train from replay buffer
        loss = self.rl_agent.train_step()

        # Gradually increase RL weight as it trains (cap at 0.7)
        if self.rl_agent.train_steps > 10:
            self.rl_weight = min(0.7, 0.3 + self.rl_agent.train_steps * 0.002)

        return ACTIONS[action], risk_score, self.rl_agent.get_stats()

    def get_weights(self) -> np.ndarray:
        return self.BASELINE_WEIGHTS.copy()

    def get_rl_stats(self) -> Dict[str, Any]:
        stats = self.rl_agent.get_stats()
        stats["rl_weight"] = round(self.rl_weight, 3)
        stats["baseline_weight"] = round(1.0 - self.rl_weight, 3)
        return stats


# ---------------------------------------------------------------------------
# Federated RL Orchestrator (REAL federated training)
# ---------------------------------------------------------------------------
class FederatedRLOrchestrator:
    """
    Real federated learning across multiple institution agents.

    Each institution has its own DQN agent that trains on local data.
    After local training, weight updates are encrypted, aggregated
    with differential privacy, and distributed back.
    """

    def __init__(self, global_scorer: HybridScoringEngine,
                 n_institutions: int = 3, epsilon: float = 1.0):
        self.global_scorer = global_scorer
        self.n_institutions = n_institutions
        self.aggregator = SecureAggregator(epsilon=epsilon)
        self.round_count = 0

        # Create local agents for each institution
        self.local_agents: List[DQNFraudAgent] = []
        for i in range(n_institutions):
            agent = DQNFraudAgent(
                state_dim=NUM_FEATURES,
                hidden1=32, hidden2=16,
                lr=0.002, gamma=0.95,
                epsilon_start=0.5,
                epsilon_end=0.05,
                epsilon_decay=0.995,
            )
            # Initialize from global weights
            agent.set_flat_weights(global_scorer.rl_agent.get_flat_weights())
            self.local_agents.append(agent)

        # Training data for each institution (simulated)
        self._generate_local_data()

    def _generate_local_data(self):
        """Generate synthetic training data for each institution."""
        from behavioral_layer import BehavioralIntelligenceLayer

        self.local_data = []
        for inst_id in range(self.n_institutions):
            layer = BehavioralIntelligenceLayer()
            data = []

            # Generate mix of normal and fraud transactions
            for _ in range(50):
                is_fraud = np.random.rand() < 0.25
                if is_fraud:
                    txn = {
                        "user_id": int(np.random.randint(8000, 9999)),
                        "amount": round(float(np.random.uniform(150000, 1000000)), 2),
                        "merchant": np.random.choice([
                            "crypto_exchange", "wire_transfer", "online_casino",
                            "gambling_site", "gift_card_bulk"
                        ]),
                        "timestamp": f"2026-02-27T{np.random.choice([1,2,3,23]):02d}:00:00Z",
                    }
                else:
                    txn = {
                        "user_id": int(np.random.choice([1001, 1002, 1003, 1004])),
                        "amount": round(float(np.random.lognormal(7.0, 0.8)), 2),
                        "merchant": np.random.choice([
                            "grocery_store", "coffee_shop", "swiggy",
                            "restaurant", "bookstore", "pharmacy"
                        ]),
                        "timestamp": f"2026-02-27T{np.random.randint(8,20):02d}:00:00Z",
                    }

                features = layer.extract_behavioral_features(txn)
                data.append((features, is_fraud))

            self.local_data.append(data)

    def train_round(self) -> Dict[str, Any]:
        """
        Execute one federated training round:
        1. Each institution trains locally on its data
        2. Collect encrypted weight updates
        3. Aggregate with DP noise
        4. Update global model
        """
        self.round_count += 1

        # Step 1: Local training at each institution
        local_losses = []
        institution_stats = []

        global_weights = self.global_scorer.rl_agent.get_flat_weights()

        for i, agent in enumerate(self.local_agents):
            # Reset to global weights before local training
            agent.set_flat_weights(global_weights.copy())

            # Train on local data for several epochs
            inst_loss = 0.0
            for epoch in range(5):
                np.random.shuffle(self.local_data[i])
                for features, is_fraud in self.local_data[i]:
                    action = agent.select_action(features, training=True)
                    reward = agent.compute_reward(action, features, is_fraud)
                    agent.store_transition(features, action, reward, features, done=True)
                    loss = agent.train_step()
                    if loss is not None:
                        inst_loss += loss

            local_losses.append(inst_loss)
            institution_stats.append(agent.get_stats())

        # Step 2: Collect weight deltas (local - global)
        deltas = []
        for agent in self.local_agents:
            delta = agent.get_flat_weights() - global_weights
            deltas.append(delta)

        # Step 3: Encrypted aggregation with differential privacy
        encrypted = [self.aggregator.encryption.encrypt(d) for d in deltas]
        aggregated_delta = self.aggregator.aggregate_gradients(encrypted)

        # Step 4: Apply aggregated update to global model
        learning_rate = 0.5  # How much to incorporate federated update
        new_global = global_weights + learning_rate * aggregated_delta
        self.global_scorer.rl_agent.set_flat_weights(new_global)

        # Regenerate local data periodically for diversity
        if self.round_count % 5 == 0:
            self._generate_local_data()

        return {
            "round": self.round_count,
            "round_status": "completed",
            "num_participants": self.n_institutions,
            "delta_norm": float(np.linalg.norm(aggregated_delta)),
            "global_weight_norm": float(np.linalg.norm(new_global)),
            "avg_local_loss": float(np.mean(local_losses)),
            "institution_stats": [
                {
                    "id": f"institution_{i+1}",
                    "train_steps": s["train_steps"],
                    "epsilon": s["epsilon"],
                    "replay_size": s["replay_size"],
                }
                for i, s in enumerate(institution_stats)
            ],
            "global_rl_stats": self.global_scorer.get_rl_stats(),
        }


# ---------------------------------------------------------------------------
# Adversarial Defense (real input cleaning)
# ---------------------------------------------------------------------------
class InputDefense:
    """Cleans and validates feature vectors."""

    @staticmethod
    def sanitize(features: np.ndarray) -> np.ndarray:
        x = np.copy(features)
        x[~np.isfinite(x)] = 0.0
        x = np.clip(x, -5.0, 5.0)
        return x


# ---------------------------------------------------------------------------
# HEBAP-FDS Core Pipeline
# ---------------------------------------------------------------------------
class HEBAPFDSPipeline:
    """
    End-to-end fraud detection pipeline with REAL RL + FL:
      1. Behavioral feature extraction (meaningful signals)
      2. Input defense (sanitization)
      3. DQN RL agent for action selection (real reinforcement learning)
      4. XAI explanations (SHAP/LIME on real features)
      5. Federated learning across institutions
    """

    DECISION_THRESHOLD = 0.5

    def __init__(self, n_institutions: int = 3):
        self.behavioral_layer = BehavioralIntelligenceLayer()
        self.scorer = HybridScoringEngine()
        self.defense = InputDefense()

        self.fed_orchestrator = FederatedRLOrchestrator(
            global_scorer=self.scorer,
            n_institutions=n_institutions,
        )

        # Use baseline scorer for XAI (stable explanations)
        self.xai_module = ExplainableAIModule(
            model_predict_fn=self.scorer.baseline_score,
            feature_names=FEATURE_NAMES,
            decision_threshold=self.DECISION_THRESHOLD,
        )

        # Monitoring
        from adversarial_defense import ModelMonitor
        self.monitor = ModelMonitor(window_size=100)

    def process_transaction(self, transaction: Dict[str, Any]) -> Dict[str, Any]:
        """Full pipeline for a single transaction."""
        start = time.time()

        # Step 1: Extract real behavioral features
        features = self.behavioral_layer.extract_behavioral_features(transaction)

        # Step 2: Sanitize
        clean_features = self.defense.sanitize(features)

        # Step 3: RL agent decides + hybrid score
        rl_action, risk_score, rl_stats = self.scorer.decide_and_learn(clean_features)

        # Step 4: Explain (LIME-based)
        explanation = self.xai_module.explain(
            clean_features, include_counterfactual=(risk_score > 0.3)
        )

        # Log
        self.monitor.log_prediction(risk_score)

        # Decision from hybrid score (override RL action if needed for safety)
        if risk_score >= 0.65:
            decision = "BLOCK"
        elif risk_score >= 0.35:
            decision = "FLAG"
        else:
            decision = "ALLOW"

        confidence = round(abs(risk_score - 0.5) * 2, 4)

        return {
            "risk_score": round(risk_score, 6),
            "decision": decision,
            "rl_action": rl_action,
            "confidence": confidence,
            "explanation": explanation.get("narrative", ""),
            "top_factors": explanation.get("top_factors", []),
            "counterfactual": explanation.get("counterfactual"),
            "features": {FEATURE_NAMES[i]: round(float(clean_features[i]), 4) for i in range(NUM_FEATURES)},
            "rl_stats": rl_stats,
            "monitor": self.monitor.get_summary(),
        }

    def run_federated_round(self) -> Dict[str, Any]:
        return self.fed_orchestrator.train_round()


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("=" * 60)
    print("  HEBAP-FDS - Real RL + Federated Learning Demo")
    print("=" * 60)

    pipeline = HEBAPFDSPipeline()

    test_cases = [
        {"label": "Normal grocery",     "user_id": 1001, "amount": 2499,    "merchant": "grocery_store",   "timestamp": "2026-02-27T14:30:00Z"},
        {"label": "Normal coffee",      "user_id": 1001, "amount": 350,     "merchant": "coffee_shop",     "timestamp": "2026-02-27T15:00:00Z"},
        {"label": "Normal online",      "user_id": 1001, "amount": 7499,    "merchant": "flipkart",        "timestamp": "2026-02-27T16:00:00Z"},
        {"label": "Moderate purchase",  "user_id": 1001, "amount": 29000,   "merchant": "electronics_hub", "timestamp": "2026-02-27T17:00:00Z"},
        {"label": "HIGH: crypto 2AM",   "user_id": 9999, "amount": 800000,  "merchant": "crypto_exchange", "timestamp": "2026-02-27T02:30:00Z"},
        {"label": "HIGH: spike wire",   "user_id": 1001, "amount": 650000,  "merchant": "wire_transfer",   "timestamp": "2026-02-27T03:15:00Z"},
        {"label": "HIGH: casino",       "user_id": 5555, "amount": 150000,  "merchant": "online_casino",   "timestamp": "2026-02-27T23:45:00Z"},
        {"label": "Normal small",       "user_id": 2222, "amount": 999,     "merchant": "bookstore",       "timestamp": "2026-02-27T10:00:00Z"},
        {"label": "HIGH: jewelry 3AM",  "user_id": 2222, "amount": 400000,  "merchant": "luxury_jewelry",  "timestamp": "2026-02-27T03:00:00Z"},
        {"label": "Normal subscription","user_id": 3333, "amount": 1249,    "merchant": "netflix_sub",     "timestamp": "2026-02-27T09:00:00Z"},
    ]

    for tc in test_cases:
        label = tc.pop("label")
        result = pipeline.process_transaction(tc)

        risk = result["risk_score"]
        icon = "!!" if risk >= 0.5 else "  "
        bar = "#" * int(risk * 30) + "-" * (30 - int(risk * 30))

        print(f"\n{icon} {label}")
        print(f"   Risk: [{bar}] {risk:.2%}  -> {result['decision']} (RL: {result['rl_action']})")
        if result["top_factors"]:
            for f in result["top_factors"][:3]:
                print(f"     {f['feature']}: {f['importance']:+.4f} ({f['direction']})")

    # Run a federated round
    print(f"\n{'=' * 60}")
    print("  Running Federated Learning Round...")
    fed_result = pipeline.run_federated_round()
    print(f"  Round {fed_result['round']}: delta_norm={fed_result['delta_norm']:.4f}, "
          f"avg_loss={fed_result['avg_local_loss']:.4f}")
    for inst in fed_result["institution_stats"]:
        print(f"    {inst['id']}: {inst['train_steps']} steps, e={inst['epsilon']:.3f}")
    print(f"  Global RL weight: {fed_result['global_rl_stats']['rl_weight']}")
    print("=" * 60)
