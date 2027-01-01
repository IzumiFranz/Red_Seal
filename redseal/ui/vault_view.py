"""Command Bar + Adaptive Split main workspace (Warm Paper & Crimson)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QFontMetrics,
    QIcon,
    QKeySequence,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from ..core.generator import estimate_strength
from ..core.health import audit_vault
from ..core.models import Entry, Vault
from ..utils.clipboard import SecureClipboard
from .entry_dialog import EntryDialog
from .generator_dialog import GeneratorDialog
from .settings_dialog import SettingsPanel
from .theme import (
    CRIMSON,
    TEXT_MUTED,
    TEXT_PLACEHOLDER,
    TEXT_PRIMARY,
    TINT_BG,
    DraggableFrame,
    HoverIconButton,
    WindowControls,
    make_chevron_icon,
    make_eye_icon,
    make_nav_icon,
    make_shield_icon,
)

_MASK = "••••••••••••••••"
_NAV_ROW_HEIGHT = 30


class _EmptyStateWidget(QWidget):
    """Unified unboxed empty state displayed directly on the warm blush canvas."""

    primary_clicked = Signal()
    secondary_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("detailCanvas")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.addStretch(1)

        holder = QWidget()
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self._badge = QLabel()
        self._badge.setFixedSize(44, 44)
        self._badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._badge.setStyleSheet(
            "background-color: #fbeeed; border: 1px solid #e7d7d5; border-radius: 12px;"
        )

        self._title = QLabel()
        self._title.setStyleSheet("font-size: 16px; font-weight: 600; color: #161212;")
        self._title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._subtitle = QLabel()
        self._subtitle.setObjectName("mutedLabel")
        self._subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._primary_btn = QPushButton()
        self._primary_btn.setObjectName("primaryButton")
        self._primary_btn.setFixedHeight(36)
        self._primary_btn.setStyleSheet("padding: 0px 18px;")
        self._primary_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._primary_btn.clicked.connect(self.primary_clicked.emit)

        self._secondary_btn = QPushButton()
        self._secondary_btn.setFixedHeight(36)
        self._secondary_btn.setStyleSheet("padding: 0px 14px;")
        self._secondary_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._secondary_btn.clicked.connect(self.secondary_clicked.emit)

        btn_row.addWidget(self._primary_btn)
        btn_row.addWidget(self._secondary_btn)

        layout.addWidget(self._badge, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addSpacing(2)
        layout.addWidget(self._title, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._subtitle, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addSpacing(4)
        layout.addLayout(btn_row)

        outer.addWidget(holder, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addStretch(1)

    def configure(
        self,
        icon_kind: str,
        title: str,
        subtitle: str,
        primary_text: str = "",
        secondary_text: str = "",
    ) -> None:
        if icon_kind == "shield":
            pm = make_shield_icon(color=CRIMSON, size=20).pixmap(20, 20)
        else:
            pm = make_nav_icon(icon_kind, color=CRIMSON, size=20).pixmap(20, 20)
        self._badge.setPixmap(pm)
        self._title.setText(title)
        self._subtitle.setText(subtitle)

        self._primary_btn.setText(primary_text)
        self._primary_btn.setVisible(bool(primary_text))
        self._secondary_btn.setText(secondary_text)
        self._secondary_btn.setVisible(bool(secondary_text))


class _SearchShell(QFrame):
    """Centered search input shell with leading icon and auto-hiding Ctrl+F chip."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("searchShell")
        self.setFixedHeight(34)
        self.setMinimumWidth(240)
        self.setMaximumWidth(360)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setProperty("focused", False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 6, 0)
        layout.setSpacing(7)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(make_nav_icon("search", color=TEXT_PLACEHOLDER, size=14).pixmap(14, 14))
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_lbl)

        self.edit = QLineEdit()
        self.edit.setObjectName("topSearchInput")
        self.edit.setPlaceholderText("Search accounts...")
        self.edit.setClearButtonEnabled(True)
        self.edit.installEventFilter(self)
        self.edit.textChanged.connect(self.sync_chip)
        layout.addWidget(self.edit, 1)

        self.kbd_chip = QLabel("Ctrl+F")
        self.kbd_chip.setObjectName("kbdChip")
        self.kbd_chip.setFixedHeight(22)
        self.kbd_chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.kbd_chip, 0, Qt.AlignmentFlag.AlignVCenter)

    def sync_chip(self) -> None:
        self.kbd_chip.setVisible(not bool(self.edit.text()))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.edit.setFocus()
            event.accept()
            return
        super().mousePressEvent(event)

    def eventFilter(self, obj, event) -> bool:
        if obj is self.edit:
            etype = event.type()
            if etype == QEvent.Type.FocusIn:
                self.setProperty("focused", True)
                self.style().unpolish(self)
                self.style().polish(self)
            elif etype == QEvent.Type.FocusOut:
                self.setProperty("focused", False)
                self.style().unpolish(self)
                self.style().polish(self)
        return super().eventFilter(obj, event)


class _GhostDropdown(QFrame):
    """Borderless inline dropdown control for the integrated card header."""

    selected = Signal(str)

    def __init__(
        self,
        prefix: str,
        options: list[tuple[str, str]],
        current_key: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ghostDropdown")
        self.setFixedHeight(28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._options = options
        self._current_key = current_key
        current_label = next((lbl for k, lbl in options if k == current_key), options[0][1])

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 0, 8, 0)
        layout.setSpacing(5)

        prefix_lbl = QLabel(prefix)
        prefix_lbl.setStyleSheet("font-size: 12px; color: #7c6d6b;")
        value_lbl = QLabel(current_label)
        value_lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #161212;")
        chev_lbl = QLabel()
        chev_lbl.setPixmap(make_chevron_icon(False).pixmap(12, 12))
        chev_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(prefix_lbl)
        layout.addWidget(value_lbl)
        layout.addWidget(chev_lbl)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            menu = QMenu(self)
            menu.setObjectName("healthMenu")
            blank_pm = QPixmap(12, 12)
            blank_pm.fill(Qt.GlobalColor.transparent)
            blank_icon = QIcon(blank_pm)
            check_icon = make_nav_icon("check", color=CRIMSON, size=12)

            for key, label in self._options:
                action = menu.addAction(label)
                action.setIcon(check_icon if key == self._current_key else blank_icon)
                action.triggered.connect(lambda _=False, k=key: self.selected.emit(k))

            menu.exec(self.mapToGlobal(QPoint(0, self.height() + 4)))
            event.accept()
            return
        super().mouseReleaseEvent(event)


class _EntryListDelegate(QStyledItemDelegate):
    """Pure typographic entry list delegate with no monogram boxes."""

    def sizeHint(self, option, index) -> QSize:
        return QSize(0, 52)

    def paint(self, painter, option, index) -> None:
        painter.save()
        painter.setRenderHint(painter.RenderHint.Antialiasing, True)

        rect = option.rect.adjusted(0, 1, 0, -1)
        is_selected = bool(option.state & QStyle.StateFlag.State_Selected)
        is_hover = bool(option.state & QStyle.StateFlag.State_MouseOver)

        if is_selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(TINT_BG))
            painter.drawRoundedRect(rect, 8, 8)
        elif is_hover:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#fdf6f5"))
            painter.drawRoundedRect(rect, 8, 8)

        title = str(index.data(Qt.ItemDataRole.UserRole + 1) or "")
        subtitle = str(index.data(Qt.ItemDataRole.UserRole + 2) or "")
        is_fav = bool(index.data(Qt.ItemDataRole.UserRole + 3))

        left = rect.left() + 12
        right = rect.right() - 12
        star_space = 18 if is_fav else 0

        title_font = QFont("Segoe UI")
        title_font.setPixelSize(13)
        title_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(title_font)
        title_fm = QFontMetrics(title_font)
        elided_title = title_fm.elidedText(
            title, Qt.TextElideMode.ElideRight, max(20, right - left - star_space)
        )
        title_rect = QRect(left, rect.top() + 8, max(20, right - left - star_space), 18)
        painter.setPen(QColor(TEXT_PRIMARY))
        painter.drawText(
            title_rect,
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            elided_title,
        )

        if is_fav:
            star_rect = QRect(right - 14, rect.top() + 8, 14, 18)
            painter.setPen(QColor("#b45309"))
            painter.drawText(
                star_rect,
                int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                "★",
            )

        sub_font = QFont("Segoe UI")
        sub_font.setPixelSize(12)
        painter.setFont(sub_font)
        sub_fm = QFontMetrics(sub_font)
        elided_sub = sub_fm.elidedText(
            subtitle, Qt.TextElideMode.ElideRight, max(20, right - left)
        )
        sub_rect = QRect(left, rect.top() + 27, max(20, right - left), 16)
        painter.setPen(QColor(TEXT_PLACEHOLDER))
        painter.drawText(
            sub_rect,
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            elided_sub,
        )

        painter.restore()


class VaultView(QWidget):
    """Unlocked vault workspace with top command bar, slim sidebar, and adaptive split."""

    vault_changed = Signal()
    lock_requested = Signal()
    settings_requested = Signal()
    settings_saved = Signal(object)           # VaultSettings
    switch_vault_requested = Signal(object)   # Path
    minimize_requested = Signal()
    maximize_requested = Signal()
    close_requested = Signal()

    def __init__(self, clipboard: SecureClipboard, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._clipboard = clipboard
        self._vault: Vault | None = None
        self._in_settings: bool = False
        self._active_filter: str = "ALL"
        self._health_filter: str = "all"
        self._health_sort: str = "severity"
        self._selected_entry_id: str | None = None
        self._password_revealed: bool = False
        self._history_expanded: bool = False
        self._revealed_cf_indices: set[int] = set()
        self._revealed_hist_indices: set[int] = set()

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._restore_footer_status)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_top_bar())

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(self._build_sidebar())
        body.addWidget(self._build_content_stack(), 1)
        root.addLayout(body, 1)

        root.addWidget(self._build_status_bar())

        self._search_shortcut = QShortcut(QKeySequence("Ctrl+F"), self)
        self._search_shortcut.activated.connect(self._focus_search)

    def _build_top_bar(self) -> DraggableFrame:
        bar = DraggableFrame(allow_double_click_maximize=True)
        bar.setObjectName("topBar")
        bar.setFixedHeight(50)
        bar.double_clicked_title.connect(self.maximize_requested.emit)

        layout = QHBoxLayout(bar)
        layout.setContentsMargins(14, 0, 10, 0)
        layout.setSpacing(8)

        # Brand mark aligned cleanly over the 200px sidebar
        brand_wrap = QWidget()
        brand_wrap.setFixedWidth(186)
        brand_row = QHBoxLayout(brand_wrap)
        brand_row.setContentsMargins(2, 0, 0, 0)
        brand_row.setSpacing(8)
        icon_lbl = QLabel()
        icon_lbl.setPixmap(make_shield_icon(size=18).pixmap(18, 18))
        brand_lbl = QLabel("Redseal")
        brand_lbl.setObjectName("brandLabel")
        brand_row.addWidget(icon_lbl)
        brand_row.addWidget(brand_lbl)
        brand_row.addStretch()
        layout.addWidget(brand_wrap)

        # Balanced centered search bar with inline Ctrl+F keycap hint
        layout.addStretch(1)
        self._search_shell = _SearchShell()
        self._search_edit = self._search_shell.edit
        self._search_edit.textChanged.connect(self._on_search_changed)
        layout.addWidget(self._search_shell, 3)
        layout.addStretch(1)

        # Quiet icon-only utility actions + primary + New button
        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(4)

        gen_btn = HoverIconButton("key", TEXT_MUTED, TEXT_PRIMARY, icon_size=15)
        gen_btn.setObjectName("topIconButton")
        gen_btn.setFixedSize(32, 32)
        gen_btn.setToolTip("Password Generator")
        gen_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        gen_btn.clicked.connect(self._open_generator)

        self._settings_btn = HoverIconButton("settings", TEXT_MUTED, TEXT_PRIMARY, icon_size=15)
        self._settings_btn.setObjectName("topIconButton")
        self._settings_btn.setFixedSize(32, 32)
        self._settings_btn.setToolTip("Settings")
        self._settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._settings_btn.clicked.connect(self._on_settings_btn_clicked)

        lock_btn = HoverIconButton("lock", TEXT_MUTED, TEXT_PRIMARY, icon_size=15)
        lock_btn.setObjectName("topIconButton")
        lock_btn.setFixedSize(32, 32)
        lock_btn.setToolTip("Lock Vault (Ctrl+L)")
        lock_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        lock_btn.clicked.connect(self.lock_requested.emit)

        new_btn = QPushButton("+ New")
        new_btn.setObjectName("primaryButton")
        new_btn.setFixedHeight(34)
        new_btn.setStyleSheet("padding: 0px 14px;")
        new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        new_btn.clicked.connect(self._add_entry)

        actions.addWidget(gen_btn)
        actions.addWidget(self._settings_btn)
        actions.addWidget(lock_btn)
        actions.addSpacing(4)
        actions.addWidget(new_btn)
        layout.addLayout(actions)

        layout.addSpacing(4)
        ctrl_sep = QFrame()
        ctrl_sep.setFixedSize(1, 18)
        ctrl_sep.setStyleSheet("background-color: #e7d7d5; border: none;")
        layout.addWidget(ctrl_sep)
        layout.addSpacing(2)

        self._win_controls = WindowControls(include_maximize=True)
        self._win_controls.minimize_clicked.connect(self.minimize_requested.emit)
        self._win_controls.maximize_clicked.connect(self.maximize_requested.emit)
        self._win_controls.close_clicked.connect(self.close_requested.emit)
        layout.addWidget(self._win_controls)
        return bar

    def set_window_maximized(self, is_maximized: bool) -> None:
        self._win_controls.set_maximized(is_maximized)

    def _build_sidebar(self) -> QStackedWidget:
        self._sidebar_stack = QStackedWidget()
        self._sidebar_stack.setFixedWidth(200)

        # Page 0: Main Vault Navigation Sidebar
        vault_sidebar = QFrame()
        vault_sidebar.setObjectName("sidebar")
        layout = QVBoxLayout(vault_sidebar)
        layout.setContentsMargins(10, 12, 10, 10)
        layout.setSpacing(6)

        self._top_nav_list = QListWidget()
        self._top_nav_list.setObjectName("navList")
        self._top_nav_list.setIconSize(QSize(14, 14))
        self._top_nav_list.setSpacing(1)
        self._top_nav_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._top_nav_list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._top_nav_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self._top_nav_list.setFixedHeight(4 * (_NAV_ROW_HEIGHT + 2) + 4)
        self._top_nav_list.currentRowChanged.connect(self._on_top_nav_changed)
        layout.addWidget(self._top_nav_list)

        sep = QFrame()
        sep.setObjectName("divider")
        layout.addWidget(sep)

        cat_header = QHBoxLayout()
        cat_header.setContentsMargins(10, 4, 4, 2)
        cat_header.setSpacing(4)
        cat_title = QLabel("CATEGORIES")
        cat_title.setObjectName("sectionLabel")
        self._add_cat_btn = QPushButton("+")
        self._add_cat_btn.setObjectName("iconAddButton")
        self._add_cat_btn.setFixedSize(22, 22)
        self._add_cat_btn.setToolTip("New category")
        self._add_cat_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._add_cat_btn.clicked.connect(self._create_category)
        cat_header.addWidget(cat_title)
        cat_header.addStretch()
        cat_header.addWidget(self._add_cat_btn)
        layout.addLayout(cat_header)

        self._cat_nav_list = QListWidget()
        self._cat_nav_list.setObjectName("navList")
        self._cat_nav_list.setIconSize(QSize(14, 14))
        self._cat_nav_list.setSpacing(1)
        self._cat_nav_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._cat_nav_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self._cat_nav_list.currentRowChanged.connect(self._on_cat_nav_changed)
        layout.addWidget(self._cat_nav_list, 1)

        self._sidebar_stack.addWidget(vault_sidebar)

        # Page 1: Settings Navigation Sidebar (Sidebar-Swap mode)
        settings_sidebar = QFrame()
        settings_sidebar.setObjectName("sidebar")
        s_layout = QVBoxLayout(settings_sidebar)
        s_layout.setContentsMargins(10, 12, 10, 10)
        s_layout.setSpacing(6)

        back_btn = QPushButton("Back to Vault")
        back_btn.setObjectName("backSidebarButton")
        back_btn.setIcon(make_nav_icon("back", color=CRIMSON, size=14))
        back_btn.setIconSize(QSize(14, 14))
        back_btn.setFixedHeight(32)
        back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        back_btn.clicked.connect(self.close_settings)
        s_layout.addWidget(back_btn)

        s_sep = QFrame()
        s_sep.setObjectName("divider")
        s_layout.addWidget(s_sep)

        s_title = QLabel("SETTINGS")
        s_title.setObjectName("sectionLabel")
        s_title.setContentsMargins(10, 4, 4, 2)
        s_layout.addWidget(s_title)

        self._settings_nav_list = QListWidget()
        self._settings_nav_list.setObjectName("navList")
        self._settings_nav_list.setIconSize(QSize(14, 14))
        self._settings_nav_list.setSpacing(1)
        self._settings_nav_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._settings_nav_list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for key, kind, label in (
            ("security", "lock", "Security"),
            ("password", "key", "Master Password"),
            ("backups", "database", "Vault & Backups"),
        ):
            item = QListWidgetItem(
                make_nav_icon(kind, color=TEXT_MUTED, size=14), label
            )
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setData(Qt.ItemDataRole.UserRole + 1, kind)
            item.setSizeHint(QSize(0, _NAV_ROW_HEIGHT))
            self._settings_nav_list.addItem(item)
        self._settings_nav_list.currentRowChanged.connect(self._on_settings_nav_changed)
        s_layout.addWidget(self._settings_nav_list, 1)

        self._sidebar_stack.addWidget(settings_sidebar)
        return self._sidebar_stack

    def _build_content_stack(self) -> QStackedWidget:
        self._workspace_stack = QStackedWidget()

        # Page 0: Unified unboxed empty state for every empty view
        self._empty_state = _EmptyStateWidget()
        self._empty_state.primary_clicked.connect(self._on_empty_primary_action)
        self._empty_state.secondary_clicked.connect(self._open_generator)
        self._workspace_stack.addWidget(self._empty_state)

        # Page 1: Adaptive Split (Entry List + Detail Pane)
        self._split_pane = QSplitter(Qt.Orientation.Horizontal)

        self._list_pane = QFrame()
        self._list_pane.setObjectName("listPane")
        self._list_pane.setMinimumWidth(220)
        self._list_pane.setMaximumWidth(320)
        list_layout = QVBoxLayout(self._list_pane)
        list_layout.setContentsMargins(8, 8, 8, 8)
        list_layout.setSpacing(2)

        list_hdr = QHBoxLayout()
        list_hdr.setContentsMargins(10, 4, 10, 6)
        self._list_count_lbl = QLabel("0 items")
        self._list_count_lbl.setStyleSheet("font-size: 12px; font-weight: 500; color: #7c6d6b;")
        sort_hint = QLabel("A–Z")
        sort_hint.setStyleSheet("font-size: 12px; color: #7c6d6b;")
        list_hdr.addWidget(self._list_count_lbl)
        list_hdr.addStretch()
        list_hdr.addWidget(sort_hint)
        list_layout.addLayout(list_hdr)

        self._entry_list = QListWidget()
        self._entry_list.setObjectName("entryList")
        self._entry_list.setItemDelegate(_EntryListDelegate(self._entry_list))
        self._entry_list.setUniformItemSizes(True)
        self._entry_list.setSpacing(1)
        self._entry_list.setMouseTracking(True)
        self._entry_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._entry_list.currentRowChanged.connect(self._on_entry_selected)
        list_layout.addWidget(self._entry_list, 1)

        self._detail_scroll = QScrollArea()
        self._detail_scroll.setWidgetResizable(True)
        self._detail_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._detail_container = QWidget()
        self._detail_container.setObjectName("detailCanvas")
        self._detail_container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._detail_layout = QVBoxLayout(self._detail_container)
        self._detail_layout.setContentsMargins(24, 20, 24, 20)
        self._detail_layout.setSpacing(12)
        self._detail_scroll.setWidget(self._detail_container)

        self._split_pane.addWidget(self._list_pane)
        self._split_pane.addWidget(self._detail_scroll)
        self._split_pane.setStretchFactor(0, 0)
        self._split_pane.setStretchFactor(1, 1)
        self._split_pane.setSizes([250, 620])
        self._workspace_stack.addWidget(self._split_pane)

        # Page 2: Full-Width Password Health Audit
        self._health_scroll = QScrollArea()
        self._health_scroll.setWidgetResizable(True)
        self._health_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._health_container = QWidget()
        self._health_container.setObjectName("healthCanvas")
        self._health_container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._health_layout = QVBoxLayout(self._health_container)
        self._health_layout.setContentsMargins(24, 20, 24, 20)
        self._health_layout.setSpacing(12)
        self._health_scroll.setWidget(self._health_container)
        self._workspace_stack.addWidget(self._health_scroll)

        # Page 3: Inline Vault Settings Panel (zero popup window!)
        self._settings_panel = SettingsPanel()
        self._settings_panel.settings_saved.connect(self._on_inline_settings_saved)
        self._settings_panel.switch_vault_requested.connect(self.switch_vault_requested.emit)
        self._settings_panel.status_message.connect(self._show_toast)
        self._workspace_stack.addWidget(self._settings_panel)

        return self._workspace_stack

    def _build_status_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("statusBar")
        bar.setFixedHeight(30)

        layout = QHBoxLayout(bar)
        layout.setContentsMargins(16, 0, 16, 0)
        layout.setSpacing(8)

        dot = QLabel()
        dot.setFixedSize(8, 8)
        dot.setStyleSheet("background-color: #15803d; border-radius: 4px;")
        left = QLabel("Unlocked locally  ·  Win+V clipboard protection active")
        left.setObjectName("mutedLabel")
        left.setStyleSheet("font-size: 11px; color: #5c5250;")

        self._footer_status = QLabel("Auto-lock: 3m  ·  Clip clear: 30s")
        self._footer_status.setStyleSheet(
            'font-family: "Cascadia Mono", "Consolas", monospace; '
            "font-size: 11px; color: #5c5250;"
        )

        layout.addWidget(dot)
        layout.addWidget(left)
        layout.addStretch()
        layout.addWidget(self._footer_status)
        return bar

    def set_vault(self, vault: Vault) -> None:
        self._vault = vault
        self._active_filter = "ALL"
        self._health_filter = "all"
        self._health_sort = "severity"
        self._selected_entry_id = None
        self._password_revealed = False
        self._history_expanded = False
        self._revealed_cf_indices.clear()
        self._revealed_hist_indices.clear()
        self._search_edit.blockSignals(True)
        self._search_edit.clear()
        self._search_edit.blockSignals(False)
        self._search_shell.sync_chip()
        self._restore_footer_status()
        self.refresh()

    def _restore_footer_status(self) -> None:
        if self._vault is not None:
            text = (
                f"Auto-lock: {self._vault.settings.auto_lock_minutes}m  ·  "
                f"Clip clear: {self._vault.settings.clipboard_clear_seconds}s"
            )
        else:
            text = "Auto-lock: 3m  ·  Clip clear: 30s"
        self._footer_status.setText(text)
        self._footer_status.setStyleSheet(
            'font-family: "Cascadia Mono", "Consolas", monospace; '
            "font-size: 11px; color: #5c5250;"
        )

    def refresh(self) -> None:
        if self._vault is None:
            return
        if not self._toast_timer.isActive():
            self._restore_footer_status()
        self._refresh_sidebar()
        self._update_workspace_view()

    def _refresh_sidebar(self) -> None:
        if self._vault is None:
            return
        active_entries = [e for e in self._vault.entries if not e.is_trashed]
        fav_count = sum(1 for e in active_entries if e.is_favorite)
        trash_count = sum(1 for e in self._vault.entries if e.is_trashed)
        health_count = audit_vault(self._vault).flagged_entry_count

        top_items: list[tuple[str, str, str]] = [
            ("ALL", "all", f"All Items ({len(active_entries)})"),
            ("FAVORITES", "star", f"Favorites ({fav_count})"),
            ("HEALTH", "health", f"Health ({health_count})"),
            ("TRASH", "trash", f"Trash ({trash_count})"),
        ]
        cat_items: list[tuple[str, str]] = [
            (f"CAT:{cat}", f"{cat} ({sum(1 for e in active_entries if e.category == cat)})")
            for cat in self._vault.all_categories()
        ]

        self._top_nav_list.blockSignals(True)
        self._cat_nav_list.blockSignals(True)

        self._top_nav_list.clear()
        top_selected = -1
        for row, (key, icon_kind, label) in enumerate(top_items):
            active = key == self._active_filter
            item = QListWidgetItem(
                make_nav_icon(icon_kind, color=CRIMSON if active else TEXT_MUTED, size=14),
                label,
            )
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setData(Qt.ItemDataRole.UserRole + 1, icon_kind)
            item.setSizeHint(QSize(0, _NAV_ROW_HEIGHT))
            self._top_nav_list.addItem(item)
            if active:
                top_selected = row
        if top_selected >= 0:
            self._top_nav_list.setCurrentRow(top_selected)
        else:
            self._top_nav_list.setCurrentRow(-1)
            self._top_nav_list.clearSelection()

        self._cat_nav_list.clear()
        cat_selected = -1
        for row, (key, label) in enumerate(cat_items):
            active = key == self._active_filter
            item = QListWidgetItem(
                make_nav_icon("folder", color=CRIMSON if active else TEXT_MUTED, size=14),
                label,
            )
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setData(Qt.ItemDataRole.UserRole + 1, "folder")
            item.setSizeHint(QSize(0, _NAV_ROW_HEIGHT))
            self._cat_nav_list.addItem(item)
            if active:
                cat_selected = row
        if cat_selected >= 0:
            self._cat_nav_list.setCurrentRow(cat_selected)
        else:
            self._cat_nav_list.setCurrentRow(-1)
            self._cat_nav_list.clearSelection()

        self._top_nav_list.blockSignals(False)
        self._cat_nav_list.blockSignals(False)

    def _update_nav_icon_colors(self) -> None:
        for lst in (self._top_nav_list, self._cat_nav_list):
            for i in range(lst.count()):
                item = lst.item(i)
                if item is None:
                    continue
                key = str(item.data(Qt.ItemDataRole.UserRole))
                kind = str(item.data(Qt.ItemDataRole.UserRole + 1))
                color = CRIMSON if key == self._active_filter else TEXT_MUTED
                item.setIcon(make_nav_icon(kind, color=color, size=14))

    def _apply_nav_filter(self, key: str) -> None:
        self._active_filter = key
        self._password_revealed = False
        self._revealed_cf_indices.clear()
        self._revealed_hist_indices.clear()
        self._update_nav_icon_colors()
        self._update_workspace_view()

    def _on_top_nav_changed(self, row: int) -> None:
        if row < 0 or self._vault is None:
            return
        item = self._top_nav_list.item(row)
        if item is None:
            return
        self._cat_nav_list.blockSignals(True)
        self._cat_nav_list.setCurrentRow(-1)
        self._cat_nav_list.clearSelection()
        self._cat_nav_list.blockSignals(False)
        self._apply_nav_filter(str(item.data(Qt.ItemDataRole.UserRole)))

    def _on_cat_nav_changed(self, row: int) -> None:
        if row < 0 or self._vault is None:
            return
        item = self._cat_nav_list.item(row)
        if item is None:
            return
        self._top_nav_list.blockSignals(True)
        self._top_nav_list.setCurrentRow(-1)
        self._top_nav_list.clearSelection()
        self._top_nav_list.blockSignals(False)
        self._apply_nav_filter(str(item.data(Qt.ItemDataRole.UserRole)))

    def _on_settings_btn_clicked(self) -> None:
        if self._in_settings:
            self.close_settings()
        else:
            self.settings_requested.emit()

    def _on_settings_nav_changed(self, row: int) -> None:
        if row < 0:
            return
        item = self._settings_nav_list.item(row)
        if item is None:
            return
        key = str(item.data(Qt.ItemDataRole.UserRole))
        self._settings_panel.set_section(key)
        for i in range(self._settings_nav_list.count()):
            it = self._settings_nav_list.item(i)
            if it is None:
                continue
            kind = str(it.data(Qt.ItemDataRole.UserRole + 1))
            it.setIcon(make_nav_icon(kind, color=CRIMSON if i == row else TEXT_MUTED, size=14))

    def _set_settings_btn_active(self, active: bool) -> None:
        self._settings_btn.setObjectName(
            "topIconButtonActive" if active else "topIconButton"
        )
        self._settings_btn.set_active(active, CRIMSON)
        self._settings_btn.style().unpolish(self._settings_btn)
        self._settings_btn.style().polish(self._settings_btn)

    def open_settings(
        self, vault_path: Path, has_keyfile: bool, on_change_password
    ) -> None:
        if self._vault is None:
            return
        self._in_settings = True
        self._settings_panel.load_state(
            self._vault.settings, vault_path, has_keyfile, on_change_password
        )
        self._settings_nav_list.blockSignals(True)
        self._settings_nav_list.setCurrentRow(0)
        self._settings_nav_list.blockSignals(False)
        self._on_settings_nav_changed(0)
        self._sidebar_stack.setCurrentIndex(1)
        self._workspace_stack.setCurrentIndex(3)
        self._set_settings_btn_active(True)

    def close_settings(self) -> None:
        if not self._in_settings:
            return
        self._in_settings = False
        self._settings_panel.clear_sensitive_widgets()
        self._sidebar_stack.setCurrentIndex(0)
        self._set_settings_btn_active(False)
        if self._vault is not None:
            self._update_workspace_view()

    def _on_inline_settings_saved(self, settings) -> None:
        self.settings_saved.emit(settings)
        self._restore_footer_status()

    def _on_search_changed(self) -> None:
        if self._vault is None:
            return
        if self._in_settings and self._search_edit.text().strip():
            self.close_settings()
        if self._active_filter == "HEALTH" and self._search_edit.text().strip():
            self._active_filter = "ALL"
            self._refresh_sidebar()
        self._update_workspace_view()

    def _create_category(self) -> None:
        if self._vault is None:
            return
        name, ok = QInputDialog.getText(self, "Create Category", "New category name:")
        clean = name.strip() if ok else ""
        if not clean:
            return
        canonical = self._vault.add_category(clean)
        self._active_filter = f"CAT:{canonical}"
        self.vault_changed.emit()
        self.refresh()
        self._show_toast(f'Category "{canonical}" ready')

    def _filtered_entries(self) -> list[Entry]:
        if self._vault is None:
            return []
        query = self._search_edit.text().strip().lower()
        entries: list[Entry] = []

        for entry in self._vault.entries:
            if self._active_filter == "TRASH":
                if not entry.is_trashed:
                    continue
            else:
                if entry.is_trashed:
                    continue
                if self._active_filter == "FAVORITES" and not entry.is_favorite:
                    continue
                if self._active_filter.startswith("CAT:"):
                    if entry.category != self._active_filter[4:]:
                        continue

            if query:
                haystack = " ".join(
                    [
                        entry.title,
                        entry.username,
                        entry.url,
                        entry.notes,
                        " ".join(entry.tags),
                    ]
                ).lower()
                if query not in haystack:
                    continue
            entries.append(entry)

        entries.sort(key=lambda e: (not e.is_favorite, e.title.lower()))
        return entries

    def _update_workspace_view(self) -> None:
        if self._vault is None:
            return
        if self._active_filter == "HEALTH":
            active_count = sum(1 for e in self._vault.entries if not e.is_trashed)
            if active_count == 0:
                self._empty_state.configure(
                    icon_kind="health",
                    title="No passwords to audit yet",
                    subtitle=(
                        "Once you add logins, this page checks locally for\n"
                        "reused, weak, and outdated passwords."
                    ),
                    primary_text="+ Add Account",
                )
                self._workspace_stack.setCurrentIndex(0)
                return
            self._render_health_view()
            self._workspace_stack.setCurrentIndex(2)
            return

        entries = self._filtered_entries()
        if not entries:
            self._configure_empty_state()
            self._workspace_stack.setCurrentIndex(0)
            return

        self._populate_entry_list(entries)
        self._render_selected_detail()
        self._workspace_stack.setCurrentIndex(1)

    def _configure_empty_state(self) -> None:
        query = self._search_edit.text().strip()
        if query:
            self._empty_state.configure(
                icon_kind="search",
                title="No matching accounts",
                subtitle=(
                    f'Nothing matched "{query}".\n'
                    "Try another search term or clear your filter."
                ),
                primary_text="Clear Search",
            )
        elif self._active_filter == "TRASH":
            self._empty_state.configure(
                icon_kind="trash",
                title="Trash is empty",
                subtitle=(
                    "Deleted entries appear here first so you can\n"
                    "restore or permanently remove them anytime."
                ),
            )
        elif self._active_filter == "FAVORITES":
            self._empty_state.configure(
                icon_kind="star",
                title="No favorite entries yet",
                subtitle=(
                    "Star an entry when adding or editing it\n"
                    "to pin it here for quick access."
                ),
                primary_text="+ Add Account",
            )
        elif self._active_filter.startswith("CAT:"):
            cat_name = self._active_filter[4:]
            self._empty_state.configure(
                icon_kind="folder",
                title=f'No entries in "{cat_name}" yet',
                subtitle=(
                    "Add a new login to organize it\n"
                    "under this category."
                ),
                primary_text="+ Add Account",
            )
        else:
            self._empty_state.configure(
                icon_kind="shield",
                title="Your Redseal vault is ready",
                subtitle=(
                    "Everything is encrypted locally with Argon2id\n"
                    "and AES-256-GCM before touching disk."
                ),
                primary_text="+ Add First Account",
                secondary_text="Generate Password",
            )

    def _on_empty_primary_action(self) -> None:
        if self._search_edit.text().strip():
            self._search_edit.clear()
        else:
            self._add_entry()

    def _populate_entry_list(self, entries: list[Entry]) -> None:
        ids = {e.id for e in entries}
        if not self._selected_entry_id or self._selected_entry_id not in ids:
            self._selected_entry_id = entries[0].id

        count = len(entries)
        self._list_count_lbl.setText(f"{count} item" if count == 1 else f"{count} items")

        self._entry_list.blockSignals(True)
        self._entry_list.clear()
        selected_row = 0
        for row, entry in enumerate(entries):
            sub = entry.username or entry.url or entry.category
            is_selected = entry.id == self._selected_entry_id
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, entry.id)
            item.setData(Qt.ItemDataRole.UserRole + 1, entry.title)
            item.setData(Qt.ItemDataRole.UserRole + 2, sub)
            item.setData(Qt.ItemDataRole.UserRole + 3, entry.is_favorite)
            item.setSizeHint(QSize(0, 52))
            self._entry_list.addItem(item)
            if is_selected:
                selected_row = row
        self._entry_list.setCurrentRow(selected_row)
        self._entry_list.blockSignals(False)

    def _on_entry_selected(self, row: int) -> None:
        if row < 0:
            self._selected_entry_id = None
            return
        item = self._entry_list.item(row)
        if item is None:
            return
        self._selected_entry_id = str(item.data(Qt.ItemDataRole.UserRole))
        self._password_revealed = False
        self._history_expanded = False
        self._revealed_cf_indices.clear()
        self._revealed_hist_indices.clear()
        self._render_selected_detail()

    def _toggle_favorite(self, entry: Entry) -> None:
        entry.is_favorite = not entry.is_favorite
        entry.updated_at = datetime.now(timezone.utc).isoformat()
        self.vault_changed.emit()
        self.refresh()
        self._show_toast("Added to Favorites" if entry.is_favorite else "Removed from Favorites")

    def _toggle_history_expanded(self) -> None:
        self._history_expanded = not self._history_expanded
        self._render_selected_detail()

    def _make_quiet_action_btn(self, text: str, icon_kind: str, on_click) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName("quietActionBtn")
        btn.setFixedHeight(30)
        btn.setIcon(make_nav_icon(icon_kind, color=TEXT_MUTED, size=13))
        btn.setIconSize(QSize(13, 13))
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(on_click)
        return btn

    def _add_detail_row(
        self,
        card_layout: QVBoxLayout,
        is_first: bool,
        label_text: str,
        value_widget: QWidget,
        action_widgets: list[QWidget] | None = None,
    ) -> None:
        if not is_first:
            div = QFrame()
            div.setObjectName("divider")
            div.setFixedHeight(1)
            card_layout.addWidget(div)

        row_wrap = QWidget()
        row = QHBoxLayout(row_wrap)
        row.setContentsMargins(16, 12, 12, 12)
        row.setSpacing(10)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(3)
        lbl = QLabel(label_text)
        lbl.setStyleSheet("font-size: 12px; color: #7c6d6b;")
        text_col.addWidget(lbl)
        text_col.addWidget(value_widget)
        row.addLayout(text_col, 1)

        if action_widgets:
            actions = QHBoxLayout()
            actions.setContentsMargins(0, 0, 0, 0)
            actions.setSpacing(2)
            for w in action_widgets:
                actions.addWidget(w)
            row.addLayout(actions)

        card_layout.addWidget(row_wrap)
        row_wrap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def _clear_layout(self, layout: QVBoxLayout | QHBoxLayout) -> None:
        while layout.count():
            child = layout.takeAt(0)
            widget = child.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
            elif child.layout() is not None:
                self._clear_layout(child.layout())

    def _render_selected_detail(self) -> None:
        self._clear_layout(self._detail_layout)
        if self._vault is None or not self._selected_entry_id:
            return
        entry = self._vault.find_entry(self._selected_entry_id)
        if entry is None:
            return

        # Pure typographic header (zero monogram box)
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 4)
        header.setSpacing(12)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title_lbl = QLabel(entry.title)
        title_lbl.setStyleSheet("font-size: 20px; font-weight: 700; color: #161212;")
        title_lbl.setWordWrap(True)
        meta = entry.category
        if entry.is_trashed:
            meta += "  ·  In Trash"
        meta_lbl = QLabel(meta)
        meta_lbl.setStyleSheet("font-size: 12px; color: #7c6d6b;")
        meta_lbl.setWordWrap(True)
        title_box.addWidget(title_lbl)
        title_box.addWidget(meta_lbl)
        header.addLayout(title_box, 1)

        if entry.is_trashed:
            restore_btn = QPushButton("Restore")
            restore_btn.setObjectName("primaryButton")
            restore_btn.setFixedHeight(32)
            restore_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            restore_btn.clicked.connect(lambda: self._restore_entry(entry))
            del_btn = QPushButton("Delete Permanently")
            del_btn.setObjectName("dangerButton")
            del_btn.setFixedHeight(32)
            del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            del_btn.clicked.connect(lambda: self._delete_permanently(entry))
            header.addWidget(restore_btn)
            header.addWidget(del_btn)
        else:
            icon_actions = QHBoxLayout()
            icon_actions.setSpacing(2)

            fav_btn = HoverIconButton(
                "star_filled" if entry.is_favorite else "star",
                "#b45309" if entry.is_favorite else TEXT_MUTED,
                "#b45309",
                icon_size=15,
            )
            fav_btn.setObjectName("detailIconBtn")
            fav_btn.setFixedSize(30, 30)
            fav_btn.setToolTip("Remove favorite" if entry.is_favorite else "Add to Favorites")
            fav_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            fav_btn.clicked.connect(lambda: self._toggle_favorite(entry))

            edit_btn = HoverIconButton("edit", TEXT_MUTED, TEXT_PRIMARY, icon_size=15)
            edit_btn.setObjectName("detailIconBtn")
            edit_btn.setFixedSize(30, 30)
            edit_btn.setToolTip("Edit")
            edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            edit_btn.clicked.connect(lambda: self._edit_entry(entry))

            trash_btn = HoverIconButton("trash", TEXT_MUTED, "#b91c1c", icon_size=15)
            trash_btn.setObjectName("detailTrashBtn")
            trash_btn.setFixedSize(30, 30)
            trash_btn.setToolTip("Move to Trash")
            trash_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            trash_btn.clicked.connect(lambda: self._move_to_trash(entry))

            icon_actions.addWidget(fav_btn)
            icon_actions.addWidget(edit_btn)
            icon_actions.addWidget(trash_btn)
            header.addLayout(icon_actions)

        self._detail_layout.addLayout(header)

        # Single hairline-divided white card
        detail_card = QFrame()
        detail_card.setObjectName("detailCard")
        detail_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        card_layout = QVBoxLayout(detail_card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.setSpacing(0)

        has_row = False

        # Username
        u_val = QLabel(entry.username or "—")
        u_val.setStyleSheet("font-size: 13px; font-weight: 500; color: #161212;")
        u_val.setWordWrap(True)
        u_val.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        u_val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        u_actions: list[QWidget] = []
        if entry.username:
            u_actions.append(
                self._make_quiet_action_btn(
                    "Copy", "copy", lambda: self._copy_text(entry.username, is_secret=False)
                )
            )
        self._add_detail_row(card_layout, not has_row, "Username", u_val, u_actions)
        has_row = True

        # Password
        displayed_pw = (
            entry.password if self._password_revealed else (_MASK if entry.password else "—")
        )
        p_val = QLabel(displayed_pw)
        p_val.setObjectName("monoValue")
        p_val.setWordWrap(True)
        p_val.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        p_val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        p_actions: list[QWidget] = []
        if entry.password:
            eye_btn = QPushButton()
            eye_btn.setObjectName("detailIconBtn")
            eye_btn.setFixedSize(30, 30)
            eye_btn.setIcon(make_eye_icon(self._password_revealed, color=TEXT_MUTED, size=15))
            eye_btn.setIconSize(QSize(15, 15))
            eye_btn.setToolTip("Hide password" if self._password_revealed else "Show password")
            eye_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            eye_btn.clicked.connect(self._toggle_password_reveal)
            p_actions.append(eye_btn)
            p_actions.append(
                self._make_quiet_action_btn(
                    "Copy", "copy", lambda: self._copy_text(entry.password, is_secret=True)
                )
            )
        self._add_detail_row(card_layout, not has_row, "Password", p_val, p_actions)

        # Website (hidden automatically when empty)
        if entry.url:
            url_val = QLabel(entry.url)
            url_val.setStyleSheet(f"font-size: 13px; color: {CRIMSON};")
            url_val.setWordWrap(True)
            url_val.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            url_val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            open_btn = self._make_quiet_action_btn(
                "Open", "external", lambda: self._open_url(entry.url)
            )
            self._add_detail_row(card_layout, False, "Website", url_val, [open_btn])

        # Custom fields inside the same card
        for idx, cf in enumerate(entry.custom_fields):
            is_masked = cf.is_secret and idx not in self._revealed_cf_indices
            v_lbl = QLabel("••••••••" if is_masked else cf.value)
            if cf.is_secret:
                v_lbl.setObjectName("monoValue")
            else:
                v_lbl.setStyleSheet("font-size: 13px; color: #161212;")
            v_lbl.setWordWrap(True)
            v_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            v_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            cf_actions: list[QWidget] = []
            if cf.is_secret:
                eye_cf = QPushButton()
                eye_cf.setObjectName("detailIconBtn")
                eye_cf.setFixedSize(30, 30)
                eye_cf.setIcon(make_eye_icon(not is_masked, color=TEXT_MUTED, size=15))
                eye_cf.setIconSize(QSize(15, 15))
                eye_cf.setToolTip("Hide value" if not is_masked else "Show value")
                eye_cf.setCursor(Qt.CursorShape.PointingHandCursor)
                eye_cf.clicked.connect(lambda _=False, i=idx: self._toggle_cf_reveal(i))
                cf_actions.append(eye_cf)
            cf_actions.append(
                self._make_quiet_action_btn(
                    "Copy",
                    "copy",
                    lambda _=False, val=cf.value, sec=cf.is_secret: self._copy_text(
                        val, is_secret=sec
                    ),
                )
            )
            self._add_detail_row(card_layout, False, cf.label, v_lbl, cf_actions)

        # Notes (hidden automatically when empty)
        if entry.notes:
            n_val = QLabel(entry.notes)
            n_val.setStyleSheet("font-size: 13px; color: #5c5250;")
            n_val.setWordWrap(True)
            n_val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self._add_detail_row(card_layout, False, "Notes", n_val)

        self._detail_layout.addWidget(detail_card)

        # Tags pill strip (only when present)
        if entry.tags:
            tags_row = QHBoxLayout()
            tags_row.setContentsMargins(0, 2, 0, 0)
            tags_row.setSpacing(6)
            for tag in entry.tags:
                pill = QLabel(f"#{tag}")
                pill.setObjectName("tagPill")
                tags_row.addWidget(pill)
            tags_row.addStretch()
            self._detail_layout.addLayout(tags_row)

        # Collapsible Password History card (only when present)
        if entry.password_history:
            hist_card = QFrame()
            hist_card.setObjectName("detailCard")
            hist_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            hist_layout = QVBoxLayout(hist_card)
            hist_layout.setContentsMargins(0, 0, 0, 0)
            hist_layout.setSpacing(0)

            toggle_row = QFrame()
            toggle_row.setObjectName("historyToggle")
            toggle_row.setCursor(Qt.CursorShape.PointingHandCursor)
            t_layout = QHBoxLayout(toggle_row)
            t_layout.setContentsMargins(16, 11, 14, 11)
            t_lbl = QLabel(f"Password history ({len(entry.password_history)})")
            t_lbl.setStyleSheet("font-size: 12px; font-weight: 500; color: #5c5250;")
            chev_lbl = QLabel()
            chev_lbl.setPixmap(
                make_chevron_icon(self._history_expanded, color=TEXT_MUTED, size=14).pixmap(14, 14)
            )
            t_layout.addWidget(t_lbl)
            t_layout.addStretch()
            t_layout.addWidget(chev_lbl)
            toggle_row.mouseReleaseEvent = lambda ev: (
                self._toggle_history_expanded()
                if ev.button() == Qt.MouseButton.LeftButton
                else None
            )
            hist_layout.addWidget(toggle_row)

            if self._history_expanded:
                for idx, hist in enumerate(reversed(entry.password_history)):
                    div = QFrame()
                    div.setObjectName("divider")
                    div.setFixedHeight(1)
                    hist_layout.addWidget(div)

                    row_wrap = QWidget()
                    row_wrap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                    row = QHBoxLayout(row_wrap)
                    row.setContentsMargins(16, 9, 12, 9)
                    row.setSpacing(10)

                    ts = hist.changed_at[:10]
                    ts_lbl = QLabel(ts)
                    ts_lbl.setStyleSheet("font-size: 12px; color: #7c6d6b;")

                    is_revealed = idx in self._revealed_hist_indices
                    val_lbl = QLabel(hist.password if is_revealed else "••••••••••••")
                    val_lbl.setObjectName("monoValue")
                    val_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

                    eye_h = QPushButton()
                    eye_h.setObjectName("detailIconBtn")
                    eye_h.setFixedSize(28, 28)
                    eye_h.setIcon(make_eye_icon(is_revealed, color=TEXT_MUTED, size=14))
                    eye_h.setIconSize(QSize(14, 14))
                    eye_h.setToolTip("Hide password" if is_revealed else "Show password")
                    eye_h.setCursor(Qt.CursorShape.PointingHandCursor)
                    eye_h.clicked.connect(lambda _=False, i=idx: self._toggle_hist_reveal(i))

                    copy_h = self._make_quiet_action_btn(
                        "Copy",
                        "copy",
                        lambda _=False, pw=hist.password: self._copy_text(pw, is_secret=True),
                    )
                    copy_h.setFixedHeight(28)

                    row.addWidget(ts_lbl)
                    row.addStretch()
                    row.addWidget(val_lbl)
                    row.addWidget(eye_h)
                    row.addWidget(copy_h)
                    hist_layout.addWidget(row_wrap)

            self._detail_layout.addWidget(hist_card)

        # Quiet timestamp footer
        created_short = entry.created_at[:16].replace("T", " ")
        updated_short = entry.updated_at[:16].replace("T", " ")
        if entry.created_at[:10] != entry.updated_at[:10]:
            ts_text = f"Created {created_short} UTC  ·  Updated {updated_short} UTC"
        else:
            ts_text = f"Updated {updated_short} UTC"
        ts_lbl = QLabel(ts_text)
        ts_lbl.setStyleSheet("font-size: 12px; color: #7c6d6b;")
        ts_lbl.setContentsMargins(2, 2, 0, 0)
        self._detail_layout.addWidget(ts_lbl)
        self._detail_layout.addStretch()
        self._detail_layout.activate()
        self._detail_container.updateGeometry()
        self._detail_container.adjustSize()

    def _set_health_filter(self, key: str) -> None:
        self._health_filter = key
        self._render_health_view()

    def _set_health_sort(self, key: str) -> None:
        self._health_sort = key
        self._render_health_view()

    def _make_health_row_widget(
        self, entry: Entry, note: str, dot_color: str
    ) -> QFrame:
        row_frame = QFrame()
        row_frame.setObjectName("healthRow")
        row_frame.setCursor(Qt.CursorShape.PointingHandCursor)

        row_layout = QHBoxLayout(row_frame)
        row_layout.setContentsMargins(16, 13, 14, 13)
        row_layout.setSpacing(12)

        dot = QLabel()
        dot.setFixedSize(8, 8)
        dot.setStyleSheet(f"background-color: {dot_color}; border-radius: 4px;")
        row_layout.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)

        top_line = QHBoxLayout()
        top_line.setContentsMargins(0, 0, 0, 0)
        top_line.setSpacing(8)
        t_lbl = QLabel(entry.title)
        t_lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #161212;")
        top_line.addWidget(t_lbl)
        if entry.username:
            u_lbl = QLabel(entry.username)
            u_lbl.setStyleSheet("font-size: 12px; color: #8b7f7c;")
            top_line.addWidget(u_lbl)
        top_line.addStretch()
        text_col.addLayout(top_line)

        n_lbl = QLabel(note)
        n_lbl.setStyleSheet("font-size: 12px; color: #695e5c;")
        n_lbl.setWordWrap(True)
        text_col.addWidget(n_lbl)

        row_layout.addLayout(text_col, 1)

        action_lbl = QLabel("Review")
        action_lbl.setStyleSheet("font-size: 12px; font-weight: 500; color: #695e5c;")
        chev_lbl = QLabel()
        chev_lbl.setPixmap(make_nav_icon("chevron_right", color="#8b7f7c", size=13).pixmap(13, 13))
        row_layout.addWidget(action_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        row_layout.addWidget(chev_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        entry_id = entry.id
        row_frame.mouseReleaseEvent = lambda ev, eid=entry_id: (
            self._jump_to_entry(eid) if ev.button() == Qt.MouseButton.LeftButton else None
        )
        return row_frame

    def _render_health_view(self) -> None:
        self._clear_layout(self._health_layout)
        if self._vault is None:
            return

        active_count = sum(1 for e in self._vault.entries if not e.is_trashed)
        if active_count == 0:
            return

        self._health_layout.setContentsMargins(24, 20, 24, 20)
        report = audit_vault(self._vault)
        now_utc = datetime.now(timezone.utc)

        # Build deduplicated per-entry issue records
        entry_map: dict[str, dict] = {}

        def _ensure_rec(entry: Entry) -> dict:
            rec = entry_map.get(entry.id)
            if rec is None:
                entropy = estimate_strength(entry.password).entropy_bits
                age_days = 0
                raw_ts = entry.password_updated_at or entry.updated_at
                if raw_ts:
                    try:
                        dt = datetime.fromisoformat(raw_ts)
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=timezone.utc)
                        age_days = max(0, (now_utc - dt).days)
                    except ValueError:
                        age_days = 0
                rec = {
                    "entry": entry,
                    "entropy": entropy,
                    "age_days": age_days,
                    "weak_note": "",
                    "reused_note": "",
                    "old_note": "",
                }
                entry_map[entry.id] = rec
            return rec

        for group in report.reused_groups:
            for entry in group:
                others = [e.title for e in group if e.id != entry.id]
                note = (
                    f"Same password as {others[0]}"
                    if len(others) == 1
                    else f"Shared across {len(group)} accounts"
                )
                _ensure_rec(entry)["reused_note"] = note

        for entry, strength in report.weak_entries:
            rec = _ensure_rec(entry)
            rec["entropy"] = strength.entropy_bits
            rec["weak_note"] = (
                "No password set"
                if not entry.password
                else f"Too weak · {strength.entropy_bits:.0f} bits"
            )

        for entry, age_days in report.old_entries:
            rec = _ensure_rec(entry)
            rec["age_days"] = age_days
            rec["old_note"] = f"Unchanged for {age_days} days"

        all_recs = list(entry_map.values())
        total_flagged = len(all_recs)
        weak_count = sum(1 for r in all_recs if r["weak_note"])
        reused_count = sum(1 for r in all_recs if r["reused_note"])
        old_count = sum(1 for r in all_recs if r["old_note"])

        # Filter records and compose the display row metadata
        filtered_items: list[tuple[dict, str, str, int, int]] = []
        for rec in all_recs:
            if self._health_filter == "weak":
                if not rec["weak_note"]:
                    continue
                note, dot, sev, count = rec["weak_note"], "#b91c1c", 3, 1
            elif self._health_filter == "reused":
                if not rec["reused_note"]:
                    continue
                note, dot, sev, count = rec["reused_note"], "#b91c1c", 2, 1
            elif self._health_filter == "old":
                if not rec["old_note"]:
                    continue
                note, dot, sev, count = rec["old_note"], "#b45309", 1, 1
            else:
                parts: list[str] = []
                sev = 0
                dot = "#b45309"
                if rec["weak_note"]:
                    parts.append(rec["weak_note"])
                    sev += 3
                    dot = "#b91c1c"
                if rec["reused_note"]:
                    parts.append(rec["reused_note"])
                    sev += 2
                    dot = "#b91c1c"
                if rec["old_note"]:
                    parts.append(rec["old_note"])
                    sev += 1
                note = "  ·  ".join(parts)
                count = len(parts)
            filtered_items.append((rec, note, dot, sev, count))

        if self._health_sort == "name":
            filtered_items.sort(
                key=lambda it: (
                    it[0]["entry"].title.lower(),
                    (it[0]["entry"].username or "").lower(),
                )
            )
        elif self._health_sort == "weakest":
            filtered_items.sort(
                key=lambda it: (it[0]["entropy"], it[0]["entry"].title.lower())
            )
        elif self._health_sort == "oldest":
            filtered_items.sort(
                key=lambda it: (-it[0]["age_days"], it[0]["entry"].title.lower())
            )
        else:
            filtered_items.sort(
                key=lambda it: (
                    -it[4],
                    -it[3],
                    it[0]["entropy"],
                    -it[0]["age_days"],
                    it[0]["entry"].title.lower(),
                )
            )

        wrapper = QWidget()
        w_layout = QVBoxLayout(wrapper)
        w_layout.setContentsMargins(0, 0, 0, 0)
        w_layout.setSpacing(16)

        # Quiet header (no score or progress bar)
        hdr = QVBoxLayout()
        hdr.setSpacing(4)
        title = QLabel("Password Health")
        title.setObjectName("detailTitle")
        acc_word = "account" if active_count == 1 else "accounts"
        sub_text = f"{active_count} {acc_word} checked offline"
        if total_flagged:
            sub_text += f"  ·  {total_flagged} flagged"
        subtitle = QLabel(sub_text)
        subtitle.setObjectName("mutedLabel")
        subtitle.setWordWrap(True)
        hdr.addWidget(title)
        hdr.addWidget(subtitle)
        w_layout.addLayout(hdr)

        if not all_recs:
            ok_card = QFrame()
            ok_card.setObjectName("detailCard")
            ok_layout = QHBoxLayout(ok_card)
            ok_layout.setContentsMargins(20, 18, 20, 18)
            ok_layout.setSpacing(14)

            check_badge = QLabel()
            check_badge.setFixedSize(32, 32)
            check_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            check_badge.setPixmap(make_nav_icon("check", color="#15803d", size=15).pixmap(15, 15))
            check_badge.setStyleSheet(
                "background-color: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 16px;"
            )
            ok_text = QVBoxLayout()
            ok_text.setSpacing(2)
            ok_title = QLabel("Everything looks good")
            ok_title.setStyleSheet("font-size: 13px; font-weight: 600; color: #161212;")
            ok_sub = QLabel(
                f"All {active_count} {'password is' if active_count == 1 else 'passwords are'} "
                "unique, strong, and updated within the last year."
            )
            ok_sub.setObjectName("mutedLabel")
            ok_sub.setWordWrap(True)
            ok_text.addWidget(ok_title)
            ok_text.addWidget(ok_sub)

            ok_layout.addWidget(check_badge)
            ok_layout.addLayout(ok_text, 1)
            w_layout.addWidget(ok_card)
        else:
            list_card = QFrame()
            list_card.setObjectName("detailCard")
            list_layout = QVBoxLayout(list_card)
            list_layout.setContentsMargins(0, 0, 0, 0)
            list_layout.setSpacing(0)

            # Integrated card header with count + ghost dropdowns
            card_hdr = QFrame()
            card_hdr.setObjectName("healthCardHeader")
            card_hdr_layout = QHBoxLayout(card_hdr)
            card_hdr_layout.setContentsMargins(16, 8, 10, 8)
            card_hdr_layout.setSpacing(8)

            count_lbl = QLabel(
                f"Showing <b style='color:#161212;'>{len(filtered_items)}</b> of {total_flagged} flagged"
            )
            count_lbl.setStyleSheet("font-size: 12px; color: #5c5250;")
            card_hdr_layout.addWidget(count_lbl)
            card_hdr_layout.addStretch()

            issue_dd = _GhostDropdown(
                "Issue:",
                [
                    ("all", f"All ({total_flagged})"),
                    ("weak", f"Weak ({weak_count})"),
                    ("reused", f"Reused ({reused_count})"),
                    ("old", f"Old 365d+ ({old_count})"),
                ],
                self._health_filter,
            )
            issue_dd.selected.connect(self._set_health_filter)
            card_hdr_layout.addWidget(issue_dd)

            vsep = QFrame()
            vsep.setFixedSize(1, 14)
            vsep.setStyleSheet("background-color: #e7d7d5; border: none;")
            card_hdr_layout.addWidget(vsep)

            sort_dd = _GhostDropdown(
                "Sort:",
                [
                    ("severity", "Severity"),
                    ("weakest", "Weakest first"),
                    ("oldest", "Oldest first"),
                    ("name", "Name (A–Z)"),
                ],
                self._health_sort,
            )
            sort_dd.selected.connect(self._set_health_sort)
            card_hdr_layout.addWidget(sort_dd)

            list_layout.addWidget(card_hdr)

            if not filtered_items:
                empty_wrap = QWidget()
                empty_row = QHBoxLayout(empty_wrap)
                empty_row.setContentsMargins(16, 18, 16, 18)
                empty_row.setSpacing(8)
                empty_note = QLabel("No accounts match this filter.")
                empty_note.setObjectName("mutedLabel")
                show_all_btn = QPushButton("Show all")
                show_all_btn.setObjectName("linkButton")
                show_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                show_all_btn.clicked.connect(lambda: self._set_health_filter("all"))
                empty_row.addWidget(empty_note)
                empty_row.addWidget(show_all_btn)
                empty_row.addStretch()
                list_layout.addWidget(empty_wrap)
            else:
                for idx, (rec, note, dot_color, _sev, _count) in enumerate(filtered_items):
                    if idx > 0:
                        div = QFrame()
                        div.setObjectName("divider")
                        div.setFixedHeight(1)
                        list_layout.addWidget(div)
                    list_layout.addWidget(
                        self._make_health_row_widget(rec["entry"], note, dot_color)
                    )

            w_layout.addWidget(list_card)

        self._health_layout.addWidget(wrapper)
        self._health_layout.addStretch()

    def _jump_to_entry(self, entry_id: str) -> None:
        self._active_filter = "ALL"
        self._selected_entry_id = entry_id
        self.refresh()

    def _toggle_password_reveal(self) -> None:
        self._password_revealed = not self._password_revealed
        self._render_selected_detail()

    def _toggle_cf_reveal(self, idx: int) -> None:
        if idx in self._revealed_cf_indices:
            self._revealed_cf_indices.remove(idx)
        else:
            self._revealed_cf_indices.add(idx)
        self._render_selected_detail()

    def _toggle_hist_reveal(self, idx: int) -> None:
        if idx in self._revealed_hist_indices:
            self._revealed_hist_indices.remove(idx)
        else:
            self._revealed_hist_indices.add(idx)
        self._render_selected_detail()

    def _focus_search(self) -> None:
        if self._in_settings:
            self.close_settings()
        if self._active_filter == "HEALTH":
            self._active_filter = "ALL"
            self.refresh()
        self._search_edit.setFocus()
        self._search_edit.selectAll()

    def _clipboard_timeout(self) -> int:
        if self._vault is not None:
            return self._vault.settings.clipboard_clear_seconds
        return 30

    def _copy_text(self, text: str, is_secret: bool) -> None:
        if not text:
            return
        timeout = self._clipboard_timeout()
        try:
            self._clipboard.copy(text, is_secret=is_secret, clear_after_seconds=timeout)
        except OSError as exc:
            self._show_toast(f"Clipboard error: {exc}")
            return
        if is_secret:
            self._show_toast(f"Copied — clearing in {timeout}s")
        else:
            self._show_toast("Username copied")

    def _open_url(self, raw_url: str) -> None:
        url = raw_url.strip()
        if not url:
            return
        if not (url.startswith("https://") or url.startswith("http://")):
            url = "https://" + url
        QDesktopServices.openUrl(QUrl(url))

    def _show_toast(self, message: str) -> None:
        self._footer_status.setText(message)
        self._footer_status.setStyleSheet(
            'font-family: "Segoe UI", sans-serif; '
            "font-size: 11px; font-weight: 600; color: #8b0000;"
        )
        self._toast_timer.start(3000)

    def _add_entry(self) -> None:
        if self._vault is None:
            return
        if self._in_settings:
            self.close_settings()
        dlg = EntryDialog(
            clipboard=self._clipboard,
            clipboard_clear_seconds=self._clipboard_timeout(),
            categories=self._vault.all_categories(),
            parent=self,
        )
        if dlg.exec() == EntryDialog.DialogCode.Accepted:
            for cat in dlg.created_categories:
                self._vault.add_category(cat)
            entry = dlg.apply_to_entry()
            self._vault.entries.append(entry)
            self._selected_entry_id = entry.id
            if self._active_filter in ("HEALTH", "TRASH"):
                self._active_filter = "ALL"
            self.vault_changed.emit()
            self.refresh()
        dlg.clear_sensitive_widgets()

    def _edit_entry(self, entry: Entry) -> None:
        if self._vault is None:
            return
        dlg = EntryDialog(
            clipboard=self._clipboard,
            clipboard_clear_seconds=self._clipboard_timeout(),
            entry=entry,
            categories=self._vault.all_categories(),
            parent=self,
        )
        if dlg.exec() == EntryDialog.DialogCode.Accepted:
            for cat in dlg.created_categories:
                self._vault.add_category(cat)
            dlg.apply_to_entry()
            self.vault_changed.emit()
            self.refresh()
        dlg.clear_sensitive_widgets()

    def _move_to_trash(self, entry: Entry) -> None:
        entry.is_trashed = True
        entry.touch()
        self._selected_entry_id = None
        self.vault_changed.emit()
        self.refresh()
        self._show_toast("Moved to Trash")

    def _restore_entry(self, entry: Entry) -> None:
        entry.is_trashed = False
        entry.touch()
        self._selected_entry_id = None
        self.vault_changed.emit()
        self.refresh()
        self._show_toast("Entry restored")

    def _delete_permanently(self, entry: Entry) -> None:
        if self._vault is None:
            return
        reply = QMessageBox.question(
            self,
            "Delete Permanently",
            f'Permanently delete "{entry.title}"? This cannot be undone.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._vault.entries = [e for e in self._vault.entries if e.id != entry.id]
        entry.clear_sensitive_data()
        self._selected_entry_id = None
        self.vault_changed.emit()
        self.refresh()

    def _open_generator(self) -> None:
        dlg = GeneratorDialog(
            clipboard=self._clipboard,
            clipboard_clear_seconds=self._clipboard_timeout(),
            parent=self,
        )
        dlg.exec()
        dlg.clear_sensitive_widgets()

    def clear_sensitive_widgets(self) -> None:
        """Clear all rendered secrets, search text, and cached entry state."""
        self._toast_timer.stop()
        self._in_settings = False
        self._settings_panel.clear_sensitive_widgets()
        self._sidebar_stack.setCurrentIndex(0)
        self._set_settings_btn_active(False)
        self._vault = None
        self._selected_entry_id = None
        self._health_tab = "all"
        self._password_revealed = False
        self._revealed_cf_indices.clear()
        self._revealed_hist_indices.clear()
        self._search_edit.blockSignals(True)
        self._search_edit.clear()
        self._search_edit.blockSignals(False)
        self._entry_list.clear()
        self._top_nav_list.clear()
        self._cat_nav_list.clear()
        self._restore_footer_status()
        self._clear_layout(self._detail_layout)
        self._clear_layout(self._health_layout)
        self._workspace_stack.setCurrentIndex(0)
