"""Application entry point, frameless window shell, lock controller, and idle filter."""

from __future__ import annotations

import ctypes
import gc
import os
from pathlib import Path
import sys

# Allow direct execution via `python redseal/main.py` as well as `python -m redseal` or `python -m redseal.main`.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QFrame, QMainWindow, QMessageBox, QStackedWidget, QVBoxLayout

from redseal.core.crypto import (
    KdfParams,
    VaultCryptoError,
    decrypt_vault_bytes,
    encrypt_vault_bytes,
    zeroize,
)
from redseal.core.models import Vault, VaultSettings
from redseal.core.storage import change_master_password, load_vault, save_vault
from redseal.ui.theme import APP_STYLESHEET, make_app_icon
from redseal.ui.unlock_view import COMPACT_CARD_WIDTH, UnlockView
from redseal.ui.vault_view import VaultView
from redseal.utils.clipboard import SecureClipboard

ACTIVITY_EVENTS = (
    QEvent.Type.MouseMove,
    QEvent.Type.MouseButtonPress,
    QEvent.Type.MouseButtonRelease,
    QEvent.Type.KeyPress,
    QEvent.Type.Wheel,
)

_RESIZE_MARGIN = 6
_DWMWA_WINDOW_CORNER_PREFERENCE = 33
_DWMWA_BORDER_COLOR = 34
_DWMWCP_ROUND = 2


def _apply_win11_rounded_corners(hwnd: int) -> None:
    """Enable native Windows 11 rounded corners and subtle warm border on a frameless window."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        dwmapi = ctypes.windll.dwmapi
        corner = ctypes.c_int(_DWMWCP_ROUND)
        dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd),
            ctypes.c_uint(_DWMWA_WINDOW_CORNER_PREFERENCE),
            ctypes.byref(corner),
            ctypes.sizeof(corner),
        )
        # COLORREF is 0x00BBGGRR; #e7d7d5 -> R=E7, G=D7, B=D5
        border = ctypes.c_uint(0x00D5D7E7)
        dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd),
            ctypes.c_uint(_DWMWA_BORDER_COLOR),
            ctypes.byref(border),
            ctypes.sizeof(border),
        )
    except Exception:
        pass


class IdleActivityFilter(QObject):
    """Global Qt event filter that resets the inactivity auto-lock timer."""

    def __init__(self, on_activity, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._on_activity = on_activity

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() in ACTIVITY_EVENTS:
            self._on_activity()
        return False


class _ResizeEdgeFilter(QObject):
    """Enables smooth native edge resizing on a frameless MainWindow when unlocked."""

    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self._window = window

    def _edges_at(self, global_pos) -> Qt.Edge:
        win = self._window
        if win._vault is None or win.isMaximized():
            return Qt.Edge(0)
        local = win.mapFromGlobal(global_pos)
        if not win.rect().contains(local):
            return Qt.Edge(0)
        w, h = win.width(), win.height()
        edges = Qt.Edge(0)
        if local.x() <= _RESIZE_MARGIN:
            edges |= Qt.Edge.LeftEdge
        elif local.x() >= w - _RESIZE_MARGIN:
            edges |= Qt.Edge.RightEdge
        if local.y() <= _RESIZE_MARGIN:
            edges |= Qt.Edge.TopEdge
        elif local.y() >= h - _RESIZE_MARGIN:
            edges |= Qt.Edge.BottomEdge
        return edges

    def _cursor_for(self, edges: Qt.Edge) -> Qt.CursorShape | None:
        left = bool(edges & Qt.Edge.LeftEdge)
        right = bool(edges & Qt.Edge.RightEdge)
        top = bool(edges & Qt.Edge.TopEdge)
        bottom = bool(edges & Qt.Edge.BottomEdge)
        if (left and top) or (right and bottom):
            return Qt.CursorShape.SizeFDiagCursor
        if (right and top) or (left and bottom):
            return Qt.CursorShape.SizeBDiagCursor
        if left or right:
            return Qt.CursorShape.SizeHorCursor
        if top or bottom:
            return Qt.CursorShape.SizeVerCursor
        return None

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        etype = event.type()
        if etype == QEvent.Type.MouseMove:
            if not (self._window._vault is not None and not self._window.isMaximized()):
                return False
            edges = self._edges_at(event.globalPosition().toPoint())
            cursor = self._cursor_for(edges)
            if cursor is not None:
                self._window.setCursor(cursor)
            elif self._window.cursor().shape() != Qt.CursorShape.ArrowCursor:
                self._window.unsetCursor()
        elif etype == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            edges = self._edges_at(event.globalPosition().toPoint())
            if edges:
                handle = self._window.windowHandle()
                if handle is not None and handle.startSystemResize(edges):
                    return True
        return False


class MainWindow(QMainWindow):
    """Frameless top-level window orchestrating UnlockView, VaultView, and auto-lock."""

    def __init__(self, default_vault_path: Path | None = None) -> None:
        super().__init__(
            flags=(
                Qt.WindowType.Window
                | Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowMinMaxButtonsHint
            )
        )
        self.setWindowTitle("Redseal")
        self.setWindowIcon(make_app_icon())
        self.setMouseTracking(True)

        self._vault_path: Path = default_vault_path or resolve_default_vault_path([])
        self._vault: Vault | None = None
        self._password_buf: bytearray | None = None
        self._keyfile_buf: bytearray | None = None
        self._workspace_size: QSize = QSize(1080, 700)
        self._workspace_maximized: bool = False
        self._dwm_applied: bool = False

        # Qt-thread timer driving conditional clipboard clearing cleanly.
        self._clip_timer = QTimer(self)
        self._clip_timer.setSingleShot(True)
        self._clip_clear_cb = None
        self._clip_timer.timeout.connect(self._on_clipboard_timer_timeout)
        self._clipboard = SecureClipboard(
            schedule_fn=self._schedule_clipboard_clear,
            cancel_fn=self._clip_timer.stop,
        )

        # Inactivity auto-lock timer.
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self.lock_vault)

        # Outer 1px border shell for clean frameless edge definition.
        shell = QFrame()
        shell.setObjectName("framelessShell")
        shell_layout = QVBoxLayout(shell)
        shell_layout.setContentsMargins(1, 1, 1, 1)
        shell_layout.setSpacing(0)

        self._stack = QStackedWidget()
        self._unlock_view = UnlockView(self._vault_path)
        self._vault_view = VaultView(self._clipboard)
        self._stack.addWidget(self._unlock_view)
        self._stack.addWidget(self._vault_view)
        shell_layout.addWidget(self._stack)
        self.setCentralWidget(shell)

        # UnlockView signals
        self._unlock_view.unlock_requested.connect(self._handle_unlock)
        self._unlock_view.setup_requested.connect(self._handle_setup)
        self._unlock_view.minimize_requested.connect(self.showMinimized)
        self._unlock_view.close_requested.connect(self.close)
        self._unlock_view.preferred_height_changed.connect(self._apply_compact_height)

        # VaultView signals
        self._vault_view.vault_changed.connect(self._persist_vault)
        self._vault_view.lock_requested.connect(self.lock_vault)
        self._vault_view.settings_requested.connect(self._open_settings)
        self._vault_view.settings_saved.connect(self._handle_settings_saved)
        self._vault_view.switch_vault_requested.connect(self._handle_switch_vault)
        self._vault_view.minimize_requested.connect(self.showMinimized)
        self._vault_view.maximize_requested.connect(self._toggle_maximize)
        self._vault_view.close_requested.connect(self.close)

        self._lock_shortcut = QShortcut(QKeySequence("Ctrl+L"), self)
        self._lock_shortcut.activated.connect(self.lock_vault)

        app = QApplication.instance()
        if app is not None:
            self._idle_filter = IdleActivityFilter(self.reset_idle_timer, parent=self)
            app.installEventFilter(self._idle_filter)
            self._resize_filter = _ResizeEdgeFilter(self)
            app.installEventFilter(self._resize_filter)
            app.aboutToQuit.connect(self.lock_vault)

        self._enter_locked_geometry(self._unlock_view.preferred_height(), center_on_screen=True)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._dwm_applied:
            self._dwm_applied = True
            _apply_win11_rounded_corners(int(self.winId()))

    def _toggle_maximize(self) -> None:
        if self._vault is None:
            return
        if self.isMaximized():
            self.showNormal()
        else:
            self._workspace_size = self.size()
            self.showMaximized()

    def _center_geometry(self, width: int, height: int, use_current_center: bool) -> None:
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            self.resize(width, height)
            return
        avail = screen.availableGeometry()
        if use_current_center and self.isVisible():
            center = self.frameGeometry().center()
        else:
            center = avail.center()
        x = max(avail.left(), min(center.x() - width // 2, avail.right() - width))
        y = max(avail.top(), min(center.y() - height // 2, avail.bottom() - height))
        self.setGeometry(x, y, width, height)

    def _enter_locked_geometry(self, preferred_h: int, center_on_screen: bool = False) -> None:
        if self.isMaximized():
            self._workspace_maximized = True
            self.showNormal()
        height = max(320, min(720, preferred_h))
        self.setMinimumSize(COMPACT_CARD_WIDTH, 320)
        self.setMaximumSize(COMPACT_CARD_WIDTH, 740)
        self._center_geometry(COMPACT_CARD_WIDTH, height, use_current_center=not center_on_screen)

    def _apply_compact_height(self, preferred_h: int) -> None:
        if self._vault is not None:
            return
        height = max(320, min(720, preferred_h))
        if abs(self.height() - height) > 1 or self.width() != COMPACT_CARD_WIDTH:
            self._center_geometry(COMPACT_CARD_WIDTH, height, use_current_center=True)

    def _enter_workspace_geometry(self) -> None:
        self.setMinimumSize(860, 560)
        self.setMaximumSize(16777215, 16777215)
        w = max(860, self._workspace_size.width())
        h = max(560, self._workspace_size.height())
        self._center_geometry(w, h, use_current_center=True)
        if self._workspace_maximized:
            self.showMaximized()

    def _schedule_clipboard_clear(self, seconds: int, callback) -> None:
        self._clip_clear_cb = callback
        self._clip_timer.start(int(seconds * 1000))

    def _on_clipboard_timer_timeout(self) -> None:
        cb = self._clip_clear_cb
        self._clip_clear_cb = None
        if cb is not None:
            cb()

    def reset_idle_timer(self) -> None:
        if self._vault is None:
            return
        timeout_ms = max(1, self._vault.settings.auto_lock_minutes) * 60 * 1000
        self._idle_timer.start(timeout_ms)

    def _read_optional_keyfile(self, keyfile_path: str) -> bytearray | None:
        path = keyfile_path.strip()
        if not path:
            return None
        return bytearray(Path(path).read_bytes())

    def _handle_unlock(self, vault_path: str, password: str, keyfile_path: str) -> None:
        pw_buf = bytearray(password.encode("utf-8"))
        kf_buf: bytearray | None = None
        try:
            target = Path(vault_path)
            if not target.exists():
                raise FileNotFoundError(f"Vault file not found: {target}")
            kf_buf = self._read_optional_keyfile(keyfile_path)
            vault = load_vault(target, pw_buf, kf_buf)
        except (VaultCryptoError, OSError, ValueError) as exc:
            zeroize(pw_buf)
            zeroize(kf_buf)
            self._unlock_view.set_error(str(exc))
            return

        self._enter_unlocked_state(target, vault, pw_buf, kf_buf)

    def _handle_setup(self, vault_path: str, password: str, keyfile_path: str) -> None:
        pw_buf = bytearray(password.encode("utf-8"))
        kf_buf: bytearray | None = None
        try:
            target = Path(vault_path)
            kf_buf = self._read_optional_keyfile(keyfile_path)
            vault = Vault(settings=VaultSettings())
            save_vault(target, vault, pw_buf, kf_buf)
        except (VaultCryptoError, OSError, ValueError) as exc:
            zeroize(pw_buf)
            zeroize(kf_buf)
            self._unlock_view.set_error(str(exc))
            return

        self._enter_unlocked_state(target, vault, pw_buf, kf_buf)

    def _enter_unlocked_state(
        self,
        vault_path: Path,
        vault: Vault,
        password_buf: bytearray,
        keyfile_buf: bytearray | None,
    ) -> None:
        self._vault_path = vault_path
        self._vault = vault
        self._password_buf = password_buf
        self._keyfile_buf = keyfile_buf
        self._unlock_view.clear_inputs()
        self._vault_view.set_vault(vault)
        self._stack.setCurrentWidget(self._vault_view)
        self._enter_workspace_geometry()
        self.reset_idle_timer()

    def _persist_vault(self) -> None:
        if self._vault is None or self._password_buf is None:
            return
        try:
            save_vault(self._vault_path, self._vault, self._password_buf, self._keyfile_buf)
        except (VaultCryptoError, OSError) as exc:
            QMessageBox.critical(
                self,
                "Save Error",
                f"Failed to save vault atomically:\n{exc}\n\nYour previous vault file was preserved.",
            )

    def _handle_change_password(
        self,
        current_pw: bytearray,
        new_pw: bytearray,
        new_kf_bytes: bytes | None,
        replace_keyfile: bool,
    ) -> None:
        target_kf = new_kf_bytes if replace_keyfile else self._keyfile_buf
        updated_vault = change_master_password(
            vault_path=self._vault_path,
            current_password=current_pw,
            new_password=new_pw,
            current_keyfile_bytes=self._keyfile_buf,
            new_keyfile_bytes=target_kf,
        )
        zeroize(self._password_buf)
        self._password_buf = bytearray(new_pw)
        if replace_keyfile:
            zeroize(self._keyfile_buf)
            self._keyfile_buf = bytearray(new_kf_bytes) if new_kf_bytes is not None else None
        self._vault = updated_vault
        self._vault_view.set_vault(updated_vault)

    def _open_settings(self) -> None:
        if self._vault is None:
            return
        self._vault_view.open_settings(
            vault_path=self._vault_path,
            has_keyfile=self._keyfile_buf is not None,
            on_change_password=self._handle_change_password,
        )

    def _handle_settings_saved(self, settings: VaultSettings) -> None:
        if self._vault is None:
            return
        self._vault.settings = settings
        self._persist_vault()
        self.reset_idle_timer()

    def _handle_switch_vault(self, new_path: Path) -> None:
        self.lock_vault()
        self._vault_path = new_path
        self._unlock_view.set_vault_path(new_path)
        self._unlock_view.show_unlock_mode()

    def lock_vault(self) -> None:
        """Stop timers, conditionally clear clipboard, zeroize secrets, wipe UI, and shrink."""
        was_unlocked = self._vault is not None
        if was_unlocked:
            self._workspace_maximized = self.isMaximized()
            if not self._workspace_maximized:
                self._workspace_size = self.size()

        self._idle_timer.stop()
        self._clip_timer.stop()
        self._clip_clear_cb = None
        self._clipboard.clear_if_matching()

        if self._password_buf is not None:
            zeroize(self._password_buf)
            self._password_buf = None
        if self._keyfile_buf is not None:
            zeroize(self._keyfile_buf)
            self._keyfile_buf = None

        if self._vault is not None:
            self._vault.clear_sensitive_data()
            self._vault = None

        self._vault_view.clear_sensitive_widgets()
        self._unlock_view.clear_inputs()
        self._unlock_view.set_vault_path(self._vault_path)
        self._unlock_view.show_unlock_mode()
        self._stack.setCurrentWidget(self._unlock_view)
        if was_unlocked:
            self._enter_locked_geometry(self._unlock_view.preferred_height())
        gc.collect()

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.WindowStateChange:
            self._vault_view.set_window_maximized(self.isMaximized())
            if (
                self.isMinimized()
                and self._vault is not None
                and self._vault.settings.lock_on_minimize
            ):
                self.lock_vault()
        super().changeEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.lock_vault()
        super().closeEvent(event)


def resolve_default_vault_path(argv: list[str] | None = None) -> Path:
    """Resolve the initial vault path from CLI argument, frozen app data, or CWD."""
    args = sys.argv[1:] if argv is None else argv[1:]
    for arg in args:
        if not arg.startswith("-"):
            return Path(arg).expanduser().resolve()

    if getattr(sys, "frozen", False):
        local_app_data = os.environ.get("LOCALAPPDATA")
        base_dir = Path(local_app_data) / "Redseal" if local_app_data else Path.home() / ".redseal"
        return base_dir / "redseal.pvlt"

    return Path.cwd() / "redseal.pvlt"


def _set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Redseal.OfflineVault")
    except Exception:
        pass


def main() -> int:
    _set_windows_app_id()
    check_mode = "--check" in sys.argv[1:]

    app = QApplication(sys.argv)
    app.setApplicationName("Redseal")
    app.setWindowIcon(make_app_icon())
    app.setStyleSheet(APP_STYLESHEET)

    vault_path = resolve_default_vault_path(sys.argv)
    window = MainWindow(default_vault_path=vault_path)

    if check_mode:
        # In-memory crypto + UI self-check for packaged builds.
        sample = b'{"redseal_check": true}'
        pw = b"build-verification-passphrase"
        fast_kdf = KdfParams(time_cost=2, memory_cost=19456, parallelism=1)
        blob = encrypt_vault_bytes(sample, pw, kdf_params=fast_kdf)
        assert decrypt_vault_bytes(blob, pw) == sample
        assert window.windowTitle() == "Redseal"
        print(f"CHECK OK: title={window.windowTitle()}, vault={vault_path}")
        return 0

    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
