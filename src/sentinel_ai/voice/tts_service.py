"""Official Gemini TTS speech generation, WAV caching, deduplication, and cleanup."""

from __future__ import annotations

import base64
import hashlib
import io
import logging
import threading
import time
import wave
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from google import genai

from sentinel_ai.config.settings import DEFAULT_TTS_MODEL
from sentinel_ai.persistence.models import CoachingAudioAsset
from sentinel_ai.persistence.repositories import AudioRepository
from sentinel_ai.preprocessing.pipeline import AnalysisCancelledError
from sentinel_ai.voice.speech_formatter import chunk_speech_script, sanitize_for_speech

logger = logging.getLogger("sentinel_ai.voice.tts")

CURATED_COACH_VOICES: tuple[str, ...] = (
    "Orus",
    "Charon",
    "Kore",
    "Iapetus",
    "Schedar",
    "Aoede",
    "Fenrir",
    "Puck",
)


class TtsSynthesisError(RuntimeError):
    """Raised when Gemini TTS generation fails or returns empty audio."""


class DuplicateVoiceRequestError(RuntimeError):
    """Raised when an identical TTS request is already executing concurrently."""


@dataclass(frozen=True, slots=True)
class VoiceCleanupStats:
    """Summary of automatic or manual voice cache pruning."""

    files_removed: int
    bytes_freed: int


def _is_transient_tts_error(exc: Exception) -> bool:
    txt = str(exc).lower()
    return any(
        tok in txt
        for tok in ("429", "500", "502", "503", "504", "rate limit", "timeout", "unavailable")
    )


def _decode_audio_payload(audio_block: Any) -> tuple[bytes, str]:
    raw_data = getattr(audio_block, "data", None)
    if raw_data is None and isinstance(audio_block, dict):
        raw_data = audio_block.get("data")
    mime_type = getattr(audio_block, "mime_type", None) or (
        audio_block.get("mime_type") if isinstance(audio_block, dict) else None
    )
    if raw_data is None:
        raise TtsSynthesisError("Gemini TTS interaction returned an audio block without data.")

    if isinstance(raw_data, bytes):
        decoded = raw_data
    elif isinstance(raw_data, str):
        decoded = base64.b64decode(raw_data)
    else:
        raise TtsSynthesisError(f"Unsupported audio payload type: {type(raw_data).__name__}")
    return decoded, str(mime_type or "audio/wav")


def _wrap_pcm_l16_to_wav(pcm_bytes: bytes, *, sample_rate: int = 24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def _concatenate_wav_segments(wav_segments: list[bytes]) -> tuple[bytes, float]:
    """Merge 1+ WAV buffers into one clean WAV file and return (wav_bytes, duration_sec)."""
    if not wav_segments:
        raise TtsSynthesisError("No audio segments produced.")

    frames_out: list[bytes] = []
    params: wave._wave_params | None = None
    total_frames = 0
    frame_rate = 24000

    for idx, seg in enumerate(wav_segments):
        try:
            with wave.open(io.BytesIO(seg), "rb") as wf:
                seg_params = wf.getparams()
                if params is None:
                    params = seg_params
                    frame_rate = max(1, seg_params.framerate)
                frames = wf.readframes(wf.getnframes())
                frames_out.append(frames)
                total_frames += seg_params.nframes
        except wave.Error as exc:
            # If raw PCM was returned without RIFF header on chunk 0, wrap cleanly
            if idx == 0 and len(seg) > 0:
                wrapped = _wrap_pcm_l16_to_wav(seg)
                return _concatenate_wav_segments([wrapped, *wav_segments[1:]])
            raise TtsSynthesisError(f"Invalid WAV container from TTS model: {exc}") from exc

    assert params is not None
    out_buf = io.BytesIO()
    with wave.open(out_buf, "wb") as out_wf:
        out_wf.setnchannels(params.nchannels)
        out_wf.setsampwidth(params.sampwidth)
        out_wf.setframerate(params.framerate)
        for chunk in frames_out:
            out_wf.writeframes(chunk)

    duration = total_frames / float(frame_rate)
    return out_buf.getvalue(), round(duration, 2)


class GeminiTtsService:
    """Official ``google-genai`` v1beta Interactions TTS synthesizer with caching & dedupe."""

    def __init__(
        self,
        *,
        audio_dir: Path,
        audio_repo: AudioRepository,
        client_factory: Any | None = None,
    ) -> None:
        self._audio_dir = audio_dir
        self._audio_repo = audio_repo
        self._client_factory = client_factory or (
            lambda api_key: genai.Client(
                api_key=api_key.strip(),
                http_options={"api_version": "v1beta"},
            )
        )
        self._lock = threading.Lock()
        self._inflight_keys: set[str] = set()

    def synthesize_speech(
        self,
        *,
        report_id: str,
        script_text: str,
        api_key: str,
        model_id: str = DEFAULT_TTS_MODEL,
        voice_name: str = "Orus",
        style: str = "calm, analytical, conversational, confident VALORANT coach",
        speaking_speed: float = 1.0,
        cancel_event: threading.Event | None = None,
    ) -> CoachingAudioAsset:
        """Synthesize natural coaching audio using Gemini TTS or return a verified cache hit."""
        cleaned_script = sanitize_for_speech(script_text)
        if not cleaned_script:
            raise TtsSynthesisError("Cannot synthesize speech from an empty script.")

        digest_input = f"{model_id}|{voice_name}|{style}|{speaking_speed:.2f}|{cleaned_script}"
        cache_hash = hashlib.sha256(digest_input.encode("utf-8")).hexdigest()[:20]

        # 1. Exact cache lookup (DB + disk verification)
        cached = self._audio_repo.find_cached(
            report_id=report_id,
            voice_name=voice_name,
            model_used=model_id,
            script_text=cleaned_script,
        )
        if cached is not None and Path(cached.file_path).is_file():
            if Path(cached.file_path).stat().st_size > 44:
                return cached

        self._audio_dir.mkdir(parents=True, exist_ok=True)
        out_path = self._audio_dir / f"coach_{cache_hash}.wav"
        if out_path.is_file() and out_path.stat().st_size > 44:
            duration = _read_wav_duration(out_path)
            return self._audio_repo.save(
                CoachingAudioAsset(
                    report_id=report_id,
                    voice_name=voice_name,
                    model_used=model_id,
                    file_path=str(out_path),
                    duration_seconds=duration,
                    script_text=cleaned_script,
                )
            )

        # 2. Prevent duplicate concurrent requests for identical speech
        with self._lock:
            if cache_hash in self._inflight_keys:
                raise DuplicateVoiceRequestError(
                    "Voice generation for this exact coaching message is already in progress."
                )
            self._inflight_keys.add(cache_hash)

        tmp_path = out_path.with_suffix(".wav.part")
        try:
            if cancel_event is not None and cancel_event.is_set():
                raise AnalysisCancelledError("Voice generation cancelled by user.")

            client = self._client_factory(api_key)
            pace_hint = ""
            if speaking_speed >= 1.15:
                pace_hint = ", crisp brisk pace"
            elif speaking_speed <= 0.88:
                pace_hint = ", measured deliberate pace"
            effective_style = f"{style}{pace_hint}".strip(", ")

            chunks = chunk_speech_script(cleaned_script, max_chars=2400)
            wav_segments: list[bytes] = []

            for chunk in chunks:
                if cancel_event is not None and cancel_event.is_set():
                    raise AnalysisCancelledError("Voice generation cancelled by user.")
                seg_bytes = self._synthesize_single_chunk(
                    client=client,
                    model_id=model_id,
                    text=chunk,
                    voice_name=voice_name,
                    style=effective_style,
                    cancel_event=cancel_event,
                )
                wav_segments.append(seg_bytes)

            merged_wav, duration_sec = _concatenate_wav_segments(wav_segments)
            tmp_path.write_bytes(merged_wav)
            tmp_path.replace(out_path)

            asset = CoachingAudioAsset(
                report_id=report_id,
                voice_name=voice_name,
                model_used=model_id,
                file_path=str(out_path),
                duration_seconds=duration_sec,
                script_text=cleaned_script,
            )
            return self._audio_repo.save(asset)
        finally:
            tmp_path.unlink(missing_ok=True)
            with self._lock:
                self._inflight_keys.discard(cache_hash)

    def _synthesize_single_chunk(
        self,
        *,
        client: Any,
        model_id: str,
        text: str,
        voice_name: str,
        style: str,
        cancel_event: threading.Event | None,
    ) -> bytes:
        last_exc: Exception | None = None
        for attempt in range(3):
            if cancel_event is not None and cancel_event.is_set():
                raise AnalysisCancelledError("Voice generation cancelled.")
            try:
                interaction = client.interactions.create(
                    model=model_id,
                    input=[
                        {
                            "type": "user_input",
                            "content": [
                                {
                                    "type": "text",
                                    "text": text,
                                    "annotations": [
                                        {
                                            "type": "speech_metadata",
                                            "style": style,
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                    response_format={"type": "audio"},
                    generation_config={
                        "speech_config": [{"voice": voice_name}],
                    },
                )
                audio_block = getattr(interaction, "output_audio", None)
                if audio_block is None:
                    raise TtsSynthesisError(
                        "Gemini TTS response did not include output audio."
                    )
                raw_bytes, mime = _decode_audio_payload(audio_block)
                if "l16" in mime.lower():
                    return _wrap_pcm_l16_to_wav(raw_bytes)
                return raw_bytes
            except (AnalysisCancelledError, DuplicateVoiceRequestError):
                raise
            except Exception as exc:
                last_exc = exc
                if attempt < 2 and _is_transient_tts_error(exc):
                    delay = 1.5 * (2**attempt)
                    if cancel_event is not None:
                        if cancel_event.wait(timeout=delay):
                            raise AnalysisCancelledError("Voice generation cancelled.") from exc
                    else:
                        time.sleep(delay)
                    continue
                break
        raise TtsSynthesisError(f"Gemini TTS synthesis failed: {last_exc}") from last_exc

    def list_available_voices(self, api_key: str | None = None) -> list[str]:
        """Return curated studio coach voices plus any accessible API voices."""
        voices = list(CURATED_COACH_VOICES)
        if not api_key or not api_key.strip():
            return voices
        try:
            client = self._client_factory(api_key)
            if hasattr(client, "voices") and hasattr(client.voices, "list"):
                for item in client.voices.list():
                    name = getattr(item, "name", None) or getattr(item, "voice_id", None)
                    if isinstance(name, str) and name.strip() and name.strip() not in voices:
                        voices.append(name.strip())
        except Exception as exc:
            logger.debug("Using default curated voice list (%s)", exc)
        return voices

    def cleanup_cache(
        self,
        *,
        max_age_days: int = 30,
        max_total_mb: int = 150,
        active_file_path: str | None = None,
    ) -> VoiceCleanupStats:
        """Prune stale/oversized WAV files and remove orphaned DB records safely."""
        if not self._audio_dir.is_dir():
            return VoiceCleanupStats(files_removed=0, bytes_freed=0)

        active_resolved = str(Path(active_file_path).resolve()) if active_file_path else None
        cutoff = datetime.now(UTC) - timedelta(days=max_age_days)
        max_bytes = max_total_mb * 1024 * 1024

        files = [p for p in self._audio_dir.glob("*.wav") if p.is_file()]
        files.sort(key=lambda p: p.stat().st_mtime)

        removed = 0
        freed = 0
        kept: list[Path] = []
        removed_paths: set[str] = set()

        for p in files:
            resolved = str(p.resolve())
            mtime = datetime.fromtimestamp(p.stat().st_mtime, tz=UTC)
            if resolved == active_resolved:
                kept.append(p)
                continue
            if mtime < cutoff:
                sz = p.stat().st_size
                try:
                    p.unlink()
                    removed += 1
                    freed += sz
                    removed_paths.add(resolved)
                except OSError:
                    kept.append(p)
            else:
                kept.append(p)

        total_size = sum(p.stat().st_size for p in kept if p.is_file())
        for p in kept:
            if total_size <= max_bytes:
                break
            resolved = str(p.resolve())
            if resolved == active_resolved:
                continue
            sz = p.stat().st_size
            try:
                p.unlink()
                total_size -= sz
                removed += 1
                freed += sz
                removed_paths.add(resolved)
            except OSError:
                continue

        # Remove dangling DB records whose files are gone
        for asset in self._audio_repo.list_all(limit=500):
            p = Path(asset.file_path)
            if not p.is_file() or str(p.resolve()) in removed_paths:
                self._audio_repo.delete(asset.id)

        return VoiceCleanupStats(files_removed=removed, bytes_freed=freed)


def _read_wav_duration(wav_path: Path) -> float:
    try:
        with wave.open(str(wav_path), "rb") as wf:
            frames = wf.getnframes()
            rate = max(1, wf.getframerate())
            return round(frames / float(rate), 2)
    except wave.Error:
        return 0.0
