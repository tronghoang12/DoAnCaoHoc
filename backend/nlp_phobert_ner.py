"""Layer 2 Facade: Re-exports modular NLP components from `backend.nlp` for backwards compatibility."""

from backend.nlp import *  # noqa: F401, F403
from backend.nlp.relevance_filter import _hf_pipeline, _onnx_runtime_available, _onnx_session
