"""Standalone password and Diceware-style passphrase generator modal."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.generator import (
    MAX_PASSPHRASE_WORDS,
    MAX_PASSWORD_LENGTH,
    MIN_PASSPHRASE_WORDS,
    MIN_PASSWORD_LENGTH,
    generate_passphrase,
    generate_password,
)
from ..utils.clipboard import SecureClipboard
from .theme import StrengthMeterWidget


class GeneratorDialog(QDialog):
    """Modal dialog for generating strong random passwords or passphrases."""

    def __init__(
        self,
        clipboard: SecureClipboard,
        clipboard_clear_seconds: int = 30,
        allow_use: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Password Generator")
        self.setMinimumWidth(480)
        self._clipboard = clipboard
        self._clipboard_clear_seconds = clipboard_clear_seconds
        self.selected_password: str = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 18)
        root.setSpacing(12)

        # Output preview
        self._output = QLineEdit()
        self._output.setObjectName("monoInput")
        self._output.setReadOnly(True)
        self._output.setFixedHeight(42)
        root.addWidget(self._output)

        # 4-segment slim strength meter
        self._strength_meter = StrengthMeterWidget(hide_when_empty=False, show_kdf_caption=False)
        root.addWidget(self._strength_meter)

        # Tabs: Random Password / Passphrase
        self._tabs = QTabWidget()
        self._tabs.addTab(self._build_password_tab(), "Random Password")
        self._tabs.addTab(self._build_passphrase_tab(), "Passphrase")
        self._tabs.currentChanged.connect(lambda _: self.regenerate())
        root.addWidget(self._tabs)

        self._status_label = QLabel("")
        self._status_label.setObjectName("mutedLabel")
        root.addWidget(self._status_label)

        # Action buttons
        btn_row = QHBoxLayout()
        regen_btn = QPushButton("Regenerate")
        regen_btn.clicked.connect(self.regenerate)
        copy_btn = QPushButton("Copy")
        copy_btn.clicked.connect(self._copy_current)
        btn_row.addWidget(regen_btn)
        btn_row.addWidget(copy_btn)
        btn_row.addStretch()

        if allow_use:
            use_btn = QPushButton("Use Password")
            use_btn.setObjectName("primaryButton")
            use_btn.clicked.connect(self._use_current)
            btn_row.addWidget(use_btn)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.reject)
        btn_row.addWidget(close_btn)
        root.addLayout(btn_row)

        self.regenerate()

    def _build_password_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        len_row = QHBoxLayout()
        len_row.addWidget(QLabel("Length:"))
        self._len_slider = QSlider(Qt.Orientation.Horizontal)
        self._len_slider.setRange(MIN_PASSWORD_LENGTH, MAX_PASSWORD_LENGTH)
        self._len_slider.setValue(20)
        self._len_spin = QSpinBox()
        self._len_spin.setRange(MIN_PASSWORD_LENGTH, MAX_PASSWORD_LENGTH)
        self._len_spin.setValue(20)
        self._len_slider.valueChanged.connect(self._len_spin.setValue)
        self._len_spin.valueChanged.connect(self._len_slider.setValue)
        self._len_spin.valueChanged.connect(lambda _: self.regenerate())
        len_row.addWidget(self._len_slider, 1)
        len_row.addWidget(self._len_spin)
        layout.addLayout(len_row)

        self._chk_upper = QCheckBox("Uppercase (A–Z)")
        self._chk_upper.setChecked(True)
        self._chk_lower = QCheckBox("Lowercase (a–z)")
        self._chk_lower.setChecked(True)
        self._chk_digits = QCheckBox("Digits (0–9)")
        self._chk_digits.setChecked(True)
        self._chk_symbols = QCheckBox("Symbols (!@#$...)")
        self._chk_symbols.setChecked(True)
        self._chk_ambiguous = QCheckBox("Exclude ambiguous (0, O, l, 1, I)")
        self._chk_ambiguous.setChecked(False)

        for chk in (
            self._chk_upper,
            self._chk_lower,
            self._chk_digits,
            self._chk_symbols,
            self._chk_ambiguous,
        ):
            chk.toggled.connect(lambda _: self.regenerate())
            layout.addWidget(chk)

        return tab

    def _build_passphrase_tab(self) -> QWidget:
        tab = QWidget()
        form = QFormLayout(tab)
        form.setContentsMargins(16, 14, 16, 14)
        form.setSpacing(10)

        self._word_count = QSpinBox()
        self._word_count.setRange(MIN_PASSPHRASE_WORDS, MAX_PASSPHRASE_WORDS)
        self._word_count.setValue(5)
        self._word_count.valueChanged.connect(lambda _: self.regenerate())
        form.addRow("Word count:", self._word_count)

        self._separator = QComboBox()
        self._separator.addItem("Hyphen (-)", "-")
        self._separator.addItem("Space ( )", " ")
        self._separator.addItem("Dot (.)", ".")
        self._separator.addItem("Underscore (_)", "_")
        self._separator.currentIndexChanged.connect(lambda _: self.regenerate())
        form.addRow("Separator:", self._separator)

        self._chk_capitalize = QCheckBox("Capitalize words")
        self._chk_capitalize.setChecked(True)
        self._chk_capitalize.toggled.connect(lambda _: self.regenerate())
        form.addRow("", self._chk_capitalize)

        self._chk_number = QCheckBox("Include a random number")
        self._chk_number.setChecked(True)
        self._chk_number.toggled.connect(lambda _: self.regenerate())
        form.addRow("", self._chk_number)

        return tab

    def regenerate(self) -> None:
        self._status_label.setText("")
        try:
            if self._tabs.currentIndex() == 0:
                value = generate_password(
                    length=self._len_spin.value(),
                    use_upper=self._chk_upper.isChecked(),
                    use_lower=self._chk_lower.isChecked(),
                    use_digits=self._chk_digits.isChecked(),
                    use_symbols=self._chk_symbols.isChecked(),
                    exclude_ambiguous=self._chk_ambiguous.isChecked(),
                )
            else:
                value = generate_passphrase(
                    word_count=self._word_count.value(),
                    separator=str(self._separator.currentData()),
                    capitalize=self._chk_capitalize.isChecked(),
                    include_number=self._chk_number.isChecked(),
                )
        except ValueError as exc:
            self._output.clear()
            self._strength_meter.update_password("")
            self._status_label.setText(str(exc))
            return

        self._output.setText(value)
        self._strength_meter.update_password(value)

    def _copy_current(self) -> None:
        text = self._output.text()
        if not text:
            return
        try:
            self._clipboard.copy(
                text,
                is_secret=True,
                clear_after_seconds=self._clipboard_clear_seconds,
            )
            self._status_label.setText(
                f"Copied to clipboard — clearing in {self._clipboard_clear_seconds}s"
            )
        except OSError as exc:
            self._status_label.setText(f"Clipboard error: {exc}")

    def _use_current(self) -> None:
        self.selected_password = self._output.text()
        if self.selected_password:
            self.accept()

    def clear_sensitive_widgets(self) -> None:
        self._output.clear()
        self.selected_password = ""
