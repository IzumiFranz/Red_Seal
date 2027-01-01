"""Add/Edit Entry modal with inline password toggle, generator, custom fields, and history."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..core.models import CATEGORIES, CustomField, Entry
from ..utils.clipboard import SecureClipboard
from .generator_dialog import GeneratorDialog
from .theme import PasswordLineEdit, StrengthMeterWidget

_CREATE_CATEGORY_SENTINEL = "__CREATE_CATEGORY__"


class _CustomFieldRow(QWidget):
    """Editable row for a single custom key/value field."""

    def __init__(
        self,
        label: str = "",
        value: str = "",
        is_secret: bool = False,
        on_remove=None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.label_edit = QLineEdit(label)
        self.label_edit.setPlaceholderText("Field name")
        self.value_edit = QLineEdit(value)
        self.value_edit.setPlaceholderText("Value")
        self.secret_chk = QCheckBox("Secret")
        self.secret_chk.setChecked(is_secret)
        self.secret_chk.toggled.connect(self._update_echo)

        remove_btn = QPushButton("Remove")
        remove_btn.clicked.connect(lambda: on_remove(self) if on_remove else None)

        layout.addWidget(self.label_edit, 2)
        layout.addWidget(self.value_edit, 3)
        layout.addWidget(self.secret_chk)
        layout.addWidget(remove_btn)
        self._update_echo(is_secret)

    def _update_echo(self, is_secret: bool) -> None:
        mode = QLineEdit.EchoMode.Password if is_secret else QLineEdit.EchoMode.Normal
        self.value_edit.setEchoMode(mode)

    def to_model(self) -> CustomField | None:
        label = self.label_edit.text().strip()
        value = self.value_edit.text()
        if not label and not value:
            return None
        return CustomField(label=label, value=value, is_secret=self.secret_chk.isChecked())

    def clear_sensitive(self) -> None:
        self.label_edit.clear()
        self.value_edit.clear()


class EntryDialog(QDialog):
    """Modal dialog to create or edit a vault entry."""

    def __init__(
        self,
        clipboard: SecureClipboard,
        clipboard_clear_seconds: int = 30,
        entry: Entry | None = None,
        categories: list[str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._clipboard = clipboard
        self._clipboard_clear_seconds = clipboard_clear_seconds
        self._existing = entry
        self._custom_rows: list[_CustomFieldRow] = []
        self.created_categories: list[str] = []
        self._last_valid_category_idx: int = 0
        self._handling_category_change: bool = False

        self.setWindowTitle("Edit Entry" if entry else "New Entry")
        self.setMinimumSize(560, 620)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 6, 0)
        body_layout.setSpacing(12)

        card = QFrame()
        card.setObjectName("card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 16, 18, 16)

        form = QFormLayout()
        form.setSpacing(10)

        self._title_edit = QLineEdit(entry.title if entry else "")
        self._title_edit.setPlaceholderText("e.g., Google Primary, Checking Bank")
        form.addRow("Title *:", self._title_edit)

        cat_row = QHBoxLayout()
        self._category_combo = QComboBox()
        available_cats = list(categories) if categories else list(CATEGORIES)
        if entry and entry.category and entry.category not in available_cats:
            other_idx = (
                available_cats.index("Other")
                if "Other" in available_cats
                else len(available_cats)
            )
            available_cats.insert(other_idx, entry.category)
        for cat in available_cats:
            self._category_combo.addItem(cat, cat)
        self._category_combo.addItem("+ Create category...", _CREATE_CATEGORY_SENTINEL)
        if entry and entry.category:
            match_idx = self._category_combo.findText(entry.category)
            if match_idx >= 0:
                self._category_combo.setCurrentIndex(match_idx)
        self._last_valid_category_idx = self._category_combo.currentIndex()
        self._category_combo.currentIndexChanged.connect(self._on_category_index_changed)
        self._fav_chk = QCheckBox("Favorite")
        self._fav_chk.setChecked(entry.is_favorite if entry else False)
        cat_row.addWidget(self._category_combo, 1)
        cat_row.addWidget(self._fav_chk)
        form.addRow("Category:", cat_row)

        self._username_edit = QLineEdit(entry.username if entry else "")
        self._username_edit.setPlaceholderText("email@example.com or username")
        form.addRow("Username:", self._username_edit)

        pw_row = QHBoxLayout()
        self._password_edit = PasswordLineEdit("Enter password", height=40)
        self._password_edit.setObjectName("monoInput")
        if entry:
            self._password_edit.setText(entry.password)
        gen_btn = QPushButton("Generate...")
        gen_btn.setFixedHeight(40)
        gen_btn.clicked.connect(self._open_generator)
        pw_row.addWidget(self._password_edit, 1)
        pw_row.addWidget(gen_btn)
        form.addRow("Password:", pw_row)

        self._strength_meter = StrengthMeterWidget(hide_when_empty=True, show_kdf_caption=False)
        self._password_edit.textChanged.connect(self._strength_meter.update_password)
        form.addRow("", self._strength_meter)

        self._url_edit = QLineEdit(entry.url if entry else "")
        self._url_edit.setPlaceholderText("https://example.com")
        form.addRow("URL:", self._url_edit)

        self._tags_edit = QLineEdit(", ".join(entry.tags) if entry else "")
        self._tags_edit.setPlaceholderText("comma, separated, tags")
        form.addRow("Tags:", self._tags_edit)

        self._notes_edit = QPlainTextEdit(entry.notes if entry else "")
        self._notes_edit.setPlaceholderText("Recovery email, backup notes, security hints...")
        self._notes_edit.setMinimumHeight(90)
        form.addRow("Notes:", self._notes_edit)

        card_layout.addLayout(form)
        body_layout.addWidget(card)

        # Custom fields
        cf_card = QFrame()
        cf_card.setObjectName("card")
        cf_card_layout = QVBoxLayout(cf_card)
        cf_card_layout.setContentsMargins(18, 14, 18, 14)
        cf_card_layout.setSpacing(8)

        cf_header = QHBoxLayout()
        cf_title = QLabel("CUSTOM FIELDS")
        cf_title.setObjectName("sectionLabel")
        add_cf_btn = QPushButton("+ Add Field")
        add_cf_btn.clicked.connect(lambda: self._add_custom_field_row())
        cf_header.addWidget(cf_title)
        cf_header.addStretch()
        cf_header.addWidget(add_cf_btn)
        cf_card_layout.addLayout(cf_header)

        self._cf_container = QVBoxLayout()
        self._cf_container.setSpacing(6)
        cf_card_layout.addLayout(self._cf_container)
        body_layout.addWidget(cf_card)

        if entry:
            for cf in entry.custom_fields:
                self._add_custom_field_row(cf.label, cf.value, cf.is_secret)

        # Password history preview when editing
        if entry and entry.password_history:
            hist_card = QFrame()
            hist_card.setObjectName("card")
            hist_layout = QVBoxLayout(hist_card)
            hist_layout.setContentsMargins(18, 14, 18, 14)
            hist_layout.setSpacing(4)
            hist_title = QLabel("PASSWORD HISTORY (LAST 5)")
            hist_title.setObjectName("sectionLabel")
            hist_layout.addWidget(hist_title)
            for item in reversed(entry.password_history):
                lbl = QLabel(f"{item.changed_at[:19].replace('T', ' ')} UTC  —  {'•' * 10}")
                lbl.setObjectName("mutedLabel")
                hist_layout.addWidget(lbl)
            body_layout.addWidget(hist_card)

        body_layout.addStretch()
        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        # Footer buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Save Entry")
        save_btn.setObjectName("primaryButton")
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        root.addLayout(btn_row)

        self._strength_meter.update_password(self._password_edit.text())

    def _open_generator(self) -> None:
        dlg = GeneratorDialog(
            clipboard=self._clipboard,
            clipboard_clear_seconds=self._clipboard_clear_seconds,
            allow_use=True,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_password:
            self._password_edit.setText(dlg.selected_password)
        dlg.clear_sensitive_widgets()

    def _add_custom_field_row(
        self, label: str = "", value: str = "", is_secret: bool = False
    ) -> None:
        row = _CustomFieldRow(
            label=label,
            value=value,
            is_secret=is_secret,
            on_remove=self._remove_custom_field_row,
        )
        self._custom_rows.append(row)
        self._cf_container.addWidget(row)

    def _remove_custom_field_row(self, row: _CustomFieldRow) -> None:
        if row in self._custom_rows:
            self._custom_rows.remove(row)
        self._cf_container.removeWidget(row)
        row.clear_sensitive()
        row.deleteLater()

    def _on_category_index_changed(self, index: int) -> None:
        if self._handling_category_change or index < 0:
            return
        if self._category_combo.itemData(index) != _CREATE_CATEGORY_SENTINEL:
            self._last_valid_category_idx = index
            return

        self._handling_category_change = True
        try:
            name, ok = QInputDialog.getText(
                self, "Create Category", "New category name:"
            )
            clean = name.strip() if ok else ""
            if not clean:
                self._category_combo.setCurrentIndex(self._last_valid_category_idx)
                return

            # Case-insensitive lookup against existing items
            existing_idx = -1
            for i in range(self._category_combo.count()):
                if self._category_combo.itemData(i) == _CREATE_CATEGORY_SENTINEL:
                    continue
                if self._category_combo.itemText(i).lower() == clean.lower():
                    existing_idx = i
                    break

            if existing_idx >= 0:
                self._category_combo.setCurrentIndex(existing_idx)
                self._last_valid_category_idx = existing_idx
                return

            # Insert right before "Other", or before "+ Create category..."
            insert_idx = self._category_combo.findText("Other")
            if insert_idx < 0:
                insert_idx = self._category_combo.count() - 1
            self._category_combo.insertItem(insert_idx, clean, clean)
            self._category_combo.setCurrentIndex(insert_idx)
            self._last_valid_category_idx = insert_idx
            self.created_categories.append(clean)
        finally:
            self._handling_category_change = False

    def _on_save(self) -> None:
        if not self._title_edit.text().strip():
            QMessageBox.warning(self, "Missing Title", "Please enter a title for this entry.")
            self._title_edit.setFocus()
            return
        self.accept()

    def apply_to_entry(self) -> Entry:
        """Build a new Entry or update the existing Entry (archiving password history)."""
        title = self._title_edit.text().strip()
        if self._category_combo.currentData() == _CREATE_CATEGORY_SENTINEL:
            category = self._category_combo.itemText(self._last_valid_category_idx) or "Other"
        else:
            category = self._category_combo.currentText().strip() or "Other"
        url = self._url_edit.text().strip()
        username = self._username_edit.text().strip()
        new_password = self._password_edit.text()
        notes = self._notes_edit.toPlainText()
        tags = [t.strip() for t in self._tags_edit.text().split(",") if t.strip()]
        is_favorite = self._fav_chk.isChecked()
        custom_fields = [
            cf for row in self._custom_rows if (cf := row.to_model()) is not None
        ]

        if self._existing is None:
            return Entry.create(
                title=title,
                category=category,
                url=url,
                username=username,
                password=new_password,
                notes=notes,
                custom_fields=custom_fields,
                tags=tags,
                is_favorite=is_favorite,
            )

        entry = self._existing
        entry.title = title
        entry.category = category
        entry.url = url
        entry.username = username
        entry.notes = notes
        entry.tags = tags
        entry.is_favorite = is_favorite
        entry.custom_fields = custom_fields
        if new_password != entry.password:
            entry.update_password(new_password)
        else:
            entry.touch()
        return entry

    def clear_sensitive_widgets(self) -> None:
        self._password_edit.clear_and_hide()
        self._username_edit.clear()
        self._notes_edit.clear()
        for row in self._custom_rows:
            row.clear_sensitive()
