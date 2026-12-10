from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QComboBox, QTabWidget
)
from PySide6.QtCore import Qt
from services.agent_service import AgentService
from services.tournament_service import TournamentService
from utils.money import fmt

class LeaderboardView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)

        # Header
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        t = QLabel("FinSight Leaderboard", self)
        t.setProperty("class", "page-title")
        sub = QLabel("Ranking human traders and AI investor agents by Total Net Worth", self)
        sub.setStyleSheet("color: #94a3b8;")
        title_box.addWidget(t)
        title_box.addWidget(sub)
        header.addLayout(title_box)

        header.addStretch()

        btn_refresh = QPushButton("🔄 Refresh Rankings", self)
        btn_refresh.setProperty("class", "btn-secondary")
        btn_refresh.clicked.connect(self.load_leaderboard)
        header.addWidget(btn_refresh)

        # Filter Dropdown
        self.filter_combo = QComboBox(self)
        self.filter_combo.addItems(["All Traders", "Human Users", "AI Agents"])
        self.filter_combo.currentTextChanged.connect(self._apply_filter)
        header.addWidget(self.filter_combo)

        layout.addLayout(header)
        layout.addSpacing(15)

        # Table
        self.table = QTableWidget(0, 7, self)
        self.table.setHorizontalHeaderLabels([
            "Rank", "Type", "Name / Email", "Persona / Model",
            "Cash Balance", "Portfolio Value", "Total Net Worth"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)

        self.tabs = QTabWidget(self)
        board_page = QWidget(self)
        board_layout = QVBoxLayout(board_page)
        board_layout.setContentsMargins(0, 8, 0, 0)
        board_layout.addWidget(self.table)
        self.tabs.addTab(board_page, "All Traders")
        self.tabs.addTab(self._build_tournament_tab(), "Tournament")
        layout.addWidget(self.tabs, stretch=1)

        self.all_data = []
        self.load_leaderboard()

    def _build_tournament_tab(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)

        self.season_lbl = QLabel("Season: -", page)
        self.season_lbl.setStyleSheet("font-size: 14px; font-weight: bold;")
        layout.addWidget(self.season_lbl)

        self.tournament_summary = QLabel("", page)
        self.tournament_summary.setStyleSheet("color: #94a3b8; font-size: 12px;")
        layout.addWidget(self.tournament_summary)

        self.tournament_table = QTableWidget(0, 7, page)
        self.tournament_table.setHorizontalHeaderLabels(
            ["Rank", "Agent", "Model", "Return %", "Trades", "Max DD %", "Badges"]
        )
        self.tournament_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.tournament_table, stretch=1)

        btn = QPushButton("Refresh Tournament", page)
        btn.setProperty("class", "btn-secondary")
        btn.clicked.connect(self.refresh_tournament)
        layout.addWidget(btn)
        return page

    def refresh_tournament(self):
        data = TournamentService.standings()
        self.season_lbl.setText(f"Season {data['season']} (weekly)")
        self.tournament_summary.setText(data.get("summary", ""))
        rows = data.get("standings", [])
        self.tournament_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            values = [
                row["rank"], row["name"], row["model"], f"{row['return_pct']:+.2f}%",
                row["trades"], f"{row['max_drawdown']:.1f}%", " ".join(row["badges"]),
            ]
            for c, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if c == 3:
                    cell.setForeground(Qt.green if row["return_pct"] >= 0 else Qt.red)
                self.tournament_table.setItem(r, c, cell)

    def load_leaderboard(self):
        self.all_data = AgentService.get_leaderboard()
        self._apply_filter()
        self.refresh_tournament()

    def _apply_filter(self):
        filter_type = self.filter_combo.currentText()

        filtered = []
        for item in self.all_data:
            if filter_type == "Human Users" and item["type"] != "User":
                continue
            if filter_type == "AI Agents" and item["type"] != "Agent":
                continue
            filtered.append(item)

        self.table.setRowCount(len(filtered))
        for r, item in enumerate(filtered):
            rank_str = f"#{r+1}"
            if r == 0:
                rank_str += " 🥇"
            elif r == 1:
                rank_str += " 🥈"
            elif r == 2:
                rank_str += " 🥉"

            self.table.setItem(r, 0, QTableWidgetItem(rank_str))

            type_item = QTableWidgetItem(f"👤 {item['type']}" if item['type'] == "User" else f"🤖 {item['type']}")
            self.table.setItem(r, 1, type_item)

            self.table.setItem(r, 2, QTableWidgetItem(item["name"]))

            persona_str = item.get("persona", "")
            if item.get("model"):
                persona_str += f" ({item['model']})"
            self.table.setItem(r, 3, QTableWidgetItem(persona_str))

            self.table.setItem(r, 4, QTableWidgetItem(f"${item['balance']:,.2f}"))
            self.table.setItem(r, 5, QTableWidgetItem(f"${item['portfolio_value']:,.2f}"))

            nw_item = QTableWidgetItem(f"${item['net_worth']:,.2f}")
            font = nw_item.font()
            font.setBold(True)
            nw_item.setFont(font)
            self.table.setItem(r, 6, nw_item)
