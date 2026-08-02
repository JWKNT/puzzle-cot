"""FILE PURPOSE: live terminal progress for long-running evaluation runs.

Provider calls on reasoning models can take minutes per case, and a silent
terminal is indistinguishable from a hung one. This module renders a single
self-updating status line - spinner, completed/total cases, ok and error
counts, elapsed time, and a naive ETA - while the runner awaits cases.

Boundaries that keep this cosmetic feature from touching research contracts:
everything is written to stderr, never stdout, so the CLI's machine-readable
JSON output remains clean for pipes and scripts; rendering is enabled only
when stderr is a TTY, so CI logs, redirected output, and fixture tests see
nothing; the NO_COLOR convention and TERM=dumb disable ANSI color while
keeping the plain line; and the display reads run state but never mutates
it - removing this module entirely would change no trace, score, or
manifest byte. Implementation is standard-library only, matching the
project's zero-dependency policy, with the spinner driven by a cancellable
asyncio ticker owned by the async context manager.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
from typing import TextIO

FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


def _supports_color(stream: TextIO) -> bool:
    return (
        hasattr(stream, "isatty")
        and stream.isatty()
        and os.environ.get("NO_COLOR") is None
        and os.environ.get("TERM", "") != "dumb"
    )


def format_duration(seconds: float) -> str:
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_line(
    frame: str,
    done: int,
    total: int,
    ok: int,
    failed: int,
    elapsed: float,
    eta: float | None,
    *,
    color: bool,
) -> str:
    """Compose one status line; pure and separately testable."""

    def paint(code: str, text: str) -> str:
        return f"\x1b[{code}m{text}\x1b[0m" if color else text

    parts = [paint("36", frame), f"{done}/{total} cases", paint("32", f"ok {ok}")]
    if failed:
        parts.append(paint("31", f"err {failed}"))
    parts.append(f"elapsed {format_duration(elapsed)}")
    if eta is not None:
        parts.append(f"eta {format_duration(eta)}")
    return "  ".join(parts)


class Progress:
    """Async context manager owning the ticker task and the status line."""

    def __init__(self, total: int, *, stream: TextIO | None = None, interval: float = 0.12):
        self.stream = stream if stream is not None else sys.stderr
        self.total = total
        self.done = 0
        self.ok = 0
        self.failed = 0
        self.enabled = (
            total > 0 and hasattr(self.stream, "isatty") and self.stream.isatty()
        )
        self.color = _supports_color(self.stream)
        self.interval = interval
        self._started = time.monotonic()
        self._frame = 0
        self._width = 0
        self._task: asyncio.Task | None = None

    def record(self, status: str) -> None:
        self.done += 1
        if status == "ok":
            self.ok += 1
        else:
            self.failed += 1

    def _render(self, *, final: bool = False) -> None:
        elapsed = time.monotonic() - self._started
        eta = (elapsed / self.done) * (self.total - self.done) if 0 < self.done < self.total else None
        frame = "\u2713" if final else FRAMES[self._frame % len(FRAMES)]
        self._frame += 1
        line = format_line(
            frame, self.done, self.total, self.ok, self.failed, elapsed,
            None if final else eta, color=self.color,
        )
        padding = " " * max(self._width - len(line), 0)
        self._width = len(line)
        self.stream.write("\r" + line + padding + ("\n" if final else ""))
        self.stream.flush()

    async def _tick(self) -> None:
        while True:
            self._render()
            await asyncio.sleep(self.interval)

    async def __aenter__(self) -> "Progress":
        if self.enabled:
            self._task = asyncio.create_task(self._tick())
        return self

    async def __aexit__(self, *_exc: object) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self.enabled:
            self._render(final=True)
