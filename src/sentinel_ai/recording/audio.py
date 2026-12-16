"""Windows WASAPI desktop audio loopback recorder with silence-aligned WAV output."""

from __future__ import annotations

import logging
import threading
import time
import wave
from collections import deque
from pathlib import Path

from sentinel_ai.capture.displays import LoopbackDeviceInfo, enumerate_desktop_loopback_devices

logger = logging.getLogger("sentinel_ai.recording.audio")


class WasapiLoopbackRecorder:
    """Captures desktop playback audio via Windows WASAPI loopback into a time-aligned WAV."""

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._output_path: Path | None = None
        self._device: LoopbackDeviceInfo | None = None
        self._error: str | None = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def output_path(self) -> Path | None:
        return self._output_path

    @property
    def last_error(self) -> str | None:
        return self._error

    def start(self, output_wav: Path, preferred_device_name: str | None = None) -> bool:
        """Start capturing desktop loopback audio. Returns False if unavailable/denied."""
        if self.is_running:
            return True

        self._error = None
        devices = enumerate_desktop_loopback_devices()
        if not devices:
            self._error = "No Windows WASAPI loopback audio device detected."
            return False

        selected = devices[0]
        if preferred_device_name:
            for dev in devices:
                if dev.name == preferred_device_name:
                    selected = dev
                    break

        try:
            import pyaudiowpatch as pa
        except Exception as exc:
            self._error = f"PyAudioWPatch unavailable: {exc}"
            return False

        output_wav.parent.mkdir(parents=True, exist_ok=True)
        self._stop_event.clear()
        self._output_path = output_wav
        self._device = selected

        ready_event = threading.Event()
        start_failed: list[str] = []

        def _worker() -> None:
            audio = None
            stream = None
            wav_file = None
            chunks: deque[bytes] = deque(maxlen=512)
            lock = threading.Lock()
            channels = selected.channels
            rate = selected.sample_rate
            sample_width = 2  # 16-bit PCM
            bytes_per_sec = rate * channels * sample_width

            def _callback(in_data, _frame_count, _time_info, _status):  # type: ignore[no-untyped-def]
                if in_data:
                    with lock:
                        chunks.append(bytes(in_data))
                return (None, pa.paContinue)

            try:
                audio = pa.PyAudio()
                stream = audio.open(
                    format=pa.paInt16,
                    channels=channels,
                    rate=rate,
                    frames_per_buffer=1024,
                    input=True,
                    input_device_index=selected.index,
                    stream_callback=_callback,
                )
                wav_file = wave.open(str(output_wav), "wb")
                wav_file.setnchannels(channels)
                wav_file.setsampwidth(sample_width)
                wav_file.setframerate(rate)

                start_mono = time.monotonic()
                bytes_written = 0
                stream.start_stream()
                ready_event.set()

                frame_bytes = channels * sample_width
                while not self._stop_event.is_set():
                    drained: list[bytes] = []
                    with lock:
                        while chunks:
                            drained.append(chunks.popleft())

                    if drained:
                        for data in drained:
                            wav_file.writeframes(data)
                            bytes_written += len(data)
                    else:
                        # Pad silence when WASAPI loopback yields no frames so WAV stays A/V synced.
                        elapsed = time.monotonic() - start_mono
                        expected_bytes = int(elapsed * bytes_per_sec)
                        deficit = expected_bytes - bytes_written
                        aligned_deficit = (deficit // frame_bytes) * frame_bytes
                        if aligned_deficit >= frame_bytes * 256:
                            wav_file.writeframes(b"\x00" * aligned_deficit)
                            bytes_written += aligned_deficit
                        time.sleep(0.02)

                # Drain any remaining buffered audio
                with lock:
                    while chunks:
                        wav_file.writeframes(chunks.popleft())
            except Exception as exc:
                msg = f"Desktop audio loopback capture error: {exc}"
                logger.warning(msg)
                start_failed.append(msg)
                self._error = msg
                ready_event.set()
            finally:
                if stream is not None:
                    try:
                        stream.stop_stream()
                        stream.close()
                    except Exception:
                        pass
                if wav_file is not None:
                    try:
                        wav_file.close()
                    except Exception:
                        pass
                if audio is not None:
                    try:
                        audio.terminate()
                    except Exception:
                        pass

        self._thread = threading.Thread(target=_worker, name="SentinelWasapiAudio", daemon=True)
        self._thread.start()
        ready_event.wait(timeout=2.5)
        if start_failed:
            self._thread = None
            return False
        logger.info("Started WASAPI loopback capture on '%s'", selected.name)
        return True

    def stop(self) -> Path | None:
        """Stop loopback capture and finalize the WAV file."""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=4.0)
            self._thread = None
        path = self._output_path
        if path and path.is_file() and path.stat().st_size > 44:
            return path
        return None
