"""Warm Paper & Crimson theme, hi-DPI QPainter vector icons, and shared widgets."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core.generator import estimate_strength

# Core palette tokens
CANVAS_BG = "#fdf6f5"
SURFACE_BG = "#ffffff"
INPUT_BG = "#fbeeed"
TINT_BG = "#f6dfdc"
BORDER_COLOR = "#e7d7d5"
INPUT_BORDER = "#e6cecc"
BORDER_HOVER = "#d4b5b2"
TEXT_PRIMARY = "#161212"
TEXT_MUTED = "#5c5250"
TEXT_PLACEHOLDER = "#7c6d6b"
CRIMSON = "#8b0000"
CRIMSON_HOVER = "#a30808"
CRIMSON_PRESS = "#6e0000"

STRENGTH_COLORS: dict[str, str] = {
    "Weak": "#b91c1c",
    "Fair": "#b45309",
    "Strong": "#15803d",
    "Very Strong": "#15803d",
}

STRENGTH_SCORES: dict[str, int] = {
    "Weak": 1,
    "Fair": 2,
    "Strong": 3,
    "Very Strong": 4,
}


def strength_color(label: str) -> str:
    return STRENGTH_COLORS.get(label, TEXT_MUTED)


APP_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #fdf6f5;
    color: #161212;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #161212;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

QWidget#unlockRoot, QWidget#detailCanvas, QWidget#healthCanvas {
    background-color: #fdf6f5;
}

QWidget#unlockCardRoot {
    background-color: #ffffff;
}

QFrame#framelessShell {
    background-color: #ffffff;
    border: 1px solid #e7d7d5;
}

QStackedWidget, QScrollArea {
    background: transparent;
    border: none;
}

QScrollArea > QWidget > QWidget {
    background: transparent;
}

QFrame#sidebar {
    background-color: #fdf6f5;
    border-right: 1px solid #e7d7d5;
}

QFrame#listPane {
    background-color: #ffffff;
    border-right: 1px solid #e7d7d5;
}

QFrame#topBar {
    background-color: #ffffff;
    border-bottom: 1px solid #e7d7d5;
}

QLineEdit#topSearch {
    min-height: 0px;
    padding: 0px 10px 0px 6px;
}

QFrame#searchShell {
    background-color: #fbeeed;
    border: 1px solid #e6cecc;
    border-radius: 8px;
}

QFrame#searchShell:hover {
    border-color: #d4b5b2;
}

QFrame#searchShell[focused="true"] {
    background-color: #ffffff;
    border: 1px solid #8b0000;
}

QLineEdit#topSearchInput,
QLineEdit#topSearchInput:hover,
QLineEdit#topSearchInput:focus {
    background: transparent;
    border: none;
    min-height: 0px;
    padding: 0px;
    color: #161212;
}

QLabel#kbdChip {
    background-color: #ffffff;
    border: 1px solid #e6cecc;
    border-radius: 5px;
    padding: 0px 6px;
    color: #7c6d6b;
    font-family: "Cascadia Mono", "Consolas", "Courier New", monospace;
    font-size: 11px;
}

QToolTip {
    background-color: #161212;
    color: #ffffff;
    border: 1px solid #2e2626;
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 12px;
}

QFrame#healthCardHeader {
    background-color: #fdfbfa;
    border: none;
    border-bottom: 1px solid #e7d7d5;
    border-top-left-radius: 9px;
    border-top-right-radius: 9px;
}

QFrame#ghostDropdown {
    background: transparent;
    border: none;
    border-radius: 7px;
}

QFrame#ghostDropdown:hover {
    background-color: #fbeeed;
}

QMenu#healthMenu {
    background-color: #ffffff;
    border: 1px solid #e7d7d5;
    border-radius: 8px;
    padding: 4px;
}

QMenu#healthMenu::item {
    padding: 6px 14px 6px 10px;
    border-radius: 5px;
    color: #161212;
    font-size: 12px;
}

QMenu#healthMenu::item:selected {
    background-color: #fbeeed;
    color: #8b0000;
}

QMenu#healthMenu::separator {
    height: 1px;
    background: #e7d7d5;
    margin: 4px 6px;
}

QFrame#statusBar {
    background-color: #ffffff;
    border-top: 1px solid #e7d7d5;
}

QFrame#emptyCard {
    background-color: #ffffff;
    border: 1px solid #e7d7d5;
    border-radius: 12px;
}

QFrame#card, QFrame#detailCard {
    background-color: #ffffff;
    border: 1px solid #e7d7d5;
    border-radius: 10px;
}

QFrame#setupCard {
    background-color: #ffffff;
    border: 1px solid #e7d7d5;
    border-radius: 12px;
}

QFrame#metricCard {
    background-color: #ffffff;
    border: 1px solid #e7d7d5;
    border-radius: 10px;
}

QFrame#divider {
    background-color: #e7d7d5;
    max-height: 1px;
    border: none;
}

QLabel {
    background: transparent;
    color: #161212;
}

QLabel#titleLabel {
    font-size: 22px;
    font-weight: 700;
    color: #161212;
}

QLabel#detailTitle {
    font-size: 19px;
    font-weight: 700;
    color: #161212;
}

QLabel#brandLabel {
    font-size: 14px;
    font-weight: 700;
    color: #161212;
}

QLabel#fieldLabel {
    font-size: 12px;
    font-weight: 600;
    color: #161212;
}

QLabel#sectionLabel {
    font-size: 11px;
    font-weight: 600;
    color: #5c5250;
    letter-spacing: 0.6px;
}

QLabel#mutedLabel {
    font-size: 12px;
    color: #5c5250;
}

QLabel#errorLabel {
    font-size: 12px;
    font-weight: 600;
    color: #b91c1c;
    background-color: #fef2f2;
    border: 1px solid #fecaca;
    border-radius: 8px;
    padding: 8px 10px;
}

QLabel#toastLabel {
    background-color: #f6dfdc;
    color: #8b0000;
    border: 1px solid #e6cecc;
    border-radius: 8px;
    padding: 7px 10px;
    font-size: 12px;
    font-weight: 600;
}

QLabel#monoValue, QLineEdit#monoInput {
    font-family: "Cascadia Mono", "Consolas", "Courier New", monospace;
    font-size: 13px;
}

QLabel#tagPill {
    background-color: #fbeeed;
    color: #5c5250;
    border: 1px solid #e7d7d5;
    border-radius: 10px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 500;
}

QLineEdit, QComboBox, QSpinBox {
    background-color: #fbeeed;
    border: 1px solid #e6cecc;
    border-radius: 8px;
    min-height: 36px;
    padding: 2px 12px;
    color: #161212;
    selection-background-color: #8b0000;
    selection-color: #ffffff;
}

QPlainTextEdit, QTextEdit {
    background-color: #fbeeed;
    border: 1px solid #e6cecc;
    border-radius: 8px;
    padding: 8px 10px;
    color: #161212;
    selection-background-color: #8b0000;
    selection-color: #ffffff;
}

QPlainTextEdit#readOnlyNotes {
    background-color: transparent;
    border: none;
    padding: 0px;
    color: #161212;
}

QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QPlainTextEdit:hover {
    border-color: #d4b5b2;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus {
    border: 1px solid #8b0000;
}

QLineEdit::placeholder {
    color: #7c6d6b;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBox QAbstractItemView {
    background-color: #ffffff;
    border: 1px solid #e7d7d5;
    selection-background-color: #f6dfdc;
    selection-color: #8b0000;
    color: #161212;
    padding: 4px;
}

QPushButton {
    background-color: #ffffff;
    border: 1px solid #e6cecc;
    border-radius: 7px;
    padding: 6px 12px;
    color: #161212;
    font-size: 12px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #fbeeed;
    border-color: #d4b5b2;
}

QPushButton:pressed {
    background-color: #f6dfdc;
}

QPushButton:disabled {
    color: #a89997;
    background-color: #faf4f3;
    border-color: #ede0de;
}

QPushButton#primaryButton {
    background-color: #8b0000;
    border: 1px solid #8b0000;
    border-radius: 8px;
    color: #ffffff;
    font-size: 13px;
    font-weight: 600;
    padding: 7px 14px;
}

QPushButton#primaryButton:hover {
    background-color: #a30808;
    border-color: #a30808;
}

QPushButton#primaryButton:pressed {
    background-color: #6e0000;
    border-color: #6e0000;
}

QPushButton#dangerButton {
    background-color: #fef2f2;
    border: 1px solid #fecaca;
    border-radius: 7px;
    color: #b91c1c;
    font-size: 12px;
    font-weight: 500;
}

QPushButton#dangerButton:hover {
    background-color: #fee2e2;
    border-color: #fca5a5;
}

QPushButton#linkButton {
    background: transparent;
    border: none;
    color: #8b0000;
    font-size: 12px;
    font-weight: 500;
    text-decoration: underline;
    padding: 4px 6px;
}

QPushButton#linkButton:hover {
    color: #a30808;
    background: transparent;
}

QPushButton#disclosureButton {
    background: transparent;
    border: none;
    color: #161212;
    font-size: 12px;
    font-weight: 500;
    text-align: left;
    padding: 6px 2px;
}

QPushButton#disclosureButton:hover {
    color: #8b0000;
    background: transparent;
}

QPushButton#topGhostButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 5px 10px;
    color: #5c5250;
    font-size: 12px;
    font-weight: 500;
}

QPushButton#topGhostButton:hover {
    background-color: #fbeeed;
    color: #161212;
}

QPushButton#topGhostButton:pressed {
    background-color: #f6dfdc;
    color: #8b0000;
}

QPushButton#topGhostButtonActive {
    background-color: #f6dfdc;
    border: 1px solid #e6cecc;
    border-radius: 7px;
    padding: 5px 10px;
    color: #8b0000;
    font-size: 12px;
    font-weight: 600;
}

QPushButton#topIconButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 0px;
}

QPushButton#topIconButton:hover {
    background-color: #fbeeed;
    border-color: transparent;
}

QPushButton#topIconButton:pressed {
    background-color: #f6dfdc;
    border-color: transparent;
}

QPushButton#topIconButtonActive {
    background-color: #f6dfdc;
    border: 1px solid #e6cecc;
    border-radius: 8px;
    padding: 0px;
}

QPushButton#topIconButtonActive:hover {
    background-color: #f2d3cf;
    border-color: #d4b5b2;
}

QPushButton#backSidebarButton {
    background: transparent;
    border: none;
    border-radius: 7px;
    padding: 6px 10px;
    color: #8b0000;
    font-size: 12px;
    font-weight: 600;
    text-align: left;
}

QPushButton#backSidebarButton:hover {
    background-color: #f6dfdc;
}

QPushButton#presetChip {
    background-color: #fbeeed;
    border: 1px solid #e7d7d5;
    border-radius: 11px;
    padding: 3px 10px;
    color: #5c5250;
    font-size: 11px;
    font-weight: 500;
}

QPushButton#presetChip:hover {
    background-color: #f6dfdc;
    color: #161212;
}

QPushButton#presetChipActive {
    background-color: #8b0000;
    border: 1px solid #8b0000;
    border-radius: 11px;
    padding: 3px 10px;
    color: #ffffff;
    font-size: 11px;
    font-weight: 600;
}

QFrame#stepperFrame {
    background-color: #fbeeed;
    border: 1px solid #e6cecc;
    border-radius: 8px;
}

QPushButton#stepperBtn {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #161212;
    font-size: 14px;
    font-weight: 600;
    padding: 0px;
}

QPushButton#stepperBtn:hover {
    background-color: #f6dfdc;
    color: #8b0000;
}

QPushButton#winCtrlBtn {
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 0px;
}

QPushButton#winCtrlBtn:hover {
    background-color: #fbeeed;
}

QPushButton#winCloseBtn {
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 0px;
}

QPushButton#winCloseBtn:hover {
    background-color: #8b0000;
}

QPushButton#sidebarButton {
    background: transparent;
    border: none;
    border-radius: 7px;
    text-align: left;
    padding: 7px 10px;
    color: #161212;
    font-size: 12px;
    font-weight: 500;
}

QPushButton#sidebarButton:hover {
    background-color: #f6dfdc;
    color: #8b0000;
}

QPushButton#iconAddButton {
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 0px;
    color: #5c5250;
    font-size: 15px;
    font-weight: 600;
}

QPushButton#iconAddButton:hover {
    background-color: #f6dfdc;
    color: #8b0000;
}

QPushButton#iconAddButton:pressed {
    background-color: #eed0cc;
    color: #6e0000;
}

QPushButton#healthItemDanger {
    background-color: #fef2f2;
    border: 1px solid #fecaca;
    border-radius: 8px;
    text-align: left;
    padding: 8px 12px;
    color: #b91c1c;
    font-weight: 600;
}

QPushButton#healthItemDanger:hover {
    background-color: #fee2e2;
}

QPushButton#healthItemWarn {
    background-color: #fffbeb;
    border: 1px solid #fde68a;
    border-radius: 8px;
    text-align: left;
    padding: 8px 12px;
    color: #b45309;
    font-weight: 600;
}

QPushButton#healthItemWarn:hover {
    background-color: #fef3c7;
}

QPushButton#healthItemNeutral {
    background-color: #fbeeed;
    border: 1px solid #e7d7d5;
    border-radius: 8px;
    text-align: left;
    padding: 8px 12px;
    color: #161212;
    font-weight: 600;
}

QPushButton#healthItemNeutral:hover {
    background-color: #f6dfdc;
    border-color: #d4b5b2;
}

QPushButton#healthTabIdle {
    background: transparent;
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0px;
    padding: 4px 2px 10px 2px;
    color: #695e5c;
    font-size: 12px;
    font-weight: 500;
}

QPushButton#healthTabIdle:hover {
    color: #161212;
    background: transparent;
}

QPushButton#healthTabActive {
    background: transparent;
    border: none;
    border-bottom: 2px solid #8b0000;
    border-radius: 0px;
    padding: 4px 2px 10px 2px;
    color: #8b0000;
    font-size: 12px;
    font-weight: 600;
}

QFrame#healthRow {
    background: transparent;
    border: none;
    border-radius: 6px;
}

QFrame#healthRow:hover {
    background-color: #fdf6f5;
}

QListWidget#navList {
    background: transparent;
    border: none;
    outline: none;
    font-size: 12px;
}

QListWidget#navList::item {
    padding: 2px 10px;
    border-radius: 7px;
    margin: 1px 0px;
    color: #161212;
    font-size: 12px;
}

QListWidget#navList::item:hover {
    background-color: #fbeeed;
}

QListWidget#navList::item:selected {
    background-color: #f6dfdc;
    color: #8b0000;
    font-weight: 600;
}

QListWidget#entryList {
    background: transparent;
    border: none;
    outline: none;
}

QListWidget#entryList::item {
    background: transparent;
    border: none;
    padding: 0px;
    margin: 0px;
}

QListWidget#entryList::item:hover,
QListWidget#entryList::item:selected {
    background: transparent;
    border: none;
}

QPushButton#quietActionBtn {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 0px 10px;
    color: #5c5250;
    font-size: 12px;
    font-weight: 500;
}

QPushButton#quietActionBtn:hover {
    background-color: #fbeeed;
    border-color: transparent;
    color: #8b0000;
}

QPushButton#quietActionBtn:pressed {
    background-color: #f6dfdc;
    border-color: transparent;
}

QPushButton#quietActionBtn:disabled {
    color: #b5a7a4;
    background: transparent;
    border-color: transparent;
}

QPushButton#detailIconBtn {
    background: transparent;
    border: none;
    border-radius: 7px;
    padding: 0px;
}

QPushButton#detailIconBtn:hover {
    background-color: #fbeeed;
}

QPushButton#detailIconBtn:pressed {
    background-color: #f6dfdc;
}

QPushButton#detailTrashBtn {
    background: transparent;
    border: none;
    border-radius: 7px;
    padding: 0px;
}

QPushButton#detailTrashBtn:hover {
    background-color: #fef2f2;
}

QPushButton#detailTrashBtn:pressed {
    background-color: #fee2e2;
}

QFrame#historyToggle {
    background: transparent;
    border: none;
    border-radius: 9px;
}

QFrame#historyToggle:hover {
    background-color: #fdfbfa;
}

QTabWidget::pane {
    border: 1px solid #e7d7d5;
    border-radius: 8px;
    background-color: #ffffff;
}

QTabBar::tab {
    background-color: #fbeeed;
    border: 1px solid #e7d7d5;
    border-bottom: none;
    padding: 7px 16px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    color: #5c5250;
    font-weight: 500;
}

QTabBar::tab:selected {
    background-color: #ffffff;
    color: #8b0000;
    font-weight: 600;
}

QCheckBox {
    spacing: 8px;
    background: transparent;
    color: #161212;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #d4b5b2;
    border-radius: 4px;
    background-color: #ffffff;
}

QCheckBox::indicator:checked {
    background-color: #8b0000;
    border-color: #8b0000;
}

QSlider::groove:horizontal {
    height: 4px;
    background: #e7d7d5;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: #8b0000;
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: #8b0000;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}

QSplitter::handle {
    background-color: #e7d7d5;
    width: 1px;
}

QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px;
}

QScrollBar::handle:vertical {
    background: #e6cecc;
    border-radius: 4px;
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background: #d4b5b2;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar:horizontal {
    background: transparent;
    height: 8px;
    margin: 2px;
}

QScrollBar::handle:horizontal {
    background: #e6cecc;
    border-radius: 4px;
    min-width: 24px;
}

QScrollBar::handle:horizontal:hover {
    background: #d4b5b2;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}
"""

# Alias kept in case any external script references DARK_STYLESHEET
DARK_STYLESHEET = APP_STYLESHEET


def _new_hidpi_pixmap(size: int) -> tuple[QPixmap, QPainter]:
    scale = 2
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(float(scale))
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    return pm, painter


def make_shield_icon(color: str = CRIMSON, size: int = 24) -> QIcon:
    """Create a crisp hi-DPI shield-with-padlock vector icon."""
    pm, p = _new_hidpi_pixmap(size)
    s = size / 24.0
    pen = QPen(QColor(color), 2.0 * s)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    shield = QPainterPath()
    shield.moveTo(12 * s, 21.5 * s)
    shield.cubicTo(17.5 * s, 18.6 * s, 20 * s, 15 * s, 20 * s, 10.5 * s)
    shield.lineTo(20 * s, 5.2 * s)
    shield.lineTo(12 * s, 2.2 * s)
    shield.lineTo(4 * s, 5.2 * s)
    shield.lineTo(4 * s, 10.5 * s)
    shield.cubicTo(4 * s, 15 * s, 6.5 * s, 18.6 * s, 12 * s, 21.5 * s)
    shield.closeSubpath()
    p.drawPath(shield)

    # Inner padlock body
    lock_rect = QRectF(9.3 * s, 10.3 * s, 5.4 * s, 4.5 * s)
    p.drawRoundedRect(lock_rect, 1.0 * s, 1.0 * s)
    # Inner shackle
    shackle = QPainterPath()
    shackle.moveTo(10.3 * s, 10.3 * s)
    shackle.lineTo(10.3 * s, 8.7 * s)
    shackle.arcTo(QRectF(10.3 * s, 7.0 * s, 3.4 * s, 3.4 * s), 180, -180)
    shackle.lineTo(13.7 * s, 10.3 * s)
    p.drawPath(shackle)

    p.end()
    return QIcon(pm)


def make_app_icon() -> QIcon:
    """Create a multi-size QIcon suitable for Windows taskbar, Alt+Tab, and window title."""
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(sz, sz)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        margin = max(1.0, sz * 0.04)
        rect = QRectF(margin, margin, sz - 2 * margin, sz - 2 * margin)
        radius = sz * 0.22
        p.setPen(QPen(QColor(INPUT_BORDER), max(0.8, sz * 0.03)))
        p.setBrush(QColor(SURFACE_BG))
        p.drawRoundedRect(rect, radius, radius)

        inner_sz = max(10, int(round(sz * 0.68)))
        shield_pm = make_shield_icon(color=CRIMSON, size=inner_sz).pixmap(inner_sz, inner_sz)
        x = (sz - inner_sz) / 2.0
        y = (sz - inner_sz) / 2.0
        p.drawPixmap(QRectF(x, y, inner_sz, inner_sz), shield_pm, QRectF(shield_pm.rect()))
        p.end()
        icon.addPixmap(pm)
    return icon


def make_eye_icon(visible: bool, color: str = TEXT_MUTED, size: int = 18) -> QIcon:
    """Create a crisp hi-DPI eye / slashed-eye icon for inline password toggles."""
    pm, p = _new_hidpi_pixmap(size)
    s = size / 24.0
    pen = QPen(QColor(color), 1.9 * s)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    eye = QPainterPath()
    eye.moveTo(2.0 * s, 12.0 * s)
    eye.cubicTo(5.2 * s, 6.4 * s, 8.6 * s, 4.5 * s, 12.0 * s, 4.5 * s)
    eye.cubicTo(15.4 * s, 4.5 * s, 18.8 * s, 6.4 * s, 22.0 * s, 12.0 * s)
    eye.cubicTo(18.8 * s, 17.6 * s, 15.4 * s, 19.5 * s, 12.0 * s, 19.5 * s)
    eye.cubicTo(8.6 * s, 19.5 * s, 5.2 * s, 17.6 * s, 2.0 * s, 12.0 * s)
    eye.closeSubpath()
    p.drawPath(eye)

    p.drawEllipse(QPointF(12.0 * s, 12.0 * s), 2.8 * s, 2.8 * s)

    if visible:
        p.drawLine(QPointF(4.0 * s, 4.0 * s), QPointF(20.0 * s, 20.0 * s))

    p.end()
    return QIcon(pm)


def make_chevron_icon(expanded: bool, color: str = TEXT_MUTED, size: int = 16) -> QIcon:
    """Create a crisp hi-DPI down/up chevron icon for collapsible sections."""
    pm, p = _new_hidpi_pixmap(size)
    s = size / 24.0
    pen = QPen(QColor(color), 2.2 * s)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)

    path = QPainterPath()
    if expanded:
        path.moveTo(6.0 * s, 15.0 * s)
        path.lineTo(12.0 * s, 9.0 * s)
        path.lineTo(18.0 * s, 15.0 * s)
    else:
        path.moveTo(6.0 * s, 9.0 * s)
        path.lineTo(12.0 * s, 15.0 * s)
        path.lineTo(18.0 * s, 9.0 * s)
    p.drawPath(path)

    p.end()
    return QIcon(pm)


def make_nav_icon(kind: str, color: str = TEXT_MUTED, size: int = 15) -> QIcon:
    """Create crisp hi-DPI outline vector icons for navigation and toolbar controls."""
    pm, p = _new_hidpi_pixmap(size)
    s = size / 24.0
    pen = QPen(QColor(color), 2.0 * s)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    if kind == "all":
        for x, y in ((3, 3), (14, 3), (3, 14), (14, 14)):
            p.drawRoundedRect(QRectF(x * s, y * s, 7 * s, 7 * s), 1.5 * s, 1.5 * s)
    elif kind == "star":
        path = QPainterPath()
        cx, cy = 12.0 * s, 12.4 * s
        outer_r, inner_r = 9.2 * s, 4.1 * s
        for i in range(10):
            ang = math.radians(-90 + i * 36)
            r = outer_r if i % 2 == 0 else inner_r
            pt = QPointF(cx + math.cos(ang) * r, cy + math.sin(ang) * r)
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        path.closeSubpath()
        p.drawPath(path)
    elif kind == "star_filled":
        path = QPainterPath()
        cx, cy = 12.0 * s, 12.4 * s
        outer_r, inner_r = 9.2 * s, 4.1 * s
        for i in range(10):
            ang = math.radians(-90 + i * 36)
            r = outer_r if i % 2 == 0 else inner_r
            pt = QPointF(cx + math.cos(ang) * r, cy + math.sin(ang) * r)
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        path.closeSubpath()
        p.setBrush(QColor(color))
        p.drawPath(path)
    elif kind == "edit":
        p.drawLine(QPointF(12 * s, 20 * s), QPointF(21 * s, 20 * s))
        pen_path = QPainterPath()
        pen_path.moveTo(16.5 * s, 3.5 * s)
        pen_path.lineTo(20.5 * s, 7.5 * s)
        pen_path.lineTo(8.5 * s, 19.5 * s)
        pen_path.lineTo(4 * s, 20 * s)
        pen_path.lineTo(4.5 * s, 15.5 * s)
        pen_path.closeSubpath()
        p.drawPath(pen_path)
    elif kind == "copy":
        p.drawRoundedRect(QRectF(9 * s, 9 * s, 12 * s, 12 * s), 2 * s, 2 * s)
        back = QPainterPath()
        back.moveTo(5 * s, 15 * s)
        back.lineTo(4 * s, 15 * s)
        back.cubicTo(3.4 * s, 15 * s, 3 * s, 14.6 * s, 3 * s, 14 * s)
        back.lineTo(3 * s, 4 * s)
        back.cubicTo(3 * s, 3.4 * s, 3.4 * s, 3 * s, 4 * s, 3 * s)
        back.lineTo(14 * s, 3 * s)
        back.cubicTo(14.6 * s, 3 * s, 15 * s, 3.4 * s, 15 * s, 4 * s)
        back.lineTo(15 * s, 5 * s)
        p.drawPath(back)
    elif kind == "external":
        box = QPainterPath()
        box.moveTo(18 * s, 13 * s)
        box.lineTo(18 * s, 19 * s)
        box.cubicTo(18 * s, 20.1 * s, 17.1 * s, 21 * s, 16 * s, 21 * s)
        box.lineTo(5 * s, 21 * s)
        box.cubicTo(3.9 * s, 21 * s, 3 * s, 20.1 * s, 3 * s, 19 * s)
        box.lineTo(3 * s, 8 * s)
        box.cubicTo(3 * s, 6.9 * s, 3.9 * s, 6 * s, 5 * s, 6 * s)
        box.lineTo(11 * s, 6 * s)
        p.drawPath(box)
        p.drawLine(QPointF(15 * s, 3 * s), QPointF(21 * s, 3 * s))
        p.drawLine(QPointF(21 * s, 3 * s), QPointF(21 * s, 9 * s))
        p.drawLine(QPointF(10 * s, 14 * s), QPointF(21 * s, 3 * s))
    elif kind == "health":
        shield = QPainterPath()
        shield.moveTo(12 * s, 21.5 * s)
        shield.cubicTo(17.5 * s, 18.6 * s, 20 * s, 15 * s, 20 * s, 10.5 * s)
        shield.lineTo(20 * s, 5.2 * s)
        shield.lineTo(12 * s, 2.2 * s)
        shield.lineTo(4 * s, 5.2 * s)
        shield.lineTo(4 * s, 10.5 * s)
        shield.cubicTo(4 * s, 15 * s, 6.5 * s, 18.6 * s, 12 * s, 21.5 * s)
        shield.closeSubpath()
        p.drawPath(shield)
        check = QPainterPath()
        check.moveTo(8.8 * s, 12.2 * s)
        check.lineTo(11.1 * s, 14.5 * s)
        check.lineTo(15.4 * s, 9.8 * s)
        p.drawPath(check)
    elif kind == "trash":
        p.drawLine(QPointF(4 * s, 6.5 * s), QPointF(20 * s, 6.5 * s))
        body = QPainterPath()
        body.moveTo(6.5 * s, 6.5 * s)
        body.lineTo(7.5 * s, 20 * s)
        body.lineTo(16.5 * s, 20 * s)
        body.lineTo(17.5 * s, 6.5 * s)
        p.drawPath(body)
        lid = QPainterPath()
        lid.moveTo(9.5 * s, 6.5 * s)
        lid.lineTo(9.5 * s, 4 * s)
        lid.lineTo(14.5 * s, 4 * s)
        lid.lineTo(14.5 * s, 6.5 * s)
        p.drawPath(lid)
        p.drawLine(QPointF(10.5 * s, 10.5 * s), QPointF(10.5 * s, 16.5 * s))
        p.drawLine(QPointF(13.5 * s, 10.5 * s), QPointF(13.5 * s, 16.5 * s))
    elif kind == "folder":
        path = QPainterPath()
        path.moveTo(3 * s, 6.5 * s)
        path.lineTo(3 * s, 18.5 * s)
        path.cubicTo(3 * s, 19.6 * s, 3.9 * s, 20.5 * s, 5 * s, 20.5 * s)
        path.lineTo(19 * s, 20.5 * s)
        path.cubicTo(20.1 * s, 20.5 * s, 21 * s, 19.6 * s, 21 * s, 18.5 * s)
        path.lineTo(21 * s, 9.5 * s)
        path.cubicTo(21 * s, 8.4 * s, 20.1 * s, 7.5 * s, 19 * s, 7.5 * s)
        path.lineTo(11.5 * s, 7.5 * s)
        path.lineTo(9.5 * s, 5 * s)
        path.lineTo(5 * s, 5 * s)
        path.cubicTo(3.9 * s, 5 * s, 3 * s, 5.6 * s, 3 * s, 6.5 * s)
        path.closeSubpath()
        p.drawPath(path)
    elif kind == "key":
        p.drawEllipse(QPointF(8.2 * s, 15.8 * s), 4.2 * s, 4.2 * s)
        p.drawLine(QPointF(11.2 * s, 12.8 * s), QPointF(20.5 * s, 3.5 * s))
        p.drawLine(QPointF(17.2 * s, 6.8 * s), QPointF(20.2 * s, 9.8 * s))
    elif kind == "settings":
        p.drawEllipse(QPointF(12 * s, 12 * s), 3.2 * s, 3.2 * s)
        p.drawEllipse(QPointF(12 * s, 12 * s), 7.2 * s, 7.2 * s)
        for deg in range(0, 360, 45):
            rad = math.radians(deg)
            p.drawLine(
                QPointF((12 + math.cos(rad) * 7.2) * s, (12 + math.sin(rad) * 7.2) * s),
                QPointF((12 + math.cos(rad) * 9.8) * s, (12 + math.sin(rad) * 9.8) * s),
            )
    elif kind == "lock":
        p.drawRoundedRect(QRectF(5 * s, 11 * s, 14 * s, 10 * s), 2 * s, 2 * s)
        shackle = QPainterPath()
        shackle.moveTo(8 * s, 11 * s)
        shackle.lineTo(8 * s, 7.5 * s)
        shackle.arcTo(QRectF(8 * s, 3.5 * s, 8 * s, 8 * s), 180, -180)
        shackle.lineTo(16 * s, 11 * s)
        p.drawPath(shackle)
    elif kind == "search":
        p.drawEllipse(QPointF(10.5 * s, 10.5 * s), 6.2 * s, 6.2 * s)
        p.drawLine(QPointF(15.2 * s, 15.2 * s), QPointF(20.5 * s, 20.5 * s))
    elif kind == "database":
        p.drawEllipse(QRectF(4 * s, 3 * s, 16 * s, 5.6 * s))
        p.drawLine(QPointF(4 * s, 5.8 * s), QPointF(4 * s, 18.2 * s))
        p.drawLine(QPointF(20 * s, 5.8 * s), QPointF(20 * s, 18.2 * s))
        p.drawArc(QRectF(4 * s, 9.2 * s, 16 * s, 5.6 * s), 0, -180 * 16)
        p.drawArc(QRectF(4 * s, 15.4 * s, 16 * s, 5.6 * s), 0, -180 * 16)
    elif kind == "download":
        p.drawLine(QPointF(12 * s, 3.5 * s), QPointF(12 * s, 15 * s))
        arr = QPainterPath()
        arr.moveTo(7.5 * s, 10.8 * s)
        arr.lineTo(12 * s, 15.2 * s)
        arr.lineTo(16.5 * s, 10.8 * s)
        p.drawPath(arr)
        tray = QPainterPath()
        tray.moveTo(4 * s, 15.5 * s)
        tray.lineTo(4 * s, 19.5 * s)
        tray.lineTo(20 * s, 19.5 * s)
        tray.lineTo(20 * s, 15.5 * s)
        p.drawPath(tray)
    elif kind == "back":
        chev = QPainterPath()
        chev.moveTo(15 * s, 6 * s)
        chev.lineTo(9 * s, 12 * s)
        chev.lineTo(15 * s, 18 * s)
        p.drawPath(chev)
    elif kind == "chevron_right":
        chev = QPainterPath()
        chev.moveTo(9 * s, 6 * s)
        chev.lineTo(15 * s, 12 * s)
        chev.lineTo(9 * s, 18 * s)
        p.drawPath(chev)
    elif kind == "check":
        check = QPainterPath()
        check.moveTo(5 * s, 12.5 * s)
        check.lineTo(10 * s, 17.5 * s)
        check.lineTo(19.5 * s, 7 * s)
        p.drawPath(check)
    elif kind == "win_min":
        p.drawLine(QPointF(5.5 * s, 12.0 * s), QPointF(18.5 * s, 12.0 * s))
    elif kind == "win_max":
        p.drawRoundedRect(QRectF(5.5 * s, 5.5 * s, 13 * s, 13 * s), 1.5 * s, 1.5 * s)
    elif kind == "win_restore":
        p.drawRoundedRect(QRectF(5.0 * s, 8.2 * s, 10.6 * s, 10.6 * s), 1.2 * s, 1.2 * s)
        back = QPainterPath()
        back.moveTo(8.4 * s, 8.2 * s)
        back.lineTo(8.4 * s, 5.2 * s)
        back.lineTo(19.0 * s, 5.2 * s)
        back.lineTo(19.0 * s, 15.8 * s)
        back.lineTo(15.6 * s, 15.8 * s)
        p.drawPath(back)
    elif kind == "win_close":
        p.drawLine(QPointF(6.2 * s, 6.2 * s), QPointF(17.8 * s, 17.8 * s))
        p.drawLine(QPointF(17.8 * s, 6.2 * s), QPointF(6.2 * s, 17.8 * s))

    p.end()
    return QIcon(pm)


def make_monogram_pixmap(
    letter: str,
    bg: str = TINT_BG,
    fg: str = CRIMSON,
    size: int = 32,
) -> QPixmap:
    """Create a rounded-square monogram pixmap for entry avatars."""
    pm, p = _new_hidpi_pixmap(size)
    rect = QRectF(0.5, 0.5, size - 1.0, size - 1.0)
    p.setPen(QPen(QColor(INPUT_BORDER), 1.0))
    p.setBrush(QColor(bg))
    radius = max(6.0, size * 0.24)
    p.drawRoundedRect(rect, radius, radius)

    font = QFont("Segoe UI")
    font.setPixelSize(int(size * 0.44))
    font.setBold(True)
    p.setFont(font)
    p.setPen(QColor(fg))
    ch = (letter or "?")[0].upper()
    p.drawText(rect, Qt.AlignmentFlag.AlignCenter, ch)

    p.end()
    return pm


def make_monogram_icon(
    letter: str,
    bg: str = TINT_BG,
    fg: str = CRIMSON,
    size: int = 32,
) -> QIcon:
    return QIcon(make_monogram_pixmap(letter, bg=bg, fg=fg, size=size))


class PasswordLineEdit(QLineEdit):
    """QLineEdit with an embedded trailing eye icon to reveal/hide secrets."""

    visibility_changed = Signal(bool)

    def __init__(
        self,
        placeholder: str = "",
        height: int = 42,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setEchoMode(QLineEdit.EchoMode.Password)
        self.setFixedHeight(height)
        if placeholder:
            self.setPlaceholderText(placeholder)

        self._visible = False
        self._toggle_action = QAction(self)
        self._toggle_action.setIcon(make_eye_icon(False))
        self._toggle_action.setToolTip("Show password")
        self._toggle_action.triggered.connect(self._toggle_visibility)
        self.addAction(self._toggle_action, QLineEdit.ActionPosition.TrailingPosition)

    def set_password_visible(self, visible: bool) -> None:
        if self._visible == visible:
            return
        self._visible = visible
        self.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )
        self._toggle_action.setIcon(make_eye_icon(visible))
        self._toggle_action.setToolTip("Hide password" if visible else "Show password")
        self.visibility_changed.emit(visible)

    def _toggle_visibility(self) -> None:
        self.set_password_visible(not self._visible)

    def clear_and_hide(self) -> None:
        self.clear()
        self.set_password_visible(False)


class StrengthMeterWidget(QWidget):
    """Compact 4-segment password strength indicator (optionally hidden when empty)."""

    def __init__(
        self,
        hide_when_empty: bool = False,
        show_kdf_caption: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._hide_when_empty = hide_when_empty

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 2, 0, 0)
        root.setSpacing(4)

        seg_row = QHBoxLayout()
        seg_row.setContentsMargins(0, 0, 0, 0)
        seg_row.setSpacing(4)
        self._segments: list[QFrame] = []
        for _ in range(4):
            seg = QFrame()
            seg.setFixedHeight(4)
            seg.setStyleSheet(f"background-color: {BORDER_COLOR}; border-radius: 2px;")
            self._segments.append(seg)
            seg_row.addWidget(seg, 1)
        root.addLayout(seg_row)

        cap_row = QHBoxLayout()
        cap_row.setContentsMargins(0, 0, 0, 0)
        if show_kdf_caption:
            kdf_lbl = QLabel("Argon2id · 64 MiB · 3 iter")
            kdf_lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px;")
            cap_row.addWidget(kdf_lbl)
        cap_row.addStretch()
        self._status_lbl = QLabel("Weak · 0 bits")
        self._status_lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px; font-weight: 600;")
        cap_row.addWidget(self._status_lbl)
        root.addLayout(cap_row)

        self.update_password("")

    def update_password(self, password: str) -> None:
        if self._hide_when_empty and not password:
            self.setVisible(False)
            return
        self.setVisible(True)

        report = estimate_strength(password)
        active_count = STRENGTH_SCORES.get(report.label, 0) if password else 0
        color = strength_color(report.label) if password else BORDER_COLOR

        for idx, seg in enumerate(self._segments):
            bg = color if idx < active_count else BORDER_COLOR
            seg.setStyleSheet(f"background-color: {bg}; border-radius: 2px;")

        text_color = strength_color(report.label) if password else TEXT_MUTED
        self._status_lbl.setText(f"{report.label} · {report.entropy_bits:.0f} bits")
        self._status_lbl.setStyleSheet(
            f"color: {text_color}; font-size: 11px; font-weight: 600;"
        )


class ToggleSwitch(QAbstractButton):
    """Crisp pill-shaped crimson toggle switch painted with QPainter."""

    def __init__(self, checked: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(40, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self) -> QSize:
        return QSize(40, 22)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        if self.isChecked():
            painter.setPen(QPen(QColor(CRIMSON), 1.0))
            painter.setBrush(QColor(CRIMSON))
            thumb_x = self.width() - 19.0
        else:
            painter.setPen(QPen(QColor(BORDER_HOVER), 1.0))
            painter.setBrush(QColor(INPUT_BORDER))
            thumb_x = 3.0

        painter.drawRoundedRect(rect, 10.5, 10.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QRectF(thumb_x, 3.0, 16.0, 16.0))
        painter.end()


class StepperControl(QFrame):
    """Compact inline '− | value | +' stepper replacing clunky Qt QSpinBox arrows."""

    valueChanged = Signal(int)

    def __init__(
        self,
        minimum: int,
        maximum: int,
        step: int = 1,
        suffix: str = "",
        value: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("stepperFrame")
        self.setFixedHeight(32)
        self._min = minimum
        self._max = maximum
        self._step = step
        self._suffix = suffix
        self._value = max(minimum, min(maximum, value if value is not None else minimum))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)

        minus_btn = QPushButton("−")
        minus_btn.setObjectName("stepperBtn")
        minus_btn.setFixedSize(28, 26)
        minus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        minus_btn.clicked.connect(lambda: self.setValue(self._value - self._step))

        self._label = QLabel()
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setMinimumWidth(58)
        self._label.setStyleSheet(
            'font-family: "Cascadia Mono", "Consolas", monospace; '
            "font-size: 12px; font-weight: 600; color: #161212;"
        )

        plus_btn = QPushButton("+")
        plus_btn.setObjectName("stepperBtn")
        plus_btn.setFixedSize(28, 26)
        plus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        plus_btn.clicked.connect(lambda: self.setValue(self._value + self._step))

        layout.addWidget(minus_btn)
        layout.addWidget(self._label)
        layout.addWidget(plus_btn)
        self._update_label()

    def _update_label(self) -> None:
        self._label.setText(f"{self._value}{self._suffix}")

    def value(self) -> int:
        return self._value

    def setValue(self, val: int) -> None:
        clamped = max(self._min, min(self._max, int(val)))
        if clamped == self._value:
            return
        self._value = clamped
        self._update_label()
        self.valueChanged.emit(clamped)


class _HoverIconButton(QPushButton):
    """Flat icon button that swaps icon color cleanly on hover and active state."""

    def __init__(
        self,
        icon_kind: str,
        normal_color: str = TEXT_MUTED,
        hover_color: str = TEXT_PRIMARY,
        icon_size: int = 12,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._icon_kind = icon_kind
        self._normal_color = normal_color
        self._hover_color = hover_color
        self._active_color = CRIMSON
        self._active = False
        self._icon_size = icon_size
        self.setIconSize(QSize(icon_size, icon_size))
        self.setIcon(make_nav_icon(icon_kind, color=normal_color, size=icon_size))

    def set_icon_kind(self, icon_kind: str) -> None:
        self._icon_kind = icon_kind
        color = self._active_color if self._active else self._normal_color
        self.setIcon(make_nav_icon(icon_kind, color=color, size=self._icon_size))

    def set_active(self, active: bool, active_color: str = CRIMSON) -> None:
        self._active = active
        self._active_color = active_color
        color = self._active_color if self._active else self._normal_color
        self.setIcon(make_nav_icon(self._icon_kind, color=color, size=self._icon_size))

    def enterEvent(self, event) -> None:
        color = self._active_color if self._active else self._hover_color
        self.setIcon(make_nav_icon(self._icon_kind, color=color, size=self._icon_size))
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        color = self._active_color if self._active else self._normal_color
        self.setIcon(make_nav_icon(self._icon_kind, color=color, size=self._icon_size))
        super().leaveEvent(event)


HoverIconButton = _HoverIconButton


class WindowControls(QWidget):
    """Integrated frameless minimize / maximize / close buttons."""

    minimize_clicked = Signal()
    maximize_clicked = Signal()
    close_clicked = Signal()

    def __init__(
        self, include_maximize: bool = True, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        self._min_btn = _HoverIconButton("win_min", TEXT_MUTED, TEXT_PRIMARY, icon_size=12)
        self._min_btn.setObjectName("winCtrlBtn")
        self._min_btn.setFixedSize(32, 28)
        self._min_btn.setToolTip("Minimize")
        self._min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._min_btn.clicked.connect(self.minimize_clicked.emit)
        layout.addWidget(self._min_btn)

        self._max_btn: _HoverIconButton | None = None
        if include_maximize:
            self._max_btn = _HoverIconButton("win_max", TEXT_MUTED, TEXT_PRIMARY, icon_size=11)
            self._max_btn.setObjectName("winCtrlBtn")
            self._max_btn.setFixedSize(32, 28)
            self._max_btn.setToolTip("Maximize")
            self._max_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self._max_btn.clicked.connect(self.maximize_clicked.emit)
            layout.addWidget(self._max_btn)

        self._close_btn = _HoverIconButton("win_close", TEXT_MUTED, "#ffffff", icon_size=12)
        self._close_btn.setObjectName("winCloseBtn")
        self._close_btn.setFixedSize(32, 28)
        self._close_btn.setToolTip("Close")
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.clicked.connect(self.close_clicked.emit)
        layout.addWidget(self._close_btn)

    def set_maximized(self, is_maximized: bool) -> None:
        if self._max_btn is None:
            return
        self._max_btn.set_icon_kind("win_restore" if is_maximized else "win_max")
        self._max_btn.setToolTip("Restore" if is_maximized else "Maximize")


class DraggableFrame(QFrame):
    """Frame supporting native Qt 6 window drag and optional double-click maximize."""

    double_clicked_title = Signal()

    def __init__(
        self, allow_double_click_maximize: bool = False, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._allow_dbl = allow_double_click_maximize
        self._drag_offset = None

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            win = self.window()
            if win is not None:
                handle = win.windowHandle()
                if handle is not None and handle.startSystemMove():
                    event.accept()
                    return
                self._drag_offset = (
                    event.globalPosition().toPoint() - win.frameGeometry().topLeft()
                )
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            win = self.window()
            if win is not None:
                win.move(event.globalPosition().toPoint() - self._drag_offset)
                event.accept()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if self._allow_dbl and event.button() == Qt.MouseButton.LeftButton:
            self.double_clicked_title.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

