"""LLM serving layer (SPEC §9.1).

One Protocol (`LLMClient`), three tier-bound implementations. Every label-
producing call goes through `label()` with a pydantic schema attached —
constrained decoding is mandatory; there is deliberately no free-form
`complete()` method on the Protocol.
"""

from .client import LLMCallResult, LLMClient, LLMTier
from .gemini_client import GeminiClient
from .ollama_client import OllamaClient
from .registry import FakeLLMClient, LLMRegistry, build_llm_registry

__all__ = [
    "FakeLLMClient",
    "GeminiClient",
    "LLMCallResult",
    "LLMClient",
    "LLMRegistry",
    "LLMTier",
    "OllamaClient",
    "build_llm_registry",
]
