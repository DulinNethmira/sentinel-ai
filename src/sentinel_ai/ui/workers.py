"""Background QThreadPool workers for non-blocking desktop operations."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, Signal, Slot


class WorkerSignals(QObject):
    """Qt signals emitted by background FunctionWorker tasks."""

    finished = Signal(object)
    error = Signal(str)
    progress = Signal(str)


class FunctionWorker(QRunnable):
    """Executes a callable on QThreadPool and marshals results back via Qt signals."""

    def __init__(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self._fn = fn
        self._args = args
        self._kwargs = kwargs
        self.signals = WorkerSignals()

    @Slot()
    def run(self) -> None:
        try:
            result = self._fn(*self._args, **self._kwargs)
        except Exception as exc:  # pragma: no cover - surfaced to UI error handler
            self.signals.error.emit(str(exc))
            return
        self.signals.finished.emit(result)
