"""
HEBAP-FDS  --  Hybrid Explainable Behavioral-Aware
               Privacy-Preserving Fraud Detection System
=========================================================

Package modules:
  behavioral_layer      : Multi-modal user behavior profiling
  secure_aggregator     : Homomorphic encryption + DP aggregation
  xai_module            : SHAP, LIME, counterfactual, NLG explanations
  adversarial_defense   : Input sanitization, PGD training, ensemble, monitoring
  gradient_compression  : TopK + stochastic quantization for FedAvg
  async_federated       : Asynchronous federated RL orchestrator
  caching               : Feature / model / explanation caches
  pipeline              : End-to-end integration pipeline
"""

from behavioral_layer import BehavioralIntelligenceLayer
from secure_aggregator import SecureAggregator
from xai_module import ExplainableAIModule
from adversarial_defense import AdversarialDefenseSystem
from gradient_compression import GradientCompressor
from caching import IntelligentCache
from pipeline import HEBAPFDSPipeline

__version__ = "0.1.0"

__all__ = [
    "BehavioralIntelligenceLayer",
    "SecureAggregator",
    "ExplainableAIModule",
    "AdversarialDefenseSystem",
    "GradientCompressor",
    "IntelligentCache",
    "HEBAPFDSPipeline",
]
