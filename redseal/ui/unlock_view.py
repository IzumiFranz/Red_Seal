"""Compact frameless Setup and Unlock card (Warm Paper & Crimson)."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.crypto import generate_keyfile
from .theme import (
    DraggableFrame,
    PasswordLineEdit,
    StrengthMeterWidget,
    WindowControls,
    make_chevron_icon,
    make_shield_icon,
)

COMPACT_CARD_WIDTH = 432
_TOP_STRIP_HEIGHT = 42
_CONTENT_TOP_PAD = 8
_CONTENT_BOTTOM_PAD = 26


class _AdaptiveStackedWidget(QStackedWidget):
    """QStackedWidget whose size hints track only the active page."""

    def sizeHint(self) -> QSize:
        current = self.currentWidget()
        if current is not None:
            return current.sizeHint()
        return super().sizeHint()

    def minimumSizeHint(self) -> QSize:
        current = self.currentWidget()
        if current is not None:
            return current.minimumSizeHint()
        return super().minimumSizeHint()


class _DisclosureRow(QWidget):
    """Collapsible section row with a right-aligned chevron icon."""

    def __init__(
        self,
        title: str,
        content: QWidget,
        on_toggled: Callable[[bool], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._expanded = False
        self._content = content
        self._on_toggled = on_toggled

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)

        self._toggle_btn = QPushButton(title)
        self._toggle_btn.setObjectName("disclosureButton")
        self._toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_btn.clicked.connect(self.toggle)

        self._chevron_btn = QPushButton()
        self._chevron_btn.setIcon(make_chevron_icon(False))
        self._chevron_btn.setFlat(True)
        self._chevron_btn.setFixedSize(28, 28)
        self._chevron_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._chevron_btn.setStyleSheet("QPushButton { background: transparent; border: none; }")
        self._chevron_btn.clicked.connect(self.toggle)

        header.addWidget(self._toggle_btn, 1)
        header.addWidget(self._chevron_btn)
        root.addLayout(header)

        self._content.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._content.setVisible(False)
        root.addWidget(self._content)

    def toggle(self) -> None:
        self.set_expanded(not self._expanded)

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = expanded
        self._content.setVisible(expanded)
        self._chevron_btn.setIcon(make_chevron_icon(expanded))
        self.updateGeometry()
        if self._on_toggled is not None:
            self._on_toggled(expanded)


class UnlockView(QWidget):
    """Frameless compact Setup & Unlock card with integrated corner controls."""

    unlock_requested = Signal(str, str, str)   # vault_path, password, keyfile_path
    setup_requested = Signal(str, str, str)    # vault_path, password, keyfile_path
    minimize_requested = Signal()
    close_requested = Signal()
    preferred_height_changed = Signal(int)

    def __init__(self, default_vault_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("unlockCardRoot")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._default_vault_path = default_vault_path

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Integrated draggable top strip with minimal — and ✕ controls
        drag_bar = DraggableFrame(allow_double_click_maximize=False)
        drag_bar.setFixedHeight(_TOP_STRIP_HEIGHT)
        drag_bar.setStyleSheet("QFrame { background: transparent; border: none; }")
        bar_layout = QHBoxLayout(drag_bar)
        bar_layout.setContentsMargins(18, 10, 10, 0)
        bar_layout.setSpacing(8)

        shield = QLabel()
        shield.setPixmap(make_shield_icon(size=15).pixmap(15, 15))
        self._strip_label = QLabel("Redseal")
        self._strip_label.setStyleSheet("font-size: 12px; font-weight: 500; color: #5c5250;")

        controls = WindowControls(include_maximize=False)
        controls.minimize_clicked.connect(self.minimize_requested.emit)
        controls.close_clicked.connect(self.close_requested.emit)

        bar_layout.addWidget(shield)
        bar_layout.addWidget(self._strip_label)
        bar_layout.addStretch()
        bar_layout.addWidget(controls)
        root.addWidget(drag_bar)

        # Scroll-safe content area (expands cleanly without clipping on shorter screens)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        body = QWidget()
        body.setObjectName("unlockCardRoot")
        body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._body_layout = QVBoxLayout(body)
        self._body_layout.setContentsMargins(32, _CONTENT_TOP_PAD, 32, _CONTENT_BOTTOM_PAD)
        self._body_layout.setSpacing(12)

        self._stack = _AdaptiveStackedWidget()
        self._stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._stack.addWidget(self._build_unlock_page())
        self._stack.addWidget(self._build_setup_page())
        self._body_layout.addWidget(self._stack)

        self._error_label = QLabel("")
        self._error_label.setObjectName("errorLabel")
        self._error_label.setWordWrap(True)
        self._error_label.setVisible(False)
        self._body_layout.addWidget(self._error_label)
        self._body_layout.addStretch()

        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        self.set_vault_path(default_vault_path)
        if default_vault_path.exists():
            self.show_unlock_mode()
        else:
            self.show_setup_mode()
        QTimer.singleShot(0, self._relayout_card)

    def preferred_height(self) -> int:
        current = self._stack.currentWidget()
        if current is not None:
            layout = current.layout()
            page_h = layout.sizeHint().height() if layout is not None else current.sizeHint().height()
        else:
            page_h = 300

        err_h = 0
        if self._error_label.isVisible():
            err_h = self._error_label.sizeHint().height() + 12

        # +2 accounts for the 1px top/bottom window border
        return _TOP_STRIP_HEIGHT + _CONTENT_TOP_PAD + page_h + err_h + _CONTENT_BOTTOM_PAD + 4

    def _relayout_card(self) -> None:
        current = self._stack.currentWidget()
        if current is not None:
            layout = current.layout()
            if layout is not None:
                layout.activate()
                target_h = layout.sizeHint().height()
            else:
                target_h = current.sizeHint().height()
            if target_h > 0:
                self._stack.setFixedHeight(target_h)
            current.updateGeometry()
        self._stack.updateGeometry()
        self._body_layout.activate()
        self.preferred_height_changed.emit(self.preferred_height())

    def _build_setup_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(12)

        header_box = QVBoxLayout()
        header_box.setSpacing(4)
        title = QLabel("Redseal")
        title.setObjectName("titleLabel")
        subtitle = QLabel(
            "Stored offline on this device. No password reset or cloud backup."
        )
        subtitle.setObjectName("mutedLabel")
        subtitle.setWordWrap(True)
        header_box.addWidget(title)
        header_box.addWidget(subtitle)
        layout.addLayout(header_box)

        pw_group = QVBoxLayout()
        pw_group.setSpacing(6)
        pw_lbl = QLabel("Master Password")
        pw_lbl.setObjectName("fieldLabel")
        self._setup_pw = PasswordLineEdit("Choose a strong Master Password", height=42)
        self._strength_meter = StrengthMeterWidget(
            hide_when_empty=True, show_kdf_caption=True
        )
        self._setup_pw.textChanged.connect(self._on_setup_pw_changed)
        pw_group.addWidget(pw_lbl)
        pw_group.addWidget(self._setup_pw)
        pw_group.addWidget(self._strength_meter)
        layout.addLayout(pw_group)

        confirm_group = QVBoxLayout()
        confirm_group.setSpacing(6)
        confirm_lbl = QLabel("Confirm Password")
        confirm_lbl.setObjectName("fieldLabel")
        self._setup_confirm = PasswordLineEdit("Confirm Master Password", height=42)
        self._setup_confirm.returnPressed.connect(self._emit_setup)
        self._setup_pw.visibility_changed.connect(self._setup_confirm.set_password_visible)
        self._setup_confirm.visibility_changed.connect(self._setup_pw.set_password_visible)
        confirm_group.addWidget(confirm_lbl)
        confirm_group.addWidget(self._setup_confirm)
        layout.addLayout(confirm_group)

        extra = QWidget()
        extra_layout = QVBoxLayout(extra)
        extra_layout.setContentsMargins(0, 6, 0, 4)
        extra_layout.setSpacing(10)

        path_group = QVBoxLayout()
        path_group.setSpacing(4)
        path_lbl = QLabel("Vault file location")
        path_lbl.setObjectName("mutedLabel")
        path_row = QHBoxLayout()
        path_row.setSpacing(6)
        self._setup_path = QLineEdit(str(self._default_vault_path))
        self._setup_path.setObjectName("monoInput")
        self._setup_path.setFixedHeight(38)
        browse_btn = QPushButton("Browse...")
        browse_btn.setFixedHeight(38)
        browse_btn.clicked.connect(self._browse_setup_vault)
        path_row.addWidget(self._setup_path, 1)
        path_row.addWidget(browse_btn)
        path_group.addWidget(path_lbl)
        path_group.addLayout(path_row)
        extra_layout.addLayout(path_group)

        kf_group = QVBoxLayout()
        kf_group.setSpacing(4)
        kf_lbl = QLabel("Optional 32-byte keyfile")
        kf_lbl.setObjectName("mutedLabel")
        kf_row = QHBoxLayout()
        kf_row.setSpacing(6)
        self._setup_kf = QLineEdit()
        self._setup_kf.setPlaceholderText("None selected")
        self._setup_kf.setFixedHeight(38)
        kf_pick = QPushButton("Select")
        kf_pick.setFixedHeight(38)
        kf_pick.clicked.connect(lambda: self._pick_keyfile(self._setup_kf))
        kf_gen = QPushButton("Generate")
        kf_gen.setFixedHeight(38)
        kf_gen.clicked.connect(self._generate_new_keyfile)
        kf_row.addWidget(self._setup_kf, 1)
        kf_row.addWidget(kf_pick)
        kf_row.addWidget(kf_gen)
        kf_group.addWidget(kf_lbl)
        kf_group.addLayout(kf_row)
        extra_layout.addLayout(kf_group)

        self._setup_disclosure = _DisclosureRow(
            "Save location && keyfile",
            extra,
            on_toggled=lambda _exp: self._relayout_card(),
        )
        layout.addWidget(self._setup_disclosure)

        create_btn = QPushButton("Create Vault")
        create_btn.setObjectName("primaryButton")
        create_btn.setFixedHeight(42)
        create_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        create_btn.clicked.connect(self._emit_setup)
        layout.addWidget(create_btn)

        switch_btn = QPushButton("Unlock an existing vault instead...")
        switch_btn.setObjectName("linkButton")
        switch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        switch_btn.clicked.connect(self.show_unlock_mode)
        layout.addWidget(switch_btn, 0, Qt.AlignmentFlag.AlignCenter)

        return page

    def _build_unlock_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(12)

        header_box = QVBoxLayout()
        header_box.setSpacing(4)
        title = QLabel("Unlock Redseal")
        title.setObjectName("titleLabel")
        self._unlock_subtitle = QLabel("Enter your Master Password to unlock locally.")
        self._unlock_subtitle.setObjectName("mutedLabel")
        self._unlock_subtitle.setWordWrap(True)
        header_box.addWidget(title)
        header_box.addWidget(self._unlock_subtitle)
        layout.addLayout(header_box)

        pw_group = QVBoxLayout()
        pw_group.setSpacing(6)
        pw_lbl = QLabel("Master Password")
        pw_lbl.setObjectName("fieldLabel")
        self._unlock_pw = PasswordLineEdit("Enter Master Password", height=42)
        self._unlock_pw.returnPressed.connect(self._emit_unlock)
        pw_group.addWidget(pw_lbl)
        pw_group.addWidget(self._unlock_pw)
        layout.addLayout(pw_group)

        extra = QWidget()
        extra_layout = QVBoxLayout(extra)
        extra_layout.setContentsMargins(0, 6, 0, 4)
        extra_layout.setSpacing(10)

        path_group = QVBoxLayout()
        path_group.setSpacing(4)
        path_lbl = QLabel("Vault file")
        path_lbl.setObjectName("mutedLabel")
        path_row = QHBoxLayout()
        path_row.setSpacing(6)
        self._unlock_path = QLineEdit(str(self._default_vault_path))
        self._unlock_path.setObjectName("monoInput")
        self._unlock_path.setFixedHeight(38)
        browse_btn = QPushButton("Browse...")
        browse_btn.setFixedHeight(38)
        browse_btn.clicked.connect(self._browse_unlock_vault)
        path_row.addWidget(self._unlock_path, 1)
        path_row.addWidget(browse_btn)
        path_group.addWidget(path_lbl)
        path_group.addLayout(path_row)
        extra_layout.addLayout(path_group)

        kf_group = QVBoxLayout()
        kf_group.setSpacing(4)
        kf_lbl = QLabel("Optional keyfile")
        kf_lbl.setObjectName("mutedLabel")
        kf_row = QHBoxLayout()
        kf_row.setSpacing(6)
        self._unlock_kf = QLineEdit()
        self._unlock_kf.setPlaceholderText("None selected")
        self._unlock_kf.setFixedHeight(38)
        kf_browse = QPushButton("Browse...")
        kf_browse.setFixedHeight(38)
        kf_browse.clicked.connect(lambda: self._pick_keyfile(self._unlock_kf))
        kf_row.addWidget(self._unlock_kf, 1)
        kf_row.addWidget(kf_browse)
        kf_group.addWidget(kf_lbl)
        kf_group.addLayout(kf_row)
        extra_layout.addLayout(kf_group)

        self._unlock_disclosure = _DisclosureRow(
            "Vault file && keyfile",
            extra,
            on_toggled=lambda _exp: self._relayout_card(),
        )
        layout.addWidget(self._unlock_disclosure)

        unlock_btn = QPushButton("Unlock Vault")
        unlock_btn.setObjectName("primaryButton")
        unlock_btn.setFixedHeight(42)
        unlock_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        unlock_btn.clicked.connect(self._emit_unlock)
        layout.addWidget(unlock_btn)

        switch_btn = QPushButton("Create a new vault instead...")
        switch_btn.setObjectName("linkButton")
        switch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        switch_btn.clicked.connect(self.show_setup_mode)
        layout.addWidget(switch_btn, 0, Qt.AlignmentFlag.AlignCenter)

        return page

    def _on_setup_pw_changed(self, password: str) -> None:
        self._strength_meter.update_password(password)
        self._relayout_card()

    def show_unlock_mode(self) -> None:
        self.set_error("")
        self._stack.setCurrentIndex(0)
        name = Path(self._unlock_path.text() or str(self._default_vault_path)).name
        self._strip_label.setText(name)
        self._relayout_card()
        self._unlock_pw.setFocus()

    def show_setup_mode(self) -> None:
        self.set_error("")
        self._stack.setCurrentIndex(1)
        self._strip_label.setText("Redseal")
        self._relayout_card()
        self._setup_pw.setFocus()

    def set_vault_path(self, path: Path) -> None:
        self._unlock_path.setText(str(path))
        self._setup_path.setText(str(path))
        if self._stack.currentIndex() == 0:
            self._strip_label.setText(path.name)

    def set_error(self, message: str) -> None:
        self._error_label.setText(message)
        self._error_label.setVisible(bool(message))
        self._relayout_card()

    def clear_inputs(self) -> None:
        self._unlock_pw.clear_and_hide()
        self._setup_pw.clear_and_hide()
        self._setup_confirm.clear_and_hide()
        self._strength_meter.update_password("")
        self.set_error("")

    def _browse_unlock_vault(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Vault File",
            self._unlock_path.text(),
            "Redseal Vault (*.pvlt);;All Files (*)",
        )
        if path:
            self._unlock_path.setText(path)
            self._strip_label.setText(Path(path).name)

    def _browse_setup_vault(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Create Vault File",
            self._setup_path.text(),
            "Redseal Vault (*.pvlt)",
        )
        if path:
            if not path.lower().endswith(".pvlt"):
                path += ".pvlt"
            self._setup_path.setText(path)

    def _pick_keyfile(self, target_edit: QLineEdit) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Keyfile", "", "Key Files (*.key);;All Files (*)"
        )
        if path:
            target_edit.setText(path)

    def _generate_new_keyfile(self) -> None:
        suggested = str(Path(self._setup_path.text()).parent / "vault.key")
        path, _ = QFileDialog.getSaveFileName(
            self, "Save New 32-Byte Keyfile", suggested, "Key Files (*.key);;All Files (*)"
        )
        if not path:
            return
        try:
            generate_keyfile(Path(path))
        except OSError as exc:
            self.set_error(f"Could not generate keyfile: {exc}")
            return
        self._setup_kf.setText(path)
        QMessageBox.information(
            self,
            "Keyfile Created",
            "A 32-byte random keyfile was generated.\n\n"
            "Keep a separate offline backup of this file — it is required alongside "
            "your Master Password to unlock the vault.",
        )

    def _emit_unlock(self) -> None:
        self.set_error("")
        vault_path = self._unlock_path.text().strip()
        password = self._unlock_pw.text()
        keyfile_path = self._unlock_kf.text().strip()
        if not vault_path:
            self.set_error("Please select a vault file.")
            return
        if not password:
            self.set_error("Please enter your Master Password.")
            return
        self.unlock_requested.emit(vault_path, password, keyfile_path)

    def _emit_setup(self) -> None:
        self.set_error("")
        vault_path = self._setup_path.text().strip()
        password = self._setup_pw.text()
        confirm = self._setup_confirm.text()
        keyfile_path = self._setup_kf.text().strip()
        if not vault_path:
            self.set_error("Please choose where to save your vault file.")
            return
        if len(password) < 8:
            self.set_error("Master Password must be at least 8 characters long.")
            return
        if password != confirm:
            self.set_error("Master Passwords do not match.")
            return
        self.setup_requested.emit(vault_path, password, keyfile_path)
