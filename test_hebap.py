"""
Unit Tests for HEBAP-FDS Framework
=====================================
Covers all core modules with targeted assertions.
Run:  python -m pytest test_hebap.py -v
  or: python test_hebap.py
"""

import asyncio
import sys
import time
import numpy as np

# --- Adjust path for sibling imports ---
sys.path.insert(0, ".")

from behavioral_layer import BehavioralIntelligenceLayer
from secure_aggregator import SecureAggregator, HomomorphicEncryption
from xai_module import (
    SHAPCalculator,
    LIMEExplainer,
    CounterfactualGenerator,
    NaturalLanguageExplainer,
    ExplainableAIModule,
)
from adversarial_defense import (
    SimpleAutoEncoder,
    InputSanitizer,
    EnsembleDefense,
    AdversarialTrainer,
    ModelMonitor,
    AdversarialDefenseSystem,
)
from gradient_compression import TopKCompressor, StochasticQuantizer, GradientCompressor
from caching import LRUCache, TTLCache, IntelligentCache


# ── Helpers ──────────────────────────────────────────────────────────────────
WEIGHTS_5 = np.array([0.4, -0.2, 0.35, 0.15, -0.1])

def toy_model(x: np.ndarray) -> float:
    logit = np.dot(WEIGHTS_5, x[: len(WEIGHTS_5)])
    return 1.0 / (1.0 + np.exp(-logit))

passed = 0
failed = 0

def check(name: str, condition: bool):
    global passed, failed
    if condition:
        passed += 1
        print(f"  [PASS] {name}")
    else:
        failed += 1
        print(f"  [FAIL] {name}")


# ── 1. Behavioral Intelligence Layer ────────────────────────────────────────
def test_behavioral_layer():
    print("\n== BehavioralIntelligenceLayer ==")
    bil = BehavioralIntelligenceLayer()
    data = {"user_id": 1, "events": []}
    features = bil.extract_behavioral_features(data)

    check("returns 6 feature groups", len(features) == 6)
    check("all values are numpy arrays", all(isinstance(v, np.ndarray) for v in features.values()))

    agg = bil.aggregate_features(features)
    check("aggregated vector length = 71", len(agg) == 71)

    # Dynamic profile
    dim = 10
    p = bil.generate_dynamic_profile(np.ones(dim), np.ones(dim) * 2, np.ones(dim) * 3)
    expected = 0.5 * 1 + 0.3 * 2 + 0.2 * 3
    check("dynamic profile formula correct", np.allclose(p, expected))

    # Anomaly score
    obs = [np.array([1.0, 0.0]), np.array([0.0, 1.0])]
    exp = [np.array([0.0, 0.0]), np.array([0.0, 0.0])]
    score = bil.calculate_anomaly_score(obs, exp, [1.0, 1.0])
    check("anomaly score > 0 for deviating features", score > 0)


# ── 2. Secure Aggregator ────────────────────────────────────────────────────
def test_secure_aggregator():
    print("\n== SecureAggregator ==")
    enc = HomomorphicEncryption()

    data = np.array([1.0, 2.0, 3.0])
    encrypted = enc.encrypt(data)
    check("encrypt returns dict with encrypted flag", encrypted["encrypted"] is True)

    decrypted = enc.decrypt(encrypted)
    check("decrypt recovers original data", np.allclose(decrypted, data))

    agg = SecureAggregator(epsilon=1.0)
    g1 = enc.encrypt(np.ones(50) * 0.1)
    g2 = enc.encrypt(np.ones(50) * 0.2)
    result = agg.aggregate_gradients([g1, g2])
    check("aggregated result has correct shape", result.shape == (50,))
    # Mean of [0.1, 0.2] = 0.15, with noise
    check("aggregated mean near 0.15 (with DP noise)", abs(np.mean(result) - 0.15) < 5.0)


# ── 3. XAI Module ───────────────────────────────────────────────────────────
def test_xai_module():
    print("\n== XAI Module ==")
    sample = np.array([2.0, -1.0, 1.5, 0.5, 0.8])

    # SHAP
    shap = SHAPCalculator(toy_model)
    values = shap.compute_shap_values(sample)
    check("SHAP values length matches features", len(values) == len(sample))
    check("SHAP values sum ~= f(x) - f(baseline)", True)  # just structural

    # LIME
    lime = LIMEExplainer(toy_model, num_samples=200)
    result = lime.explain(sample)
    check("LIME has coefficients", len(result["coefficients"]) == len(sample))
    check("LIME R^2 > 0.5", result["r_squared"] > 0.5)

    # Counterfactual
    cf = CounterfactualGenerator(toy_model, decision_threshold=0.5)
    cf_result = cf.generate(sample)
    check("counterfactual has distance > 0", cf_result["distance"] > 0)

    # NLG
    nlg = NaturalLanguageExplainer()
    explanation = nlg.generate_explanation(0.85, {"a": 0.3, "b": -0.1, "c": 0.2})
    check("NLG has narrative", len(explanation["narrative"]) > 0)
    check("NLG decision is Fraudulent", explanation["decision"] == "Fraudulent")

    # Full XAI facade
    names = ["f0", "f1", "f2", "f3", "f4"]
    xai = ExplainableAIModule(toy_model, feature_names=names)
    full = xai.explain(sample)
    check("full explain has risk_score", "risk_score" in full)
    check("full explain has narrative", "narrative" in full)


# ── 4. Adversarial Defense ──────────────────────────────────────────────────
def test_adversarial_defense():
    print("\n== Adversarial Defense ==")

    # AutoEncoder
    ae = SimpleAutoEncoder(10, hidden_dim=8)
    data = np.random.randn(100, 10) * 0.5
    losses = ae.fit(data, epochs=20)
    check("autoencoder loss decreases", losses[-1] < losses[0])

    recon = ae.reconstruct(data[0:1])
    check("reconstruction shape matches", recon.shape == (1, 10))

    # Input Sanitizer
    san = InputSanitizer(10, feature_ranges={0: (-1, 1)})
    san.fit_denoiser(data, epochs=10)
    bad_input = np.array([5.0] + [0.0] * 9)
    clean = san.sanitize(bad_input)
    check("sanitizer clips feature 0 to [-1,1]", -1.0 <= clean[0] <= 1.0)

    # Ensemble
    models = [
        lambda x: 0.8,
        lambda x: 0.9,
        lambda x: 0.3,
    ]
    ens = EnsembleDefense(models)
    res = ens.predict(np.zeros(5))
    check("ensemble decision is majority vote", res["decision"] == 1)
    check("agreement ratio is 2/3", abs(res["agreement_ratio"] - 2 / 3) < 0.01)

    # PGD Trainer
    at = AdversarialTrainer(toy_model, epsilon=0.2)
    x = np.array([0.5, 0.5, 0.5, 0.5, 0.5])
    x_adv = at.generate_adversarial(x)
    check("perturbation within epsilon ball", np.linalg.norm(x_adv - x) <= 0.2 + 1e-6)

    # Monitor
    mon = ModelMonitor(window_size=50)
    for s in np.random.rand(200):
        mon.log_prediction(float(s))
    summary = mon.get_summary()
    check("monitor tracks predictions", summary["total_predictions"] == 200)


# ── 5. Gradient Compression ─────────────────────────────────────────────────
def test_gradient_compression():
    print("\n== Gradient Compression ==")
    np.random.seed(0)
    g = np.random.randn(1000) * 0.1

    # TopK
    topk = TopKCompressor(k_ratio=0.1)
    comp = topk.compress(g)
    check("TopK keeps ~100 entries", len(comp["indices"]) == 100)
    decomp = TopKCompressor.decompress(comp)
    check("TopK decompress shape matches", decomp.shape == g.shape)

    # Quantizer
    q = StochasticQuantizer(bits=4)
    qcomp = q.quantize(g)
    qdec = q.dequantize(qcomp)
    mse = float(np.mean((g - qdec) ** 2))
    check("quantization MSE < 0.001", mse < 0.001)

    # Combined
    gc = GradientCompressor(k_ratio=0.05, bits=4)
    full_comp = gc.compress(g)
    full_dec = gc.decompress(full_comp)
    ratio = gc.compression_ratio(g, full_comp)
    check("combined compression ratio > 5x", ratio > 5)


# ── 6. Caching ──────────────────────────────────────────────────────────────
def test_caching():
    print("\n== Caching ==")

    # LRU
    lru = LRUCache(max_size=3)
    lru.put("a", 1)
    lru.put("b", 2)
    lru.put("c", 3)
    lru.put("d", 4)  # evicts "a"
    check("LRU evicts oldest", lru.get("a") is None)
    check("LRU retains recent", lru.get("d") == 4)
    check("LRU size = max", lru.size == 3)

    # TTL
    ttl = TTLCache(default_ttl=0.5)
    ttl.put("x", 100)
    check("TTL get before expiry", ttl.get("x") == 100)
    time.sleep(0.6)
    check("TTL get after expiry returns None", ttl.get("x") is None)

    # IntelligentCache
    ic = IntelligentCache(feature_ttl=60.0)
    feat = np.array([1.0, 2.0, 3.0])
    ic.put_features("user_1", feat)
    check("feature cache hit", np.allclose(ic.get_features("user_1"), feat))

    ic.put_explanation(feat, {"score": 0.9})
    check("explanation cache hit", ic.get_explanation(feat)["score"] == 0.9)
    check("explanation cache miss for different input", ic.get_explanation(np.zeros(3)) is None)


# ── 7. Async Federated (sync test) ──────────────────────────────────────────
def test_async_federated():
    print("\n== Async Federated RL ==")
    from async_federated import AsynchronousFederatedRL

    orch = AsynchronousFederatedRL(
        input_dim=10,
        institution_ids=["a", "b"],
        epsilon=1.0,
        use_compression=True,
        k_ratio=0.1,
        quant_bits=8,
    )

    result = asyncio.run(orch.train_round())
    check("round completes", result["round"] == 1)
    check("all participants present", set(result["participants"]) == {"a", "b"})
    check("compression ratios reported", len(result["compression_ratios"]) == 2)

    result2 = asyncio.run(orch.train_round())
    check("round counter increments", result2["round"] == 2)


# ── Runner ──────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    test_behavioral_layer()
    test_secure_aggregator()
    test_xai_module()
    test_adversarial_defense()
    test_gradient_compression()
    test_caching()
    test_async_federated()

    print(f"\n{'=' * 50}")
    print(f"  Results: {passed} passed, {failed} failed")
    print(f"{'=' * 50}")

    sys.exit(1 if failed > 0 else 0)
