"""Design tokens and application-wide Qt Style Sheet for SENTINEL AI."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThemePalette:
    """Color tokens for the dark charcoal competitive analytics interface."""

    bg_canvas: str = "#0D0F14"
    bg_sidebar: str = "#11141C"
    bg_surface: str = "#151924"
    bg_surface_alt: str = "#1A1F2D"
    bg_input: str = "#0F1219"
    border_subtle: str = "#222838"
    border_strong: str = "#2E364D"
    accent_purple: str = "#8B5CF6"
    accent_purple_hover: str = "#9D74FF"
    accent_blue: str = "#38BDF8"
    accent_indigo: str = "#5B7CFA"
    text_primary: str = "#F1F5F9"
    text_secondary: str = "#94A3B8"
    text_muted: str = "#64748B"
    success: str = "#10B981"
    warning: str = "#F59E0B"
    danger: str = "#EF4444"


PALETTE = ThemePalette()


def build_stylesheet() -> str:
    """Return the complete dark-mode commercial QSS stylesheet."""
    p = PALETTE
    return f"""
    QMainWindow, QWidget#SentinelRoot {{
        background-color: {p.bg_canvas};
        color: {p.text_primary};
        font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", sans-serif;
        font-size: 13px;
    }}

    QWidget {{
        color: {p.text_primary};
        font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", sans-serif;
    }}

    QScrollArea {{
        background: transparent;
        border: none;
    }}

    QScrollArea > QWidget > QWidget {{
        background: transparent;
    }}

    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 4px 0;
    }}
    QScrollBar::handle:vertical {{
        background: #283044;
        border-radius: 4px;
        min-height: 28px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: #3A4562;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        height: 0px;
        background: transparent;
    }}

    QScrollBar:horizontal {{
        background: transparent;
        height: 8px;
        margin: 0 4px;
    }}
    QScrollBar::handle:horizontal {{
        background: #283044;
        border-radius: 4px;
        min-width: 28px;
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        width: 0px;
        background: transparent;
    }}

    /* Sidebar */
    QFrame#SidebarRail {{
        background-color: {p.bg_sidebar};
        border-right: 1px solid {p.border_subtle};
    }}

    QPushButton[navItem="true"] {{
        background-color: transparent;
        color: {p.text_secondary};
        border: 1px solid transparent;
        border-radius: 10px;
        padding: 10px 14px;
        text-align: left;
        font-size: 13px;
        font-weight: 500;
    }}
    QPushButton[navItem="true"]:hover {{
        background-color: rgba(255, 255, 255, 0.04);
        color: {p.text_primary};
    }}
    QPushButton[navItem="true"][active="true"] {{
        background-color: rgba(139, 92, 246, 0.14);
        border: 1px solid rgba(139, 92, 246, 0.38);
        color: {p.text_primary};
        font-weight: 600;
    }}

    /* Header Bar */
    QFrame#TopHeaderBar {{
        background-color: {p.bg_canvas};
        border-bottom: 1px solid {p.border_subtle};
    }}

    /* Cards & Surfaces */
    QFrame[card="true"] {{
        background-color: {p.bg_surface};
        border: 1px solid {p.border_subtle};
        border-radius: 14px;
    }}
    QFrame[card="true"][interactive="true"]:hover {{
        background-color: {p.bg_surface_alt};
        border: 1px solid {p.border_strong};
    }}
    QFrame[cardSubtle="true"] {{
        background-color: {p.bg_input};
        border: 1px solid {p.border_subtle};
        border-radius: 10px;
    }}

    /* Typography helpers */
    QLabel[role="pageTitle"] {{
        font-size: 22px;
        font-weight: 700;
        color: {p.text_primary};
    }}
    QLabel[role="sectionTitle"] {{
        font-size: 15px;
        font-weight: 600;
        color: {p.text_primary};
    }}
    QLabel[role="subtitle"] {{
        font-size: 12.5px;
        color: {p.text_secondary};
    }}
    QLabel[role="muted"] {{
        font-size: 12px;
        color: {p.text_muted};
    }}
    QLabel[role="kpiValue"] {{
        font-size: 26px;
        font-weight: 700;
        color: {p.text_primary};
    }}
    QLabel[role="timerReadout"] {{
        font-family: "Cascadia Mono", "Consolas", monospace;
        font-size: 38px;
        font-weight: 700;
        color: {p.text_primary};
    }}

    /* Buttons */
    QPushButton {{
        background-color: {p.bg_surface_alt};
        color: {p.text_primary};
        border: 1px solid {p.border_strong};
        border-radius: 9px;
        padding: 8px 15px;
        font-size: 13px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background-color: #22283A;
        border-color: #3B4664;
    }}
    QPushButton:pressed {{
        background-color: #181D2B;
    }}
    QPushButton:disabled {{
        background-color: #12151E;
        color: #4D5870;
        border-color: #1C2130;
    }}
    QPushButton:focus {{
        border: 1px solid {p.accent_blue};
    }}

    QPushButton[variant="primary"] {{
        background: qlineargradient(
            x1:0, y1:0, x2:1, y2:0,
            stop:0 {p.accent_purple}, stop:1 {p.accent_indigo}
        );
        border: 1px solid rgba(157, 116, 255, 0.55);
        color: #FFFFFF;
    }}
    QPushButton[variant="primary"]:hover {{
        background: qlineargradient(
            x1:0, y1:0, x2:1, y2:0,
            stop:0 {p.accent_purple_hover}, stop:1 #6E8BFF
        );
    }}
    QPushButton[variant="primary"]:disabled {{
        background: #23213A;
        border-color: #2E2B48;
        color: #6B6A88;
    }}

    QPushButton[variant="danger"] {{
        background-color: rgba(239, 68, 68, 0.16);
        border: 1px solid rgba(239, 68, 68, 0.55);
        color: #FCA5A5;
    }}
    QPushButton[variant="danger"]:hover {{
        background-color: rgba(239, 68, 68, 0.28);
        color: #FFFFFF;
    }}

    QPushButton[variant="ghost"] {{
        background-color: transparent;
        border: 1px solid transparent;
        color: {p.text_secondary};
        padding: 6px 10px;
    }}
    QPushButton[variant="ghost"]:hover {{
        background-color: rgba(255, 255, 255, 0.05);
        color: {p.text_primary};
    }}

    /* Inputs */
    QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        background-color: {p.bg_input};
        color: {p.text_primary};
        border: 1px solid {p.border_strong};
        border-radius: 9px;
        padding: 8px 12px;
        selection-background-color: {p.accent_purple};
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus,
    QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border: 1px solid {p.accent_purple};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 26px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {p.bg_surface};
        color: {p.text_primary};
        border: 1px solid {p.border_strong};
        selection-background-color: rgba(139, 92, 246, 0.28);
        outline: 0;
    }}

    /* Lists & Tooltips */
    QListWidget {{
        background-color: {p.bg_input};
        color: {p.text_primary};
        border: 1px solid {p.border_subtle};
        border-radius: 10px;
        padding: 4px;
        outline: 0;
    }}
    QListWidget::item {{
        padding: 8px 10px;
        border-radius: 7px;
        color: {p.text_secondary};
    }}
    QListWidget::item:hover {{
        background-color: rgba(255, 255, 255, 0.04);
        color: {p.text_primary};
    }}
    QListWidget::item:selected {{
        background-color: rgba(139, 92, 246, 0.22);
        color: #F3E8FF;
        font-weight: 600;
    }}
    QToolTip {{
        background-color: {p.bg_surface_alt};
        color: {p.text_primary};
        border: 1px solid {p.border_strong};
        border-radius: 6px;
        padding: 6px 10px;
        font-size: 12px;
    }}
    QTabBar::tab:focus, QSlider:focus {{
        outline: none;
        border-bottom: 2px solid {p.accent_blue};
    }}

    /* Checkboxes & Sliders */
    QCheckBox {{
        spacing: 9px;
        color: {p.text_primary};
    }}
    QCheckBox::indicator {{
        width: 18px;
        height: 18px;
        border-radius: 5px;
        border: 1px solid {p.border_strong};
        background-color: {p.bg_input};
    }}
    QCheckBox::indicator:checked {{
        background-color: {p.accent_purple};
        border-color: {p.accent_purple};
    }}

    QSlider::groove:horizontal {{
        height: 6px;
        background: #232A3B;
        border-radius: 3px;
    }}
    QSlider::sub-page:horizontal {{
        background: qlineargradient(
            x1:0, y1:0, x2:1, y2:0, stop:0 {p.accent_purple}, stop:1 {p.accent_blue}
        );
        border-radius: 3px;
    }}
    QSlider::handle:horizontal {{
        background: #FFFFFF;
        border: 2px solid {p.accent_purple};
        width: 16px;
        height: 16px;
        margin: -6px 0;
        border-radius: 9px;
    }}

    /* Tabs */
    QTabWidget::pane {{
        border: 1px solid {p.border_subtle};
        border-radius: 12px;
        background-color: {p.bg_surface};
        top: -1px;
    }}
    QTabBar::tab {{
        background: transparent;
        color: {p.text_secondary};
        padding: 9px 16px;
        margin-right: 4px;
        border-bottom: 2px solid transparent;
        font-weight: 600;
    }}
    QTabBar::tab:hover {{
        color: {p.text_primary};
    }}
    QTabBar::tab:selected {{
        color: {p.text_primary};
        border-bottom: 2px solid {p.accent_purple};
    }}

    /* Tables */
    QTableWidget {{
        background-color: {p.bg_surface};
        alternate-background-color: #131722;
        gridline-color: {p.border_subtle};
        border: 1px solid {p.border_subtle};
        border-radius: 12px;
        selection-background-color: rgba(139, 92, 246, 0.22);
        selection-color: {p.text_primary};
        outline: 0;
    }}
    QHeaderView::section {{
        background-color: #11151F;
        color: {p.text_secondary};
        border: none;
        border-bottom: 1px solid {p.border_subtle};
        padding: 10px 12px;
        font-size: 12px;
        font-weight: 600;
        text-align: left;
    }}
    QTableWidget::item {{
        padding: 8px 12px;
        border-bottom: 1px solid #1C2130;
    }}

    /* Progress Bar */
    QProgressBar {{
        background-color: #1E2433;
        border: none;
        border-radius: 4px;
        height: 8px;
        text-align: center;
    }}
    QProgressBar::chunk {{
        background: qlineargradient(
            x1:0, y1:0, x2:1, y2:0, stop:0 {p.accent_purple}, stop:1 {p.accent_blue}
        );
        border-radius: 4px;
    }}
    """
