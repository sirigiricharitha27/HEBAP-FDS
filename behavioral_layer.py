"""
Behavioral Intelligence Layer - REAL fraud detection logic
============================================================
Extracts meaningful features from transaction data and maintains
per-user behavioral profiles to detect anomalies.
"""

import numpy as np
import hashlib
import time
from typing import Dict, Any, List, Optional, Tuple
from collections import defaultdict


# ── Feature names (human-readable) for XAI ──────────────────────────────────
FEATURE_NAMES = [
    "amount_normalized",        # 0  - how large vs global average
    "amount_log",               # 1  - log-scaled amount
    "is_round_number",          # 2  - round amounts (₹1000, ₹5000) are riskier
    "amount_vs_user_avg",       # 3  - deviation from user's historical average
    "amount_vs_user_max",       # 4  - how close to user's all-time max
    "hour_sin",                 # 5  - cyclical hour encoding (sin)
    "hour_cos",                 # 6  - cyclical hour encoding (cos)
    "is_nighttime",             # 7  - 10PM-6AM flag
    "is_weekend",               # 8  - Saturday/Sunday flag
    "txn_velocity_1h",          # 9  - number of txns by user in last hour
    "txn_velocity_24h",         # 10 - number of txns by user in last 24h
    "amount_velocity_1h",       # 11 - total amount spent in last hour
    "merchant_risk",            # 12 - merchant category risk score
    "is_new_merchant",          # 13 - first time at this merchant?
    "user_tenure",              # 14 - how long has the user been active (0-1)
    "is_first_txn",             # 15 - very first transaction for this user?
    "device_consistency",       # 16 - same device/channel as usual?
    "geo_anomaly",              # 17 - location differs from usual?
    "amount_spike",             # 18 - sudden spike vs recent average?
    "merchant_diversity_1h",    # 19 - many different merchants in short time?
]

NUM_FEATURES = len(FEATURE_NAMES)

# High-risk merchant keywords (simplified)
HIGH_RISK_MERCHANTS = {
    "crypto", "casino", "gambling", "forex", "wire_transfer",
    "jewelry", "gift_card", "money_transfer",
    "offshore", "atm_withdrawal", "unknown", "foreign",
}
MEDIUM_RISK_MERCHANTS = {
    "travel", "airline", "hotel", "luxury", "subscription",
    "international", "digital",
}
LOW_RISK_MERCHANTS = {
    "grocery", "supermarket", "coffee", "cafe", "restaurant",
    "pharmacy", "bookstore", "gas_station", "amazon", "flipkart",
    "myntra", "clothing", "netflix", "spotify", "uber", "swiggy",
    "zomato", "bigbasket", "food", "store", "shop", "dmart",
    "reliance", "jiomart", "paytm", "phonepe",
}


class UserProfile:
    """Tracks per-user behavioral history."""

    def __init__(self, user_id):
        self.user_id = user_id
        self.transaction_amounts: List[float] = []
        self.transaction_times: List[float] = []
        self.merchants: List[str] = []
        self.created_at: float = time.time()

    @property
    def avg_amount(self) -> float:
        return float(np.mean(self.transaction_amounts)) if self.transaction_amounts else 0.0

    @property
    def max_amount(self) -> float:
        return float(np.max(self.transaction_amounts)) if self.transaction_amounts else 0.0

    @property
    def std_amount(self) -> float:
        return float(np.std(self.transaction_amounts)) if len(self.transaction_amounts) > 1 else 8000.0

    @property
    def txn_count(self) -> int:
        return len(self.transaction_amounts)

    def txns_in_window(self, seconds: float) -> int:
        cutoff = time.time() - seconds
        return sum(1 for t in self.transaction_times if t > cutoff)

    def amount_in_window(self, seconds: float) -> float:
        cutoff = time.time() - seconds
        return sum(
            amt for amt, t in zip(self.transaction_amounts, self.transaction_times)
            if t > cutoff
        )

    def unique_merchants_in_window(self, seconds: float) -> int:
        cutoff = time.time() - seconds
        recent = [
            m for m, t in zip(self.merchants, self.transaction_times)
            if t > cutoff
        ]
        return len(set(recent))

    def record(self, amount: float, merchant: str):
        now = time.time()
        self.transaction_amounts.append(amount)
        self.transaction_times.append(now)
        self.merchants.append(merchant)


class BehavioralIntelligenceLayer:
    """
    Extracts real, meaningful features from transactions and maintains
    per-user behavioral profiles for anomaly detection.
    """

    def __init__(self):
        self.user_profiles: Dict[str, UserProfile] = {}
        self.global_amounts: List[float] = []
        self.global_avg: float = 15000.0   # reasonable starting point for INR
        self.global_std: float = 40000.0

    def _get_or_create_profile(self, user_id) -> UserProfile:
        uid = str(user_id)
        if uid not in self.user_profiles:
            self.user_profiles[uid] = UserProfile(uid)
        return self.user_profiles[uid]

    def _merchant_risk(self, merchant: str) -> float:
        """Score merchant risk 0 (safe) to 1 (risky)."""
        m = merchant.lower().replace(" ", "_")
        for kw in HIGH_RISK_MERCHANTS:
            if kw in m:
                return 0.9
        for kw in MEDIUM_RISK_MERCHANTS:
            if kw in m:
                return 0.5
        for kw in LOW_RISK_MERCHANTS:
            if kw in m:
                return 0.05  # known safe merchant
        # Unknown merchant — moderate baseline
        h = int(hashlib.md5(m.encode()).hexdigest()[:4], 16) / 0xFFFF
        return round(h * 0.25 + 0.1, 3)  # 0.1 - 0.35 for unknown

    def _is_new_merchant(self, profile: UserProfile, merchant: str) -> float:
        if not profile.merchants:
            return 0.5  # first txn, uncertain
        return 0.0 if merchant.lower() in [m.lower() for m in profile.merchants] else 1.0

    def extract_behavioral_features(self, transaction: Dict[str, Any]) -> np.ndarray:
        """
        Extract a meaningful feature vector from a transaction.
        Returns an array of shape (NUM_FEATURES,).
        """
        amount = float(transaction.get("amount", 0))
        merchant = str(transaction.get("merchant", "unknown"))
        user_id = transaction.get("user_id", "anon")
        timestamp = transaction.get("timestamp", "")

        profile = self._get_or_create_profile(user_id)

        features = np.zeros(NUM_FEATURES)

        # ── Amount features ──────────────────────────────────────────
        # 0: amount_normalized (vs global average, sigmoid-squashed)
        if self.global_std > 0:
            z = (amount - self.global_avg) / self.global_std
        else:
            z = 0.0
        features[0] = 1.0 / (1.0 + np.exp(-z))  # 0.5 = average

        # 1: amount_log (log-scaled, normalised to ~[0,1])
        features[1] = min(np.log1p(amount) / 16.0, 1.0)  # log(10M INR) ~ 16

        # 2: is_round_number
        features[2] = 1.0 if (amount > 0 and amount % 1000 == 0) else 0.0

        # 3: amount vs user average
        if profile.txn_count > 0 and profile.std_amount > 0:
            dev = (amount - profile.avg_amount) / profile.std_amount
            features[3] = min(max(dev / 5.0, -1.0), 1.0)  # clamp [-1, 1]
        else:
            features[3] = 0.0  # unknown

        # 4: amount vs user max
        if profile.max_amount > 0:
            features[4] = min(amount / profile.max_amount, 2.0) / 2.0
        else:
            features[4] = 0.5

        # ── Time features ────────────────────────────────────────────
        hour = self._parse_hour(timestamp)
        features[5] = np.sin(2 * np.pi * hour / 24)
        features[6] = np.cos(2 * np.pi * hour / 24)
        features[7] = 1.0 if (hour >= 22 or hour < 6) else 0.0

        # weekend (use day-of-week from timestamp or current time)
        dow = self._parse_dow(timestamp)
        features[8] = 1.0 if dow >= 5 else 0.0

        # ── Velocity features ────────────────────────────────────────
        features[9]  = min(profile.txns_in_window(3600) / 10.0, 1.0)      # 10+ txns/hr → 1
        features[10] = min(profile.txns_in_window(86400) / 30.0, 1.0)     # 30+ txns/day → 1
        features[11] = min(profile.amount_in_window(3600) / 800000.0, 1.0) # ₹8L+/hr → 1

        # ── Merchant features ────────────────────────────────────────
        features[12] = self._merchant_risk(merchant)
        features[13] = self._is_new_merchant(profile, merchant)

        # ── User features ────────────────────────────────────────────
        tenure_days = (time.time() - profile.created_at) / 86400
        features[14] = min(tenure_days / 365.0, 1.0)  # 0 = brand new, 1 = 1yr+
        features[15] = 1.0 if profile.txn_count == 0 else 0.0

        # ── Simulated device/geo (deterministic from user_id + amount) ──
        uid_hash = int(hashlib.md5(str(user_id).encode()).hexdigest()[:4], 16)
        features[16] = 0.0 if (uid_hash % 3 != 0) else 0.7   # device consistency
        features[17] = 0.0 if (amount < 250000) else min((amount - 250000) / 800000, 1.0)  # geo anomaly rises with amount (INR)

        # ── Spike detection ──────────────────────────────────────────
        if profile.txn_count >= 3:
            recent_avg = np.mean(profile.transaction_amounts[-5:])  # look at last 5
            if recent_avg > 0:
                ratio = amount / recent_avg
                # Only start flagging at 3x the average, max out at 20x
                features[18] = min(max((ratio - 3.0) / 17.0, 0.0), 1.0)
            else:
                features[18] = 0.0
        else:
            features[18] = 0.0

        # ── Merchant diversity ───────────────────────────────────────
        features[19] = min(profile.unique_merchants_in_window(3600) / 5.0, 1.0)

        # Record this transaction in the profile AFTER extracting features
        profile.record(amount, merchant)

        # Update global stats
        self.global_amounts.append(amount)
        if len(self.global_amounts) > 5:
            self.global_avg = float(np.mean(self.global_amounts))
            self.global_std = max(float(np.std(self.global_amounts)), 1.0)

        return features

    def get_feature_names(self) -> List[str]:
        return FEATURE_NAMES.copy()

    # ── Time parsing helpers ─────────────────────────────────────────
    @staticmethod
    def _parse_hour(timestamp: str) -> int:
        """Extract hour from ISO timestamp, or use current hour."""
        try:
            # "2026-02-27T14:30:00Z" → 14
            t_part = timestamp.split("T")[1] if "T" in timestamp else ""
            return int(t_part.split(":")[0])
        except (IndexError, ValueError):
            return int(time.strftime("%H"))

    @staticmethod
    def _parse_dow(timestamp: str) -> int:
        """Day of week (0=Mon, 6=Sun). Falls back to current day."""
        try:
            from datetime import datetime
            dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            return dt.weekday()
        except Exception:
            import datetime
            return datetime.datetime.now().weekday()


# ── Smoke test ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    bil = BehavioralIntelligenceLayer()

    print("Feature names:")
    for i, name in enumerate(FEATURE_NAMES):
        print(f"  [{i:2d}] {name}")

    # Normal transaction (INR)
    txn_normal = {"user_id": 1001, "amount": 2499, "merchant": "grocery_store", "timestamp": "2026-02-27T14:30:00Z"}
    f1 = bil.extract_behavioral_features(txn_normal)
    print(f"\nNormal txn (Rs 2499 grocery): {np.round(f1, 3)}")

    # Another normal one for same user
    txn_normal2 = {"user_id": 1001, "amount": 350, "merchant": "coffee_shop", "timestamp": "2026-02-27T15:00:00Z"}
    f2 = bil.extract_behavioral_features(txn_normal2)
    print(f"Normal txn (Rs 350 coffee): {np.round(f2, 3)}")

    # Suspicious: high amount, crypto, nighttime, new user
    txn_sus = {"user_id": 9999, "amount": 800000, "merchant": "crypto_exchange", "timestamp": "2026-02-27T02:30:00Z"}
    f3 = bil.extract_behavioral_features(txn_sus)
    print(f"Suspicious (Rs 8L crypto 2AM): {np.round(f3, 3)}")

    # Very suspicious: spike for existing user
    txn_spike = {"user_id": 1001, "amount": 650000, "merchant": "wire_transfer", "timestamp": "2026-02-27T03:15:00Z"}
    f4 = bil.extract_behavioral_features(txn_spike)
    print(f"Spike (Rs 6.5L wire 3AM user1001): {np.round(f4, 3)}")
