"""Inline Vault Settings panel (Sidebar-Swap mode) plus a thin dialog wrapper."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.crypto import VaultCryptoError, generate_keyfile, zeroize
from ..core.models import VaultSettings
from ..core.storage import export_backup
from .theme import (
    PasswordLineEdit,
    StepperControl,
    StrengthMeterWidget,
    ToggleSwitch,
    make_chevron_icon,
    make_nav_icon,
)


class _PresetChipRow(QWidget):
    """Row of pill preset chips synchronized with a StepperControl."""

    preset_selected = Signal(int)

    def __init__(
        self, presets: list[tuple[int, str]], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._buttons: list[tuple[int, QPushButton]] = []
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        for value, label in presets:
            btn = QPushButton(label)
            btn.setObjectName("presetChip")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, v=value: self.preset_selected.emit(v))
            self._buttons.append((value, btn))
            layout.addWidget(btn)
        layout.addStretch()

    def set_active_value(self, active_value: int) -> None:
        for value, btn in self._buttons:
            target_name = "presetChipActive" if value == active_value else "presetChip"
            if btn.objectName() != target_name:
                btn.setObjectName(target_name)
                btn.style().unpolish(btn)
                btn.style().polish(btn)


class SettingsPanel(QWidget):
    """Inline 3-section settings panel rendered inside the main workspace."""

    settings_saved = Signal(object)           # VaultSettings
    switch_vault_requested = Signal(object)   # Path
    status_message = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("detailCanvas")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self._vault_path: Path = Path.cwd() / "redseal.pvlt"
        self._has_keyfile: bool = False
        self._on_change_password = None
        self._kf_expanded: bool = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        canvas = QWidget()
        canvas.setObjectName("detailCanvas")
        canvas.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        canvas_layout = QVBoxLayout(canvas)
        canvas_layout.setContentsMargins(24, 20, 24, 20)
        canvas_layout.setSpacing(0)

        inner = QWidget()
        inner_layout = QVBoxLayout(inner)
        inner_layout.setContentsMargins(0, 0, 0, 0)
        inner_layout.setSpacing(0)

        self._stack = QStackedWidget()
        self._stack.addWidget(self._build_security_section())   # 0: security
        self._stack.addWidget(self._build_password_section())   # 1: password
        self._stack.addWidget(self._build_backups_section())    # 2: backups
        inner_layout.addWidget(self._stack)

        canvas_layout.addWidget(inner)
        canvas_layout.addStretch()
        scroll.setWidget(canvas)
        outer.addWidget(scroll)

    def _build_security_section(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Security & Auto-Lock")
        title.setObjectName("detailTitle")
        subtitle = QLabel(
            "Configure inactivity timeouts, clipboard protection, and minimize locking."
        )
        subtitle.setObjectName("mutedLabel")
        subtitle.setWordWrap(True)
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)

        save_btn = QPushButton("Save Changes")
        save_btn.setObjectName("primaryButton")
        save_btn.setFixedHeight(34)
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.clicked.connect(self._emit_save_settings)
        header.addWidget(save_btn)
        layout.addLayout(header)

        card = QFrame()
        card.setObjectName("detailCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 18, 20, 18)
        card_layout.setSpacing(14)

        # Row 1: Inactivity auto-lock
        lock_block = QVBoxLayout()
        lock_block.setSpacing(8)
        lock_row = QHBoxLayout()
        lock_row.setSpacing(14)
        lock_text = QVBoxLayout()
        lock_text.setSpacing(2)
        lt = QLabel("Inactivity auto-lock")
        lt.setObjectName("fieldLabel")
        ls = QLabel("Automatically lock and wipe memory after idle time")
        ls.setObjectName("mutedLabel")
        ls.setWordWrap(True)
        lock_text.addWidget(lt)
        lock_text.addWidget(ls)
        lock_row.addLayout(lock_text, 1)

        self._auto_lock_stepper = StepperControl(1, 120, step=1, suffix=" min", value=3)
        lock_row.addWidget(self._auto_lock_stepper)
        lock_block.addLayout(lock_row)

        self._lock_chips = _PresetChipRow(
            [(1, "1m"), (3, "3m"), (5, "5m"), (15, "15m"), (30, "30m")]
        )
        self._lock_chips.preset_selected.connect(self._auto_lock_stepper.setValue)
        self._auto_lock_stepper.valueChanged.connect(self._lock_chips.set_active_value)
        self._lock_chips.set_active_value(self._auto_lock_stepper.value())
        lock_block.addWidget(self._lock_chips)
        card_layout.addLayout(lock_block)

        div1 = QFrame()
        div1.setObjectName("divider")
        div1.setFixedHeight(1)
        card_layout.addWidget(div1)

        # Row 2: Clipboard auto-clear
        clip_block = QVBoxLayout()
        clip_block.setSpacing(8)
        clip_row = QHBoxLayout()
        clip_row.setSpacing(14)
        clip_text = QVBoxLayout()
        clip_text.setSpacing(2)
        ct = QLabel("Clipboard auto-clear")
        ct.setObjectName("fieldLabel")
        cs = QLabel("Clears copied secret if unchanged (Win+V excluded)")
        cs.setObjectName("mutedLabel")
        cs.setWordWrap(True)
        clip_text.addWidget(ct)
        clip_text.addWidget(cs)
        clip_row.addLayout(clip_text, 1)

        self._clip_stepper = StepperControl(5, 300, step=5, suffix=" sec", value=30)
        clip_row.addWidget(self._clip_stepper)
        clip_block.addLayout(clip_row)

        self._clip_chips = _PresetChipRow(
            [(15, "15s"), (30, "30s"), (60, "60s"), (120, "120s")]
        )
        self._clip_chips.preset_selected.connect(self._clip_stepper.setValue)
        self._clip_stepper.valueChanged.connect(self._clip_chips.set_active_value)
        self._clip_chips.set_active_value(self._clip_stepper.value())
        clip_block.addWidget(self._clip_chips)
        card_layout.addLayout(clip_block)

        div2 = QFrame()
        div2.setObjectName("divider")
        div2.setFixedHeight(1)
        card_layout.addWidget(div2)

        # Row 3: Lock on minimize
        min_row = QHBoxLayout()
        min_row.setSpacing(14)
        min_text = QVBoxLayout()
        min_text.setSpacing(2)
        mt = QLabel("Lock when minimized")
        mt.setObjectName("fieldLabel")
        ms = QLabel("Immediately lock vault whenever the window minimizes")
        ms.setObjectName("mutedLabel")
        ms.setWordWrap(True)
        min_text.addWidget(mt)
        min_text.addWidget(ms)
        min_row.addLayout(min_text, 1)

        self._lock_min_switch = ToggleSwitch(False)
        min_row.addWidget(self._lock_min_switch)
        card_layout.addLayout(min_row)

        layout.addWidget(card)
        layout.addStretch()
        return page

    def _build_password_section(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Master Password & Keyfile")
        title.setObjectName("detailTitle")
        subtitle = QLabel(
            "Re-verify your current password to re-encrypt the vault atomically."
        )
        subtitle.setObjectName("mutedLabel")
        subtitle.setWordWrap(True)
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        layout.addLayout(title_box)

        card = QFrame()
        card.setObjectName("detailCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 18, 20, 18)
        card_layout.setSpacing(12)

        # Current password
        cur_group = QVBoxLayout()
        cur_group.setSpacing(5)
        cur_lbl = QLabel("Current Master Password")
        cur_lbl.setObjectName("fieldLabel")
        self._cur_pw = PasswordLineEdit("Enter current password", height=38)
        cur_group.addWidget(cur_lbl)
        cur_group.addWidget(self._cur_pw)
        card_layout.addLayout(cur_group)

        # New + confirm side-by-side
        new_row = QHBoxLayout()
        new_row.setSpacing(10)

        new_group = QVBoxLayout()
        new_group.setSpacing(5)
        new_lbl = QLabel("New Master Password")
        new_lbl.setObjectName("fieldLabel")
        self._new_pw = PasswordLineEdit("New password", height=38)
        new_group.addWidget(new_lbl)
        new_group.addWidget(self._new_pw)

        conf_group = QVBoxLayout()
        conf_group.setSpacing(5)
        conf_lbl = QLabel("Confirm New Password")
        conf_lbl.setObjectName("fieldLabel")
        self._confirm_pw = PasswordLineEdit("Confirm password", height=38)
        conf_group.addWidget(conf_lbl)
        conf_group.addWidget(self._confirm_pw)

        self._new_pw.visibility_changed.connect(self._confirm_pw.set_password_visible)
        self._confirm_pw.visibility_changed.connect(self._new_pw.set_password_visible)

        new_row.addLayout(new_group, 1)
        new_row.addLayout(conf_group, 1)
        card_layout.addLayout(new_row)

        self._strength_meter = StrengthMeterWidget(
            hide_when_empty=True, show_kdf_caption=True
        )
        self._new_pw.textChanged.connect(self._strength_meter.update_password)
        card_layout.addWidget(self._strength_meter)

        # Collapsible optional keyfile replacement
        kf_header = QHBoxLayout()
        kf_header.setContentsMargins(0, 2, 0, 0)
        self._kf_toggle_btn = QPushButton("Optional: Replace 32-byte keyfile")
        self._kf_toggle_btn.setObjectName("disclosureButton")
        self._kf_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._kf_toggle_btn.clicked.connect(self._toggle_keyfile_row)
        self._kf_chev_btn = QPushButton()
        self._kf_chev_btn.setIcon(make_chevron_icon(False))
        self._kf_chev_btn.setFlat(True)
        self._kf_chev_btn.setFixedSize(26, 26)
        self._kf_chev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._kf_chev_btn.setStyleSheet("QPushButton { background: transparent; border: none; }")
        self._kf_chev_btn.clicked.connect(self._toggle_keyfile_row)
        kf_header.addWidget(self._kf_toggle_btn, 1)
        kf_header.addWidget(self._kf_chev_btn)
        card_layout.addLayout(kf_header)

        self._kf_box = QWidget()
        kf_row = QHBoxLayout(self._kf_box)
        kf_row.setContentsMargins(0, 0, 0, 0)
        kf_row.setSpacing(6)
        self._new_kf_edit = QLineEdit()
        self._new_kf_edit.setPlaceholderText("Keep current keyfile (leave blank)")
        self._new_kf_edit.setFixedHeight(36)
        kf_pick = QPushButton("Select")
        kf_pick.setFixedHeight(36)
        kf_pick.clicked.connect(self._pick_keyfile)
        kf_gen = QPushButton("Generate")
        kf_gen.setFixedHeight(36)
        kf_gen.clicked.connect(self._generate_keyfile)
        kf_row.addWidget(self._new_kf_edit, 1)
        kf_row.addWidget(kf_pick)
        kf_row.addWidget(kf_gen)
        self._kf_box.setVisible(False)
        card_layout.addWidget(self._kf_box)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        update_btn = QPushButton("Update Master Password")
        update_btn.setObjectName("primaryButton")
        update_btn.setFixedHeight(36)
        update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        update_btn.clicked.connect(self._handle_change_password)
        btn_row.addWidget(update_btn)
        card_layout.addLayout(btn_row)

        layout.addWidget(card)
        layout.addStretch()
        return page

    def _build_backups_section(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Vault File & Backups")
        title.setObjectName("detailTitle")
        subtitle = QLabel("Export verified offline copies or switch to another .pvlt file.")
        subtitle.setObjectName("mutedLabel")
        subtitle.setWordWrap(True)
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        layout.addLayout(title_box)

        card = QFrame()
        card.setObjectName("detailCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 18, 20, 18)
        card_layout.setSpacing(14)

        path_lbl = QLabel("Active Vault File")
        path_lbl.setObjectName("fieldLabel")
        card_layout.addWidget(path_lbl)

        path_box = QFrame()
        path_box.setObjectName("stepperFrame")
        path_box_layout = QHBoxLayout(path_box)
        path_box_layout.setContentsMargins(12, 8, 10, 8)
        path_box_layout.setSpacing(8)
        self._vault_path_label = QLabel(str(self._vault_path))
        self._vault_path_label.setObjectName("monoValue")
        self._vault_path_label.setWordWrap(True)
        enc_badge = QLabel("Encrypted")
        enc_badge.setStyleSheet(
            "background-color: #f0fdf4; color: #15803d; border: 1px solid #bbf7d0; "
            "border-radius: 10px; padding: 2px 9px; font-size: 11px; font-weight: 600;"
        )
        path_box_layout.addWidget(self._vault_path_label, 1)
        path_box_layout.addWidget(enc_badge)
        card_layout.addWidget(path_box)

        badges_row = QHBoxLayout()
        badges_row.setSpacing(6)
        for text in ("Argon2id · 64 MiB · 3 iter", "AES-256-GCM", "5 rolling backups"):
            pill = QLabel(text)
            pill.setObjectName("tagPill")
            badges_row.addWidget(pill)
        badges_row.addStretch()
        card_layout.addLayout(badges_row)

        div = QFrame()
        div.setObjectName("divider")
        div.setFixedHeight(1)
        card_layout.addWidget(div)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        export_btn = QPushButton("Export Encrypted Backup")
        export_btn.setIcon(make_nav_icon("download", color="#161212", size=14))
        export_btn.setIconSize(QSize(14, 14))
        export_btn.setFixedHeight(38)
        export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        export_btn.clicked.connect(self._export_backup)

        switch_btn = QPushButton("Open / Switch Vault")
        switch_btn.setIcon(make_nav_icon("folder", color="#161212", size=14))
        switch_btn.setIconSize(QSize(14, 14))
        switch_btn.setFixedHeight(38)
        switch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        switch_btn.clicked.connect(self._switch_vault)

        actions.addWidget(export_btn, 1)
        actions.addWidget(switch_btn, 1)
        card_layout.addLayout(actions)

        layout.addWidget(card)
        layout.addStretch()
        return page

    def _toggle_keyfile_row(self) -> None:
        self._kf_expanded = not self._kf_expanded
        self._kf_box.setVisible(self._kf_expanded)
        self._kf_chev_btn.setIcon(make_chevron_icon(self._kf_expanded))

    def load_state(
        self,
        settings: VaultSettings,
        vault_path: Path,
        has_keyfile: bool,
        on_change_password,
    ) -> None:
        self._vault_path = vault_path
        self._has_keyfile = has_keyfile
        self._on_change_password = on_change_password

        self._auto_lock_stepper.setValue(settings.auto_lock_minutes)
        self._lock_chips.set_active_value(settings.auto_lock_minutes)
        self._clip_stepper.setValue(settings.clipboard_clear_seconds)
        self._clip_chips.set_active_value(settings.clipboard_clear_seconds)
        self._lock_min_switch.setChecked(settings.lock_on_minimize)

        self._vault_path_label.setText(str(vault_path))
        self._new_kf_edit.setPlaceholderText(
            "Keep current keyfile (leave blank)" if has_keyfile else "Optional new keyfile"
        )
        self.clear_sensitive_widgets()

    def set_section(self, key: str) -> None:
        mapping = {"security": 0, "password": 1, "backups": 2}
        self._stack.setCurrentIndex(mapping.get(key, 0))

    def _emit_save_settings(self) -> None:
        updated = VaultSettings(
            auto_lock_minutes=self._auto_lock_stepper.value(),
            clipboard_clear_seconds=self._clip_stepper.value(),
            lock_on_minimize=self._lock_min_switch.isChecked(),
        )
        self.settings_saved.emit(updated)
        self.status_message.emit("Settings saved")

    def _pick_keyfile(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Keyfile", "", "Key Files (*.key);;All Files (*)"
        )
        if path:
            self._new_kf_edit.setText(path)

    def _generate_keyfile(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save New Keyfile",
            str(self._vault_path.parent / "vault.key"),
            "Key Files (*.key)",
        )
        if not path:
            return
        try:
            generate_keyfile(Path(path))
        except OSError as exc:
            QMessageBox.critical(self, "Error", f"Could not generate keyfile: {exc}")
            return
        self._new_kf_edit.setText(path)

    def _handle_change_password(self) -> None:
        if self._on_change_password is None:
            return
        cur = self._cur_pw.text()
        new = self._new_pw.text()
        confirm = self._confirm_pw.text()

        if not cur:
            QMessageBox.warning(self, "Required", "Enter your current Master Password.")
            return
        if len(new) < 8:
            QMessageBox.warning(
                self, "Too Short", "New Master Password must be at least 8 characters."
            )
            return
        if new != confirm:
            QMessageBox.warning(self, "Mismatch", "New passwords do not match.")
            return

        new_kf_bytes: bytes | None = None
        new_kf_path = self._new_kf_edit.text().strip()
        if new_kf_path:
            try:
                new_kf_bytes = Path(new_kf_path).read_bytes()
            except OSError as exc:
                QMessageBox.critical(self, "Keyfile Error", f"Could not read keyfile: {exc}")
                return

        cur_buf = bytearray(cur.encode("utf-8"))
        new_buf = bytearray(new.encode("utf-8"))
        try:
            self._on_change_password(cur_buf, new_buf, new_kf_bytes, bool(new_kf_path))
        except (VaultCryptoError, OSError) as exc:
            QMessageBox.critical(self, "Failed", str(exc))
            return
        finally:
            zeroize(cur_buf)
            zeroize(new_buf)
            self.clear_sensitive_widgets()

        self.status_message.emit("Master Password updated")
        QMessageBox.information(
            self,
            "Password Updated",
            "Your vault has been re-encrypted atomically with the new Master Password.",
        )

    def _export_backup(self) -> None:
        suggested = str(self._vault_path.parent / "redseal_backup.pvlt")
        dest, _ = QFileDialog.getSaveFileName(
            self, "Export Encrypted Backup", suggested, "Redseal Vault (*.pvlt)"
        )
        if not dest:
            return
        try:
            export_backup(self._vault_path, Path(dest))
        except (VaultCryptoError, OSError) as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))
            return
        self.status_message.emit("Encrypted backup exported")
        QMessageBox.information(
            self,
            "Backup Exported",
            f"Verified encrypted copy saved to:\n{dest}",
        )

    def _switch_vault(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Vault File",
            str(self._vault_path.parent),
            "Redseal Vault (*.pvlt);;All Files (*)",
        )
        if path:
            self.switch_vault_requested.emit(Path(path))

    def clear_sensitive_widgets(self) -> None:
        self._cur_pw.clear_and_hide()
        self._new_pw.clear_and_hide()
        self._confirm_pw.clear_and_hide()
        self._new_kf_edit.clear()
        self._strength_meter.update_password("")


class SettingsDialog(QDialog):
    """Thin modal wrapper around SettingsPanel for standalone reuse if needed."""

    def __init__(
        self,
        settings: VaultSettings,
        vault_path: Path,
        has_keyfile: bool,
        on_change_password,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Redseal Settings")
        self.setMinimumSize(640, 480)
        self.updated_settings: VaultSettings | None = None
        self.switch_vault_path: Path | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._panel = SettingsPanel(self)
        self._panel.load_state(settings, vault_path, has_keyfile, on_change_password)
        self._panel.settings_saved.connect(self._on_saved)
        self._panel.switch_vault_requested.connect(self._on_switch)
        layout.addWidget(self._panel)

    def _on_saved(self, settings: VaultSettings) -> None:
        self.updated_settings = settings
        self.accept()

    def _on_switch(self, path: Path) -> None:
        self.switch_vault_path = path
        self.accept()

    def clear_sensitive_widgets(self) -> None:
        self._panel.clear_sensitive_widgets()
