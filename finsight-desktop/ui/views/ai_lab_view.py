from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextEdit,
    QTableWidget, QTableWidgetItem, QHeaderView, QTabWidget, QComboBox, QMessageBox
)
from PySide6.QtCore import Qt

from services.audit_service import AuditService
from services.debate_service import DebateService
from services.llm_service import LLMService
from services.stock_service import StockService


class AILabView(QWidget):
    """Debate Arena + decision audit trail + provider health board."""

    def __init__(self, parent=None):
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)

        title = QLabel("AI Lab", self)
        title.setProperty("class", "page-title")
        sub = QLabel(
            "Watch agents debate a stock, inspect why every AI trade happened, and check provider health",
            self,
        )
        sub.setStyleSheet("color: #94a3b8; font-size: 13px;")
        layout.addWidget(title)
        layout.addWidget(sub)
        layout.addSpacing(12)

        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_debate_tab(), "Debate Arena")
        self.tabs.addTab(self._build_audit_tab(), "Decision Audit")
        self.tabs.addTab(self._build_provider_tab(), "Provider Health")
        layout.addWidget(self.tabs, stretch=1)

        self.refresh_audit()
        self.refresh_providers()

    # ------------------------------------------------------------- debate tab
    def _build_debate_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        row = QHBoxLayout()
        self.debate_symbol = QComboBox(page)
        self.debate_symbol.setEditable(True)
        symbols = [s["symbol"] for s in StockService.get_all_stocks()]
        self.debate_symbol.addItems(symbols)
        row.addWidget(self.debate_symbol, stretch=2)

        btn = QPushButton("Start Bull vs Bear Debate", page)
        btn.setProperty("class", "btn-primary")
        btn.clicked.connect(self._run_debate)
        row.addWidget(btn, stretch=1)
        layout.addLayout(row)

        self.debate_output = QTextEdit(page)
        self.debate_output.setReadOnly(True)
        self.debate_output.setPlaceholderText(
            "Bull (Gemini) argues the buy case, Bear (Claude) rebuts, Judge (OpenAI) gives the verdict."
        )
        layout.addWidget(self.debate_output, stretch=1)
        return page

    def _run_debate(self):
        symbol = self.debate_symbol.currentText().strip().upper()
        if not symbol:
            QMessageBox.warning(self, "Input Error", "Enter a stock symbol.")
            return
        self.debate_output.setPlainText(f"Running debate for {symbol}...")
        self.tabs.repaint()
        try:
            result = DebateService.run(symbol)
        except Exception as exc:  # noqa: BLE001
            self.debate_output.setPlainText(f"Debate failed: {exc}")
            return

        if result.get("status") != "success":
            self.debate_output.setPlainText(result.get("message", "Debate failed."))
            return

        lines = [
            f"DEBATE: {result['symbol']} - {result['stock']['name']} @ ${result['stock']['price']:,.2f}",
            f"Sector: {result['stock'].get('sector', 'n/a')}",
            "",
        ]
        for turn in result["turns"]:
            tag = "" if turn["ok"] else "  (offline template - no live LLM)"
            lines.append(f"[{turn['role'].upper()}] via {turn['provider']}{tag}")
            lines.append(turn["text"])
            lines.append("")
        lines.append("VERDICT")
        lines.append(result["verdict"])
        self.debate_output.setPlainText("\n".join(lines))

    # -------------------------------------------------------------- audit tab
    def _build_audit_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        top = QHBoxLayout()
        self.audit_filter = QLineEdit(page)
        self.audit_filter.setPlaceholderText("Filter by agent id (blank = all)")
        top.addWidget(self.audit_filter)
        btn = QPushButton("Refresh", page)
        btn.clicked.connect(self.refresh_audit)
        top.addWidget(btn)
        layout.addLayout(top)

        self.audit_table = QTableWidget(0, 8, page)
        self.audit_table.setHorizontalHeaderLabels(
            ["Time", "Agent", "Provider", "Decision", "Symbol", "Qty", "Latency", "Reasoning"]
        )
        self.audit_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.audit_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.audit_table.horizontalHeader().setSectionResizeMode(7, QHeaderView.Stretch)
        layout.addWidget(self.audit_table, stretch=1)

        self.audit_note = QLabel(
            "Every LLM call is stored with provider, latency and whether the offline fallback answered.",
            page,
        )
        self.audit_note.setStyleSheet("color: #94a3b8; font-size: 11px;")
        layout.addWidget(self.audit_note)
        return page

    def refresh_audit(self):
        agent_filter = self.audit_filter.text().strip() if hasattr(self, "audit_filter") else ""
        agent_id = int(agent_filter) if agent_filter.isdigit() else None
        rows = AuditService.recent(agent_id=agent_id, limit=60)
        self.audit_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            provider = row["provider"] + (" (fallback)" if row["fallback"] else "")
            values = [
                row["created_at"],
                row["agent_name"],
                provider,
                row["decision"],
                row["symbol"],
                f"{row['quantity']:g}",
                f"{row['latency_ms']:.0f} ms",
                (row["reasoning"] or row["error"] or "")[:160],
            ]
            for c, value in enumerate(values):
                self.audit_table.setItem(r, c, QTableWidgetItem(str(value)))

    # ----------------------------------------------------------- provider tab
    def _build_provider_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        self.provider_table = QTableWidget(0, 6, page)
        self.provider_table.setHorizontalHeaderLabels(
            ["Provider", "Calls", "Avg latency", "Fallbacks", "Success rate", "Last seen"]
        )
        self.provider_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.provider_table, stretch=2)

        layout.addWidget(QLabel("Configured providers (from .env):", page))
        self.provider_config = QTextEdit(page)
        self.provider_config.setReadOnly(True)
        self.provider_config.setMaximumHeight(150)
        layout.addWidget(self.provider_config)

        btn = QPushButton("Refresh", page)
        btn.clicked.connect(self.refresh_providers)
        layout.addWidget(btn)
        return page

    def refresh_providers(self):
        rows = AuditService.provider_health()
        self.provider_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            values = [
                row["provider"],
                row["calls"],
                f"{row['avg_latency_ms']:.0f} ms",
                row["fallbacks"],
                f"{row['success_rate']:.1f}%",
                row["last_seen"],
            ]
            for c, value in enumerate(values):
                self.provider_table.setItem(r, c, QTableWidgetItem(str(value)))

        lines = []
        for item in LLMService.provider_status():
            state = "key configured" if item["configured"] else "no key (skipped)"
            lines.append(f"{item['label']}: {item['model']} - {state}")
        self.provider_config.setPlainText("\n".join(lines))
