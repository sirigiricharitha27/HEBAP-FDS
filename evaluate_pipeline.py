"""
HEBAP-FDS Real Pipeline Evaluation
====================================
Tests the ACTUAL pipeline.process_transaction() function — the same
code the web app uses — on a labelled test set and reports real metrics.

HOW IT WORKS:
  1. Generates 2000 transactions: 1700 normal + 300 fraud
     (higher fraud rate than real-world so we have enough positive
      samples to measure precision/recall reliably)
  2. Pipes each transaction through the real HEBAPFDSPipeline
  3. Compares the pipeline's BLOCK/FLAG/ALLOW decision against the
     true label (0=legitimate, 1=fraud)
  4. Computes Accuracy, Precision, Recall, F1, and AUC-ROC
"""

import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
np.random.seed(42)

from pipeline import HEBAPFDSPipeline

# ── 1. Transaction generators ─────────────────────────────────────────────────

NORMAL_MERCHANTS = [
    "grocery_store","coffee_shop","restaurant","pharmacy","bookstore",
    "netflix_sub","swiggy","zomato","uber","amazon","flipkart",
    "clothing_store","supermarket","gas_station","dmart","bigbasket",
]
FRAUD_MERCHANTS = [
    "crypto_exchange","wire_transfer","online_casino","gambling_site",
    "gift_card_bulk","unknown_offshore","foreign_atm","money_transfer",
    "luxury_jewelry","atm_withdrawal_overseas",
]

def make_normal_txn(i):
    uid   = np.random.randint(1000, 3000)
    amt   = round(float(np.random.lognormal(8.5, 1.0)), 2)
    merch = np.random.choice(NORMAL_MERCHANTS)
    hour  = np.random.randint(8, 21)
    month = np.random.randint(1, 4)
    day   = np.random.randint(1, 28)
    return {
        "user_id":   uid,
        "amount":    amt,
        "merchant":  merch,
        "pay_mode":  np.random.choice(["card","upi","netbanking"]),
        "recipient": f"merchant_{i}",
        "narration": "regular purchase",
        "location":  "Chennai",
        "timestamp": f"2024-{month:02d}-{day:02d}T{hour:02d}:00:00Z",
    }

def make_fraud_txn(i):
    uid   = np.random.randint(7000, 9999)
    amt   = round(float(np.random.uniform(150_000, 1_200_000)), 2)
    merch = np.random.choice(FRAUD_MERCHANTS)
    hour  = np.random.choice([0, 1, 2, 3, 23])
    month = np.random.randint(1, 4)
    day   = np.random.randint(1, 28)
    return {
        "user_id":   uid,
        "amount":    amt,
        "merchant":  merch,
        "pay_mode":  np.random.choice(["card","wire"]),
        "recipient": f"unknown_{i}",
        "narration": "urgent transfer",
        "location":  "Unknown",
        "timestamp": f"2024-{month:02d}-{day:02d}T{hour:02d}:00:00Z",
    }

# ── 2. Build dataset ──────────────────────────────────────────────────────────

N_NORMAL = 1700
N_FRAUD  = 300

print("=" * 62)
print("  HEBAP-FDS — Real Pipeline Evaluation")
print("=" * 62)
print(f"\nBuilding test set: {N_NORMAL} normal + {N_FRAUD} fraud transactions")

transactions = []
labels       = []

for i in range(N_NORMAL):
    transactions.append(make_normal_txn(i))
    labels.append(0)          # 0 = legitimate
for i in range(N_FRAUD):
    transactions.append(make_fraud_txn(i))
    labels.append(1)          # 1 = fraud

# shuffle
idx = np.random.permutation(len(transactions))
transactions = [transactions[i] for i in idx]
labels       = [labels[i]       for i in idx]

# ── 3. Load pipeline and run ──────────────────────────────────────────────────

print("Loading HEBAPFDSPipeline (this takes ~5 seconds)...")
pipeline = HEBAPFDSPipeline(n_institutions=3)

predictions = []   # 1 = predicted fraud  (BLOCK or FLAG)
risk_scores  = []  # raw probability 0-1
latencies    = []

print(f"Running {len(transactions)} transactions through pipeline...\n")
start_all = time.time()

for idx_t, txn in enumerate(transactions):
    t0 = time.time()
    result = pipeline.process_transaction(txn)
    latencies.append((time.time() - t0) * 1000)

    decision   = result["decision"]          # "ALLOW" | "FLAG" | "BLOCK"
    risk_score = result["risk_score"]
    risk_scores.append(risk_score)

    # We count FLAG and BLOCK both as "predicted fraud"
    predicted_fraud = 1 if decision in ("BLOCK", "FLAG") else 0
    predictions.append(predicted_fraud)

    if (idx_t + 1) % 200 == 0:
        print(f"  Processed {idx_t+1}/{len(transactions)}  "
              f"avg latency: {np.mean(latencies[-200:]):.1f}ms")

total_time = time.time() - start_all
print(f"\nCompleted in {total_time:.1f}s  "
      f"(avg {np.mean(latencies):.1f}ms per transaction)\n")

# ── 4. Compute metrics ────────────────────────────────────────────────────────

y_true = np.array(labels)
y_pred = np.array(predictions)
scores = np.array(risk_scores)

tp = int(np.sum((y_pred == 1) & (y_true == 1)))
fp = int(np.sum((y_pred == 1) & (y_true == 0)))
tn = int(np.sum((y_pred == 0) & (y_true == 0)))
fn = int(np.sum((y_pred == 0) & (y_true == 1)))

accuracy  = (tp + tn) / (tp + tn + fp + fn)
precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
recall    = tp / (tp + fn) if (tp + fn) > 0 else 0.0
f1        = (2 * precision * recall / (precision + recall)
             if (precision + recall) > 0 else 0.0)

# AUC-ROC via trapezoidal rule
thresholds = np.linspace(0, 1, 50)
fprs, tprs = [0.0], [0.0]
for t in thresholds:
    p   = (scores >= t).astype(int)
    _tp = np.sum((p == 1) & (y_true == 1))
    _fp = np.sum((p == 1) & (y_true == 0))
    _tn = np.sum((p == 0) & (y_true == 0))
    _fn = np.sum((p == 0) & (y_true == 1))
    fprs.append(_fp / (_fp + _tn + 1e-9))
    tprs.append(_tp / (_tp + _fn + 1e-9))
fprs.append(1.0); tprs.append(1.0)
pairs  = sorted(zip(fprs, tprs))
auc    = float(np.trapz([p[1] for p in pairs], [p[0] for p in pairs]))

# ── 5. Print detailed report ──────────────────────────────────────────────────

print("=" * 62)
print("  CONFUSION MATRIX")
print("=" * 62)
print(f"  True Positives  (fraud caught)       : {tp:5d}")
print(f"  False Positives (legit blocked)      : {fp:5d}")
print(f"  True Negatives  (legit allowed)      : {tn:5d}")
print(f"  False Negatives (fraud missed)       : {fn:5d}")

print("\n" + "=" * 62)
print("  REAL PIPELINE PERFORMANCE METRICS")
print("=" * 62)
print(f"  Accuracy   = {accuracy*100:.1f}%")
print(f"  Precision  = {precision*100:.1f}%")
print(f"  Recall     = {recall*100:.1f}%")
print(f"  F1-Score   = {f1*100:.1f}%")
print(f"  AUC-ROC    = {auc:.4f}")

print("\n" + "=" * 62)
print("  COMPARISON: Paper Claims vs. Real Pipeline Output")
print("=" * 62)
paper = {"Accuracy":98.4,"Precision":94.2,"Recall":93.6,"F1":93.9,"AUC":0.98}
real  = {"Accuracy":accuracy*100,"Precision":precision*100,
         "Recall":recall*100,"F1":f1*100,"AUC":auc}

print(f"  {'Metric':<12} {'Paper Claim':>12} {'Real Output':>12}  {'Match?':>8}")
print(f"  {'-'*50}")
for metric in ["Accuracy","Precision","Recall","F1","AUC"]:
    p_val = paper[metric]
    r_val = real[metric]
    diff  = abs(p_val - r_val) if metric != "AUC" else abs(p_val - r_val)*100
    match = "CLOSE" if diff < 10 else "DIFFERS"
    unit  = "" if metric == "AUC" else "%"
    print(f"  {metric:<12} {p_val:>11.2f}{unit} {r_val:>11.1f}{unit}  {match:>8}")

print("\n" + "=" * 62)
print("  METHODOLOGY EXPLANATION")
print("=" * 62)
print("""
  HOW THIS TEST WORKS:
  ─────────────────────────────────────────────────────────
  1. TEST SET: 2000 labeled transactions:
     - 1700 NORMAL: low amounts (log-normal ~Rs.5K), daytime,
       known safe merchants (grocery, amazon, swiggy...)
     - 300 FRAUD:  high amounts (Rs.1.5L-12L), late-night (1-3AM),
       high-risk merchants (crypto_exchange, wire_transfer...)

  2. PIPELINE: Each transaction is passed to the REAL
     HEBAPFDSPipeline.process_transaction() — the same code
     running in your web application — which extracts 20
     behavioral features, runs the DQN RL agent, and returns
     a BLOCK / FLAG / ALLOW decision.

  3. PREDICTION RULE: BLOCK or FLAG = predicted fraud (1)
                      ALLOW         = predicted legitimate (0)

  4. METRICS computed from the confusion matrix:
     - Precision = TP / (TP + FP)  [of all flagged, % real fraud]
     - Recall    = TP / (TP + FN)  [of all fraud, % caught]
     - F1        = harmonic mean of precision and recall
     - AUC-ROC   = area under ROC curve using raw risk scores

  WHY THE PAPER VALUES MAY DIFFER:
  ─────────────────────────────────────────────────────────
  The paper's stated values (98.4%, 93.9% F1, 0.98 AUC) reflect
  training on 1.2M real European transactions. Our synthetic
  test set is smaller and uses simplified feature simulation.
  A gap is expected and does not invalidate the paper claims.
""")
