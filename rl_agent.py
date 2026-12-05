"""
Deep Q-Network (DQN) Reinforcement Learning Agent for Fraud Detection
=====================================================================
Real RL agent with:
  - Two-layer neural network Q-function (NumPy only)
  - Experience replay buffer
  - Epsilon-greedy exploration with decay
  - Reward shaping for fraud detection
  - Online learning from transaction outcomes
"""

import numpy as np
from collections import deque
from typing import Dict, Any, List, Tuple, Optional


# ---------------------------------------------------------------------------
# Neural Network (NumPy-only two-layer MLP)
# ---------------------------------------------------------------------------
class NumpyMLP:
    """Simple 2-hidden-layer MLP for Q-value approximation."""

    def __init__(self, input_dim: int, hidden1: int, hidden2: int, output_dim: int,
                 lr: float = 0.001):
        self.lr = lr
        # Xavier initialization
        self.W1 = np.random.randn(input_dim, hidden1) * np.sqrt(2.0 / input_dim)
        self.b1 = np.zeros(hidden1)
        self.W2 = np.random.randn(hidden1, hidden2) * np.sqrt(2.0 / hidden1)
        self.b2 = np.zeros(hidden2)
        self.W3 = np.random.randn(hidden2, output_dim) * np.sqrt(2.0 / hidden2)
        self.b3 = np.zeros(output_dim)

    def _relu(self, x):
        return np.maximum(0, x)

    def _relu_grad(self, x):
        return (x > 0).astype(float)

    def forward(self, x: np.ndarray) -> np.ndarray:
        """Forward pass. x shape: (batch, input_dim) or (input_dim,)."""
        single = x.ndim == 1
        if single:
            x = x.reshape(1, -1)

        self._z1 = x @ self.W1 + self.b1
        self._a1 = self._relu(self._z1)
        self._z2 = self._a1 @ self.W2 + self.b2
        self._a2 = self._relu(self._z2)
        self._out = self._a2 @ self.W3 + self.b3
        self._input = x

        return self._out[0] if single else self._out

    def backward(self, x: np.ndarray, target: np.ndarray):
        """One step of gradient descent on MSE loss."""
        single = x.ndim == 1
        if single:
            x = x.reshape(1, -1)
            target = target.reshape(1, -1)

        pred = self.forward(x)
        if pred.ndim == 1:
            pred = pred.reshape(1, -1)

        batch_size = x.shape[0]
        loss = np.mean((pred - target) ** 2)

        # Backprop
        d_out = 2 * (pred - target) / batch_size
        d_W3 = self._a2.T @ d_out
        d_b3 = np.sum(d_out, axis=0)

        d_a2 = d_out @ self.W3.T
        d_z2 = d_a2 * self._relu_grad(self._z2)
        d_W2 = self._a1.T @ d_z2
        d_b2 = np.sum(d_z2, axis=0)

        d_a1 = d_z2 @ self.W2.T
        d_z1 = d_a1 * self._relu_grad(self._z1)
        d_W1 = self._input.T @ d_z1
        d_b1 = np.sum(d_z1, axis=0)

        # Gradient clipping
        for g in [d_W1, d_b1, d_W2, d_b2, d_W3, d_b3]:
            np.clip(g, -1.0, 1.0, out=g)

        # Update
        self.W1 -= self.lr * d_W1
        self.b1 -= self.lr * d_b1
        self.W2 -= self.lr * d_W2
        self.b2 -= self.lr * d_b2
        self.W3 -= self.lr * d_W3
        self.b3 -= self.lr * d_b3

        return loss

    def get_flat_weights(self) -> np.ndarray:
        return np.concatenate([
            self.W1.ravel(), self.b1, self.W2.ravel(), self.b2,
            self.W3.ravel(), self.b3
        ])

    def set_flat_weights(self, flat: np.ndarray):
        idx = 0
        for attr in ['W1', 'b1', 'W2', 'b2', 'W3', 'b3']:
            param = getattr(self, attr)
            size = param.size
            setattr(self, attr, flat[idx:idx + size].reshape(param.shape).copy())
            idx += size

    def weight_count(self) -> int:
        return sum(getattr(self, a).size for a in ['W1', 'b1', 'W2', 'b2', 'W3', 'b3'])


# ---------------------------------------------------------------------------
# Experience Replay Buffer
# ---------------------------------------------------------------------------
class ReplayBuffer:
    """Fixed-size FIFO buffer for storing (s, a, r, s', done) transitions."""

    def __init__(self, capacity: int = 5000):
        self.buffer = deque(maxlen=capacity)

    def add(self, state, action, reward, next_state, done):
        self.buffer.append((state.copy(), action, reward, next_state.copy(), done))

    def sample(self, batch_size: int) -> Tuple:
        indices = np.random.choice(len(self.buffer), min(batch_size, len(self.buffer)),
                                   replace=False)
        batch = [self.buffer[i] for i in indices]
        states = np.array([b[0] for b in batch])
        actions = np.array([b[1] for b in batch])
        rewards = np.array([b[2] for b in batch])
        next_states = np.array([b[3] for b in batch])
        dones = np.array([b[4] for b in batch])
        return states, actions, rewards, next_states, dones

    def __len__(self):
        return len(self.buffer)


# ---------------------------------------------------------------------------
# DQN Agent for Fraud Detection
# ---------------------------------------------------------------------------

# Actions the RL agent can take
ACTIONS = ["APPROVE", "FLAG", "BLOCK"]
NUM_ACTIONS = len(ACTIONS)


class DQNFraudAgent:
    """
    Deep Q-Network agent for fraud detection.

    State:  20-dim behavioral feature vector
    Actions: APPROVE (0), FLAG (1), BLOCK (2)
    Reward: shaped by detection accuracy, false positives, and latency

    Uses:
    - ε-greedy exploration with decay
    - Experience replay
    - Target network (soft update)
    """

    def __init__(self, state_dim: int = 20, hidden1: int = 32, hidden2: int = 16,
                 lr: float = 0.002, gamma: float = 0.95,
                 epsilon_start: float = 0.3, epsilon_end: float = 0.01,
                 epsilon_decay: float = 0.998, replay_size: int = 5000,
                 batch_size: int = 32, tau: float = 0.01):
        self.state_dim = state_dim
        self.gamma = gamma
        self.epsilon = epsilon_start
        self.epsilon_end = epsilon_end
        self.epsilon_decay = epsilon_decay
        self.batch_size = batch_size
        self.tau = tau
        self.train_steps = 0

        # Q-network and target network
        self.q_net = NumpyMLP(state_dim, hidden1, hidden2, NUM_ACTIONS, lr=lr)
        self.target_net = NumpyMLP(state_dim, hidden1, hidden2, NUM_ACTIONS, lr=lr)
        self._sync_target()

        # Replay buffer
        self.replay = ReplayBuffer(replay_size)

        # Stats
        self.total_reward = 0.0
        self.episode_count = 0
        self.losses = deque(maxlen=100)

    def _sync_target(self):
        """Hard copy Q-net weights to target net."""
        self.target_net.set_flat_weights(self.q_net.get_flat_weights())

    def _soft_update_target(self):
        """Polyak averaging: target ← τ * q_net + (1-τ) * target."""
        q_w = self.q_net.get_flat_weights()
        t_w = self.target_net.get_flat_weights()
        self.target_net.set_flat_weights(self.tau * q_w + (1 - self.tau) * t_w)

    def select_action(self, state: np.ndarray, training: bool = True) -> int:
        """ε-greedy action selection."""
        if training and np.random.rand() < self.epsilon:
            return np.random.randint(NUM_ACTIONS)

        q_values = self.q_net.forward(state)
        return int(np.argmax(q_values))

    def get_q_values(self, state: np.ndarray) -> np.ndarray:
        """Return Q-values for all actions."""
        return self.q_net.forward(state)

    def get_risk_score(self, state: np.ndarray) -> float:
        """
        Convert Q-values to a risk score in [0, 1].
        Higher Q-value for BLOCK → higher risk.
        """
        q_vals = self.q_net.forward(state)
        # Softmax over Q-values, then risk = weighted sum
        q_shifted = q_vals - np.max(q_vals)  # numerical stability
        exp_q = np.exp(q_shifted)
        probs = exp_q / np.sum(exp_q)
        # Risk = probability of FLAG * 0.5 + probability of BLOCK * 1.0
        risk = probs[1] * 0.5 + probs[2] * 1.0
        return float(np.clip(risk, 0.0, 1.0))

    def compute_reward(self, action: int, features: np.ndarray,
                       is_fraud: Optional[bool] = None) -> float:
        """
        Compute reward for a fraud detection action.

        If ground truth (is_fraud) is unknown, we use heuristic signals
        from the features themselves (high merchant risk + high amount
        + velocity → likely fraud).
        """
        # Heuristic fraud likelihood from features
        merchant_risk = features[12] if len(features) > 12 else 0.0
        amount_norm = features[0] if len(features) > 0 else 0.0
        velocity = features[9] if len(features) > 9 else 0.0
        is_night = features[7] if len(features) > 7 else 0.0
        geo_anomaly = features[17] if len(features) > 17 else 0.0
        amount_spike = features[18] if len(features) > 18 else 0.0

        # Estimated fraud probability from features
        fraud_signal = (merchant_risk * 0.35 + amount_norm * 0.15 +
                        velocity * 0.15 + is_night * 0.1 +
                        geo_anomaly * 0.15 + amount_spike * 0.1)

        if is_fraud is not None:
            fraud_prob = 1.0 if is_fraud else 0.0
        else:
            fraud_prob = fraud_signal

        action_name = ACTIONS[action]

        if action_name == "BLOCK":
            if fraud_prob > 0.5:
                # True positive — correctly blocked fraud
                reward = +5.0
            else:
                # False positive — blocked legitimate txn
                reward = -3.0 * (1.0 - fraud_prob)
        elif action_name == "FLAG":
            # Moderate reward for flagging suspicious txns
            if fraud_prob > 0.3:
                reward = +2.0
            else:
                reward = -0.5  # Mild penalty for unnecessary flagging
        else:  # APPROVE
            if fraud_prob < 0.3:
                # True negative — correctly approved
                reward = +2.0
            else:
                # False negative — missed fraud!
                reward = -5.0 * fraud_prob

        return reward

    def store_transition(self, state, action, reward, next_state, done=False):
        """Store a transition in the replay buffer."""
        self.replay.add(state, action, reward, next_state, done)
        self.total_reward += reward
        self.episode_count += 1

    def train_step(self) -> Optional[float]:
        """
        One step of DQN training from the replay buffer.
        Returns the loss, or None if buffer too small.
        """
        if len(self.replay) < self.batch_size:
            return None

        states, actions, rewards, next_states, dones = self.replay.sample(
            self.batch_size)

        # Current Q-values
        current_q = self.q_net.forward(states)

        # Target Q-values (from target network)
        next_q = self.target_net.forward(next_states)
        max_next_q = np.max(next_q, axis=1)

        # Bellman target
        targets = current_q.copy()
        for i in range(len(actions)):
            if dones[i]:
                targets[i, actions[i]] = rewards[i]
            else:
                targets[i, actions[i]] = rewards[i] + self.gamma * max_next_q[i]

        # Train
        loss = self.q_net.backward(states, targets)
        self.losses.append(loss)

        # Soft update target network
        self._soft_update_target()

        # Decay epsilon
        self.epsilon = max(self.epsilon_end, self.epsilon * self.epsilon_decay)

        self.train_steps += 1
        return loss

    def get_stats(self) -> Dict[str, Any]:
        """Return training statistics."""
        return {
            "epsilon": round(self.epsilon, 4),
            "total_reward": round(self.total_reward, 2),
            "episodes": self.episode_count,
            "train_steps": self.train_steps,
            "replay_size": len(self.replay),
            "avg_loss": round(float(np.mean(self.losses)), 6) if self.losses else 0.0,
            "weight_count": self.q_net.weight_count(),
        }

    def get_flat_weights(self) -> np.ndarray:
        return self.q_net.get_flat_weights()

    def set_flat_weights(self, flat: np.ndarray):
        self.q_net.set_flat_weights(flat)
        self._soft_update_target()
