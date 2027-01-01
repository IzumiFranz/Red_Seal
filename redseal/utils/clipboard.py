"""Windows clipboard protection with Win+V exclusion and conditional auto-clear.

On Windows, uses stdlib `ctypes` Win32 API to register and attach exclusion
formats so Windows Clipboard History (Win+V), Cloud Clipboard, and clipboard
monitors do not record copied secrets. Falls back cleanly on non-Windows hosts
or when a custom backend adapter is injected for testing.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import hashlib
import hmac
import sys
import threading
import time
from typing import Callable, Protocol

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

EXCLUSION_FLAG_FORMATS: tuple[str, ...] = (
    "ExcludeClipboardContentFromMonitorProcessing",
    "Clipboard Viewer Ignore",
)
EXCLUSION_DWORD_ZERO_FORMATS: tuple[str, ...] = (
    "CanIncludeInClipboardHistory",
    "CanUploadToCloudClipboard",
)


class ClipboardBackend(Protocol):
    def set_text(self, text: str, is_secret: bool) -> None: ...
    def get_text(self) -> str | None: ...
    def clear(self) -> None: ...


class _Win32ClipboardBackend:
    """Win32 clipboard backend with explicit 64-bit-safe ctypes signatures."""

    def __init__(self) -> None:
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._configure_signatures()

    def _configure_signatures(self) -> None:
        k = self._kernel32
        u = self._user32

        k.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        k.GlobalAlloc.restype = ctypes.c_void_p

        k.GlobalLock.argtypes = [ctypes.c_void_p]
        k.GlobalLock.restype = ctypes.c_void_p

        k.GlobalUnlock.argtypes = [ctypes.c_void_p]
        k.GlobalUnlock.restype = wintypes.BOOL

        k.GlobalFree.argtypes = [ctypes.c_void_p]
        k.GlobalFree.restype = ctypes.c_void_p

        u.OpenClipboard.argtypes = [wintypes.HWND]
        u.OpenClipboard.restype = wintypes.BOOL

        u.EmptyClipboard.argtypes = []
        u.EmptyClipboard.restype = wintypes.BOOL

        u.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
        u.SetClipboardData.restype = ctypes.c_void_p

        u.GetClipboardData.argtypes = [wintypes.UINT]
        u.GetClipboardData.restype = ctypes.c_void_p

        u.CloseClipboard.argtypes = []
        u.CloseClipboard.restype = wintypes.BOOL

        u.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
        u.RegisterClipboardFormatW.restype = wintypes.UINT

        u.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
        u.IsClipboardFormatAvailable.restype = wintypes.BOOL

    def _open_clipboard_with_retry(self, retries: int = 5, delay: float = 0.02) -> bool:
        for _ in range(retries):
            if self._user32.OpenClipboard(None):
                return True
            time.sleep(delay)
        return False

    def _set_bytes(self, fmt: int, data: bytes) -> bool:
        hmem = self._kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not hmem:
            return False
        ptr = self._kernel32.GlobalLock(hmem)
        if not ptr:
            self._kernel32.GlobalFree(hmem)
            return False
        try:
            ctypes.memmove(ptr, data, len(data))
        finally:
            self._kernel32.GlobalUnlock(hmem)

        # On success the OS takes ownership of `hmem`; free only on failure.
        if not self._user32.SetClipboardData(fmt, hmem):
            self._kernel32.GlobalFree(hmem)
            return False
        return True

    def set_text(self, text: str, is_secret: bool) -> None:
        if not self._open_clipboard_with_retry():
            raise OSError("Unable to open Windows clipboard.")
        try:
            self._user32.EmptyClipboard()

            encoded = (text + "\x00").encode("utf-16-le")
            if not self._set_bytes(CF_UNICODETEXT, encoded):
                raise OSError("Failed to write Unicode text to clipboard.")

            if is_secret:
                for fmt_name in EXCLUSION_FLAG_FORMATS:
                    fmt_id = self._user32.RegisterClipboardFormatW(fmt_name)
                    if fmt_id:
                        self._set_bytes(fmt_id, b"\x00")

                zero_dword = (0).to_bytes(4, byteorder="little", signed=False)
                for fmt_name in EXCLUSION_DWORD_ZERO_FORMATS:
                    fmt_id = self._user32.RegisterClipboardFormatW(fmt_name)
                    if fmt_id:
                        self._set_bytes(fmt_id, zero_dword)
        finally:
            self._user32.CloseClipboard()

    def get_text(self) -> str | None:
        if not self._user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            return None
        if not self._open_clipboard_with_retry():
            return None
        try:
            handle = self._user32.GetClipboardData(CF_UNICODETEXT)
            if not handle:
                return None
            ptr = self._kernel32.GlobalLock(handle)
            if not ptr:
                return None
            try:
                return ctypes.wstring_at(ptr)
            finally:
                self._kernel32.GlobalUnlock(handle)
        finally:
            self._user32.CloseClipboard()

    def clear(self) -> None:
        if not self._open_clipboard_with_retry():
            return
        try:
            self._user32.EmptyClipboard()
        finally:
            self._user32.CloseClipboard()


class _InMemoryClipboardFallback:
    """Minimal fallback backend for non-Windows environments."""

    def __init__(self) -> None:
        self._content: str | None = None

    def set_text(self, text: str, is_secret: bool) -> None:
        self._content = text

    def get_text(self) -> str | None:
        return self._content

    def clear(self) -> None:
        self._content = None


class SecureClipboard:
    """Copies secrets with Windows history exclusion and SHA-256 conditional auto-clear."""

    def __init__(
        self,
        backend: ClipboardBackend | None = None,
        schedule_fn: Callable[[int, Callable[[], None]], None] | None = None,
        cancel_fn: Callable[[], None] | None = None,
    ) -> None:
        if backend is not None:
            self._backend = backend
        elif sys.platform == "win32":
            self._backend = _Win32ClipboardBackend()
        else:
            self._backend = _InMemoryClipboardFallback()

        self._schedule_fn = schedule_fn
        self._cancel_fn = cancel_fn
        self._timer: threading.Timer | None = None
        self._expected_digest: bytes | None = None

    def _cancel_timer(self) -> None:
        if self._cancel_fn is not None:
            self._cancel_fn()
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _schedule_clear(self, seconds: int) -> None:
        self._cancel_timer()
        if seconds <= 0:
            return
        if self._schedule_fn is not None:
            self._schedule_fn(seconds, self.clear_if_matching)
            return
        timer = threading.Timer(seconds, self.clear_if_matching)
        timer.daemon = True
        self._timer = timer
        timer.start()

    def copy(self, text: str, is_secret: bool = True, clear_after_seconds: int = 30) -> None:
        """Copy text to the clipboard with optional Win+V exclusion and auto-clear."""
        self._cancel_timer()
        self._backend.set_text(text, is_secret=is_secret)
        if is_secret and text:
            self._expected_digest = hashlib.sha256(text.encode("utf-8")).digest()
            self._schedule_clear(clear_after_seconds)
        else:
            self._expected_digest = None

    def clear_if_matching(self) -> bool:
        """Clear clipboard only if its current content matches the last copied secret."""
        self._cancel_timer()
        expected = self._expected_digest
        if expected is None:
            return False

        self._expected_digest = None
        current = self._backend.get_text()
        if current is None:
            return False

        current_digest = hashlib.sha256(current.encode("utf-8")).digest()
        if hmac.compare_digest(current_digest, expected):
            self._backend.clear()
            return True
        return False

    def cancel(self) -> None:
        self._cancel_timer()
