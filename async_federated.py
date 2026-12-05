"""
Asynchronous Federated Reinforcement Learning Protocol
========================================================
Implements the async training loop described in design doc Part 5.4:
  - Non-blocking local training per institution
  - Weighted aggregation based on data quality / staleness
  - Gradient compression for bandwidth efficiency
  - Staleness-aware weighting to handle stragglers
"""

import asyncio
import numpy as np
from typing import Dict, Any, List, Optional
from secure_aggregator import SecureAggregator
from gradient_compression import GradientCompressor


# ---------------------------------------------------------------------------
# Local RL Agent  (lightweight NumPy stub)
# ---------------------------------------------------------------------------
class LocalRLAgent:
    """
    Represents one institution's local RL agent.
    In production, replace with a PyTorch DQN / PPO policy.
    """

    def __init__(self, agent_id: str, input_dim: int, hidden_dim: int = 32):
        self.agent_id = agent_id
        self.input_dim = input_dim
        self.hidden_dim = hidden_dim

        # Two-layer network (stub)
        self.W1 = np.random.randn(input_dim, hidden_dim) * 0.3
        self.b1 = np.zeros(hidden_dim)
        self.W2 = np.random.randn(hidden_dim, 1) * 0.3
        self.b2 = np.zeros(1)

        # Metadata
        self.local_data_size: int = np.random.randint(1000, 10000)
        self.last_sync_round: int = 0
        self.training_rounds_done: int = 0

    def get_weights(self) -> np.ndarray:
        return np.concatenate([
            self.W1.flatten(), self.b1, self.W2.flatten(), self.b2
        ])

    def set_weights(self, flat: np.ndarray) -> None:
        idx = 0
        s = self.W1.size; self.W1 = flat[idx:idx+s].reshape(self.W1.shape); idx += s
        s = self.b1.size;  self.b1 = flat[idx:idx+s]; idx += s
        s = self.W2.size;  self.W2 = flat[idx:idx+s].reshape(self.W2.shape); idx += s
        s = self.b2.size;  self.b2 = flat[idx:idx+s]; idx += s

    async def train_local(self, epochs: int = 5) -> Dict[str, Any]:
        """
        Simulate local training (async).
        In production this would run real gradient descent on private data.
        """
        old_weights = self.get_weights()

        # Simulate variable training time (0.1 - 0.5s)
        train_time = np.random.uniform(0.05, 0.2)
        await asyncio.sleep(train_time)

        # Simulate gradient updates
        delta = np.random.randn(len(old_weights)) * 0.01
        self.set_weights(old_weights + delta)
        self.training_rounds_done += 1

        return {
            "agent_id": self.agent_id,
            "delta": delta,
            "data_size": self.local_data_size,
            "train_time": train_time,
            "rounds_done": self.training_rounds_done,
        }


# ---------------------------------------------------------------------------
# Async Federated RL Orchestrator
# ---------------------------------------------------------------------------
class AsynchronousFederatedRL:
    """
    Non-blocking federated training with:
      - Async gather of local updates
      - Staleness-aware weighted aggregation
      - Optional gradient compression
      - Differential-privacy noise via SecureAggregator
    """

    def __init__(
        self,
        input_dim: int,
        institution_ids: Optional[List[str]] = None,
        epsilon: float = 1.0,
        use_compression: bool = True,
        k_ratio: float = 0.1,
        quant_bits: int = 8,
    ):
        if institution_ids is None:
            institution_ids = ["bank_a", "bank_b", "bank_c"]

        self.input_dim = input_dim
        self.current_round = 0

        # Global model (same stub architecture)
        self.global_weights: np.ndarray = np.random.randn(
            input_dim * 32 + 32 + 32 + 1
        ) * 0.3

        # Local agents
        self.local_agents: Dict[str, LocalRLAgent] = {
            name: LocalRLAgent(name, input_dim)
            for name in institution_ids
        }

        # Sync all locals to global
        for agent in self.local_agents.values():
            agent.set_weights(np.copy(self.global_weights))

        # Aggregator & compressor
        self.aggregator = SecureAggregator(epsilon=epsilon)
        self.use_compression = use_compression
        self.compressor = GradientCompressor(k_ratio=k_ratio, bits=quant_bits) if use_compression else None

        # History
        self.round_history: List[Dict[str, Any]] = []

    def _calculate_contribution_weights(
        self, updates: List[Dict[str, Any]]
    ) -> np.ndarray:
        """
        Weight each institution's update by:
          - Data size (more data = higher weight)
          - Staleness (more stale = lower weight)
        """
        data_sizes = np.array([u["data_size"] for u in updates], dtype=float)
        staleness = np.array([
            self.current_round - self.local_agents[u["agent_id"]].last_sync_round + 1
            for u in updates
        ], dtype=float)

        # Inverse staleness weighting
        freshness = 1.0 / staleness
        raw_weights = data_sizes * freshness
        normalised = raw_weights / raw_weights.sum()
        return normalised

    async def train_round(self) -> Dict[str, Any]:
        """
        Execute one asynchronous federated training round.
        """
        self.current_round += 1

        # 1. Non-blocking local training
        tasks = [agent.train_local() for agent in self.local_agents.values()]
        updates = await asyncio.gather(*tasks)

        # 2. Compute contribution weights
        weights = self._calculate_contribution_weights(updates)

        # 3. Optionally compress deltas
        deltas = [u["delta"] for u in updates]
        if self.use_compression and self.compressor is not None:
            compressed = [self.compressor.compress(d) for d in deltas]
            deltas = [self.compressor.decompress(c) for c in compressed]
            compression_ratios = [
                self.compressor.compression_ratio(updates[i]["delta"], compressed[i])
                for i in range(len(updates))
            ]
        else:
            compression_ratios = [1.0] * len(updates)

        # 4. Weighted average of deltas
        weighted_delta = np.zeros_like(deltas[0])
        for w, d in zip(weights, deltas):
            weighted_delta += w * d

        # 5. Add DP noise via secure aggregator path
        encrypted = [self.aggregator.encryption.encrypt(weighted_delta)]
        noisy_delta = self.aggregator.aggregate_gradients(encrypted)

        # 6. Update global model
        self.global_weights = self.global_weights + noisy_delta

        # 7. Push to locals
        for agent in self.local_agents.values():
            agent.set_weights(np.copy(self.global_weights))
            agent.last_sync_round = self.current_round

        # Diagnostics
        round_info = {
            "round": self.current_round,
            "participants": [u["agent_id"] for u in updates],
            "contribution_weights": {u["agent_id"]: float(w) for u, w in zip(updates, weights)},
            "train_times": {u["agent_id"]: round(u["train_time"], 4) for u in updates},
            "compression_ratios": {u["agent_id"]: round(cr, 1) for u, cr in zip(updates, compression_ratios)},
            "delta_norm": float(np.linalg.norm(noisy_delta)),
            "global_weight_norm": float(np.linalg.norm(self.global_weights)),
        }
        self.round_history.append(round_info)
        return round_info


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------
async def main():
    print("=" * 60)
    print("  Asynchronous Federated RL Training Demo")
    print("=" * 60)

    orchestrator = AsynchronousFederatedRL(
        input_dim=71,
        institution_ids=["bank_alpha", "bank_beta", "bank_gamma", "bank_delta"],
        epsilon=0.8,
        use_compression=True,
        k_ratio=0.05,
        quant_bits=4,
    )

    for r in range(5):
        result = await orchestrator.train_round()
        print(f"\n--- Round {result['round']} ---")
        print(f"  Participants    : {result['participants']}")
        print(f"  Weights         : {result['contribution_weights']}")
        print(f"  Train times     : {result['train_times']}")
        print(f"  Compression     : {result['compression_ratios']}")
        print(f"  Delta ||w||     : {result['delta_norm']:.6f}")
        print(f"  ||w_global||    : {result['global_weight_norm']:.4f}")

    print("\n" + "=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
