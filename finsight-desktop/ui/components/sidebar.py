from PySide6.QtWidgets import QFrame, QVBoxLayout, QLabel, QPushButton, QButtonGroup
from PySide6.QtCore import Signal, Qt
from config import APP_VERSION

class Sidebar(QFrame):
    # Signal emitted when user selects a navigation index: (index_int, view_name_str)
    nav_changed = Signal(int, str)

    NAV_ITEMS = [
        ("Dashboard", "dashboard"),
        ("Admin / Triggers", "admin"),
        ("News & Reactions", "news"),
        ("Portfolio", "portfolio"),
        ("Leaderboard", "leaderboard"),
        ("AI Agents", "agents"),
        ("AI Lab", "ai_lab"),
        ("Automation", "automation"),
        ("Risk Lab", "risk_lab"),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SidebarFrame")
        self.setFixedWidth(220)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 20, 10, 20)
        layout.setSpacing(8)

        # Brand / App Title
        title_label = QLabel("📈 FinSight", self)
        title_label.setObjectName("SidebarTitle")
        title_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        layout.addWidget(title_label)

        layout.addSpacing(15)

        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(True)

        self.buttons = []
        for idx, (label, name) in enumerate(self.NAV_ITEMS):
            # '&' is a Qt mnemonic marker - escape it so "News & Reactions" shows fully
            btn = QPushButton(label.replace("&", "&&"), self)
            btn.setCheckable(True)
            btn.setProperty("class", "nav-btn")
            btn.setCursor(Qt.PointingHandCursor)

            self.btn_group.addButton(btn, idx)
            layout.addWidget(btn)
            self.buttons.append(btn)

            # Connect click
            btn.clicked.connect(lambda _, i=idx, n=name: self._on_btn_clicked(i, n))

        # Check first by default
        if self.buttons:
            self.buttons[0].setChecked(True)

        layout.addStretch()

        # Footer version label
        ver_label = QLabel(f"v{APP_VERSION} Desktop", self)
        ver_label.setStyleSheet("color: #64748b; font-size: 11px; padding: 10px;")
        layout.addWidget(ver_label)

    def _on_btn_clicked(self, index: int, name: str):
        self.nav_changed.emit(index, name)

    def set_active_index(self, index: int):
        if 0 <= index < len(self.buttons):
            self.buttons[index].setChecked(True)
