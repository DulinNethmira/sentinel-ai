"""Isolated Google Gemini SDK wrapper for Files API uploads, video analysis, and Q&A."""

from __future__ import annotations

import base64
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from google import genai

from sentinel_ai.config.settings import ThinkingLevel, VideoProcessingMode
from sentinel_ai.gemini.schemas import GeminiMatchAnalysisPayload
from sentinel_ai.persistence.models import TokenUsageSummary
from sentinel_ai.preprocessing.pipeline import AnalysisCancelledError, ExtractedKeyframe

logger = logging.getLogger("sentinel_ai.gemini.client")

_INLINE_VIDEO_THRESHOLD_BYTES = 14 * 1024 * 1024


class GeminiClientError(RuntimeError):
    """Raised when a Gemini API request fails or returns invalid output."""


class GeminiFileProcessingError(GeminiClientError):
    """Raised when Files API upload or server-side video processing fails."""


@dataclass(frozen=True, slots=True)
class GeminiTextResponse:
    """Normalized text response from a Gemini interaction."""

    text: str
    model: str
    interaction_id: str | None = None


@dataclass(frozen=True, slots=True)
class UploadedMediaRef:
    """Reference to a remote file uploaded via Gemini Files API."""

    name: str
    uri: str
    mime_type: str


@dataclass(frozen=True, slots=True)
class GeminiVideoAnalysisResult:
    """Validated structured gameplay analysis response paired with token accounting."""

    payload: GeminiMatchAnalysisPayload
    token_usage: TokenUsageSummary
    model: str
    interaction_id: str | None = None
    remote_file_name: str | None = None


def _is_transient_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return any(
        token in text
        for token in (
            "429",
            "500",
            "502",
            "503",
            "504",
            "rate limit",
            "resource exhausted",
            "temporarily unavailable",
            "timeout",
            "timed out",
            "connection reset",
        )
    )


def _sleep_with_cancel(seconds: float, cancel_event: threading.Event | None) -> None:
    if cancel_event is None:
        time.sleep(seconds)
        return
    if cancel_event.wait(timeout=seconds):
        raise AnalysisCancelledError("Gemini analysis cancelled by user.")


def format_friendly_gemini_error(exc: Exception) -> str:
    """Translate raw Google SDK/HTTP failures into clear, actionable English guidance."""
    raw = str(exc)
    low = raw.lower()
    if any(t in low for t in ("api_key_invalid", "api key not valid", "401", "permission_denied")):
        return (
            "Your Gemini API key appears invalid or lacks permission. "
            "Check or update your key in AI Settings."
        )
    if any(t in low for t in ("429", "quota", "resource exhausted", "rate limit")):
        return (
            "Gemini API quota or rate limit exceeded. Wait briefly or check your Google AI "
            "Studio quota limits before retrying."
        )
    if any(t in low for t in ("timeout", "timed out", "connection", "gaierror", "network", "ssl")):
        return (
            "Network connection to Google Gemini timed out or dropped. Verify your internet "
            "connection and retry."
        )
    if any(t in low for t in ("unsupported", "codec", "mime", "failed state")):
        return (
            "Gemini could not process the uploaded media format. Try re-recording or converting "
            "the file to standard H.264 MP4."
        )
    return raw


class GeminiClientAdapter:
    """Thin boundary over ``google-genai`` keeping SDK imports out of UI modules."""

    def __init__(self, api_key: str, *, client: Any | None = None) -> None:
        cleaned = api_key.strip()
        if not cleaned and client is None:
            raise ValueError("Gemini API key must not be empty.")
        self._client = (
            client
            if client is not None
            else genai.Client(api_key=cleaned, http_options={"timeout": 120_000})
        )

    def verify_connectivity(self) -> list[str]:
        """Verify the API key by listing a small page of accessible models."""
        try:
            models = list(self._client.models.list(config={"page_size": 10}))
            return [getattr(m, "name", "") for m in models if getattr(m, "name", None)]
        except Exception as exc:
            logger.warning("Gemini API key verification failed: %s", exc)
            raise GeminiClientError(
                f"API key verification failed: {format_friendly_gemini_error(exc)}"
            ) from exc

    def answer_coaching_question(
        self,
        *,
        model: str,
        system_instruction: str,
        prompt: str,
    ) -> GeminiTextResponse:
        """Generate a grounded coaching response using the Interactions API."""
        try:
            interaction = self._client.interactions.create(
                model=model,
                system_instruction=system_instruction,
                input=prompt,
                store=False,
            )
            text = (getattr(interaction, "output_text", None) or "").strip()
            if not text:
                raise GeminiClientError("Gemini returned an empty coaching response.")
            return GeminiTextResponse(
                text=text,
                model=model,
                interaction_id=getattr(interaction, "id", None),
            )
        except GeminiClientError:
            raise
        except Exception as exc:
            logger.warning("Gemini coaching Q&A failed: %s", exc)
            raise GeminiClientError(f"Gemini request failed: {exc}") from exc

    def upload_video_file(
        self,
        video_path: Path,
        *,
        mime_type: str = "video/mp4",
        poll_interval_sec: float = 2.0,
        max_wait_sec: float = 600.0,
        cancel_event: threading.Event | None = None,
        progress_cb: Callable[[int, str], None] | None = None,
    ) -> UploadedMediaRef:
        """Upload video via Gemini Files API and poll until state == ACTIVE."""
        if not video_path.is_file():
            raise FileNotFoundError(f"Video file not found for upload: {video_path}")

        if progress_cb:
            progress_cb(48, f"Uploading {video_path.name} to Gemini Files API...")

        uploaded = self._with_retries(
            lambda: self._client.files.upload(
                file=str(video_path),
                config={"mime_type": mime_type},
            ),
            operation_name="Files API upload",
            cancel_event=cancel_event,
        )
        file_name = str(getattr(uploaded, "name", "") or "")
        if not file_name:
            raise GeminiFileProcessingError("Files API did not return a valid file resource name.")

        deadline = time.monotonic() + max_wait_sec
        current = uploaded
        while True:
            if cancel_event is not None and cancel_event.is_set():
                self.delete_remote_file(file_name)
                raise AnalysisCancelledError("Cancelled while waiting for Gemini file processing.")

            state_obj = getattr(current, "state", None)
            state_name = (
                getattr(state_obj, "name", None)
                or (str(state_obj) if state_obj is not None else "ACTIVE")
            ).upper()

            if state_name == "ACTIVE":
                uri = str(getattr(current, "uri", "") or "")
                resolved_mime = str(getattr(current, "mime_type", None) or mime_type)
                if not uri:
                    raise GeminiFileProcessingError("Active Gemini file is missing a URI.")
                return UploadedMediaRef(name=file_name, uri=uri, mime_type=resolved_mime)

            if state_name == "FAILED":
                self.delete_remote_file(file_name)
                err_info = getattr(current, "error", None)
                raise GeminiFileProcessingError(
                    f"Gemini Files API processing failed for {file_name}: {err_info or 'FAILED'}"
                )

            if time.monotonic() >= deadline:
                self.delete_remote_file(file_name)
                raise GeminiFileProcessingError(
                    f"Timed out waiting for Gemini Files API processing ({file_name})."
                )

            if progress_cb:
                progress_cb(56, "Waiting for Gemini video processing (state: PROCESSING)...")
            _sleep_with_cancel(poll_interval_sec, cancel_event)
            current = self._with_retries(
                lambda: self._client.files.get(name=file_name),
                operation_name="Files API status poll",
                cancel_event=cancel_event,
            )

    def delete_remote_file(self, file_name: str) -> bool:
        """Delete a temporary remote file from Gemini Files API."""
        if not file_name:
            return False
        try:
            self._client.files.delete(name=file_name)
            logger.info("Deleted temporary remote Gemini file %s", file_name)
            return True
        except Exception as exc:
            logger.warning("Failed to delete remote Gemini file %s: %s", file_name, exc)
            return False

    def analyze_gameplay_video(
        self,
        *,
        model: str,
        video_path: Path,
        system_instruction: str,
        prompt: str,
        keyframes: list[ExtractedKeyframe] | None = None,
        processing_mode: VideoProcessingMode = "agentic",
        thinking_level: ThinkingLevel = "medium",
        delete_remote_after: bool = True,
        force_files_api: bool = True,
        use_background: bool | None = None,
        poll_interval_sec: float = 3.0,
        cancel_event: threading.Event | None = None,
        progress_cb: Callable[[int, str], None] | None = None,
    ) -> GeminiVideoAnalysisResult:
        """Run structured multimodal video + keyframe analysis via Interactions API."""
        if not video_path.is_file():
            raise FileNotFoundError(f"Video file missing: {video_path}")

        file_size = video_path.stat().st_size
        use_files_api = force_files_api or file_size > _INLINE_VIDEO_THRESHOLD_BYTES

        remote_ref: UploadedMediaRef | None = None
        try:
            resolution = "high" if thinking_level == "high" else "medium"
            processing_param: Any = (
                "agentic"
                if processing_mode == "agentic"
                else {"type": "static", "fps": 1.0, "content_layers": ["frames", "audio"]}
            )

            if use_files_api:
                remote_ref = self.upload_video_file(
                    video_path,
                    cancel_event=cancel_event,
                    progress_cb=progress_cb,
                )
                video_part: dict[str, Any] = {
                    "type": "video",
                    "uri": remote_ref.uri,
                    "mime_type": remote_ref.mime_type,
                    "processing": processing_param,
                    "resolution": resolution,
                }
            else:
                if progress_cb:
                    progress_cb(52, "Encoding compact video clip for Gemini request...")
                raw_bytes = video_path.read_bytes()
                video_part = {
                    "type": "video",
                    "data": base64.b64encode(raw_bytes).decode("ascii"),
                    "mime_type": "video/mp4",
                    "processing": processing_param,
                    "resolution": resolution,
                }

            input_items: list[dict[str, Any]] = [video_part]

            # Attach representative high-res keyframes with explicit timestamps for HUD reading.
            for kf in (keyframes or [])[:12]:
                if not kf.image_path.is_file():
                    continue
                img_b64 = base64.b64encode(kf.image_path.read_bytes()).decode("ascii")
                input_items.append(
                    {
                        "type": "text",
                        "text": (
                            f"[Extracted Keyframe at {kf.timestamp_seconds:.1f}s — {kf.reason}]"
                        ),
                    }
                )
                input_items.append(
                    {
                        "type": "image",
                        "data": img_b64,
                        "mime_type": "image/jpeg",
                        "resolution": "high",
                    }
                )

            input_items.append({"type": "text", "text": prompt})

            if progress_cb:
                progress_cb(68, f"Running {model} multimodal gameplay analysis...")

            run_bg = (
                (file_size > _INLINE_VIDEO_THRESHOLD_BYTES)
                if use_background is None
                else use_background
            )
            create_kwargs: dict[str, Any] = {
                "model": model,
                "system_instruction": system_instruction,
                "input": input_items,
                "generation_config": {
                    "thinking_level": thinking_level,
                    "temperature": 0.2,
                },
                "response_format": {
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": GeminiMatchAnalysisPayload.model_json_schema(),
                },
            }
            if run_bg:
                create_kwargs["background"] = True
                create_kwargs["store"] = True
            else:
                create_kwargs["store"] = False

            interaction = self._with_retries(
                lambda: self._client.interactions.create(**create_kwargs),
                operation_name="Interactions API analysis",
                cancel_event=cancel_event,
            )
            interaction_id = getattr(interaction, "id", None)

            # Poll background execution if status is in_progress
            status = str(getattr(interaction, "status", "completed") or "completed").lower()
            while status in {"in_progress", "queued", "requires_action"}:
                if cancel_event is not None and cancel_event.is_set():
                    if interaction_id:
                        try:
                            self._client.interactions.cancel(interaction_id)
                        except Exception:
                            pass
                    raise AnalysisCancelledError("Gemini interaction cancelled by user.")

                if progress_cb:
                    progress_cb(76, "Gemini is analyzing rounds, HUD cues, and minimap context...")
                _sleep_with_cancel(poll_interval_sec, cancel_event)
                interaction = self._with_retries(
                    lambda: self._client.interactions.get(interaction_id),
                    operation_name="Interactions API poll",
                    cancel_event=cancel_event,
                )
                status = str(getattr(interaction, "status", "completed") or "completed").lower()

            if status in {"failed", "cancelled"}:
                errors = getattr(interaction, "errors", None)
                raise GeminiClientError(
                    f"Gemini analysis interaction ended with status '{status}': {errors}"
                )

            output_text = (getattr(interaction, "output_text", None) or "").strip()
            if not output_text:
                raise GeminiClientError("Gemini analysis returned empty output_text.")

            if progress_cb:
                progress_cb(86, "Validating structured analysis output...")

            try:
                payload = GeminiMatchAnalysisPayload.model_validate_json(output_text)
            except Exception as exc:
                raise GeminiClientError(
                    f"Gemini response failed structured schema validation: {exc}"
                ) from exc

            usage = self._extract_token_usage(interaction)
            return GeminiVideoAnalysisResult(
                payload=payload,
                token_usage=usage,
                model=model,
                interaction_id=interaction_id,
                remote_file_name=remote_ref.name if remote_ref else None,
            )
        finally:
            if remote_ref is not None and delete_remote_after:
                self.delete_remote_file(remote_ref.name)

    @staticmethod
    def _extract_token_usage(interaction: Any) -> TokenUsageSummary:
        usage = getattr(interaction, "usage", None)
        if usage is None:
            return TokenUsageSummary()
        in_tok = int(getattr(usage, "total_input_tokens", 0) or 0)
        out_tok = int(getattr(usage, "total_output_tokens", 0) or 0)
        thought_tok = int(getattr(usage, "total_thought_tokens", 0) or 0)
        total_tok = int(getattr(usage, "total_tokens", 0) or (in_tok + out_tok + thought_tok))
        return TokenUsageSummary(
            input_tokens=max(0, in_tok),
            output_tokens=max(0, out_tok),
            thought_tokens=max(0, thought_tok),
            total_tokens=max(0, total_tok),
        )

    @staticmethod
    def _with_retries(
        fn: Callable[[], Any],
        *,
        operation_name: str,
        max_attempts: int = 3,
        base_delay_sec: float = 1.5,
        cancel_event: threading.Event | None = None,
    ) -> Any:
        last_exc: Exception | None = None
        for attempt in range(1, max_attempts + 1):
            if cancel_event is not None and cancel_event.is_set():
                raise AnalysisCancelledError(f"Cancelled before {operation_name}.")
            try:
                return fn()
            except AnalysisCancelledError:
                raise
            except Exception as exc:
                last_exc = exc
                if attempt >= max_attempts or not _is_transient_error(exc):
                    raise GeminiClientError(
                        f"{operation_name} failed: {format_friendly_gemini_error(exc)}"
                    ) from exc
                delay = base_delay_sec * (2 ** (attempt - 1))
                logger.warning(
                    "%s transient error (attempt %d/%d), retrying in %.1fs: %s",
                    operation_name,
                    attempt,
                    max_attempts,
                    delay,
                    exc,
                )
                _sleep_with_cancel(delay, cancel_event)
        raise GeminiClientError(f"{operation_name} failed: {last_exc}")
