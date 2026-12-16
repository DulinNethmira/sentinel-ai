"""Natural English Gemini TTS voice synthesis, speech formatting, and mic coach chat."""

from __future__ import annotations

from sentinel_ai.voice.conversation import (
    MicrophoneRecorder,
    VoiceCoachConversationService,
    VoiceConversationTurn,
    VoiceInputError,
    check_coaching_scope,
)
from sentinel_ai.voice.speech_formatter import (
    chunk_speech_script,
    format_finding_speech,
    format_match_summary_speech,
    format_qa_answer_speech,
    format_timestamp_natural,
    sanitize_for_speech,
)
from sentinel_ai.voice.tts_service import (
    CURATED_COACH_VOICES,
    DuplicateVoiceRequestError,
    GeminiTtsService,
    TtsSynthesisError,
    VoiceCleanupStats,
)

__all__ = [
    "CURATED_COACH_VOICES",
    "DuplicateVoiceRequestError",
    "GeminiTtsService",
    "MicrophoneRecorder",
    "TtsSynthesisError",
    "VoiceCleanupStats",
    "VoiceCoachConversationService",
    "VoiceConversationTurn",
    "VoiceInputError",
    "check_coaching_scope",
    "chunk_speech_script",
    "format_finding_speech",
    "format_match_summary_speech",
    "format_qa_answer_speech",
    "format_timestamp_natural",
    "sanitize_for_speech",
]
