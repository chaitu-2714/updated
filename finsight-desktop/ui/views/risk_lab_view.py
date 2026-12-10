from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QTabWidget, QComboBox, QTextEdit, QDoubleSpinBox, QMessageBox
)
from PySide6.QtCore import Qt

import pyqtgraph as pg

from services.backtest_service import STRATEGIES, BacktestService
from services.risk_service import RiskService
from services.scenario_service import ScenarioService
from services.stock_service import StockService


class RiskLabView(QWidget):
    """Portfolio risk analytics, what-if backtester and market stress tests."""

    def __init__(self, current_user_func, parent=None):
        super().__init__(parent)
        self.get_current_user = current_user_func

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)

        title = QLabel("Risk Lab", self)
        title.setProperty("class", "page-title")
        sub = QLabel(
            "Concentration limits, strategy backtests on stored price history, and scenario stress tests",
            self,
        )
        sub.setStyleSheet("color: #94a3b8; font-size: 13px;")
        layout.addWidget(title)
        layout.addWidget(sub)
        layout.addSpacing(12)

        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_risk_tab(), "Portfolio Risk")
        self.tabs.addTab(self._build_backtest_tab(), "Backtest")
        self.tabs.addTab(self._build_scenario_tab(), "Stress Test")
        layout.addWidget(self.tabs, stretch=1)

        self.refresh_risk()

    # ------------------------------------------------------------------ risk
    def _build_risk_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        cards = QHBoxLayout()
        self.risk_score_lbl = self._card("Risk Score", "-", cards, page)
        self.risk_label_lbl = self._card("Assessment", "-", cards, page)
        self.top_holding_lbl = self._card("Top Holding", "-", cards, page)
        self.cash_pct_lbl = self._card("Cash %", "-", cards, page)
        layout.addLayout(cards)

        layout.addWidget(QLabel("Sector exposure (% of net worth):", page))
        self.sector_table = QTableWidget(0, 2, page)
        self.sector_table.setHorizontalHeaderLabels(["Sector", "Weight %"])
        self.sector_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.sector_table.setMaximumHeight(180)
        layout.addWidget(self.sector_table)

        layout.addWidget(QLabel("Holdings vs concentration limit:", page))
        self.weight_table = QTableWidget(0, 4, page)
        self.weight_table.setHorizontalHeaderLabels(["Symbol", "Value", "Weight %", "Status"])
        self.weight_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.weight_table, stretch=1)

        btn = QPushButton("Re-run Analysis", page)
        btn.setProperty("class", "btn-primary")
        btn.clicked.connect(self.refresh_risk)
        layout.addWidget(btn)
        return page

    @staticmethod
    def _card(title: str, value: str, parent_layout, parent) -> QLabel:
        card = QWidget(parent)
        card.setProperty("class", "card-panel")
        box = QVBoxLayout(card)
        label = QLabel(title, card)
        label.setStyleSheet("color: #94a3b8; font-size: 12px;")
        val = QLabel(value, card)
        val.setStyleSheet("font-size: 18px; font-weight: bold;")
        box.addWidget(label)
        box.addWidget(val)
        parent_layout.addWidget(card)
        return val

    def refresh_risk(self):
        if hasattr(self, "bt_symbol"):
            current = self.bt_symbol.currentText()
            symbols = [s["symbol"] for s in StockService.get_all_stocks()]
            self.bt_symbol.blockSignals(True)
            self.bt_symbol.clear()
            self.bt_symbol.addItems(symbols)
            if current:
                self.bt_symbol.setCurrentText(current)
            self.bt_symbol.blockSignals(False)

        user = self.get_current_user()
        if not user:
            self.risk_score_lbl.setText("-")
            self.risk_label_lbl.setText("Log in to see risk")
            self.top_holding_lbl.setText("-")
            self.cash_pct_lbl.setText("-")
            self.sector_table.setRowCount(0)
            self.weight_table.setRowCount(0)
            return

        data = RiskService.analyze_user_portfolio(user["id"])
        self.risk_score_lbl.setText(f"{data['risk_score']:.0f} / 100")
        self.risk_label_lbl.setText(data["risk_label"])
        self.top_holding_lbl.setText(f"{data['top_holding_percent']:.1f}%")
        self.cash_pct_lbl.setText(f"{data['cash_percent']:.1f}%")

        sectors = data["sector_exposure"]
        self.sector_table.setRowCount(len(sectors))
        for r, (sector, weight) in enumerate(sectors.items()):
            self.sector_table.setItem(r, 0, QTableWidgetItem(sector))
            self.sector_table.setItem(r, 1, QTableWidgetItem(f"{weight:.1f}%"))

        holdings = data["holdings"]
        self.weight_table.setRowCount(len(holdings))
        limit = data["max_stock_weight_percent"]
        for r, item in enumerate(holdings):
            status = "OK" if item["weight"] <= limit else f"OVER LIMIT ({limit:.0f}%)"
            self.weight_table.setItem(r, 0, QTableWidgetItem(item["symbol"]))
            self.weight_table.setItem(r, 1, QTableWidgetItem(f"${item['value']:,.2f}"))
            self.weight_table.setItem(r, 2, QTableWidgetItem(f"{item['weight']:.1f}%"))
            cell = QTableWidgetItem(status)
            cell.setForeground(Qt.green if status == "OK" else Qt.red)
            self.weight_table.setItem(r, 3, cell)

    # -------------------------------------------------------------- backtest
    def _build_backtest_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        form = QHBoxLayout()
        self.bt_symbol = QComboBox(page)
        self.bt_symbol.setEditable(True)
        self.bt_symbol.addItems([s["symbol"] for s in StockService.get_all_stocks()])
        form.addWidget(QLabel("Symbol:", page))
        form.addWidget(self.bt_symbol, stretch=2)

        self.bt_strategy = QComboBox(page)
        for key, label in STRATEGIES.items():
            self.bt_strategy.addItem(key.replace("_", " ").title(), key)
        form.addWidget(self.bt_strategy, stretch=2)

        self.bt_cash = QDoubleSpinBox(page)
        self.bt_cash.setMaximum(10_000_000)
        self.bt_cash.setValue(10000)
        self.bt_cash.setDecimals(0)
        form.addWidget(QLabel("Start $:", page))
        form.addWidget(self.bt_cash)

        btn = QPushButton("Run Backtest", page)
        btn.setProperty("class", "btn-primary")
        btn.clicked.connect(self._run_backtest)
        form.addWidget(btn)
        layout.addLayout(form)

        self.bt_summary = QLabel("Run a backtest to see the equity curve.", page)
        self.bt_summary.setWordWrap(True)
        layout.addWidget(self.bt_summary)

        self.bt_plot = pg.PlotWidget(page)
        self.bt_plot.setBackground("#0b1220")
        self.bt_plot.showGrid(x=True, y=True, alpha=0.2)
        self.bt_plot.addLegend()
        layout.addWidget(self.bt_plot, stretch=1)
        return page

    def _run_backtest(self):
        result = BacktestService.run(
            self.bt_symbol.currentText(), self.bt_strategy.currentData(), self.bt_cash.value()
        )
        if result.get("status") != "success":
            self.bt_summary.setText(result.get("message", "Backtest failed."))
            return

        self.bt_summary.setText(
            f"{result['message']}   |   final equity ${result['final_equity']:,.2f}, "
            f"max drawdown {result['max_drawdown']:.1f}%, win rate {result['win_rate']:.0f}% "
            f"({result['round_trips']} round trips)"
        )
        self.bt_plot.clear()
        self.bt_plot.plot(result["equity_curve"], pen=pg.mkPen("#10b981", width=2), name="Strategy")
        self.bt_plot.plot(result["benchmark_curve"], pen=pg.mkPen("#60a5fa", width=2, style=Qt.DashLine), name="Buy & hold")

    # -------------------------------------------------------------- scenario
    def _build_scenario_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        form = QHBoxLayout()
        self.scenario_combo = QComboBox(page)
        for item in ScenarioService.list_scenarios():
            self.scenario_combo.addItem(item["label"], item["key"])
        form.addWidget(self.scenario_combo, stretch=3)

        btn = QPushButton("Run Stress Test", page)
        btn.setProperty("class", "btn-primary")
        btn.clicked.connect(self._run_scenario)
        form.addWidget(btn, stretch=1)
        layout.addLayout(form)

        note = QLabel(
            "Shocks prices by sector, publishes the news event and lets every AI agent react. "
            "This permanently moves prices - run it on a copy if you want a clean book.",
            page,
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #94a3b8; font-size: 11px;")
        layout.addWidget(note)

        self.scenario_output = QTextEdit(page)
        self.scenario_output.setReadOnly(True)
        layout.addWidget(self.scenario_output, stretch=1)
        return page

    def _run_scenario(self):
        key = self.scenario_combo.currentData()
        self.scenario_output.setPlainText("Running stress test...")
        self.tabs.repaint()
        result = ScenarioService.run(key)
        if result.get("status") != "success":
            self.scenario_output.setPlainText(result.get("message", "Scenario failed."))
            return

        lines = [f"SCENARIO: {result['label']}", f"News: {result['headline']}", ""]
        lines.append("Biggest repricings:")
        for move in result["moves"]:
            lines.append(
                f"  {move['symbol']:<14} {move['sector']:<12} ${move['old_price']:>9,.2f} -> "
                f"${move['new_price']:>9,.2f}  ({move['change_pct']:+.1f}%)"
            )
        lines.append("")
        lines.append(result["message"])
        self.scenario_output.setPlainText("\n".join(lines))
