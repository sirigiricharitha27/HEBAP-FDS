"""
Gradient Compression for Communication-Efficient Federated Learning
=====================================================================
Implements two complementary strategies from the design document (Part 5.3):

    Compressed(g) = TopK(g, k) + Quantize(g, b)

- TopK sparsification: transmit only the k largest-magnitude gradient entries
- Stochastic quantization: reduce each entry to b bits
- Error-feedback (memory) for unbiased convergence
"""

import numpy as np
from typing import Dict, Any, Tuple


class TopKCompressor:
    """
    TopK sparsification: keep only the *k* largest absolute values.
    All other entries are zeroed out but accumulated in an error-feedback
    buffer so they are eventually transmitted.
    """

    def __init__(self, k_ratio: float = 0.1):
        """
        Parameters
        ----------
        k_ratio : float
            Fraction of gradient entries to keep (0 < k_ratio <= 1).
        """
        self.k_ratio = k_ratio
        self._error_feedback: np.ndarray | None = None

    def compress(self, gradient: np.ndarray) -> Dict[str, Any]:
        """
        Compress a gradient vector by keeping only TopK entries.

        Returns
        -------
        dict with keys:
            indices  : np.ndarray – positions of the kept values
            values   : np.ndarray – the kept values
            shape    : tuple      – original shape (for decompression)
        """
        # Add error feedback from the previous round
        if self._error_feedback is not None:
            gradient = gradient + self._error_feedback

        flat = gradient.flatten()
        k = max(1, int(len(flat) * self.k_ratio))

        # Indices of the k largest absolute values
        top_indices = np.argpartition(np.abs(flat), -k)[-k:]
        top_values = flat[top_indices]

        # Error feedback: everything that was NOT transmitted
        compressed = np.zeros_like(flat)
        compressed[top_indices] = top_values
        self._error_feedback = (gradient.flatten() - compressed).reshape(gradient.shape)

        return {
            "indices": top_indices,
            "values": top_values,
            "shape": gradient.shape,
        }

    @staticmethod
    def decompress(compressed: Dict[str, Any]) -> np.ndarray:
        """Reconstruct the (sparse) gradient vector."""
        result = np.zeros(int(np.prod(compressed["shape"])))
        result[compressed["indices"]] = compressed["values"]
        return result.reshape(compressed["shape"])


class StochasticQuantizer:
    """
    Stochastic b-bit quantization.

    Each gradient value g is mapped to one of 2^b levels between
    [min(g), max(g)] using a stochastic rounding scheme that is
    *unbiased in expectation*.
    """

    def __init__(self, bits: int = 8):
        self.bits = bits
        self.num_levels = 2 ** bits

    def quantize(self, gradient: np.ndarray) -> Dict[str, Any]:
        """
        Quantize a gradient vector.

        Returns
        -------
        dict with keys:
            quantized : np.ndarray(int)  – quantized level indices
            g_min     : float
            g_max     : float
            shape     : tuple
        """
        g_min = float(gradient.min())
        g_max = float(gradient.max())
        span = g_max - g_min

        if span < 1e-12:
            return {
                "quantized": np.zeros(gradient.shape, dtype=np.int32),
                "g_min": g_min,
                "g_max": g_max,
                "shape": gradient.shape,
            }

        # Normalise to [0, num_levels - 1]
        normalised = (gradient - g_min) / span * (self.num_levels - 1)

        # Stochastic rounding
        floor = np.floor(normalised).astype(np.int32)
        prob = normalised - floor
        stochastic_round = floor + (np.random.rand(*gradient.shape) < prob).astype(np.int32)
        stochastic_round = np.clip(stochastic_round, 0, self.num_levels - 1)

        return {
            "quantized": stochastic_round,
            "g_min": g_min,
            "g_max": g_max,
            "shape": gradient.shape,
        }

    def dequantize(self, compressed: Dict[str, Any]) -> np.ndarray:
        """Reconstruct the gradient from quantized levels."""
        span = compressed["g_max"] - compressed["g_min"]
        if span < 1e-12:
            return np.full(compressed["shape"], compressed["g_min"])
        return compressed["g_min"] + compressed["quantized"] / (self.num_levels - 1) * span


class GradientCompressor:
    """
    Combined compressor:   Compressed(g) = TopK(g, k) + Quantize(g, b)

    1. TopK sparsification reduces the *number* of transmitted values.
    2. Quantization reduces the *precision* of each value.
    """

    def __init__(self, k_ratio: float = 0.1, bits: int = 8):
        self.topk = TopKCompressor(k_ratio=k_ratio)
        self.quantizer = StochasticQuantizer(bits=bits)

    def compress(self, gradient: np.ndarray) -> Dict[str, Any]:
        # Step 1: TopK
        sparse = self.topk.compress(gradient)

        # Step 2: Quantize only the non-zero values
        quantized_values = self.quantizer.quantize(sparse["values"])

        return {
            "indices": sparse["indices"],
            "quantized_values": quantized_values,
            "shape": sparse["shape"],
        }

    def decompress(self, compressed: Dict[str, Any]) -> np.ndarray:
        values = self.quantizer.dequantize(compressed["quantized_values"])
        result = np.zeros(int(np.prod(compressed["shape"])))
        result[compressed["indices"]] = values
        return result.reshape(compressed["shape"])

    def compression_ratio(self, original: np.ndarray, compressed: Dict[str, Any]) -> float:
        """
        Approximate compression ratio (original_bytes / compressed_bytes).
        """
        original_bytes = original.nbytes  # float64
        # Compressed: indices (int64) + quantized values (int32) + metadata
        k = len(compressed["indices"])
        compressed_bytes = k * 8 + k * 4 + 24  # indices + values + min/max/shape
        return original_bytes / compressed_bytes if compressed_bytes > 0 else float("inf")


# ---------------------------------------------------------------------------
# Smoke test
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    np.random.seed(42)
    gradient = np.random.randn(2000) * 0.1

    gc = GradientCompressor(k_ratio=0.05, bits=4)
    compressed = gc.compress(gradient)
    decompressed = gc.decompress(compressed)

    mse = float(np.mean((gradient - decompressed) ** 2))
    ratio = gc.compression_ratio(gradient, compressed)

    print(f"Original size   : {gradient.nbytes} bytes")
    print(f"Compression ratio: {ratio:.1f}x")
    print(f"Reconstruction MSE: {mse:.6f}")
    print(f"TopK entries kept : {len(compressed['indices'])} / {len(gradient)}")
