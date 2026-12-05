"""
Adversarial Defense System for HEBAP-FDS
=========================================
Defence-in-depth against adversarial attacks on the fraud-detection model:
  - Input Sanitization  (auto-encoder denoiser + clipping)
  - Adversarial Training wrapper (PGD inner-max)
  - Ensemble Defense    (multi-model majority vote)
  - Continuous Monitoring (drift / degradation alerts)
"""

import numpy as np
from typing import Dict, List, Any, Callable, Optional, Tuple


# ---------------------------------------------------------------------------
# 4.2  Input Sanitizer / Auto-Encoder Denoiser
# ---------------------------------------------------------------------------
class SimpleAutoEncoder:
    """
    Minimal single-hidden-layer auto-encoder (NumPy only).
    Serves as a denoising filter to remove small adversarial perturbations.
    """

    def __init__(self, input_dim: int, hidden_dim: int = 32, lr: float = 0.01):
        self.input_dim = input_dim
        self.hidden_dim = hidden_dim
        self.lr = lr

        # Xavier-style initialisation
        scale_enc = np.sqrt(2.0 / (input_dim + hidden_dim))
        scale_dec = np.sqrt(2.0 / (hidden_dim + input_dim))
        self.W_enc = np.random.randn(input_dim, hidden_dim) * scale_enc
        self.b_enc = np.zeros(hidden_dim)
        self.W_dec = np.random.randn(hidden_dim, input_dim) * scale_dec
        self.b_dec = np.zeros(input_dim)

    @staticmethod
    def _relu(x: np.ndarray) -> np.ndarray:
        return np.maximum(0, x)

    def encode(self, x: np.ndarray) -> np.ndarray:
        return self._relu(x @ self.W_enc + self.b_enc)

    def decode(self, h: np.ndarray) -> np.ndarray:
        return h @ self.W_dec + self.b_dec  # linear output

    def reconstruct(self, x: np.ndarray) -> np.ndarray:
        return self.decode(self.encode(x))

    def train_step(self, batch: np.ndarray) -> float:
        """One gradient-descent step on MSE reconstruction loss."""
        h = self.encode(batch)
        x_hat = self.decode(h)
        error = x_hat - batch
        loss = float(np.mean(error ** 2))

        # Backprop (manual, single layer)
        d_dec = error / batch.shape[0]  # ∂L/∂x_hat
        dW_dec = h.T @ d_dec
        db_dec = d_dec.sum(axis=0)

        d_h = d_dec @ self.W_dec.T
        d_h[self.encode(batch) <= 0] = 0  # ReLU grad
        dW_enc = batch.T @ d_h
        db_enc = d_h.sum(axis=0)

        self.W_dec -= self.lr * dW_dec
        self.b_dec -= self.lr * db_dec
        self.W_enc -= self.lr * dW_enc
        self.b_enc -= self.lr * db_enc

        return loss

    def fit(self, data: np.ndarray, epochs: int = 50, batch_size: int = 64) -> List[float]:
        losses = []
        n = data.shape[0]
        for _ in range(epochs):
            indices = np.random.permutation(n)
            epoch_loss = 0.0
            batches = 0
            for start in range(0, n, batch_size):
                batch = data[indices[start : start + batch_size]]
                epoch_loss += self.train_step(batch)
                batches += 1
            losses.append(epoch_loss / batches)
        return losses


class InputSanitizer:
    """
    Removes adversarial perturbations through:
      1. Auto-encoder denoising
      2. Clipping to valid feature ranges
      3. Feature-consistency validation
    """

    def __init__(
        self,
        input_dim: int,
        epsilon: float = 0.1,
        feature_ranges: Optional[Dict[int, Tuple[float, float]]] = None,
    ):
        self.epsilon = epsilon
        self.denoiser = SimpleAutoEncoder(input_dim)
        self.feature_ranges = feature_ranges or {}
        self._trained = False

    def fit_denoiser(self, clean_data: np.ndarray, epochs: int = 50) -> None:
        """Pre-train the auto-encoder on known-clean data."""
        self.denoiser.fit(clean_data, epochs=epochs)
        self._trained = True

    def _clip_to_valid_range(self, x: np.ndarray) -> np.ndarray:
        x_clipped = np.copy(x)
        for idx, (lo, hi) in self.feature_ranges.items():
            if idx < len(x_clipped):
                x_clipped[idx] = np.clip(x_clipped[idx], lo, hi)
        return x_clipped

    def _validate_features(self, x: np.ndarray) -> np.ndarray:
        """Replace NaN / Inf with zeros."""
        x_clean = np.copy(x)
        x_clean[~np.isfinite(x_clean)] = 0.0
        return x_clean

    def sanitize(self, x: np.ndarray) -> np.ndarray:
        """Full sanitization pipeline for a single feature vector."""
        x = self._validate_features(x)

        if self._trained:
            x = self.denoiser.reconstruct(x.reshape(1, -1)).flatten()

        x = self._clip_to_valid_range(x)
        return x


# ---------------------------------------------------------------------------
# 4.3  Ensemble Defense  (Multi-Model Majority Vote)
# ---------------------------------------------------------------------------
class EnsembleDefense:
    """
    Decision = mode({ M1(x), M2(x), …, Mn(x) })

    Each member can be any callable that returns a binary decision (0/1)
    or a probability (thresholded here).
    """

    def __init__(
        self,
        models: List[Callable[[np.ndarray], float]],
        threshold: float = 0.5,
    ):
        self.models = models
        self.threshold = threshold

    def predict(self, x: np.ndarray) -> Dict[str, Any]:
        scores = [float(m(x)) for m in self.models]
        votes = [1 if s >= self.threshold else 0 for s in scores]
        decision = 1 if sum(votes) > len(votes) / 2 else 0

        return {
            "decision": decision,
            "individual_scores": scores,
            "individual_votes": votes,
            "agreement_ratio": max(sum(votes), len(votes) - sum(votes)) / len(votes),
            "mean_score": float(np.mean(scores)),
        }


# ---------------------------------------------------------------------------
# 4.1  Adversarial Training Wrapper  (PGD inner-max)
# ---------------------------------------------------------------------------
class AdversarialTrainer:
    """
    Implements Projected Gradient Descent (PGD) adversarial training:

        min_θ  E_{(x,y)~D} [ max_{||δ||≤ε}  L( f_θ(x + δ), y ) ]

    This class provides utilities to *generate* adversarial examples
    and to wrap a training loop.
    """

    def __init__(
        self,
        model_predict_fn: Callable[[np.ndarray], float],
        epsilon: float = 0.1,
        step_size: float = 0.01,
        num_steps: int = 10,
    ):
        self.predict = model_predict_fn
        self.epsilon = epsilon
        self.step_size = step_size
        self.num_steps = num_steps

    def _numerical_gradient(self, x: np.ndarray) -> np.ndarray:
        grad = np.zeros_like(x)
        f0 = self.predict(x)
        eps = 1e-5
        for i in range(len(x)):
            x_p = np.copy(x)
            x_p[i] += eps
            grad[i] = (self.predict(x_p) - f0) / eps
        return grad

    def generate_adversarial(self, x: np.ndarray, target_label: int = 1) -> np.ndarray:
        """
        PGD attack to find worst-case perturbation within ε-ball.
        """
        x_adv = np.copy(x).astype(float)

        for _ in range(self.num_steps):
            grad = self._numerical_gradient(x_adv)

            # For untargeted: maximise the loss → move along gradient sign
            direction = 1.0 if target_label == 1 else -1.0
            x_adv += direction * self.step_size * np.sign(grad)

            # Project back into ε-ball around original x
            delta = x_adv - x
            norm = np.linalg.norm(delta)
            if norm > self.epsilon:
                delta = delta * self.epsilon / norm
            x_adv = x + delta

        return x_adv

    def augment_batch(
        self, X: np.ndarray, mix_ratio: float = 0.5
    ) -> np.ndarray:
        """
        Return a batch that is (1 - mix_ratio) clean + mix_ratio adversarial.
        """
        n = X.shape[0]
        n_adv = int(n * mix_ratio)
        adv_indices = np.random.choice(n, size=n_adv, replace=False)

        X_aug = np.copy(X)
        for idx in adv_indices:
            X_aug[idx] = self.generate_adversarial(X[idx])
        return X_aug


# ---------------------------------------------------------------------------
# 4.4  Continuous Model Monitoring
# ---------------------------------------------------------------------------
class ModelMonitor:
    """
    Tracks model health over time:
      • Distribution drift (PSI)
      • Performance degradation
      • Anomalous prediction patterns
    """

    def __init__(self, window_size: int = 1000, drift_threshold: float = 0.2):
        self.window_size = window_size
        self.drift_threshold = drift_threshold
        self.score_history: List[float] = []
        self.alerts: List[Dict[str, Any]] = []

    def log_prediction(self, score: float) -> None:
        self.score_history.append(score)

    def _psi(self, expected: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
        """Population Stability Index."""
        eps = 1e-6
        e_hist, edges = np.histogram(expected, bins=bins, density=True)
        a_hist, _ = np.histogram(actual, bins=edges, density=True)
        e_hist = e_hist + eps
        a_hist = a_hist + eps
        return float(np.sum((a_hist - e_hist) * np.log(a_hist / e_hist)))

    def check_drift(self) -> Optional[Dict[str, Any]]:
        """Compare the latest window to the preceding window."""
        if len(self.score_history) < 2 * self.window_size:
            return None

        expected = np.array(self.score_history[-2 * self.window_size : -self.window_size])
        actual = np.array(self.score_history[-self.window_size :])
        psi = self._psi(expected, actual)

        alert = None
        if psi > self.drift_threshold:
            alert = {
                "type": "DRIFT",
                "psi": psi,
                "threshold": self.drift_threshold,
                "message": f"Score distribution drift detected (PSI={psi:.4f}). Consider retraining.",
            }
            self.alerts.append(alert)
        return alert

    def get_summary(self) -> Dict[str, Any]:
        recent = self.score_history[-self.window_size:] if self.score_history else []
        return {
            "total_predictions": len(self.score_history),
            "recent_mean_score": float(np.mean(recent)) if recent else None,
            "recent_std_score": float(np.std(recent)) if recent else None,
            "active_alerts": len(self.alerts),
        }


# ---------------------------------------------------------------------------
# Unified Adversarial Defense Façade
# ---------------------------------------------------------------------------
class AdversarialDefenseSystem:
    """
    Orchestrates all defence components into a single interface consumed
    by the HEBAP-FDS pipeline.
    """

    def __init__(
        self,
        model_predict_fn: Callable[[np.ndarray], float],
        input_dim: int,
        ensemble_models: Optional[List[Callable[[np.ndarray], float]]] = None,
        epsilon: float = 0.1,
    ):
        self.sanitizer = InputSanitizer(input_dim, epsilon=epsilon)
        self.trainer = AdversarialTrainer(model_predict_fn, epsilon=epsilon)
        self.ensemble = (
            EnsembleDefense(ensemble_models)
            if ensemble_models
            else None
        )
        self.monitor = ModelMonitor()

    def sanitize(self, x: np.ndarray) -> np.ndarray:
        return self.sanitizer.sanitize(x)

    def predict_with_defense(self, x: np.ndarray) -> Dict[str, Any]:
        clean_x = self.sanitize(x)
        if self.ensemble:
            result = self.ensemble.predict(clean_x)
        else:
            score = self.trainer.predict(clean_x)
            result = {"decision": 1 if score >= 0.5 else 0, "mean_score": score}

        self.monitor.log_prediction(result["mean_score"])
        result["monitor"] = self.monitor.get_summary()
        return result


# ---------------------------------------------------------------------------
# Smoke test
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    dim = 10
    w = np.random.randn(dim) * 0.5

    def model_fn(x: np.ndarray) -> float:
        return float(1.0 / (1.0 + np.exp(-np.dot(w, x[:dim]))))

    # --- Input Sanitizer ---
    san = InputSanitizer(dim, feature_ranges={0: (-2, 2), 1: (-2, 2)})
    clean_data = np.random.randn(200, dim) * 0.5
    san.fit_denoiser(clean_data, epochs=30)

    noisy = clean_data[0] + np.random.randn(dim) * 0.3
    cleaned = san.sanitize(noisy)
    print(f"Sanitizer  | Noisy L2={np.linalg.norm(noisy - clean_data[0]):.4f}  "
          f"Cleaned L2={np.linalg.norm(cleaned - clean_data[0]):.4f}")

    # --- Adversarial Trainer ---
    at = AdversarialTrainer(model_fn, epsilon=0.15)
    x_orig = clean_data[0]
    x_adv = at.generate_adversarial(x_orig)
    print(f"PGD Attack | Original score={model_fn(x_orig):.4f}  "
          f"Adversarial score={model_fn(x_adv):.4f}  "
          f"Perturbation L2={np.linalg.norm(x_adv - x_orig):.4f}")

    # --- Ensemble ---
    models = [
        lambda x, w=np.random.randn(dim) * 0.5: float(1 / (1 + np.exp(-np.dot(w, x[:dim]))))
        for _ in range(5)
    ]
    ens = EnsembleDefense(models)
    res = ens.predict(clean_data[0])
    print(f"Ensemble   | Decision={res['decision']}  Agreement={res['agreement_ratio']:.0%}  "
          f"Mean={res['mean_score']:.4f}")

    # --- Monitor ---
    mon = ModelMonitor(window_size=50)
    for row in clean_data:
        mon.log_prediction(model_fn(row))
    drift = mon.check_drift()
    print(f"Monitor    | {mon.get_summary()}  Drift alert={drift}")
