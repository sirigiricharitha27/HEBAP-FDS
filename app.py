"""
HEBAP-FDS Web App — Full RBAC Edition
======================================
Role-based access control with 4 roles:
  customer | fraud_analyst | bank_admin | sys_admin
Run:  python app.py  →  http://localhost:5000
Demo accounts (password: Demo@1234):
  customer1 / analyst1 / bankadmin1 / sysadmin1
"""

import sys
import os
import json
import time
import csv
import io
import random
import secrets
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, jsonify, request, send_from_directory, session, Response
from functools import wraps
from behavioral_layer import FEATURE_NAMES, NUM_FEATURES
from pipeline import HEBAPFDSPipeline
from database import (
    init_db, register_user, login_user,
    save_transaction, get_history, get_aggregate_stats,
    get_all_transactions,
    create_fraud_alert, get_fraud_alerts, update_alert_status,
    create_notification, get_notifications, mark_notification_read, get_unread_count,
    get_all_users, update_user_role, update_user_active,
    save_model_log, get_model_logs,
)

app = Flask(__name__, static_folder="static")
app.secret_key = secrets.token_hex(32)

# ---------- Global ML pipeline ----------
pipeline = HEBAPFDSPipeline(n_institutions=3)
federated_rounds = []


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _safe(obj):
    if isinstance(obj, dict):
        return {k: _safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_safe(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, (np.floating, float)):
        v = float(obj)
        return 0.0 if not np.isfinite(v) else v
    if isinstance(obj, (np.integer, int)):
        return int(obj)
    return obj


def require_login(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"ok": False, "error": "Not authenticated"}), 401
        return f(*args, **kwargs)
    return decorated


def require_role(*allowed_roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if "user_id" not in session:
                return jsonify({"ok": False, "error": "Not authenticated"}), 401
            user_role = session.get("role", "customer")
            if user_role not in allowed_roles:
                return jsonify({"ok": False, "error": f"Access denied. Required: {list(allowed_roles)}"}), 403
            return f(*args, **kwargs)
        return decorated
    return decorator


# ─── Auth ────────────────────────────────────────────────────────────────────

@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json(force=True)
    name     = data.get("name", "").strip()
    username = data.get("username", "").strip()
    email    = data.get("email", "").strip()
    password = data.get("password", "")
    phone    = data.get("phone", "").strip()
    role     = data.get("role", "customer")
    if not all([name, username, email, password]):
        return jsonify({"ok": False, "error": "All fields are required"}), 400
    if len(password) < 6:
        return jsonify({"ok": False, "error": "Password must be at least 6 characters"}), 400
    result = register_user(username, name, email, password, role, phone)
    if result["ok"]:
        session["user_id"]  = result["user_id"]
        session["username"] = result["username"]
        session["name"]     = result["name"]
        session["role"]     = result["role"]
    return jsonify(result)


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(force=True)
    username = data.get("username", "").strip()
    password = data.get("password", "")
    result = login_user(username, password)
    if result["ok"]:
        session["user_id"]  = result["user_id"]
        session["username"] = result["username"]
        session["name"]     = result["name"]
        session["role"]     = result["role"]
    return jsonify(result)


@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/me")
def api_me():
    if "user_id" not in session:
        return jsonify({"logged_in": False})
    return jsonify({
        "logged_in": True,
        "user_id":   session["user_id"],
        "username":  session["username"],
        "name":      session["name"],
        "role":      session.get("role", "customer"),
        "unread":    get_unread_count(session["user_id"]),
    })


# ─── Payment (Customer) ──────────────────────────────────────────────────────

@app.route("/api/payment", methods=["POST"])
@require_login
def submit_payment():
    data = request.get_json(force=True)
    required = ["amount", "merchant", "pay_mode", "recipient"]
    for f in required:
        if not data.get(f):
            return jsonify({"ok": False, "error": f"Field '{f}' is required"}), 400

    amount = float(data["amount"])
    if amount <= 0:
        return jsonify({"ok": False, "error": "Amount must be greater than 0"}), 400

    txn = {
        "user_id":   session["user_id"],
        "amount":    amount,
        "merchant":  data["merchant"].strip(),
        "pay_mode":  data.get("pay_mode", "card"),
        "recipient": data.get("recipient", "").strip(),
        "narration": data.get("narration", "").strip(),
        "location":  data.get("location", "").strip(),
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "events":    [],
    }

    start = time.time()
    result = pipeline.process_transaction(txn)
    latency_ms = round((time.time() - start) * 1000, 1)
    result = _safe(result)

    txn_id = save_transaction(session["user_id"], txn, result, latency_ms)

    decision = result.get("decision", "ALLOW")

    # Create fraud alert + notification for suspicious transactions
    if decision in ("BLOCK", "FLAG"):
        alert_id = create_fraud_alert(
            txn_id, session["user_id"], decision, result.get("risk_score", 0)
        )
        notif_title = "🚨 Suspicious Transaction Detected" if decision == "BLOCK" else "⚠️ Transaction Flagged for Review"
        notif_msg = (
            f"A {decision} was issued for ₹{amount:,.2f} payment to {txn['merchant']}. "
            f"Risk score: {result.get('risk_score', 0):.2f}. "
            f"Please confirm or report this transaction."
        )
        create_notification(
            session["user_id"], notif_title, notif_msg,
            notif_type="FRAUD_ALERT" if decision == "BLOCK" else "CONFIRM_REQUEST",
            txn_id=txn_id, alert_id=alert_id, action="confirm_or_reject"
        )

    return jsonify({
        "ok":         True,
        "txn_id":     txn_id,
        "txn": {
            "amount":    txn["amount"],
            "merchant":  txn["merchant"],
            "pay_mode":  txn["pay_mode"],
            "recipient": txn["recipient"],
            "narration": txn["narration"],
            "timestamp": txn["timestamp"],
        },
        "result":     result,
        "latency_ms": latency_ms,
    })


# ─── History & Stats ─────────────────────────────────────────────────────────

@app.route("/api/history")
@require_login
def transaction_history():
    limit = int(request.args.get("limit", 50))
    rows = get_history(session["user_id"], limit)
    return jsonify({"ok": True, "transactions": rows})


@app.route("/api/stats")
@require_login
def my_stats():
    stats = get_aggregate_stats(session["user_id"])
    stats["federated_rounds"] = len(federated_rounds)
    stats["user_profiles"]    = len(pipeline.behavioral_layer.user_profiles)
    stats["rl_stats"]         = _safe(pipeline.scorer.get_rl_stats())
    return jsonify(_safe(stats))


# ─── Notifications (Customer) ─────────────────────────────────────────────

@app.route("/api/notifications")
@require_login
def get_my_notifications():
    unread_only = request.args.get("unread_only", "false").lower() == "true"
    notifs = get_notifications(session["user_id"], unread_only)
    return jsonify({"ok": True, "notifications": notifs})


@app.route("/api/notifications/<int:nid>/read", methods=["POST"])
@require_login
def read_notification(nid):
    mark_notification_read(nid, session["user_id"])
    return jsonify({"ok": True})


@app.route("/api/notifications/<int:nid>/confirm", methods=["POST"])
@require_login
def confirm_transaction(nid):
    mark_notification_read(nid, session["user_id"])
    return jsonify({"ok": True, "message": "Transaction confirmed as legitimate."})


@app.route("/api/notifications/<int:nid>/reject", methods=["POST"])
@require_login
def reject_transaction(nid):
    mark_notification_read(nid, session["user_id"])
    # Create a follow-up notification
    create_notification(
        session["user_id"],
        "✅ Fraud Report Received",
        "Your fraud report has been submitted. Our team will investigate within 24 hours.",
        notif_type="INFO"
    )
    return jsonify({"ok": True, "message": "Fraud report submitted. Investigation initiated."})


@app.route("/api/unread-count")
@require_login
def unread_count():
    return jsonify({"ok": True, "count": get_unread_count(session["user_id"])})


# ─── Fraud Alerts (Analyst / Admin) ──────────────────────────────────────────

@app.route("/api/fraud-alerts")
@require_role("fraud_analyst", "bank_admin", "sys_admin")
def list_fraud_alerts():
    status = request.args.get("status", None)
    limit  = int(request.args.get("limit", 100))
    alerts = get_fraud_alerts(status, limit)
    return jsonify({"ok": True, "alerts": alerts})


@app.route("/api/fraud-alerts/<int:aid>/status", methods=["PUT"])
@require_role("fraud_analyst", "bank_admin", "sys_admin")
def update_fraud_alert(aid):
    data   = request.get_json(force=True)
    status = data.get("status", "investigating")
    notes  = data.get("notes", "")
    ok = update_alert_status(aid, status, session["user_id"], notes)
    return jsonify({"ok": ok})


# ─── All Transactions (Analyst / Admin) ──────────────────────────────────────

@app.route("/api/transactions/all")
@require_role("fraud_analyst", "bank_admin", "sys_admin")
def all_transactions():
    limit  = int(request.args.get("limit", 200))
    dec    = request.args.get("decision", None)
    search = request.args.get("search", None)
    rows   = get_all_transactions(limit, dec, search)
    return jsonify({"ok": True, "transactions": rows})


# ─── Admin: User Management ───────────────────────────────────────────────────

@app.route("/api/users")
@require_role("bank_admin", "sys_admin")
def list_users():
    return jsonify({"ok": True, "users": get_all_users()})


@app.route("/api/users/<int:uid>/role", methods=["PUT"])
@require_role("bank_admin", "sys_admin")
def change_user_role(uid):
    data = request.get_json(force=True)
    role = data.get("role", "customer")
    ok   = update_user_role(uid, role)
    return jsonify({"ok": ok})


@app.route("/api/users/<int:uid>/active", methods=["PUT"])
@require_role("bank_admin", "sys_admin")
def change_user_active(uid):
    data      = request.get_json(force=True)
    is_active = bool(data.get("is_active", True))
    ok        = update_user_active(uid, is_active)
    return jsonify({"ok": ok})


# ─── Admin: System-Wide Stats ─────────────────────────────────────────────────

@app.route("/api/admin/stats")
@require_role("bank_admin", "sys_admin", "fraud_analyst")
def admin_stats():
    stats = get_aggregate_stats()
    stats["total_users"]      = len(get_all_users())
    stats["open_alerts"]      = len(get_fraud_alerts(status="open"))
    stats["federated_rounds"] = len(federated_rounds)
    stats["rl_stats"]         = _safe(pipeline.scorer.get_rl_stats())
    return jsonify(_safe(stats))


# ─── Reports / Export ─────────────────────────────────────────────────────────

@app.route("/api/reports/csv")
@require_role("bank_admin", "sys_admin", "fraud_analyst")
def export_csv():
    rows = get_all_transactions(limit=5000)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "ID", "User ID", "User Name", "Amount", "Merchant", "Pay Mode",
        "Recipient", "Narration", "Risk Score", "Decision",
        "Confidence", "Latency ms", "Created At"
    ])
    for r in rows:
        writer.writerow([
            r.get("id"), r.get("user_id"), r.get("user_name", ""),
            r.get("amount"), r.get("merchant"), r.get("pay_mode"),
            r.get("recipient"), r.get("narration"), r.get("risk_score"),
            r.get("decision"), r.get("confidence"), r.get("latency_ms"),
            r.get("created_at"),
        ])
    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=fraud_report.csv"}
    )


@app.route("/api/reports/json")
@require_role("bank_admin", "sys_admin", "fraud_analyst")
def export_json():
    stats  = _safe(get_aggregate_stats())
    alerts = get_fraud_alerts(limit=500)
    txns   = get_all_transactions(limit=500)
    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generated_by": session.get("username"),
        "summary":      stats,
        "fraud_alerts": alerts,
        "transactions": txns,
    }
    return Response(
        json.dumps(report, indent=2),
        mimetype="application/json",
        headers={"Content-Disposition": "attachment; filename=fraud_report.json"}
    )


# ─── Model Monitoring (Sys Admin) ────────────────────────────────────────────

@app.route("/api/model/metrics")
@require_role("sys_admin", "fraud_analyst", "bank_admin")
def model_metrics():
    logs = get_model_logs(limit=30)
    return jsonify({"ok": True, "logs": logs})


@app.route("/api/model/retrain", methods=["POST"])
@require_role("sys_admin")
def trigger_retrain():
    """Simulate a retraining run and log metrics."""
    n = len(get_model_logs()) + 1
    # Simulate improving metrics with some noise
    base_acc  = min(0.97, 0.88 + n * 0.003)
    accuracy  = round(base_acc  + random.uniform(-0.01, 0.01), 4)
    precision = round(min(0.99, base_acc + 0.02 + random.uniform(-0.01, 0.01)), 4)
    recall    = round(min(0.99, base_acc - 0.01 + random.uniform(-0.015, 0.015)), 4)
    f1        = round(2 * precision * recall / (precision + recall), 4)
    fpr       = round(max(0.01, 0.12 - n * 0.004 + random.uniform(-0.005, 0.005)), 4)
    n_samples = random.randint(10000, 50000)

    # Run a real federated round for flavor
    fed_result = _safe(pipeline.run_federated_round())
    federated_rounds.append(fed_result)

    log_id = save_model_log(
        triggered_by=session["user_id"],
        round_num=n,
        accuracy=accuracy,
        precision_s=precision,
        recall_s=recall,
        f1=f1,
        fpr=fpr,
        n_samples=n_samples,
        notes=f"Federated round {len(federated_rounds)} completed"
    )
    return jsonify({
        "ok": True, "log_id": log_id,
        "metrics": {
            "round_num": n, "accuracy": accuracy, "precision": precision,
            "recall": recall, "f1_score": f1, "fpr": fpr, "n_samples": n_samples
        },
        "federated": fed_result
    })


# ─── Federated Learning ───────────────────────────────────────────────────────

@app.route("/api/federated/round", methods=["POST"])
@require_role("sys_admin")
def federated_round():
    start  = time.time()
    result = pipeline.run_federated_round()
    result["duration_ms"] = round((time.time() - start) * 1000, 1)
    result = _safe(result)
    federated_rounds.append(result)
    return jsonify(result)


# ─── Static / Misc ───────────────────────────────────────────────────────────

@app.route("/")
def index():
    return send_from_directory("static", "index.html")


@app.route("/api/features")
def feature_names():
    return jsonify({"features": FEATURE_NAMES, "count": NUM_FEATURES})


@app.route("/api/weights")
@require_login
def model_weights():
    weights  = pipeline.scorer.get_weights().tolist()
    bias     = float(pipeline.scorer.BIAS)
    rl_stats = pipeline.scorer.get_rl_stats()
    return jsonify({
        "features": FEATURE_NAMES,
        "weights":  weights,
        "bias":     bias,
        "threshold": pipeline.DECISION_THRESHOLD,
        "rl_stats": rl_stats,
    })


@app.route("/api/architecture")
def architecture_data():
    layers = [
        {"id": "ingestion",   "name": "Data Ingestion & Preprocessing",       "icon": "🗄️",  "color": "#3b82f6",
         "summary": "Streams raw transaction data from payment gateways. Normalises timestamps, currencies, and merchant codes.",
         "details": ["Real-time event streaming", "Schema validation", "Timestamp alignment", "Deduplication"]},
        {"id": "behavioral",  "name": "Behavioral Intelligence Layer",          "icon": "🧠",  "color": "#8b5cf6",
         "summary": f"Builds per-user profiles from {NUM_FEATURES} engineered features.",
         "details": [f"Extracts {NUM_FEATURES} features per transaction", "Rolling UserProfile (last 100 txns)", "Cyclical time encoding", "Sliding-window velocity"],
         "features": FEATURE_NAMES},
        {"id": "rl_engine",   "name": "Hybrid RL Fraud Detection Engine",      "icon": "⚙️",  "color": "#f59e0b",
         "summary": "DQN + baseline logistic regression hybrid. RL weight grows with experience.",
         "details": [f"Bias = {float(pipeline.scorer.BIAS):.1f}", "Actions: APPROVE, FLAG, BLOCK", "Experience replay (5000 buffer)", "ε-greedy exploration"]},
        {"id": "xai",         "name": "Explainable AI Module",                  "icon": "🔍",  "color": "#22c55e",
         "summary": "SHAP, LIME, Counterfactual, Rule Extraction, and NL narratives for every decision.",
         "details": ["SHAP: exact Shapley values", "LIME: local linear model", "Counterfactual: minimal flip via PGD", "NL Explainer: analyst-readable text"]},
        {"id": "adversarial", "name": "Adversarial Robustness & Security",     "icon": "🛡️",  "color": "#ef4444",
         "summary": "Defense-in-depth: denoising, PGD training, ensemble voting, PSI drift monitoring.",
         "details": ["Auto-encoder denoising + range clipping", "PGD adversarial training ε=0.1", "Ensemble majority vote", "PSI drift monitoring"]},
        {"id": "federated",   "name": "Federated RL & Privacy Layer",           "icon": "🔐",  "color": "#06b6d4",
         "summary": f"Trains across {pipeline.fed_orchestrator.n_institutions} institutions with HE + DP.",
         "details": [f"DP: ε={pipeline.fed_orchestrator.aggregator.epsilon}", "TopK 5% + 4-bit quantisation", "Staleness-aware weighted aggregation"]},
    ]
    return jsonify({"layers": layers})


@app.route("/api/compliance")
def compliance_data():
    return jsonify({"regulations": [
        {"code": "FATF AML/CFT",     "name": "Anti-Money Laundering",         "component": "Behavioral scoring + RL thresholds",  "status": "aligned"},
        {"code": "GDPR Art. 22",     "name": "Right to Explanation",          "component": "LIME/SHAP + NL explainer",            "status": "aligned"},
        {"code": "GDPR Art. 25",     "name": "Data Protection by Design",     "component": "Federated learning + DP",             "status": "aligned"},
        {"code": "PSD2 SCA",         "name": "Strong Customer Authentication", "component": "Step-up verification (RL FLAG)",      "status": "aligned"},
        {"code": "SOC 2 / ISO 27001","name": "Security Controls",             "component": "Adversarial defense + monitoring",    "status": "aligned"},
        {"code": "FFIEC SR 11-7",    "name": "Model Risk Management",         "component": "Rule extraction + distillation",      "status": "aligned"},
        {"code": "CFPB",             "name": "Fair Lending",                  "component": "Feature attribution via SHAP",        "status": "aligned"},
    ]})


if __name__ == "__main__":
    init_db()
    print("=" * 60)
    print("  HEBAP-FDS  —  Hybrid Explainable Behavior Analysis Platform")
    print("  http://localhost:5000")
    print()
    print("  Demo accounts (password: Demo@1234):")
    print("    customer1   -> Customer Dashboard")
    print("    analyst1    -> Fraud Analyst Dashboard")
    print("    bankadmin1  -> Bank Admin Dashboard")
    print("    sysadmin1   -> System Admin Dashboard")
    print("=" * 60)
    app.run(host="0.0.0.0", port=5000, debug=False)
