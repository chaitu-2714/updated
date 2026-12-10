from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QMessageBox,
    QStackedWidget, QWidget, QFrame, QSizePolicy
)
from PySide6.QtCore import Signal, Qt

from config import APP_VERSION
from services.auth_service import AuthService


class AuthView(QWidget):
    """Login / signup / password reset with a split brand + form layout."""

    user_authenticated = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_brand_panel(), stretch=5)

        form_host = QWidget(self)
        form_layout = QVBoxLayout(form_host)
        form_layout.setContentsMargins(24, 24, 24, 24)
        form_layout.addStretch()

        self.card = QFrame(form_host)
        self.card.setObjectName("AuthCard")
        self.card.setFixedWidth(440)
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(32, 30, 32, 30)
        card_layout.setSpacing(0)

        self.stack = QStackedWidget(self.card)
        card_layout.addWidget(self.stack)

        self.login_widget = self._create_login_widget()
        self.signup_widget = self._create_signup_widget()
        self.forgot_widget = self._create_forgot_widget()

        for page in (self.login_widget, self.signup_widget, self.forgot_widget):
            self.stack.addWidget(page)

        holder = QHBoxLayout()
        holder.addStretch()
        holder.addWidget(self.card)
        holder.addStretch()
        form_layout.addLayout(holder)
        form_layout.addStretch()

        root.addWidget(form_host, stretch=6)

    # ------------------------------------------------------------------ brand
    def _build_brand_panel(self) -> QWidget:
        panel = QWidget(self)
        panel.setObjectName("AuthBrand")
        panel.setMinimumWidth(360)
        panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(44, 44, 44, 44)
        layout.setSpacing(6)
        layout.addStretch()

        logo = QLabel("📈", panel)
        logo.setObjectName("AuthBrandLogo")
        layout.addWidget(logo)

        name = QLabel("FinSight", panel)
        name.setObjectName("AuthBrandTitle")
        layout.addWidget(name)

        tagline = QLabel("AI paper-trading desk for Indian and US markets", panel)
        tagline.setObjectName("AuthBrandTag")
        tagline.setWordWrap(True)
        layout.addWidget(tagline)

        layout.addSpacing(22)

        for text in (
            "Live NSE / BSE and US quotes with automatic simulation fallback",
            "Multiple AI agents: Gemini, OpenAI, Claude and offline Ollama",
            "Auto orders, price alerts, risk limits and a FIFO tax report",
        ):
            bullet = QLabel(f"•  {text}", panel)
            bullet.setObjectName("AuthFeature")
            bullet.setWordWrap(True)
            layout.addWidget(bullet)

        layout.addStretch()

        footer = QLabel(f"v{APP_VERSION}  ·  Local database, no cloud needed", panel)
        footer.setObjectName("AuthBrandFooter")
        layout.addWidget(footer)
        return panel

    # --------------------------------------------------------------- helpers
    def _title(self, text: str, parent) -> QLabel:
        label = QLabel(text, parent)
        label.setObjectName("AuthTitle")
        return label

    def _subtitle(self, text: str, parent) -> QLabel:
        label = QLabel(text, parent)
        label.setObjectName("AuthSub")
        label.setWordWrap(True)
        return label

    def _field(self, label_text: str, parent, placeholder: str = "", password: bool = False) -> QLineEdit:
        caption = QLabel(label_text, parent)
        caption.setObjectName("AuthCaption")
        parent.layout().addWidget(caption)

        field = QLineEdit(parent)
        field.setObjectName("AuthInput")
        field.setPlaceholderText(placeholder)
        field.setMinimumHeight(42)
        if password:
            field.setEchoMode(QLineEdit.Password)
        parent.layout().addWidget(field)
        parent.layout().addSpacing(12)
        return field

    def _password_row(self, field: QLineEdit, parent) -> QHBoxLayout:
        """Inline 'Show / Hide' toggle for a password field."""
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        toggle = QPushButton("Show", parent)
        toggle.setObjectName("AuthLink")
        toggle.setCursor(Qt.PointingHandCursor)
        toggle.setFixedWidth(60)

        def flip():
            hidden = field.echoMode() == QLineEdit.Password
            field.setEchoMode(QLineEdit.Normal if hidden else QLineEdit.Password)
            toggle.setText("Hide" if hidden else "Show")

        toggle.clicked.connect(flip)
        row.addStretch()
        row.addWidget(toggle)
        return row

    def _link(self, text: str, parent) -> QPushButton:
        btn = QPushButton(text, parent)
        btn.setObjectName("AuthLink")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFlat(True)
        return btn

    def _primary(self, text: str, parent) -> QPushButton:
        btn = QPushButton(text, parent)
        btn.setProperty("class", "btn-primary")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setMinimumHeight(44)
        return btn

    # ---------------------------------------------------------------- login
    def _create_login_widget(self) -> QWidget:
        w = QWidget(self)
        l = QVBoxLayout(w)
        l.setContentsMargins(0, 0, 0, 0)
        l.setSpacing(0)

        l.addWidget(self._title("Welcome back", w))
        l.addWidget(self._subtitle("Log in to your FinSight paper-trading account", w))
        l.addSpacing(22)

        self.login_email_input = self._field("Email address", w, "you@example.com")
        self.login_pass_input = self._field("Password", w, "Your password", password=True)
        l.addLayout(self._password_row(self.login_pass_input, w))
        l.addSpacing(8)

        btn_login = self._primary("Log In", w)
        btn_login.clicked.connect(self._handle_login)
        l.addWidget(btn_login)

        l.addSpacing(16)
        row = QHBoxLayout()
        btn_go_signup = self._link("Create an account", w)
        btn_go_signup.clicked.connect(lambda: self.stack.setCurrentWidget(self.signup_widget))
        btn_go_forgot = self._link("Forgot password?", w)
        btn_go_forgot.clicked.connect(lambda: self.stack.setCurrentWidget(self.forgot_widget))
        row.addWidget(btn_go_signup)
        row.addStretch()
        row.addWidget(btn_go_forgot)
        l.addLayout(row)
        return w

    # --------------------------------------------------------------- signup
    def _create_signup_widget(self) -> QWidget:
        w = QWidget(self)
        l = QVBoxLayout(w)
        l.setContentsMargins(0, 0, 0, 0)
        l.setSpacing(0)

        l.addWidget(self._title("Create your account", w))
        l.addWidget(self._subtitle("Sign up with your email and password", w))
        l.addSpacing(22)

        self.signup_email_input = self._field("Email address", w, "you@example.com")
        self.signup_pass_input = self._field("Password", w, "Minimum 6 characters", password=True)
        l.addLayout(self._password_row(self.signup_pass_input, w))
        l.addSpacing(8)

        btn_signup = self._primary("Create Account", w)
        btn_signup.clicked.connect(self._handle_signup)
        l.addWidget(btn_signup)

        l.addSpacing(14)
        btn_go_login = self._link("Already have an account? Log in", w)
        btn_go_login.clicked.connect(lambda: self.stack.setCurrentWidget(self.login_widget))
        l.addWidget(btn_go_login)
        return w

    # --------------------------------------------------------------- forgot
    def _create_forgot_widget(self) -> QWidget:
        w = QWidget(self)
        l = QVBoxLayout(w)
        l.setContentsMargins(0, 0, 0, 0)
        l.setSpacing(0)

        l.addWidget(self._title("Reset your password", w))
        l.addWidget(self._subtitle("We will generate a reset token for your email", w))
        l.addSpacing(22)

        self.forgot_email_input = self._field("Registered email", w, "you@example.com")

        btn_send = self._primary("Request reset token", w)
        btn_send.clicked.connect(self._handle_forgot)
        l.addWidget(btn_send)

        l.addSpacing(14)
        btn_back = self._link("Back to login", w)
        btn_back.clicked.connect(lambda: self.stack.setCurrentWidget(self.login_widget))
        l.addWidget(btn_back)
        return w

    # --------------------------------------------------------------- actions
    def _handle_login(self):
        email = self.login_email_input.text().strip()
        password = self.login_pass_input.text()

        res = AuthService.login(email, password)
        if res["status"] == "success":
            QMessageBox.information(self, "Success", res["message"])
            self.user_authenticated.emit(res["user"])
        else:
            QMessageBox.warning(self, "Login Error", res["message"])

    def _handle_signup(self):
        email = self.signup_email_input.text().strip()
        password = self.signup_pass_input.text()

        res = AuthService.signup(email, password)
        if res["status"] == "success":
            QMessageBox.information(self, "Success", res["message"])
            self.user_authenticated.emit(res["user"])
        else:
            QMessageBox.warning(self, "Signup Error", res["message"])

    def _handle_forgot(self):
        email = self.forgot_email_input.text().strip()
        res = AuthService.request_password_reset(email)
        if res["status"] == "success":
            QMessageBox.information(self, "Reset Token", res["message"])
            self.stack.setCurrentWidget(self.login_widget)
        else:
            QMessageBox.warning(self, "Reset Error", res["message"])
