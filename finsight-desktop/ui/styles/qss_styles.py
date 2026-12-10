"""
QSS Stylesheets for FinSight Desktop App (Dark & Light Themes)
"""

DARK_THEME_QSS = """
/* Global Window & Typography */
QWidget {
    background-color: #090d16;
    color: #f3f4f6;
    font-family: 'Segoe UI', 'SF Pro Text', system-ui, sans-serif;
    font-size: 13px;
}

/* Scrollbars */
QScrollBar:vertical {
    border: none;
    background: #111827;
    width: 8px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #374151;
    border-radius: 4px;
    min-height: 20px;
}
QScrollBar::handle:vertical:hover {
    background: #4b5563;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

/* Sidebar Styling */
#SidebarFrame {
    background-color: #0f172a;
    border-right: 1px solid #1e293b;
}

#SidebarTitle {
    font-size: 18px;
    font-weight: bold;
    color: #10b981;
    padding: 15px;
}

QPushButton.nav-btn {
    background-color: transparent;
    color: #94a3b8;
    border: none;
    text-align: left;
    padding: 12px 20px;
    font-size: 14px;
    font-weight: 500;
    border-radius: 8px;
    margin: 2px 10px;
}

QPushButton.nav-btn:hover {
    background-color: #1e293b;
    color: #f8fafc;
}

QPushButton.nav-btn:checked, QPushButton.nav-btn.active {
    background-color: rgba(16, 185, 129, 0.15);
    color: #10b981;
    font-weight: bold;
}

/* Navbar Frame */
#NavbarFrame {
    background-color: #0f172a;
    border-bottom: 1px solid #1e293b;
    padding: 8px 20px;
}

/* Cards & Content Containers */
.card-panel {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 12px;
    padding: 12px;
}

.card-panel QLabel {
    background: transparent;
}

.stock-card {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 12px;
    padding: 14px;
}
.stock-card:hover {
    border-color: #10b981;
    background-color: #24334a;
}

/* Buttons */
QPushButton.btn-primary {
    background-color: #10b981;
    color: #ffffff;
    border: none;
    padding: 8px 18px;
    border-radius: 8px;
    font-weight: 600;
    min-height: 20px;
}
QPushButton.btn-primary:hover {
    background-color: #059669;
}

QPushButton.btn-danger {
    background-color: #ef4444;
    color: #ffffff;
    border: none;
    padding: 8px 18px;
    border-radius: 8px;
    font-weight: 600;
    min-height: 20px;
}
QPushButton.btn-danger:hover {
    background-color: #dc2626;
}

/* Compact buttons and transparent containers used inside table cells (Sell / Details / Delete).
   These must beat the global QWidget background and btn-primary/btn-danger/btn-secondary
   padding rules, otherwise cells get black boxes and button text clips. */
QTableWidget QWidget {
    background: transparent;
}
QTableWidget QPushButton,
QTableWidget QPushButton.btn-primary,
QTableWidget QPushButton.btn-danger,
QTableWidget QPushButton.btn-secondary {
    padding: 3px 12px;
    border-radius: 6px;
    font-size: 11px;
    font-weight: 600;
    min-height: 24px;
    max-height: 28px;
}

QPushButton.btn-secondary {
    background-color: #334155;
    color: #f8fafc;
    border: none;
    padding: 8px 18px;
    border-radius: 8px;
    font-weight: 500;
    min-height: 20px;
}
QPushButton.btn-secondary:hover {
    background-color: #475569;
}

/* Input Controls */
QLineEdit, QComboBox, QTextEdit, QSpinBox, QDoubleSpinBox {
    background-color: #0f172a;
    border: 1px solid #334155;
    border-radius: 8px;
    color: #f8fafc;
    padding: 7px 12px;
    font-size: 13px;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    min-height: 22px;
}
QLineEdit:focus, QComboBox:focus, QTextEdit:focus {
    border-color: #10b981;
}

/* Tabs */
QTabWidget::pane {
    border: 1px solid #1e293b;
    border-radius: 10px;
    background-color: #090d16;
    padding: 8px;
}
QTabBar::tab {
    background-color: #0f172a;
    color: #94a3b8;
    border: 1px solid #1e293b;
    padding: 9px 18px;
    margin-right: 6px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #1e293b;
    color: #10b981;
    border-bottom-color: #1e293b;
}

/* Tables */
QTableWidget {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 8px;
    gridline-color: #334155;
    color: #f8fafc;
}
QHeaderView::section {
    background-color: #0f172a;
    color: #94a3b8;
    padding: 10px;
    font-weight: 600;
    border: none;
    border-bottom: 1px solid #334155;
}
QTableWidget::item {
    padding: 10px;
}
QTableWidget::item:selected {
    background-color: rgba(16, 185, 129, 0.2);
    color: #10b981;
}

/* Headers & Labels */
QLabel.page-title {
    font-size: 24px;
    font-weight: bold;
    color: #f8fafc;
}

QLabel.stat-value {
    font-size: 22px;
    font-weight: bold;
    color: #10b981;
}

QLabel.positive {
    color: #10b981;
    font-weight: 600;
}
QLabel.negative {
    color: #ef4444;
    font-weight: 600;
}
"""

LIGHT_THEME_QSS = """
/* Global Window & Typography */
QWidget {
    background-color: #f8fafc;
    color: #0f172a;
    font-family: 'Segoe UI', 'SF Pro Text', system-ui, sans-serif;
    font-size: 13px;
}

/* Sidebar Styling */
#SidebarFrame {
    background-color: #ffffff;
    border-right: 1px solid #e2e8f0;
}

#SidebarTitle {
    font-size: 18px;
    font-weight: bold;
    color: #059669;
    padding: 15px;
}

QPushButton.nav-btn {
    background-color: transparent;
    color: #64748b;
    border: none;
    text-align: left;
    padding: 12px 20px;
    font-size: 14px;
    font-weight: 500;
    border-radius: 8px;
    margin: 2px 10px;
}

QPushButton.nav-btn:hover {
    background-color: #f1f5f9;
    color: #0f172a;
}

QPushButton.nav-btn:checked, QPushButton.nav-btn.active {
    background-color: #d1fae5;
    color: #059669;
    font-weight: bold;
}

/* Navbar Frame */
#NavbarFrame {
    background-color: #ffffff;
    border-bottom: 1px solid #e2e8f0;
    padding: 8px 20px;
}

/* Cards & Content Containers */
.card-panel {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
    padding: 12px;
}

.card-panel QLabel {
    background: transparent;
}

.stock-card {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
    padding: 14px;
}
.stock-card:hover {
    border-color: #10b981;
    background-color: #f0fdf4;
}

/* Buttons */
QPushButton.btn-primary {
    background-color: #10b981;
    color: #ffffff;
    border: none;
    padding: 8px 18px;
    border-radius: 8px;
    font-weight: 600;
    min-height: 20px;
}
QPushButton.btn-primary:hover {
    background-color: #059669;
}

QPushButton.btn-danger {
    background-color: #ef4444;
    color: #ffffff;
    border: none;
    padding: 8px 18px;
    border-radius: 8px;
    font-weight: 600;
    min-height: 20px;
}
QPushButton.btn-danger:hover {
    background-color: #dc2626;
}

/* Compact buttons and transparent containers used inside table cells (Sell / Details / Delete).
   These must beat the global QWidget background and btn-primary/btn-danger/btn-secondary
   padding rules, otherwise cells get black boxes and button text clips. */
QTableWidget QWidget {
    background: transparent;
}
QTableWidget QPushButton,
QTableWidget QPushButton.btn-primary,
QTableWidget QPushButton.btn-danger,
QTableWidget QPushButton.btn-secondary {
    padding: 3px 12px;
    border-radius: 6px;
    font-size: 11px;
    font-weight: 600;
    min-height: 24px;
    max-height: 28px;
}

QPushButton.btn-secondary {
    background-color: #e2e8f0;
    color: #0f172a;
    border: none;
    padding: 10px 18px;
    border-radius: 8px;
    font-weight: 500;
}
QPushButton.btn-secondary:hover {
    background-color: #cbd5e1;
}

/* Input Controls */
QLineEdit, QComboBox, QTextEdit, QSpinBox, QDoubleSpinBox {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    color: #0f172a;
    padding: 7px 12px;
    font-size: 13px;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    min-height: 22px;
}
QLineEdit:focus, QComboBox:focus, QTextEdit:focus {
    border-color: #10b981;
}

/* Tabs */
QTabWidget::pane {
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    background-color: #f8fafc;
    padding: 8px;
}
QTabBar::tab {
    background-color: #f1f5f9;
    color: #64748b;
    border: 1px solid #e2e8f0;
    padding: 9px 18px;
    margin-right: 6px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #ffffff;
    color: #059669;
    border-bottom-color: #ffffff;
}

/* Tables */
QTableWidget {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    gridline-color: #f1f5f9;
    color: #0f172a;
}
QHeaderView::section {
    background-color: #f8fafc;
    color: #475569;
    padding: 10px;
    font-weight: 600;
    border: none;
    border-bottom: 1px solid #e2e8f0;
}

/* Headers & Labels */
QLabel.page-title {
    font-size: 24px;
    font-weight: bold;
    color: #0f172a;
}

QLabel.stat-value {
    font-size: 22px;
    font-weight: bold;
    color: #059669;
}

QLabel.positive {
    color: #059669;
    font-weight: 600;
}
QLabel.negative {
    color: #dc2626;
    font-weight: 600;
}
"""

# Auth screen rules are appended last so they win over the base widget styles
DARK_THEME_QSS = DARK_THEME_QSS + '\n/* ---------------- Authentication screen (dark) ---------------- */\nQWidget#AuthBrand {\n    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0b1220, stop:1 #13253f);\n}\nQLabel#AuthBrandLogo { background: transparent; font-size: 40px; }\nQLabel#AuthBrandTitle { background: transparent; color: #f8fafc; font-size: 34px; font-weight: 800; }\nQLabel#AuthBrandTag { background: transparent; color: #94a3b8; font-size: 14px; }\nQLabel#AuthFeature { background: transparent; color: #cbd5e1; font-size: 12px; }\nQLabel#AuthBrandFooter { background: transparent; color: #64748b; font-size: 11px; }\nQFrame#AuthCard {\n    background-color: #0f172a;\n    border: 1px solid #1e293b;\n    border-radius: 16px;\n}\nQLabel#AuthTitle { background: transparent; color: #f8fafc; font-size: 22px; font-weight: 700; }\nQLabel#AuthSub { background: transparent; color: #94a3b8; font-size: 12px; }\nQLabel#AuthCaption { background: transparent; color: #cbd5e1; font-size: 12px; font-weight: 600; }\nQLabel#AuthNote { background: transparent; color: #64748b; font-size: 11px; }\nQLineEdit#AuthInput {\n    background-color: #0b1220;\n    border: 1px solid #24314a;\n    border-radius: 10px;\n    padding: 8px 12px;\n    color: #e2e8f0;\n    font-size: 14px;\n}\nQLineEdit#AuthInput:focus { border: 1px solid #10b981; }\nQPushButton#AuthLink {\n    background: transparent;\n    border: none;\n    color: #10b981;\n    font-size: 12px;\n    padding: 2px;\n}\nQPushButton#AuthLink:hover { color: #34d399; }\n'
LIGHT_THEME_QSS = LIGHT_THEME_QSS + '\n/* ---------------- Authentication screen (light) ---------------- */\nQWidget#AuthBrand {\n    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0f766e, stop:1 #134e4a);\n}\nQLabel#AuthBrandLogo { background: transparent; font-size: 40px; }\nQLabel#AuthBrandTitle { background: transparent; color: #f8fafc; font-size: 34px; font-weight: 800; }\nQLabel#AuthBrandTag { background: transparent; color: #d1fae5; font-size: 14px; }\nQLabel#AuthFeature { background: transparent; color: #ecfdf5; font-size: 12px; }\nQLabel#AuthBrandFooter { background: transparent; color: #a7f3d0; font-size: 11px; }\nQFrame#AuthCard {\n    background-color: #ffffff;\n    border: 1px solid #e2e8f0;\n    border-radius: 16px;\n}\nQLabel#AuthTitle { background: transparent; color: #0f172a; font-size: 22px; font-weight: 700; }\nQLabel#AuthSub { background: transparent; color: #64748b; font-size: 12px; }\nQLabel#AuthCaption { background: transparent; color: #334155; font-size: 12px; font-weight: 600; }\nQLabel#AuthNote { background: transparent; color: #94a3b8; font-size: 11px; }\nQLineEdit#AuthInput {\n    background-color: #f8fafc;\n    border: 1px solid #cbd5e1;\n    border-radius: 10px;\n    padding: 8px 12px;\n    color: #0f172a;\n    font-size: 14px;\n}\nQLineEdit#AuthInput:focus { border: 1px solid #0f766e; }\nQPushButton#AuthLink {\n    background: transparent;\n    border: none;\n    color: #0f766e;\n    font-size: 12px;\n    padding: 2px;\n}\nQPushButton#AuthLink:hover { color: #0d9488; }\n'
