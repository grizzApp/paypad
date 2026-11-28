"""One-shot clipboard access; provider injection keeps automated tests isolated."""
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class ClipboardResult:
    text: str | None
    status: str


class ClipboardService:
    MAX_BYTES = 1024 * 1024

    def __init__(self, read_text: Callable[[], str]) -> None:
        self._read_text = read_text

    def read(self, *, active: bool, dirty: bool) -> ClipboardResult:
        if not active:
            return ClipboardResult(None, "Clipboard unavailable until window is active. Paste manually.")
        if dirty:
            return ClipboardResult(None, "Draft protected. Clear the source before reading clipboard.")
        try:
            text = self._read_text()
        except Exception:
            # Clipboard content and provider errors may contain secrets.
            return ClipboardResult(None, "Clipboard unavailable. Paste manually into Source.")
        if not text:
            return ClipboardResult(None, "No clipboard text available. Paste manually into Source.")
        if len(text) > self.MAX_BYTES or len(text.encode("utf-8")) > self.MAX_BYTES:
            return ClipboardResult(None, "Clipboard exceeds the 1 MiB limit. Paste a smaller sample.")
        return ClipboardResult(text, "Clipboard read once. Content remains in memory.")
