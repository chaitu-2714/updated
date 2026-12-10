from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QHeaderView, QDialog, QLineEdit, QComboBox, QTextEdit,
    QMessageBox, QSplitter, QInputDialog, QSlider, QSpinBox
)
from PySide6.QtCore import Qt
from services.agent_orchestrator import AgentOrchestrator
from services.agent_service import AgentService
from services.llm_service import LLMService
from services.news_service import NewsService
from utils.async_worker import BackgroundTask
from config import ANTHROPIC_MODEL, GEMINI_MODEL, OLLAMA_MODEL, OPENAI_MODEL

class CreateAgentDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Create New AI Investor Agent")
        self.setFixedWidth(450)

        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("Agent Name:", self))
        self.name_input = QLineEdit(self)
        self.name_input.setPlaceholderText("e.g. Warren Buffet Bot")
        layout.addWidget(self.name_input)

        layout.addSpacing(10)

        layout.addWidget(QLabel("Investment Persona / Strategy:", self))
        self.persona_input = QTextEdit(self)
        self.persona_input.setPlaceholderText(
            "Optional - leave blank and the persona is generated from the DNA sliders below"
        )
        self.persona_input.setMaximumHeight(80)
        layout.addWidget(self.persona_input)

        layout.addSpacing(10)

        layout.addWidget(QLabel("Agent DNA - Risk appetite (0 = cautious, 100 = aggressive):", self))
        dna_row = QHBoxLayout()
        self.risk_slider = QSlider(Qt.Horizontal, self)
        self.risk_slider.setRange(0, 100)
        self.risk_slider.setValue(50)
        self.risk_value_lbl = QLabel("50", self)
        self.risk_value_lbl.setFixedWidth(30)
        self.risk_slider.valueChanged.connect(lambda v: self.risk_value_lbl.setText(str(v)))
        dna_row.addWidget(self.risk_slider, stretch=1)
        dna_row.addWidget(self.risk_value_lbl)
        layout.addLayout(dna_row)

        dna_row2 = QHBoxLayout()
        dna_row2.addWidget(QLabel("Patience (ticks held):", self))
        self.patience_spin = QSpinBox(self)
        self.patience_spin.setRange(1, 60)
        self.patience_spin.setValue(5)
        dna_row2.addWidget(self.patience_spin)
        dna_row2.addSpacing(12)
        dna_row2.addWidget(QLabel("Style:", self))
        self.style_combo = QComboBox(self)
        self.style_combo.addItems(["balanced", "contrarian", "momentum"])
        dna_row2.addWidget(self.style_combo, stretch=1)
        layout.addLayout(dna_row2)

        layout.addSpacing(10)

        layout.addWidget(QLabel("AI Engine / Model:", self))
        self.model_combo = QComboBox(self)
        self.model_combo.addItems(
            [
                GEMINI_MODEL,
                f"openai/{OPENAI_MODEL}",
                f"claude/{ANTHROPIC_MODEL}",
                f"ollama/{OLLAMA_MODEL}",
                "ollama/llama3",
                "ollama/mistral",
            ]
        )
        layout.addWidget(self.model_combo)

        # Show which providers actually have credentials configured
        configured = [p["provider"] for p in LLMService.provider_status() if p["configured"]]
        hint = QLabel(
            "Configured providers: " + (", ".join(configured) if configured else "none (fallback only)"),
            self,
        )
        hint.setStyleSheet("color: #94a3b8; font-size: 11px;")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        layout.addSpacing(20)

        btn_row = QHBoxLayout()
        btn_cancel = QPushButton("Cancel", self)
        btn_cancel.clicked.connect(self.reject)

        btn_create = QPushButton("Create Agent", self)
        btn_create.setProperty("class", "btn-primary")
        btn_create.clicked.connect(self._handle_create)

        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_create)
        layout.addLayout(btn_row)

    def _handle_create(self):
        name = self.name_input.text().strip()
        persona = self.persona_input.toPlainText().strip()
        model = self.model_combo.currentText()

        res = AgentService.create_agent(
            name,
            persona,
            model,
            risk_appetite=self.risk_slider.value() / 100.0,
            patience=self.patience_spin.value(),
            style=self.style_combo.currentText(),
        )
        if res["status"] == "success":
            QMessageBox.information(self, "Success", res["message"])
            self.accept()
        else:
            QMessageBox.warning(self, "Error", res["message"])


class AgentDetailsDialog(QDialog):
    def __init__(self, agent_id: int, parent=None):
        super().__init__(parent)
        self.agent_id = agent_id
        self.setWindowTitle("AI Agent Details & Analytics")
        self.resize(750, 550)

        layout = QVBoxLayout(self)

        self.details = AgentService.get_agent_details(agent_id)
        if not self.details:
            layout.addWidget(QLabel("Agent details not found."))
            return

        # Title & Financial Summary
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        t = QLabel(f"🤖 {self.details['name']}", self)
        t.setStyleSheet("font-size: 20px; font-weight: bold;")
        model_lbl = QLabel(f"Persona: {self.details['persona']} | Model: {self.details['model']}", self)
        model_lbl.setStyleSheet("color: #94a3b8;")
        title_box.addWidget(t)
        title_box.addWidget(model_lbl)
        header.addLayout(title_box)

        header.addStretch()

        net_lbl = QLabel(f"Net Worth: ${self.details['net_worth']:,.2f}", self)
        net_lbl.setStyleSheet("font-size: 18px; font-weight: bold; color: #10b981;")
        header.addWidget(net_lbl)
        layout.addLayout(header)

        layout.addSpacing(10)

        # Action bar: Take Loan
        act_row = QHBoxLayout()
        btn_loan = QPushButton("🏦 Apply for Capital Loan", self)
        btn_loan.setProperty("class", "btn-secondary")
        btn_loan.clicked.connect(self._take_loan)
        act_row.addWidget(btn_loan)

        act_row.addStretch()

        cash_lbl = QLabel(f"Cash Balance: ${self.details['balance']:,.2f} | Portfolio: ${self.details['portfolio_value']:,.2f}", self)
        act_row.addWidget(cash_lbl)
        layout.addLayout(act_row)

        layout.addSpacing(10)

        # Splitter: Left Holdings & Loans, Right AI Decision Log Timeline
        splitter = QSplitter(Qt.Horizontal, self)

        # Left Widget
        w_left = QWidget(self)
        l_left = QVBoxLayout(w_left)
        l_left.addWidget(QLabel("Current Portfolio Holdings", w_left))

        port_table = QTableWidget(len(self.details["portfolio"]), 4, w_left)
        port_table.setHorizontalHeaderLabels(["Symbol", "Qty", "Avg Price", "Valuation"])
        port_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for r, item in enumerate(self.details["portfolio"]):
            port_table.setItem(r, 0, QTableWidgetItem(item["symbol"]))
            port_table.setItem(r, 1, QTableWidgetItem(str(item["quantity"])))
            port_table.setItem(r, 2, QTableWidgetItem(f"${item['average_buy_price']:.2f}"))
            port_table.setItem(r, 3, QTableWidgetItem(f"${item['current_value']:.2f}"))
        l_left.addWidget(port_table)

        l_left.addWidget(QLabel("Active Loans", w_left))
        loan_table = QTableWidget(len(self.details["loans"]), 3, w_left)
        loan_table.setHorizontalHeaderLabels(["Amount", "Interest Rate", "Repayment"])
        loan_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for r, loan in enumerate(self.details["loans"]):
            loan_table.setItem(r, 0, QTableWidgetItem(f"${loan['amount']:,.2f}"))
            loan_table.setItem(r, 1, QTableWidgetItem(f"{loan['interest_rate']*100:.1f}%"))
            loan_table.setItem(r, 2, QTableWidgetItem(f"${loan['repayment_amount']:,.2f}"))
        l_left.addWidget(loan_table)

        splitter.addWidget(w_left)

        # Right Widget: Logs
        w_right = QWidget(self)
        l_right = QVBoxLayout(w_right)
        l_right.addWidget(QLabel("AI Decision & Reasoning Timeline Logs", w_right))

        log_table = QTableWidget(len(self.details["logs"]), 4, w_right)
        log_table.setHorizontalHeaderLabels(["Time", "Sentiment", "Action Taken", "AI Insight"])
        log_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for r, log in enumerate(self.details["logs"]):
            log_table.setItem(r, 0, QTableWidgetItem(log["created_at"]))
            log_table.setItem(r, 1, QTableWidgetItem(log["market_sentiment"]))
            log_table.setItem(r, 2, QTableWidgetItem(log["actions_taken"]))
            log_table.setItem(r, 3, QTableWidgetItem(log["insight"]))
        l_right.addWidget(log_table)

        splitter.addWidget(w_right)

        layout.addWidget(splitter)

    def _take_loan(self):
        amount, ok = QInputDialog.getDouble(
            self, "Apply for Agent Loan", "Enter Loan Amount ($):\n(Tiered interest: <$10k=8%, <$50k=6%, >=$50k=4%)",
            value=10000.0, minValue=1000.0, maxValue=500000.0, decimals=2
        )
        if ok and amount > 0:
            res = AgentService.take_loan(self.agent_id, amount)
            if res["status"] == "success":
                QMessageBox.information(self, "Loan Approved", res["message"])
                self.accept()
            else:
                QMessageBox.warning(self, "Loan Error", res["message"])


class AgentsView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._news_worker = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)

        # Header Row
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        t = QLabel("AI Autonomous Investor Agents", self)
        t.setProperty("class", "page-title")
        sub = QLabel("Autonomous trading agents driven by Gemini & Ollama LLM reasoning", self)
        sub.setStyleSheet("color: #94a3b8;")
        title_box.addWidget(t)
        title_box.addWidget(sub)
        header.addLayout(title_box)

        header.addStretch()

        self.btn_live_news = QPushButton("🌐 Run Agents on Live Internet News", self)
        self.btn_live_news.setProperty("class", "btn-secondary")
        self.btn_live_news.clicked.connect(self._run_on_live_news)
        header.addWidget(self.btn_live_news)

        btn_create = QPushButton("➕ Create AI Agent", self)
        btn_create.setProperty("class", "btn-primary")
        btn_create.clicked.connect(self._create_agent)
        header.addWidget(btn_create)

        layout.addLayout(header)
        layout.addSpacing(15)

        # Agents Table
        self.table = QTableWidget(0, 7, self)
        self.table.setHorizontalHeaderLabels([
            "ID", "Agent Name", "Persona", "Model",
            "Cash Balance", "Net Worth", "Actions"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.Fixed)
        self.table.setColumnWidth(6, 200)
        self.table.verticalHeader().setDefaultSectionSize(46)
        layout.addWidget(self.table)

        self.load_agents()

    def load_agents(self):
        agents = AgentService.get_all_agents()
        self.table.setRowCount(0)
        self.table.setRowCount(len(agents))

        for r, ag in enumerate(agents):
            self.table.setItem(r, 0, QTableWidgetItem(str(ag["id"])))
            self.table.setItem(r, 1, QTableWidgetItem(ag["name"]))
            self.table.setItem(r, 2, QTableWidgetItem(ag["persona"]))
            self.table.setItem(r, 3, QTableWidgetItem(ag["model"]))
            self.table.setItem(r, 4, QTableWidgetItem(f"${ag['balance']:,.2f}"))
            self.table.setItem(r, 5, QTableWidgetItem(f"${ag['net_worth']:,.2f}"))

            btn_box = QWidget()
            bl = QHBoxLayout(btn_box)
            bl.setContentsMargins(6, 4, 6, 4)
            bl.setSpacing(8)

            btn_details = QPushButton("Details", btn_box)
            btn_details.setFixedHeight(28)
            btn_details.setProperty("class", "btn-secondary")
            btn_details.clicked.connect(lambda _, aid=ag["id"]: self._view_details(aid))

            btn_del = QPushButton("Delete", btn_box)
            btn_del.setFixedHeight(28)
            btn_del.setProperty("class", "btn-danger")
            btn_del.clicked.connect(lambda _, aid=ag["id"]: self._delete_agent(aid))

            bl.addWidget(btn_details)
            bl.addWidget(btn_del)
            self.table.setCellWidget(r, 6, btn_box)

    def _create_agent(self):
        dlg = CreateAgentDialog(self)
        if dlg.exec():
            self.load_agents()

    def _view_details(self, agent_id: int):
        dlg = AgentDetailsDialog(agent_id, self)
        dlg.exec()

    def _delete_agent(self, agent_id: int):
        reply = QMessageBox.question(
            self, "Confirm Delete", "Are you sure you want to delete this AI Agent?",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            AgentService.delete_agent(agent_id)
            self.load_agents()

    def _run_on_live_news(self):
        self.btn_live_news.setEnabled(False)
        self.btn_live_news.setText("Searching web & running agents...")
        self._news_worker = BackgroundTask(AgentOrchestrator.trigger_live_news_review, parent=self)
        self._news_worker.finished_ok.connect(self._on_live_news_done)
        self._news_worker.failed.connect(self._on_live_news_failed)
        self._news_worker.start()

    def _on_live_news_done(self, res: dict):
        self.btn_live_news.setEnabled(True)
        self.btn_live_news.setText("🌐 Run Agents on Live Internet News")
        self.load_agents()

        brief = res.get("brief") or {}
        dlg = QDialog(self)
        dlg.setWindowTitle("AI Agents Live Internet News Cycle")
        dlg.resize(680, 480)
        dl = QVBoxLayout(dlg)
        dl.addWidget(QLabel(res.get("message", "Agents completed live news cycle."), dlg))
        txt = QTextEdit(dlg)
        txt.setReadOnly(True)
        txt.setPlainText(NewsService.format_brief(brief))
        dl.addWidget(txt)
        btn = QPushButton("Close", dlg)
        btn.clicked.connect(dlg.accept)
        dl.addWidget(btn)
        dlg.exec()

    def _on_live_news_failed(self, err: str):
        self.btn_live_news.setEnabled(True)
        self.btn_live_news.setText("🌐 Run Agents on Live Internet News")
        QMessageBox.warning(self, "Live News Error", f"Failed to run agents on live news: {err}")
