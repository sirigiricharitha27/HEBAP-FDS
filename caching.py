"""
Intelligent Caching Layer for HEBAP-FDS
=========================================
Implements the caching strategy from design doc Part 9.2:
  - Feature cache    (simulates Redis-backed, with TTL)
  - Model cache      (in-memory weight snapshots)
  - Explanation cache (LRU with configurable max size)
"""

import time
import hashlib
import numpy as np
from collections import OrderedDict
from typing import Any, Dict, Optional, Tuple


# ---------------------------------------------------------------------------
# LRU Cache (generic)
# ---------------------------------------------------------------------------
class LRUCache:
    """
    Least-Recently-Used cache with a configurable maximum size.
    Evicts the oldest entry when the capacity is reached.
    """

    def __init__(self, max_size: int = 10000):
        self.max_size = max_size
        self._store: OrderedDict[str, Any] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> Optional[Any]:
        if key in self._store:
            self._store.move_to_end(key)
            self.hits += 1
            return self._store[key]
        self.misses += 1
        return None

    def put(self, key: str, value: Any) -> None:
        if key in self._store:
            self._store.move_to_end(key)
        self._store[key] = value
        if len(self._store) > self.max_size:
            self._store.popitem(last=False)

    def invalidate(self, key: str) -> bool:
        if key in self._store:
            del self._store[key]
            return True
        return False

    def clear(self) -> None:
        self._store.clear()
        self.hits = 0
        self.misses = 0

    @property
    def size(self) -> int:
        return len(self._store)

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return self.hits / total if total > 0 else 0.0

    def stats(self) -> Dict[str, Any]:
        return {
            "size": self.size,
            "max_size": self.max_size,
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": round(self.hit_rate, 4),
        }


# ---------------------------------------------------------------------------
# TTL Cache (simulates Redis-style expiry)
# ---------------------------------------------------------------------------
class TTLCache:
    """
    Cache with per-entry Time-To-Live.
    Expired entries are lazily evicted on access and periodically pruned.
    """

    def __init__(self, default_ttl: float = 300.0, max_size: int = 50000):
        self.default_ttl = default_ttl
        self.max_size = max_size
        self._store: Dict[str, Tuple[Any, float]] = {}  # key -> (value, expiry_ts)
        self.hits = 0
        self.misses = 0

    def _is_expired(self, key: str) -> bool:
        if key not in self._store:
            return True
        _, expiry = self._store[key]
        return time.time() > expiry

    def get(self, key: str) -> Optional[Any]:
        if key in self._store and not self._is_expired(key):
            self.hits += 1
            return self._store[key][0]
        # Lazy eviction
        self._store.pop(key, None)
        self.misses += 1
        return None

    def put(self, key: str, value: Any, ttl: Optional[float] = None) -> None:
        if len(self._store) >= self.max_size:
            self._prune_expired()
        if len(self._store) >= self.max_size:
            # Evict oldest entry
            oldest_key = min(self._store, key=lambda k: self._store[k][1])
            del self._store[oldest_key]
        expiry = time.time() + (ttl if ttl is not None else self.default_ttl)
        self._store[key] = (value, expiry)

    def _prune_expired(self) -> int:
        now = time.time()
        expired_keys = [k for k, (_, exp) in self._store.items() if now > exp]
        for k in expired_keys:
            del self._store[k]
        return len(expired_keys)

    def invalidate(self, key: str) -> bool:
        return self._store.pop(key, None) is not None

    def clear(self) -> None:
        self._store.clear()
        self.hits = 0
        self.misses = 0

    @property
    def size(self) -> int:
        return len(self._store)

    def stats(self) -> Dict[str, Any]:
        total = self.hits + self.misses
        return {
            "size": self.size,
            "max_size": self.max_size,
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": round(self.hits / total, 4) if total > 0 else 0.0,
            "default_ttl_s": self.default_ttl,
        }


# ---------------------------------------------------------------------------
# Intelligent Cache Facade
# ---------------------------------------------------------------------------
class IntelligentCache:
    """
    Unified caching layer consumed by HEBAPFDSPipeline:
      - feature_cache  : TTL-based (simulates Redis) for user feature vectors
      - model_cache    : LRU for model weight snapshots
      - explanation_cache : LRU for XAI output (keyed by feature hash)
    """

    def __init__(
        self,
        feature_ttl: float = 300.0,
        feature_max: int = 50000,
        model_max: int = 20,
        explanation_max: int = 10000,
    ):
        self.feature_cache = TTLCache(default_ttl=feature_ttl, max_size=feature_max)
        self.model_cache = LRUCache(max_size=model_max)
        self.explanation_cache = LRUCache(max_size=explanation_max)

    # ---- helpers ----
    @staticmethod
    def _hash_features(features: np.ndarray) -> str:
        return hashlib.sha256(features.tobytes()).hexdigest()[:16]

    # ---- Feature cache ----
    def get_features(self, user_id: str) -> Optional[np.ndarray]:
        return self.feature_cache.get(f"feat:{user_id}")

    def put_features(self, user_id: str, features: np.ndarray, ttl: Optional[float] = None) -> None:
        self.feature_cache.put(f"feat:{user_id}", features, ttl)

    # ---- Model cache ----
    def get_model_snapshot(self, version: str) -> Optional[np.ndarray]:
        return self.model_cache.get(f"model:{version}")

    def put_model_snapshot(self, version: str, weights: np.ndarray) -> None:
        self.model_cache.put(f"model:{version}", weights)

    # ---- Explanation cache ----
    def get_explanation(self, features: np.ndarray) -> Optional[Dict[str, Any]]:
        key = f"xai:{self._hash_features(features)}"
        return self.explanation_cache.get(key)

    def put_explanation(self, features: np.ndarray, explanation: Dict[str, Any]) -> None:
        key = f"xai:{self._hash_features(features)}"
        self.explanation_cache.put(key, explanation)

    # ---- Aggregate stats ----
    def stats(self) -> Dict[str, Any]:
        return {
            "feature_cache": self.feature_cache.stats(),
            "model_cache": self.model_cache.stats(),
            "explanation_cache": self.explanation_cache.stats(),
        }


# ---------------------------------------------------------------------------
# Smoke test
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    cache = IntelligentCache(feature_ttl=2.0)

    # Feature cache
    for i in range(100):
        cache.put_features(f"user_{i}", np.random.randn(71))

    for i in range(120):
        cache.get_features(f"user_{i}")

    # Explanation cache
    feat = np.random.randn(71)
    cache.put_explanation(feat, {"decision": "BLOCK", "score": 0.92})
    hit = cache.get_explanation(feat)
    miss = cache.get_explanation(np.random.randn(71))

    # Model cache
    cache.put_model_snapshot("v1.0", np.random.randn(2000))
    cache.put_model_snapshot("v1.1", np.random.randn(2000))

    print("Cache Statistics:")
    for name, s in cache.stats().items():
        print(f"  {name}: {s}")
