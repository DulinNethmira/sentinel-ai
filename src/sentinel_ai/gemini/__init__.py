"""Google Gemini SDK adapter and structured video analysis schema exports."""

from __future__ import annotations

from sentinel_ai.gemini.client import (
    GeminiClientAdapter,
    GeminiClientError,
    GeminiFileProcessingError,
    GeminiTextResponse,
    GeminiVideoAnalysisResult,
    UploadedMediaRef,
)
from sentinel_ai.gemini.schemas import GeminiMatchAnalysisPayload, GeminiMistakeItem

__all__ = [
    "GeminiClientAdapter",
    "GeminiClientError",
    "GeminiFileProcessingError",
    "GeminiMatchAnalysisPayload",
    "GeminiMistakeItem",
    "GeminiTextResponse",
    "GeminiVideoAnalysisResult",
    "UploadedMediaRef",
]
