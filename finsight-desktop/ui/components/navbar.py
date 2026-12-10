from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton
from PySide6.QtCore import Signal, Qt

from utils.money import fmt, get_currency

class Navbar(QFrame):
    theme_toggled = Signal(bool)  # True = Dark, False = Light
    logout_requested = Signal()
    login_requested = Signal()
    notifications_requested = Signal()
    currency_toggled = Signal(str)  # "USD" or "INR"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("NavbarFrame")
        self.setMinimumHeight(55)

        self.is_dark = True
        self.current_user = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(15, 5, 15, 5)

        # Page breadcrumb / title label
        self.view_title = QLabel("Dashboard", self)
        self.view_title.setStyleSheet("font-size: 16px; font-weight: bold;")
        layout.addWidget(self.view_title)

        layout.addStretch()

        # Net worth pill
        self.net_worth_label = QLabel("Net Worth: $100,000.00", self)
        self.net_worth_label.setStyleSheet(
            "background-color: rgba(16, 185, 129, 0.15); color: #10b981; "
            "padding: 6px 14px; border-radius: 16px; font-weight: 600;"
        )
        layout.addWidget(self.net_worth_label)

        # Currency toggle (stored values are USD, display can be INR)
        self.currency_btn = QPushButton("$ USD", self)
        self.currency_btn.setProperty("class", "btn-secondary")
        self.currency_btn.setCursor(Qt.PointingHandCursor)
        self.currency_btn.setToolTip("Switch display currency between USD and INR")
        self.currency_btn.clicked.connect(self._toggle_currency)
        layout.addWidget(self.currency_btn)

        # Notification bell
        self.bell_btn = QPushButton("🔔 0", self)
        self.bell_btn.setProperty("class", "btn-secondary")
        self.bell_btn.setCursor(Qt.PointingHandCursor)
        self.bell_btn.setToolTip("Notifications")
        self.bell_btn.clicked.connect(self.notifications_requested.emit)
        layout.addWidget(self.bell_btn)

        # Theme toggle button
        self.theme_btn = QPushButton("🌙 Dark", self)
        self.theme_btn.setProperty("class", "btn-secondary")
        self.theme_btn.setCursor(Qt.PointingHandCursor)
        self.theme_btn.clicked.connect(self._toggle_theme)
        layout.addWidget(self.theme_btn)

        # User profile / Auth button
        self.auth_btn = QPushButton("Login", self)
        self.auth_btn.setProperty("class", "btn-primary")
        self.auth_btn.setCursor(Qt.PointingHandCursor)
        self.auth_btn.clicked.connect(self._on_auth_clicked)
        layout.addWidget(self.auth_btn)

    def set_unread_count(self, count: int):
        self.bell_btn.setText(f"🔔 {count}" if count else "🔔")

    def set_currency_label(self, mode: str):
        self.currency_btn.setText(f"{'₹' if mode == 'INR' else '$'} {mode}")

    def _toggle_currency(self):
        new_mode = "INR" if get_currency() == "USD" else "USD"
        self.set_currency_label(new_mode)
        self.currency_toggled.emit(new_mode)

    def set_view_title(self, title: str):
        self.view_title.setText(title)

    def update_user_info(self, user_dict: dict | None, net_worth: float = 100000.0):
        self.current_user = user_dict
        if user_dict:
            email = user_dict.get("email", "User")
            self.auth_btn.setText(f"👤 {email[:15]}... (Logout)")
            self.auth_btn.setProperty("class", "btn-secondary")
            self.auth_btn.setStyle(self.auth_btn.style())
        else:
            self.auth_btn.setText("Login")
            self.auth_btn.setProperty("class", "btn-primary")
            self.auth_btn.setStyle(self.auth_btn.style())

        self.net_worth_label.setText(f"Net Worth: {fmt(net_worth)}")

    def _toggle_theme(self):
        self.is_dark = not self.is_dark
        if self.is_dark:
            self.theme_btn.setText("🌙 Dark")
        else:
            self.theme_btn.setText("☀️ Light")
        self.theme_toggled.emit(self.is_dark)

    def _on_auth_clicked(self):
        if self.current_user:
            self.logout_requested.emit()
        else:
            self.login_requested.emit()
