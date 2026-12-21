"""OBSIDIAN GLASS design tokens, glass materials, typography, and Qt Style Sheet."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThemePalette:
    """Centralized OBSIDIAN GLASS color and material tokens."""

    # Primary obsidian & midnight backgrounds
    bg_canvas: str = "#090B12"
    bg_midnight: str = "#0D1120"
    bg_secondary: str = "#111625"
    bg_sidebar: str = "rgba(13, 17, 32, 0.90)"
    bg_surface: str = "rgba(17, 22, 37, 0.80)"
    bg_surface_alt: str = "rgba(25, 32, 54, 0.72)"
    bg_card_elevated: str = "rgba(30, 38, 64, 0.78)"
    bg_input: str = "rgba(9, 12, 20, 0.88)"
    bg_modal: str = "rgba(14, 18, 32, 0.96)"

    # Specular hairlines & glass borders
    border_subtle: str = "rgba(255, 255, 255, 0.08)"
    border_strong: str = "rgba(255, 255, 255, 0.14)"
    border_highlight: str = "rgba(255, 255, 255, 0.18)"
    border_violet: str = "rgba(147, 102, 255, 0.48)"
    border_blue: str = "rgba(101, 217, 255, 0.45)"

    # Controlled futuristic accents
    accent_purple: str = "#9366FF"
    accent_purple_hover: str = "#A57EFF"
    accent_lavender: str = "#B49AFF"
    accent_blue: str = "#65D9FF"
    accent_cyan: str = "#55D7D0"
    accent_indigo: str = "#5B7CFA"

    # Typography hierarchy
    text_primary: str = "#F1F5F9"
    text_secondary: str = "#A5B4CB"
    text_muted: str = "#6B7B94"

    # Status tones
    success: str = "#10B981"
    warning: str = "#F59E0B"
    danger: str = "#EF4444"
    neutral: str = "#64748B"


PALETTE = ThemePalette()


def build_stylesheet(*, reduced_motion: bool = False) -> str:
    """Generate the complete OBSIDIAN GLASS stylesheet from centralized tokens."""
    _ = reduced_motion
    p = PALETTE
    return f"""
    QMainWindow, QWidget#SentinelRoot {{
        background: qlineargradient(
            x1: 0, y1: 0, x2: 1, y2: 1,
            stop: 0 {p.bg_canvas},
            stop: 0.55 {p.bg_midnight},
            stop: 1 #0A0E19
        );
        color: {p.text_primary};
        font-family: "Inter", "Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif;
        font-size: 13px;
    }}

    QWidget#WindowShell {{
        background: qlineargradient(
            x1: 0, y1: 0, x2: 1, y2: 1,
            stop: 0 {p.bg_canvas},
            stop: 0.55 {p.bg_midnight},
            stop: 1 #0B101D
        );
        border: 1px solid rgba(255, 255, 255, 0.10);
        border-radius: 12px;
    }}
    QWidget#WindowShell[maximized="true"] {{
        border: none;
        border-radius: 0px;
    }}

    QWidget {{
        color: {p.text_primary};
        font-family: "Inter", "Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif;
    }}

    QDialog, QMessageBox {{
        background-color: {p.bg_modal};
        color: {p.text_primary};
        border: 1px solid {p.border_strong};
    }}

    QScrollArea, QScrollArea > QWidget > QWidget {{
        background-color: transparent;
        border: none;
    }}

    /* Custom Frameless Title Bar */
    QFrame#CustomTitleBar {{
        background: qlineargradient(
            x1: 0, y1: 0, x2: 1, y2: 0,
            stop: 0 rgba(13, 17, 32, 0.94),
            stop: 0.5 rgba(18, 24, 44, 0.90),
            stop: 1 rgba(13, 17, 32, 0.94)
        );
        border-bottom: 1px solid rgba(255, 255, 255, 0.08);
        border-top-left-radius: 12px;
        border-top-right-radius: 12px;
    }}
    QFrame#CustomTitleBar[maximized="true"] {{
        border-top-left-radius: 0px;
        border-top-right-radius: 0px;
    }}

    QPushButton[titleAction="true"] {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 7px;
        padding: 0px;
        min-width: 34px;
        max-width: 34px;
        min-height: 28px;
        max-height: 28px;
    }}
    QPushButton[titleAction="true"]:hover {{
        background-color: rgba(255, 255, 255, 0.09);
        border-color: rgba(255, 255, 255, 0.12);
    }}
    QPushButton[titleAction="true"]:pressed {{
        background-color: rgba(255, 255, 255, 0.05);
    }}
    QPushButton[titleClose="true"] {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 7px;
        padding: 0px;
        min-width: 36px;
        max-width: 36px;
        min-height: 28px;
        max-height: 28px;
    }}
    QPushButton[titleClose="true"]:hover {{
        background-color: rgba(239, 68, 68, 0.85);
        border-color: rgba(252, 165, 165, 0.5);
    }}
    QPushButton[titleClose="true"]:pressed {{
        background-color: #DC2626;
    }}

    /* Glass Sidebar Rail */
    QFrame#SidebarRail {{
        background: qlineargradient(
            x1: 0, y1: 0, x2: 0, y2: 1,
            stop: 0 rgba(13, 17, 32, 0.94),
            stop: 1 rgba(9, 11, 18, 0.96)
        );
        border-right: 1px solid {p.border_subtle};
    }}

    QPushButton[navItem="true"] {{
        text-align: left;
        padding: 9px 12px;
        border-radius: 10px;
        border: 1px solid transparent;
        background-color: transparent;
        color: {p.text_secondary};
        font-size: 13px;
        font-weight: 500;
    }}
    QPushButton[navItem="true"]:hover {{
        background-color: rgba(255, 255, 255, 0.05);
        border-color: rgba(255, 255, 255, 0.07);
        color: {p.text_primary};
    }}
    QPushButton[navItem="true"][active="true"] {{
        background: qlineargradient(
            x1: 0, y1: 0, x2: 1, y2: 0,
            stop: 0 rgba(147, 102, 255, 0.24),
            stop: 1 rgba(101, 217, 255, 0.08)
        );
        border: 1px solid rgba(180, 154, 255, 0.34);
        border-left: 3px solid {p.accent_purple};
        color: #FFFFFF;
        font-weight: 600;
    }}
    QPushButton[navItem="true"]:focus {{
        border: 1px solid {p.accent_blue};
    }}

    /* Workspace Header Bar */
    QFrame#TopHeaderBar {{
        background-color: rgba(13, 17, 32, 0.52);
        border-bottom: 1px solid {p.border_subtle};
    }}

    /* Glass Material Surfaces */
    QFrame[material="card"], QFrame[card="true"] {{
        background: qlineargradient(
            x1: 0, y1: 0, x2: 0, y2: 1,
            stop: 0 rgba(23, 29, 49, 0.78),
            stop: 1 rgba(15, 20, 34, 0.84)
        );
        border: 1px solid {p.border_subtle};
        border-top: 1px solid rgba(255, 255, 255, 0.13);
        border-radius: 14px;
    }}
    QFrame[material="card-elevated"] {{
        background: qlineargradient(
            x1: 0, y1: 0, x2: 1, y2: 1,
            stop: 0 rgba(33, 41, 70, 0.80),
            stop: 1 rgba(18, 24, 42, 0.88)
        );
        border: 1px solid rgba(180, 154, 255, 0.24);
        border-top: 1px solid rgba(255, 255, 255, 0.18);
        border-radius: 14px;
    }}
    QFrame[material="panel"], QFrame[cardSubtle="true"] {{
        background-color: rgba(15, 20, 34, 0.68);
        border: 1px solid rgba(255, 255, 255, 0.07);
        border-radius: 11px;
    }}
    QFrame[cardInteractive="true"]:hover {{
        border: 1px solid rgba(180, 154, 255, 0.34);
        background-color: rgba(25, 32, 54, 0.84);
    }}

    /* Hero Card */
    QFrame#HeroCard {{
        background: qlineargradient(
            x1: 0, y1: 0, x2: 1, y2: 1,
            stop: 0 rgba(147, 102, 255, 0.20),
            stop: 0.45 rgba(20, 26, 46, 0.88),
            stop: 1 rgba(101, 217, 255, 0.12)
        );
        border: 1px solid rgba(180, 154, 255, 0.26);
        border-top: 1px solid rgba(255, 255, 255, 0.18);
        border-radius: 16px;
    }}

    /* Typography Hierarchy */
    QLabel[role="pageTitle"] {{
        font-size: 20px;
        font-weight: 600;
        color: {p.text_primary};
        letter-spacing: -0.2px;
    }}
    QLabel[role="sectionTitle"] {{
        font-size: 14.5px;
        font-weight: 600;
        color: {p.text_primary};
    }}
    QLabel[role="subtitle"] {{
        font-size: 12.5px;
        font-weight: 400;
        color: {p.text_secondary};
    }}
    QLabel[role="muted"] {{
        font-size: 11.5px;
        font-weight: 400;
        color: {p.text_muted};
    }}
    QLabel[role="kpiValue"] {{
        font-size: 22px;
        font-weight: 700;
        color: {p.text_primary};
        letter-spacing: -0.3px;
    }}
    QLabel[role="timerReadout"] {{
        font-family: "Cascadia Mono", "Consolas", monospace;
        font-size: 28px;
        font-weight: 700;
        color: {p.text_primary};
    }}

    /* Interactive Glass Buttons */
    QPushButton {{
        background-color: rgba(28, 35, 58, 0.72);
        color: {p.text_primary};
        border: 1px solid rgba(255, 255, 255, 0.12);
        border-top: 1px solid rgba(255, 255, 255, 0.18);
        border-radius: 9px;
        padding: 7px 14px;
        font-size: 12.5px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: rgba(40, 49, 80, 0.85);
        border-color: rgba(180, 154, 255, 0.34);
    }}
    QPushButton:pressed {{
        background-color: rgba(22, 28, 46, 0.90);
    }}
    QPushButton:disabled {{
        background-color: rgba(16, 20, 32, 0.45);
        color: #536079;
        border-color: rgba(255, 255, 255, 0.04);
    }}
    QPushButton:focus {{
        border: 1px solid {p.accent_blue};
    }}

    QPushButton[variant="primary"] {{
        background: qlineargradient(
            x1: 0, y1: 0, x2: 1, y2: 1,
            stop: 0 {p.accent_purple},
            stop: 1 #6D5BFF
        );
        color: #FFFFFF;
        border: 1px solid rgba(180, 154, 255, 0.65);
        border-top: 1px solid rgba(255, 255, 255, 0.35);
        font-weight: 600;
    }}
    QPushButton[variant="primary"]:hover {{
        background: qlineargradient(
            x1: 0, y1: 0, x2: 1, y2: 1,
            stop: 0 {p.accent_purple_hover},
            stop: 1 #7C6CFF
        );
    }}
    QPushButton[variant="primary"]:disabled {{
        background: rgba(147, 102, 255, 0.22);
        color: rgba(255, 255, 255, 0.45);
        border-color: rgba(147, 102, 255, 0.20);
    }}

    QPushButton[variant="danger"] {{
        background-color: rgba(239, 68, 68, 0.14);
        color: #FCA5A5;
        border: 1px solid rgba(239, 68, 68, 0.38);
    }}
    QPushButton[variant="danger"]:hover {{
        background-color: rgba(239, 68, 68, 0.26);
        border-color: rgba(248, 113, 113, 0.65);
    }}

    /* Inputs */
    QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        background-color: {p.bg_input};
        color: {p.text_primary};
        border: 1px solid {p.border_subtle};
        border-radius: 9px;
        padding: 6px 10px;
        min-height: 20px;
        selection-background-color: {p.accent_purple};
    }}
    QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{
        border-color: rgba(255, 255, 255, 0.16);
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus,
    QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border: 1px solid {p.accent_blue};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 24px;
    }}
    QComboBox QAbstractItemView {{
        background-color: #101524;
        color: {p.text_primary};
        border: 1px solid {p.border_strong};
        border-radius: 8px;
        padding: 4px;
        selection-background-color: rgba(147, 102, 255, 0.28);
        outline: 0;
    }}

    /* Lists & Popover Tooltips */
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
        border-radius: 8px;
        color: {p.text_secondary};
    }}
    QListWidget::item:hover {{
        background-color: rgba(255, 255, 255, 0.05);
        color: {p.text_primary};
    }}
    QListWidget::item:selected {{
        background-color: rgba(147, 102, 255, 0.24);
        color: #FFFFFF;
        font-weight: 600;
    }}
    QToolTip {{
        background-color: rgba(15, 20, 36, 0.96);
        color: {p.text_primary};
        border: 1px solid rgba(180, 154, 255, 0.30);
        border-radius: 8px;
        padding: 6px 10px;
        font-size: 12px;
    }}

    /* Checkboxes & Glass Sliders */
    QCheckBox {{
        spacing: 9px;
        color: {p.text_primary};
    }}
    QCheckBox::indicator {{
        width: 17px;
        height: 17px;
        border-radius: 5px;
        border: 1px solid {p.border_strong};
        background-color: {p.bg_input};
    }}
    QCheckBox::indicator:checked {{
        background-color: {p.accent_purple};
        border-color: {p.accent_lavender};
    }}
    QCheckBox:focus, QTabBar::tab:focus, QSlider:focus {{
        outline: none;
        border-bottom: 2px solid {p.accent_blue};
    }}

    QSlider::groove:horizontal {{
        height: 5px;
        background: rgba(255, 255, 255, 0.09);
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: qlineargradient(
            x1: 0, y1: 0, x2: 1, y2: 0,
            stop: 0 {p.accent_purple},
            stop: 1 {p.accent_blue}
        );
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        width: 14px;
        height: 14px;
        margin: -5px 0;
        border-radius: 7px;
        background: #FFFFFF;
        border: 2px solid {p.accent_purple};
    }}

    /* Tables */
    QTableWidget {{
        background-color: rgba(11, 14, 24, 0.72);
        alternate-background-color: rgba(20, 26, 44, 0.45);
        gridline-color: rgba(255, 255, 255, 0.05);
        border: 1px solid {p.border_subtle};
        border-radius: 11px;
        selection-background-color: rgba(147, 102, 255, 0.22);
    }}
    QTableWidget::item {{
        padding: 7px 10px;
    }}
    QHeaderView::section {{
        background-color: rgba(15, 20, 34, 0.90);
        color: {p.text_secondary};
        border: none;
        border-bottom: 1px solid {p.border_subtle};
        padding: 8px 10px;
        font-size: 11.5px;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.4px;
    }}

    /* Tabs */
    QTabWidget::pane {{
        border: 1px solid {p.border_subtle};
        border-radius: 12px;
        background-color: rgba(15, 20, 34, 0.72);
        top: -1px;
    }}
    QTabBar::tab {{
        background-color: transparent;
        color: {p.text_secondary};
        padding: 8px 14px;
        margin-right: 4px;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        font-weight: 500;
    }}
    QTabBar::tab:hover {{
        color: {p.text_primary};
        background-color: rgba(255, 255, 255, 0.04);
    }}
    QTabBar::tab:selected {{
        color: #FFFFFF;
        background-color: rgba(147, 102, 255, 0.16);
        border-bottom: 2px solid {p.accent_blue};
        font-weight: 600;
    }}

    /* Progress Bar */
    QProgressBar {{
        background-color: rgba(255, 255, 255, 0.06);
        border: 1px solid {p.border_subtle};
        border-radius: 5px;
        text-align: center;
        color: {p.text_primary};
        font-size: 11px;
        min-height: 7px;
    }}
    QProgressBar::chunk {{
        border-radius: 4px;
        background: qlineargradient(
            x1: 0, y1: 0, x2: 1, y2: 0,
            stop: 0 {p.accent_purple},
            stop: 1 {p.accent_blue}
        );
    }}

    /* Minimal Glass Scrollbars */
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 4px 2px 4px 2px;
    }}
    QScrollBar::handle:vertical {{
        background: rgba(255, 255, 255, 0.14);
        border-radius: 4px;
        min-height: 28px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: rgba(180, 154, 255, 0.38);
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        height: 0px;
        background: none;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 8px;
        margin: 2px 4px 2px 4px;
    }}
    QScrollBar::handle:horizontal {{
        background: rgba(255, 255, 255, 0.14);
        border-radius: 4px;
        min-width: 28px;
    }}
    """
