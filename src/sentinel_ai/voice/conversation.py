"""Microphone capture and Gemini STT-to-Coach-to-TTS conversational pipeline."""

from __future__ import annotations

import logging
import threading
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from google import genai

from sentinel_ai.capture.displays import enumerate_audio_inputs
from sentinel_ai.coaching.context_engine import CompetitiveContextPackage
from sentinel_ai.config.settings import DEFAULT_TRANSCRIPTION_MODEL, DEFAULT_TTS_MODEL
from sentinel_ai.gemini import GeminiClientAdapter
from sentinel_ai.knowledge import search_knowledge_pillars
from sentinel_ai.persistence.models import (
    CoachingAudioAsset,
    CoachingQAEntry,
    KnowledgeEntry,
    MatchAnalysisReport,
)
from sentinel_ai.voice.speech_formatter import format_qa_answer_speech
from sentinel_ai.voice.tts_service import GeminiTtsService, TtsSynthesisError

logger = logging.getLogger("sentinel_ai.voice.conversation")

_COACHING_ALLOW_KEYWORDS = (
    "match",
    "round",
    "peek",
    "aim",
    "crosshair",
    "spray",
    "burst",
    "strafe",
    "move",
    "position",
    "cover",
    "angle",
    "rotate",
    "rotation",
    "utility",
    "smoke",
    "flash",
    "ult",
    "ultimate",
    "eco",
    "economy",
    "buy",
    "save",
    "trade",
    "clutch",
    "plant",
    "defuse",
    "retake",
    "attack",
    "defend",
    "defense",
    "map",
    "agent",
    "duelist",
    "controller",
    "initiator",
    "sentinel",
    "weakness",
    "strength",
    "improve",
    "practice",
    "routine",
    "drill",
    "training",
    "previous",
    "compare",
    "score",
    "rank",
    "coach",
    "valorant",
    "mistake",
    "decision",
    "timing",
    "minimap",
    "report",
    "vod",
    "death",
    "kill",
    "why",
    "how",
    "what",
)

_DISALLOWED_OFFTOPIC_TOKENS = (
    "hack",
    "cheat",
    "aimbot",
    "wallhack",
    "triggerbot",
    "bypass vanguard",
    "inject",
    "read memory",
    "crypto price",
    "stock market",
    "write python script",
    "solve my math homework",
)


class VoiceInputError(RuntimeError):
    """Raised when microphone capture or audio transcription fails."""


@dataclass(frozen=True, slots=True)
class VoiceConversationTurn:
    """Result bundle for one spoken or typed coaching conversation turn."""

    question: str
    answer_text: str
    qa_entry: CoachingQAEntry
    audio_asset: CoachingAudioAsset | None = None
    tts_error: str | None = None


def check_coaching_scope(question: str) -> tuple[bool, str | None]:
    """Ensure interactive coach questions stay within post-match review & training."""
    lowered = question.strip().lower()
    if not lowered:
        return False, "Please ask a question about your completed match or training."

    for bad in _DISALLOWED_OFFTOPIC_TOKENS:
        if bad in lowered:
            return (
                False,
                "I only coach completed VALORANT match reviews, training routines, and "
                "competitive gameplay fundamentals.",
            )

    if any(tok in lowered for tok in _COACHING_ALLOW_KEYWORDS):
        return True, None

    # Short ambiguous follow-ups like "explain that" or "why" are treated as follow-ups;
    # clearly unrelated requests get a polite boundary.
    if len(lowered.split()) <= 5:
        return True, None

    return (
        False,
        "Let's keep our session focused on your completed VALORANT matches, training drills, "
        "and competitive decision-making.",
    )


class MicrophoneRecorder:
    """Non-blocking Windows microphone recorder outputting 16 kHz mono 16-bit PCM WAV."""

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._output_path: Path | None = None
        self._error: str | None = None
        self._lock = threading.Lock()

    @property
    def is_recording(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, output_wav: Path, preferred_device_name: str | None = None) -> Path:
        if self.is_recording:
            assert self._output_path is not None
            return self._output_path

        devices = enumerate_audio_inputs()
        if not devices:
            raise VoiceInputError(
                "No active microphone input device was detected on this system."
            )

        selected_name = devices[0]
        if preferred_device_name and preferred_device_name in devices:
            selected_name = preferred_device_name

        try:
            import pyaudiowpatch as pa
        except Exception as exc:
            raise VoiceInputError(f"Microphone capture backend unavailable: {exc}") from exc

        output_wav.parent.mkdir(parents=True, exist_ok=True)
        self._stop_event.clear()
        self._error = None
        self._output_path = output_wav
        ready = threading.Event()

        def _capture_loop() -> None:
            audio = None
            stream = None
            wf = None
            try:
                audio = pa.PyAudio()
                dev_index: int | None = None
                for idx in range(audio.get_device_count()):
                    info = audio.get_device_info_by_index(idx)
                    if (
                        int(info.get("maxInputChannels", 0)) > 0
                        and not bool(info.get("isLoopbackDevice", False))
                        and str(info.get("name", "")) == selected_name
                    ):
                        dev_index = idx
                        break

                rate = 16000
                stream = audio.open(
                    format=pa.paInt16,
                    channels=1,
                    rate=rate,
                    input=True,
                    input_device_index=dev_index,
                    frames_per_buffer=1024,
                )
                wf = wave.open(str(output_wav), "wb")
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(rate)
                ready.set()

                while not self._stop_event.is_set():
                    data = stream.read(1024, exception_on_overflow=False)
                    if data:
                        wf.writeframes(data)
            except Exception as exc:
                self._error = str(exc)
                ready.set()
            finally:
                for resource, fn in ((stream, "stop_stream"), (stream, "close"), (wf, "close")):
                    if resource is not None:
                        try:
                            getattr(resource, fn)()
                        except Exception:
                            pass
                if audio is not None:
                    try:
                        audio.terminate()
                    except Exception:
                        pass

        self._thread = threading.Thread(target=_capture_loop, daemon=True)
        self._thread.start()
        ready.wait(timeout=3.0)
        if self._error:
            self._thread.join(timeout=1.0)
            self._thread = None
            raise VoiceInputError(f"Unable to start microphone capture: {self._error}")
        return output_wav

    def stop(self) -> Path:
        if self._thread is None:
            raise VoiceInputError("Microphone recording is not active.")
        self._stop_event.set()
        self._thread.join(timeout=3.0)
        self._thread = None
        if self._error:
            raise VoiceInputError(f"Microphone capture error: {self._error}")
        if self._output_path is None or not self._output_path.is_file():
            raise VoiceInputError("Captured microphone audio file was missing.")
        return self._output_path

    def cancel(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None
        if self._output_path is not None:
            self._output_path.unlink(missing_ok=True)


class VoiceCoachConversationService:
    """Orchestrates STT transcription, history-grounded coach Q&A, and Gemini TTS."""

    def __init__(
        self,
        *,
        tts_service: GeminiTtsService,
        client_factory: Any | None = None,
    ) -> None:
        self._tts = tts_service
        self._client_factory = client_factory or (
            lambda api_key: genai.Client(
                api_key=api_key.strip(),
                http_options={"api_version": "v1beta"},
            )
        )

    def transcribe_question_audio(
        self,
        *,
        audio_path: Path,
        api_key: str,
        transcription_model: str = DEFAULT_TRANSCRIPTION_MODEL,
    ) -> str:
        """Upload user mic WAV to Gemini Files API, transcribe, and immediately delete remote."""
        if not audio_path.is_file() or audio_path.stat().st_size <= 44:
            raise VoiceInputError("Recorded audio clip contains no speech.")

        client = self._client_factory(api_key)
        uploaded: Any | None = None
        try:
            uploaded = client.files.upload(file=str(audio_path))
            interaction = client.interactions.create(
                model=transcription_model,
                input=[uploaded],
            )
            transcript = (getattr(interaction, "output_text", None) or "").strip()
            if not transcript:
                raise VoiceInputError("Could not transcribe speech clearly. Please try again.")
            return transcript
        except VoiceInputError:
            raise
        except Exception as exc:
            raise VoiceInputError(f"Audio transcription failed: {exc}") from exc
        finally:
            if uploaded is not None and getattr(uploaded, "name", None):
                try:
                    client.files.delete(name=uploaded.name)
                except Exception as cleanup_exc:
                    logger.warning("Failed to cleanup uploaded mic audio: %s", cleanup_exc)

    def build_coaching_prompt(
        self,
        *,
        question: str,
        report: MatchAnalysisReport,
        previous_report: MatchAnalysisReport | None,
        competitive_context: CompetitiveContextPackage,
        custom_notes: list[KnowledgeEntry],
        report_summary_text: str,
    ) -> tuple[str, str]:
        """Build system instruction & grounded prompt spanning match history and rank context."""
        system_prompt = (
            "You are SENTINEL AI, a calm, analytical, approachable VALORANT coach in a "
            "spoken post-match review.\n"
            "Rules:\n"
            "1. Stay strictly within completed match coaching, training drills, and general "
            "VALORANT gameplay fundamentals.\n"
            "2. Sound like a knowledgeable human coach: natural, concise conversational English "
            "(2 to 5 clear sentences unless detail is requested). Never read raw JSON, database "
            "field names, UUIDs, or robotic filler.\n"
            "3. Distinguish confirmed footage facts from interpretations and uncertainties.\n"
            "4. Never judge decisions using hidden info unavailable to the player at that time.\n"
            "5. If a previous match report is provided, reference real observable differences."
        )

        prev_block = "No earlier match report recorded for comparison."
        if previous_report is not None:
            ps, cs = previous_report.skill_scores, report.skill_scores
            prev_block = (
                f"Previous Match ({previous_report.map_name} · {previous_report.agent_name}, "
                f"Scoreline {previous_report.scoreline}, App Score "
                f"{previous_report.overall_rating:.1f}/100): "
                f"Crosshair {ps.crosshair_placement:.0f}->{cs.crosshair_placement:.0f}, "
                f"Duel {ps.duel_mechanics:.0f}->{cs.duel_mechanics:.0f}, "
                f"Positioning {ps.positioning:.0f}->{cs.positioning:.0f}, "
                f"Utility {ps.utility_usage:.0f}->{cs.utility_usage:.0f}, "
                f"Economy {ps.economy_management:.0f}->{cs.economy_management:.0f}. "
                f"Prev summary: {previous_report.executive_summary}"
            )

        pillars = search_knowledge_pillars(question, limit=2)
        kb_block = "\n".join(
            f"- {p.topic_title}: {p.summary} ({'; '.join(p.key_principles[:2])})"
            for p in pillars
        )
        notes_block = "\n".join(
            f"- [{n.source}] {n.title}: {n.content[:260]}" for n in custom_notes[:4]
        )

        prompt = (
            f"{competitive_context.to_prompt_block()}\n\n"
            f"Current Match Report:\n{report_summary_text}\n\n"
            f"Match History Comparison:\n{prev_block}\n\n"
            f"Competitive Coaching Principles:\n{kb_block}\n\n"
            + (f"Player Reference Notes:\n{notes_block}\n\n" if notes_block else "")
            + f"Player Question: {question}"
        )
        return system_prompt, prompt

    def synthesize_reply_audio(
        self,
        *,
        report_id: str,
        answer_text: str,
        api_key: str,
        tts_model: str = DEFAULT_TTS_MODEL,
        voice_name: str = "Orus",
        style: str = "calm, analytical, conversational, confident VALORANT coach",
        speaking_speed: float = 1.0,
        cancel_event: threading.Event | None = None,
    ) -> tuple[CoachingAudioAsset | None, str | None]:
        """Generate natural TTS audio for a Q&A answer, recovering cleanly if TTS fails."""
        spoken_text = format_qa_answer_speech(answer_text)
        if not spoken_text:
            return None, None
        try:
            asset = self._tts.synthesize_speech(
                report_id=report_id,
                script_text=spoken_text,
                api_key=api_key,
                model_id=tts_model,
                voice_name=voice_name,
                style=style,
                speaking_speed=speaking_speed,
                cancel_event=cancel_event,
            )
            return asset, None
        except TtsSynthesisError as exc:
            logger.warning("TTS synthesis failed during Q&A; keeping text reply: %s", exc)
            return None, str(exc)

    def answer_with_gemini_sdk(
        self,
        *,
        api_key: str,
        model: str,
        system_instruction: str,
        prompt: str,
        adapter: GeminiClientAdapter | None = None,
    ) -> str:
        cli = adapter or GeminiClientAdapter(api_key)
        return cli.answer_coaching_question(
            model=model,
            system_instruction=system_instruction,
            prompt=prompt,
        ).text
