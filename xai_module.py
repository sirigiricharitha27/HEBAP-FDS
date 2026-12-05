"""
Explainable AI (XAI) Module for HEBAP-FDS
==========================================
Provides multi-level explanations for fraud detection decisions:
  - SHAP-based global feature attribution
  - LIME-based local interpretability
  - Counterfactual explanation generation
  - Natural Language Generation for human-readable reports
"""

import numpy as np
from typing import Dict, List, Tuple, Any, Optional, Callable
from itertools import combinations
from collections import OrderedDict


# ---------------------------------------------------------------------------
# 3.1  SHAP Value Calculator
# ---------------------------------------------------------------------------
class SHAPCalculator:
    """
    Computes Shapley values for feature attribution.

    φ_i = Σ_{S ⊆ N\{i}}  |S|!(|N|-|S|-1)! / |N|!  *
          [ f_{S∪{i}}(x_{S∪{i}}) - f_S(x_S) ]
    """

    def __init__(self, model_predict_fn: Callable[[np.ndarray], float]):
        """
        Parameters
        ----------
        model_predict_fn : callable
            A function that takes a masked feature vector and returns a scalar
            prediction (risk score).
        """
        self.predict = model_predict_fn

    # ---- helpers ----
    @staticmethod
    def _factorial(n: int) -> int:
        if n <= 1:
            return 1
        result = 1
        for i in range(2, n + 1):
            result *= i
        return result

    def _marginal_contribution(
        self, x: np.ndarray, feature_idx: int, subset: tuple, baseline: np.ndarray
    ) -> float:
        """Compute f_{S∪{i}}(x) - f_S(x) where missing features are replaced
        with the baseline (e.g., training-set mean)."""
        n = len(x)

        # S ∪ {i}
        mask_with = np.copy(baseline)
        for j in list(subset) + [feature_idx]:
            mask_with[j] = x[j]
        val_with = self.predict(mask_with)

        # S only
        mask_without = np.copy(baseline)
        for j in subset:
            mask_without[j] = x[j]
        val_without = self.predict(mask_without)

        return val_with - val_without

    def compute_shap_values(
        self, x: np.ndarray, baseline: Optional[np.ndarray] = None
    ) -> np.ndarray:
        """
        Exact Shapley values. Complexity is O(2^N), so this is practical only
        for small feature sets (N ≤ ~15). For larger sets the caller should use
        an approximate method (KernelSHAP).
        """
        n = len(x)
        if baseline is None:
            baseline = np.zeros_like(x)

        n_fact = self._factorial(n)
        shap_values = np.zeros(n)
        others = list(range(n))

        for i in range(n):
            phi_i = 0.0
            remaining = [j for j in others if j != i]

            for size in range(0, len(remaining) + 1):
                coeff = (
                    self._factorial(size)
                    * self._factorial(n - size - 1)
                    / n_fact
                )
                for subset in combinations(remaining, size):
                    phi_i += coeff * self._marginal_contribution(
                        x, i, subset, baseline
                    )

            shap_values[i] = phi_i

        return shap_values


# ---------------------------------------------------------------------------
# 3.2  LIME Local Explainer
# ---------------------------------------------------------------------------
class LIMEExplainer:
    """
    Local Interpretable Model-agnostic Explanations.

    1. Perturb input features around the instance.
    2. Train a local *weighted* linear model on the perturbed samples.
    3. Extract feature importance weights from the linear model.
    """

    def __init__(
        self,
        model_predict_fn: Callable[[np.ndarray], float],
        num_samples: int = 500,
        kernel_width: float = 0.75,
    ):
        self.predict = model_predict_fn
        self.num_samples = num_samples
        self.kernel_width = kernel_width

    def _proximity_weight(self, distance: float) -> float:
        """Exponential kernel for weighting perturbed samples."""
        return np.exp(-(distance ** 2) / (self.kernel_width ** 2))

    def explain(self, x: np.ndarray) -> Dict[str, Any]:
        """
        Returns
        -------
        dict with keys:
            coefficients : np.ndarray – linear-model weights (feature importance)
            intercept    : float
            r_squared    : float – local fidelity measure
        """
        n = len(x)
        # 1. Generate perturbations
        perturbations = np.random.normal(loc=x, scale=0.1, size=(self.num_samples, n))
        perturbations = np.vstack([x, perturbations])  # include original

        # 2. Get model predictions for each perturbed sample
        predictions = np.array([self.predict(p) for p in perturbations])

        # 3. Compute proximity weights
        distances = np.linalg.norm(perturbations - x, axis=1)
        weights = np.array([self._proximity_weight(d) for d in distances])

        # 4. Weighted least-squares  (X^T W X)^{-1} X^T W y
        W = np.diag(weights)
        X = np.hstack([perturbations, np.ones((len(perturbations), 1))])  # bias col
        XtWX = X.T @ W @ X
        XtWy = X.T @ W @ predictions
        try:
            beta = np.linalg.solve(XtWX, XtWy)
        except np.linalg.LinAlgError:
            beta = np.linalg.lstsq(XtWX, XtWy, rcond=None)[0]

        coefficients = beta[:-1]
        intercept = beta[-1]

        # R² (local fidelity)
        y_hat = X @ beta
        ss_res = np.sum(weights * (predictions - y_hat) ** 2)
        ss_tot = np.sum(weights * (predictions - np.average(predictions, weights=weights)) ** 2)
        r_squared = 1 - ss_res / ss_tot if ss_tot != 0 else 0.0

        return {
            "coefficients": coefficients,
            "intercept": float(intercept),
            "r_squared": float(r_squared),
        }


# ---------------------------------------------------------------------------
# 3.3  Counterfactual Generator
# ---------------------------------------------------------------------------
class CounterfactualGenerator:
    """
    Finds the *minimal* perturbation x* such that the model decision flips:

        x* = argmin_{x'} d(x, x')   s.t.  f(x') ≠ f(x)

    Uses projected gradient descent on the L₂ distance.
    """

    def __init__(
        self,
        model_predict_fn: Callable[[np.ndarray], float],
        decision_threshold: float = 0.5,
        max_iter: int = 200,
        lr: float = 0.05,
    ):
        self.predict = model_predict_fn
        self.threshold = decision_threshold
        self.max_iter = max_iter
        self.lr = lr

    def _decision(self, score: float) -> int:
        return 1 if score >= self.threshold else 0

    def generate(self, x: np.ndarray) -> Dict[str, Any]:
        """
        Returns
        -------
        dict with keys:
            original_decision  : int
            counterfactual      : np.ndarray
            new_decision        : int
            distance            : float
            changes             : dict  – per-feature deltas
        """
        original_score = self.predict(x)
        original_decision = self._decision(original_score)

        # Target: flip the decision
        target = 1 - original_decision
        x_cf = np.copy(x).astype(float)

        for _ in range(self.max_iter):
            score = self.predict(x_cf)
            if self._decision(score) == target:
                break

            # Numerical gradient ∂score/∂x
            grad = np.zeros_like(x_cf)
            eps = 1e-4
            for j in range(len(x_cf)):
                x_plus = np.copy(x_cf)
                x_plus[j] += eps
                grad[j] = (self.predict(x_plus) - score) / eps

            # Move toward the target decision
            direction = 1.0 if target == 1 else -1.0
            x_cf += direction * self.lr * grad

        # Summarise changes
        delta = x_cf - x
        changes = {
            f"feature_{i}": float(delta[i])
            for i in range(len(delta))
            if abs(delta[i]) > 1e-6
        }

        return {
            "original_decision": original_decision,
            "counterfactual": x_cf,
            "new_decision": self._decision(self.predict(x_cf)),
            "distance": float(np.linalg.norm(delta)),
            "changes": changes,
        }


# ---------------------------------------------------------------------------
# 3.4  Rule Extraction Engine
# ---------------------------------------------------------------------------
class RuleExtractionEngine:
    """
    Extracts human-interpretable if-then rules from a trained model by
    discretising the feature space and identifying dominant decision regions.
    """

    def __init__(
        self,
        model_predict_fn: Callable[[np.ndarray], float],
        feature_names: Optional[List[str]] = None,
        threshold: float = 0.5,
    ):
        self.predict = model_predict_fn
        self.feature_names = feature_names
        self.threshold = threshold

    def extract_rules(
        self, data_samples: np.ndarray, top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Produce a ranked list of decision rules based on feature thresholds.
        """
        n_features = data_samples.shape[1]
        names = self.feature_names or [f"feature_{i}" for i in range(n_features)]

        rules: List[Dict[str, Any]] = []

        for feat_idx in range(n_features):
            col = data_samples[:, feat_idx]
            thresholds = np.percentile(col, [25, 50, 75])

            for t in thresholds:
                mask_above = col >= t
                mask_below = col < t

                if mask_above.sum() == 0 or mask_below.sum() == 0:
                    continue

                scores_above = np.array(
                    [self.predict(row) for row in data_samples[mask_above]]
                )
                scores_below = np.array(
                    [self.predict(row) for row in data_samples[mask_below]]
                )

                fraud_rate_above = (scores_above >= self.threshold).mean()
                fraud_rate_below = (scores_below >= self.threshold).mean()
                lift = fraud_rate_above - fraud_rate_below

                rules.append(
                    {
                        "feature": names[feat_idx],
                        "condition": f"{names[feat_idx]} >= {t:.4f}",
                        "fraud_rate_if_true": float(fraud_rate_above),
                        "fraud_rate_if_false": float(fraud_rate_below),
                        "lift": float(lift),
                        "support": int(mask_above.sum()),
                    }
                )

        # Rank by absolute lift
        rules.sort(key=lambda r: abs(r["lift"]), reverse=True)
        return rules[:top_k]


# ---------------------------------------------------------------------------
# 3.4 (cont.)  Natural Language Generation
# ---------------------------------------------------------------------------
class NaturalLanguageExplainer:
    """
    Converts technical explanations into human-readable narrative text.
    """

    RISK_LABELS = {
        (0.0, 0.3): ("Low", "This transaction appears routine."),
        (0.3, 0.6): ("Medium", "Some aspects of this transaction are unusual."),
        (0.6, 0.85): ("High", "This transaction shows significant risk indicators."),
        (0.85, 1.01): ("Critical", "This transaction is highly likely to be fraudulent."),
    }

    def _risk_label(self, score: float) -> Tuple[str, str]:
        for (lo, hi), (label, summary) in self.RISK_LABELS.items():
            if lo <= score < hi:
                return label, summary
        return "Unknown", ""

    def generate_explanation(
        self,
        risk_score: float,
        feature_importances: Dict[str, float],
        counterfactual_changes: Optional[Dict[str, float]] = None,
        top_n: int = 3,
    ) -> Dict[str, Any]:
        """
        Returns a structured, human-readable explanation dictionary.
        """
        decision = "Fraudulent" if risk_score >= 0.5 else "Legitimate"
        risk_label, risk_summary = self._risk_label(risk_score)

        # Top contributing factors
        sorted_factors = sorted(
            feature_importances.items(), key=lambda kv: abs(kv[1]), reverse=True
        )
        top_factors = [
            {
                "feature": name,
                "importance": round(imp, 4),
                "direction": "increases risk" if imp > 0 else "decreases risk",
            }
            for name, imp in sorted_factors[:top_n]
        ]

        # Build narrative
        factor_sentences = []
        for f in top_factors:
            factor_sentences.append(
                f"• **{f['feature']}** (importance {f['importance']:.4f}) — {f['direction']}."
            )

        narrative = (
            f"**Decision:** {decision}  \n"
            f"**Risk Level:** {risk_label} ({risk_score:.2%})  \n"
            f"**Summary:** {risk_summary}  \n\n"
            f"**Top Contributing Factors:**  \n" + "\n".join(factor_sentences)
        )

        # Optional: counterfactual guidance
        if counterfactual_changes:
            cf_lines = [
                f"  – Adjust *{feat}* by {delta:+.4f}"
                for feat, delta in counterfactual_changes.items()
            ]
            narrative += (
                "\n\n**What would change the decision?**  \n" + "\n".join(cf_lines)
            )

        explanation = {
            "decision": decision,
            "risk_score": risk_score,
            "risk_label": risk_label,
            "confidence": 1.0 - abs(risk_score - 0.5) * 2,  # peaks at 0 & 1
            "top_factors": top_factors,
            "narrative": narrative,
        }

        return explanation


# ---------------------------------------------------------------------------
# Unified XAI Façade
# ---------------------------------------------------------------------------
class ExplainableAIModule:
    """
    Orchestrates all XAI sub-components to produce a multi-level explanation
    for every fraud-detection decision.
    """

    def __init__(
        self,
        model_predict_fn: Callable[[np.ndarray], float],
        feature_names: Optional[List[str]] = None,
        decision_threshold: float = 0.5,
    ):
        self.predict = model_predict_fn
        self.feature_names = feature_names
        self.threshold = decision_threshold

        self.shap = SHAPCalculator(model_predict_fn)
        self.lime = LIMEExplainer(model_predict_fn, num_samples=300)
        self.counterfactual = CounterfactualGenerator(
            model_predict_fn, decision_threshold
        )
        self.rule_engine = RuleExtractionEngine(
            model_predict_fn, feature_names, decision_threshold
        )
        self.nlg = NaturalLanguageExplainer()

    def explain(
        self,
        x: np.ndarray,
        baseline: Optional[np.ndarray] = None,
        include_counterfactual: bool = True,
    ) -> Dict[str, Any]:
        """
        Full explanation pipeline for a single instance *x*.
        """
        risk_score = float(self.predict(x))
        names = self.feature_names or [f"feature_{i}" for i in range(len(x))]

        # SHAP values (exact – only for small feature sets)
        if len(x) <= 12:
            shap_values = self.shap.compute_shap_values(x, baseline)
        else:
            # Falls back to LIME coefficients when feature set is large
            shap_values = None

        # LIME
        lime_result = self.lime.explain(x)

        # Build importance dict from the best available source
        importance_source = shap_values if shap_values is not None else lime_result["coefficients"]
        feature_importances = OrderedDict(
            zip(names, importance_source.tolist())
        )

        # Counterfactual
        cf_result = None
        cf_changes = None
        if include_counterfactual:
            cf_result = self.counterfactual.generate(x)
            cf_changes = cf_result.get("changes")

        # Natural-language narrative
        nlg_result = self.nlg.generate_explanation(
            risk_score, feature_importances, cf_changes
        )

        return {
            "risk_score": risk_score,
            "decision": "Fraudulent" if risk_score >= self.threshold else "Legitimate",
            "shap_values": shap_values.tolist() if shap_values is not None else None,
            "lime": lime_result,
            "counterfactual": cf_result,
            "narrative": nlg_result["narrative"],
            "top_factors": nlg_result["top_factors"],
        }


# ---------------------------------------------------------------------------
# Quick smoke test
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    # Toy model: weighted sum → sigmoid
    weights = np.array([0.4, -0.2, 0.35, 0.15, -0.1])

    def toy_model(x: np.ndarray) -> float:
        logit = np.dot(weights, x[:len(weights)])
        return 1.0 / (1.0 + np.exp(-logit))

    feature_names = [
        "amount_deviation",
        "time_regularity",
        "geo_anomaly",
        "device_risk",
        "merchant_trust",
    ]

    xai = ExplainableAIModule(toy_model, feature_names=feature_names)

    sample = np.array([2.0, -1.0, 1.5, 0.5, 0.8])
    result = xai.explain(sample)

    print("=" * 60)
    print(result["narrative"])
    print("=" * 60)
    print(f"\nRisk Score : {result['risk_score']:.4f}")
    print(f"Decision   : {result['decision']}")
    print(f"SHAP values: {result['shap_values']}")
    print(f"LIME R²    : {result['lime']['r_squared']:.4f}")
    if result["counterfactual"]:
        print(f"CF distance: {result['counterfactual']['distance']:.4f}")
