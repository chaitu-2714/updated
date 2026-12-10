from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QMessageBox,
    QFileDialog, QScrollArea
)
from ui.components.api_key_dialog import ApiKeyDialog
from services.agent_orchestrator import AgentOrchestrator
from services.stock_service import StockService
from services.agent_service import AgentService
from services.llm_service import LLMService
from services.market_data_service import MarketDataService
from utils.async_worker import BackgroundTask
from config import APP_VERSION, DB_PATH, MARKET_MODE, USD_INR_RATE


class AdminView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.data_source = MARKET_MODE
        self._review_worker = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        outer.addWidget(scroll)

        body = QWidget()
        scroll.setWidget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        # Title
        title = QLabel("System Control & AI Triggers", self)
        title.setProperty("class", "page-title")
        layout.addWidget(title)
        layout.addSpacing(15)

        # 1. Manual AI Triggers Card
        t_card = QWidget(self)
        t_card.setProperty("class", "card-panel")
        tl = QVBoxLayout(t_card)

        tl.addWidget(QLabel("⚡ Manual AI Agent Triggers", t_card))
        tl.addWidget(QLabel(
            "Trigger routine daily market evaluation or initiate AI decision cycles across all registered investor agents.", t_card
        ))
        tl.addSpacing(10)

        self.btn_daily = QPushButton("📅 Trigger Daily Market Review (with Live Web News)", t_card)
        self.btn_daily.setProperty("class", "btn-primary")
        self.btn_daily.setMinimumHeight(38)
        self.btn_daily.clicked.connect(self._trigger_daily_review)
        tl.addWidget(self.btn_daily)

        layout.addWidget(t_card)

        # 2. Data Import Card (CSV / files)
        i_card = QWidget(self)
        i_card.setProperty("class", "card-panel")
        il = QVBoxLayout(i_card)

        il.addWidget(QLabel("📥 Add Stocks From File (CSV)", i_card))
        il.addWidget(QLabel(
            "Required columns: symbol, name, sector, price. Optional: currency (USD/INR), "
            "volatility, avg_volume, market_cap, pe_ratio, dividend_yield, description, logo_url. "
            "Existing symbols are updated, new ones are added.", i_card
        ))
        il.addSpacing(10)

        row = QHBoxLayout()
        btn_import = QPushButton("📄 Import Stocks CSV", i_card)
        btn_import.setProperty("class", "btn-primary")
        btn_import.setMinimumHeight(38)
        btn_import.clicked.connect(self._import_csv)
        row.addWidget(btn_import)

        btn_template = QPushButton("⬇️ Download CSV Template", i_card)
        btn_template.setProperty("class", "btn-secondary")
        btn_template.setMinimumHeight(38)
        btn_template.clicked.connect(self._download_template)
        row.addWidget(btn_template)
        row.addStretch()
        il.addLayout(row)

        layout.addWidget(i_card)

        # 3. System Status Overview Card
        s_card = QWidget(self)
        s_card.setProperty("class", "card-panel")
        sl = QVBoxLayout(s_card)

        sl.addWidget(QLabel("⚙️ System Environment Status", s_card))
        sl.addSpacing(10)

        stocks_cnt = len(StockService.get_all_stocks())
        agents_cnt = len(AgentService.get_all_agents())

        sl.addWidget(QLabel(f"• <b>App Version:</b> {APP_VERSION}", s_card))
        sl.addWidget(QLabel(f"• <b>Database Path:</b> {DB_PATH}", s_card))
        sl.addWidget(QLabel(f"• <b>Active Stocks in Database:</b> {stocks_cnt}", s_card))
        sl.addWidget(QLabel(f"• <b>Registered AI Agents:</b> {agents_cnt}", s_card))

        self.source_lbl = QLabel("", s_card)
        sl.addWidget(self.source_lbl)

        self.llm_lbl = QLabel("", s_card)
        self.llm_lbl.setWordWrap(True)
        sl.addWidget(self.llm_lbl)
        sl.addWidget(QLabel(
            "• <b>Fallback order:</b> Gemini (Google Search) → OpenAI → Claude → Ollama (offline) → rule based", s_card
        ))

        market = MarketDataService.status()
        sl.addWidget(QLabel(
            f"• <b>Live market data:</b> {'available' if market['available'] else 'yfinance missing'} "
            f"(USD/INR rate used for NSE/BSE: {USD_INR_RATE})", s_card
        ))

        btn_keys = QPushButton("🔑 Configure Gemini / LLM API Keys (.env)", s_card)
        btn_keys.setProperty("class", "btn-secondary")
        btn_keys.setMinimumHeight(38)
        btn_keys.clicked.connect(self._configure_api_keys)
        sl.addWidget(btn_keys)

        layout.addWidget(s_card)
        layout.addStretch()

        self._refresh_llm_label()
        self.set_data_source(self.data_source)

    # ------------------------------------------------------------------ helpers
    def _refresh_llm_label(self):
        llm_status = LLMService.provider_status()
        llm_text = ", ".join(
            f"{p['label']}: {'configured' if p['configured'] else 'no key'}" for p in llm_status
        )
        self.llm_lbl.setText(f"• <b>LLM Providers:</b> {llm_text}")

    def _configure_api_keys(self):
        dlg = ApiKeyDialog(self)
        if dlg.exec():
            self._refresh_llm_label()
    def set_data_source(self, mode: str):
        """Called from main window when the feed switches between live/simulated."""
        self.data_source = mode
        if mode == "live":
            self.source_lbl.setText("• <b>Price feed:</b> LIVE (real market quotes)")
        else:
            self.source_lbl.setText(
                "• <b>Price feed:</b> SIMULATED (live quotes unavailable, auto-retrying in background)"
            )

    def _trigger_daily_review(self):
        self.btn_daily.setEnabled(False)
        self.btn_daily.setText("Fetching live news & running agents...")
        self._review_worker = BackgroundTask(AgentOrchestrator.trigger_daily_market_review, parent=self)
        self._review_worker.finished_ok.connect(self._on_daily_review_done)
        self._review_worker.failed.connect(self._on_daily_review_failed)
        self._review_worker.start()

    def _on_daily_review_done(self, res: dict):
        self.btn_daily.setEnabled(True)
        self.btn_daily.setText("📅 Trigger Daily Market Review (with Live Web News)")
        if res.get("status") == "success":
            QMessageBox.information(self, "Trigger Success", res["message"])
        else:
            QMessageBox.warning(self, "Trigger Error", res.get("message", "Trigger failed."))

    def _on_daily_review_failed(self, err: str):
        self.btn_daily.setEnabled(True)
        self.btn_daily.setText("📅 Trigger Daily Market Review (with Live Web News)")
        QMessageBox.warning(self, "Trigger Error", err)

    def _import_csv(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select stocks CSV", "", "CSV files (*.csv);;All files (*)"
        )
        if not path:
            return

        res = StockService.import_stocks_from_csv(path)
        details = res["message"]
        if res.get("errors"):
            details += "\n\nSkipped rows:\n" + "\n".join(res["errors"][:10])

        if res["status"] == "success":
            QMessageBox.information(self, "Import Complete", details)
        else:
            QMessageBox.warning(self, "Import Failed", details)

    def _download_template(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save CSV template", "stocks_template.csv", "CSV files (*.csv)"
        )
        if not path:
            return
        res = StockService.write_stocks_template_csv(path)
        if res["status"] == "success":
            QMessageBox.information(self, "Template Saved", res["message"])
        else:
            QMessageBox.warning(self, "Template Error", res["message"])
