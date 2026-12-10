from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QTabWidget, QTableWidget, QTableWidgetItem, QMessageBox, QHeaderView, QTextEdit
)
from PySide6.QtCore import Signal, Qt
from ui.components.chart_widget import StockChartWidget
from services.news_service import NewsService
from services.stock_service import StockService
from services.portfolio_service import PortfolioService
from utils.async_worker import BackgroundTask
from utils.money import fmt

class StockDetailView(QWidget):
    back_requested = Signal()
    trade_executed = Signal()

    def __init__(self, current_user_func, parent=None):
        super().__init__(parent)
        self.get_current_user = current_user_func
        self.current_symbol = None
        self.stock_data = None
        self._news_worker = None
        self._hist_worker = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)

        # Top Bar: Back Button & Title
        top_bar = QHBoxLayout()
        btn_back = QPushButton("← Back to Dashboard", self)
        btn_back.setProperty("class", "btn-secondary")
        btn_back.clicked.connect(self.back_requested.emit)
        top_bar.addWidget(btn_back)

        top_bar.addSpacing(15)

        self.title_lbl = QLabel("Stock Symbol", self)
        self.title_lbl.setProperty("class", "page-title")
        top_bar.addWidget(self.title_lbl)

        top_bar.addStretch()

        self.price_lbl = QLabel("$0.00", self)
        self.price_lbl.setStyleSheet("font-size: 24px; font-weight: bold; color: #10b981;")
        top_bar.addWidget(self.price_lbl)

        layout.addLayout(top_bar)
        layout.addSpacing(15)

        # Main Split: Left Chart & Stats (2/3), Right Trade Panel (1/3)
        main_content = QHBoxLayout()

        # Left Column
        left_col = QVBoxLayout()

        # Company description card
        self.desc_card = QWidget(self)
        self.desc_card.setProperty("class", "card-panel")
        desc_layout = QVBoxLayout(self.desc_card)
        self.company_desc = QLabel("", self.desc_card)
        self.company_desc.setWordWrap(True)
        self.company_desc.setStyleSheet("color: #94a3b8; font-size: 13px;")
        desc_layout.addWidget(self.company_desc)
        left_col.addWidget(self.desc_card)

        # Financial Metrics Row
        stats_row = QHBoxLayout()
        self.mcap_lbl = self._create_stat_box("Market Cap", "$0B", stats_row)
        self.pe_lbl = self._create_stat_box("P/E Ratio", "0.0", stats_row)
        self.div_lbl = self._create_stat_box("Dividend Yield", "0.0%", stats_row)
        self.vol_lbl = self._create_stat_box("24h Volume", "0", stats_row)
        left_col.addLayout(stats_row)

        # Tabbed Chart + Live Web News in left column so neither is squeezed
        detail_tabs = QTabWidget(self)
        self.chart_widget = StockChartWidget(detail_tabs)
        self.chart_widget.setMinimumHeight(260)
        detail_tabs.addTab(self.chart_widget, "📈 Price Chart")

        news_card = QWidget(detail_tabs)
        nl = QVBoxLayout(news_card)
        nl.setContentsMargins(10, 10, 10, 10)
        nl.setSpacing(10)
        n_hdr = QHBoxLayout()
        n_hdr.addWidget(QLabel("🌐 Live Web News & Gemini Insight", news_card))
        n_hdr.addStretch()
        self.btn_stock_news = QPushButton("Fetch Live News", news_card)
        self.btn_stock_news.setProperty("class", "btn-primary")
        self.btn_stock_news.setMinimumHeight(36)
        self.btn_stock_news.clicked.connect(self._fetch_stock_news)
        n_hdr.addWidget(self.btn_stock_news)
        nl.addLayout(n_hdr)

        self.stock_news_output = QTextEdit(news_card)
        self.stock_news_output.setReadOnly(True)
        self.stock_news_output.setMinimumHeight(200)
        self.stock_news_output.setPlaceholderText(
            "Click 'Fetch Live News' to search the internet and summarize catalysts with Gemini."
        )
        nl.addWidget(self.stock_news_output, stretch=1)
        detail_tabs.addTab(news_card, "🌐 Live Web News & AI")

        left_col.addWidget(detail_tabs, stretch=1)

        main_content.addLayout(left_col, stretch=2)

        # Right Column: Trade Panel Card
        right_card = QWidget(self)
        right_card.setProperty("class", "card-panel")
        right_layout = QVBoxLayout(right_card)

        trade_title = QLabel("Execute Trade Order", right_card)
        trade_title.setStyleSheet("font-size: 18px; font-weight: bold;")
        right_layout.addWidget(trade_title)

        # Holdings summary label
        self.user_holdings_lbl = QLabel("Your Holdings: 0 shares", right_card)
        self.user_holdings_lbl.setStyleSheet("color: #94a3b8; margin-bottom: 10px;")
        right_layout.addWidget(self.user_holdings_lbl)

        # Quantity Input
        right_layout.addWidget(QLabel("Share Quantity:", right_card))
        self.qty_input = QLineEdit("1", right_card)
        self.qty_input.textChanged.connect(self._update_total_cost)
        right_layout.addWidget(self.qty_input)

        # Total estimated cost
        self.total_cost_lbl = QLabel("Estimated Total: $0.00", right_card)
        self.total_cost_lbl.setStyleSheet("font-size: 15px; font-weight: bold; margin: 10px 0;")
        right_layout.addWidget(self.total_cost_lbl)

        # Buy & Sell Action Buttons
        btn_buy = QPushButton("BUY Stock", right_card)
        btn_buy.setProperty("class", "btn-primary")
        btn_buy.clicked.connect(self._handle_buy)
        right_layout.addWidget(btn_buy)

        btn_sell = QPushButton("SELL Stock", right_card)
        btn_sell.setProperty("class", "btn-danger")
        btn_sell.clicked.connect(self._handle_sell)
        right_layout.addWidget(btn_sell)

        right_layout.addSpacing(15)

        # Transactions table for this stock
        right_layout.addWidget(QLabel("Recent Transactions", right_card))
        self.txn_table = QTableWidget(0, 3, right_card)
        self.txn_table.setHorizontalHeaderLabels(["Type", "Qty", "Price"])
        self.txn_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        right_layout.addWidget(self.txn_table)

        main_content.addWidget(right_card, stretch=1)

        layout.addLayout(main_content)

    def _create_stat_box(self, label: str, val: str, parent_layout: QHBoxLayout) -> QLabel:
        card = QWidget(self)
        card.setProperty("class", "card-panel")
        l = QVBoxLayout(card)
        lbl_title = QLabel(label, card)
        lbl_title.setStyleSheet("color: #94a3b8; font-size: 11px;")
        lbl_val = QLabel(val, card)
        lbl_val.setStyleSheet("font-size: 16px; font-weight: bold;")
        l.addWidget(lbl_title)
        l.addWidget(lbl_val)
        parent_layout.addWidget(card)
        return lbl_val

    def load_stock_symbol(self, symbol: str):
        self.current_symbol = symbol
        stock_data = StockService.get_stock_by_symbol(symbol)
        if not stock_data:
            return

        self.stock_data = stock_data
        self.title_lbl.setText(f"{stock_data['name']} ({stock_data['symbol']})")
        self.price_lbl.setText(fmt(stock_data["price"]))
        self.company_desc.setText(stock_data.get("description", ""))

        mcap = stock_data.get("market_cap")
        pe = stock_data.get("pe_ratio")
        div_yield = stock_data.get("dividend_yield")
        volume = stock_data.get("volume")
        self.mcap_lbl.setText(f"${mcap:,.0f}B" if mcap is not None else "N/A")
        self.pe_lbl.setText(f"{pe:.1f}" if pe is not None else "N/A")
        self.div_lbl.setText(f"{div_yield:.2f}%" if div_yield is not None else "N/A")
        self.vol_lbl.setText(f"{volume:,.0f}" if volume is not None else "N/A")

        # Set chart data
        hist_prices = [h["price"] for h in stock_data.get("history", [])]
        self.chart_widget.set_data(hist_prices)

        self.refresh_user_data()
        self._update_total_cost()
        self.stock_news_output.clear()

        self._hist_worker = BackgroundTask(StockService.refresh_stock_history_and_quote, symbol, parent=self)
        self._hist_worker.finished_ok.connect(lambda data, sym=symbol: self._on_live_detail_ready(sym, data))
        self._hist_worker.start()

    def _on_live_detail_ready(self, symbol: str, data: dict | None):
        if not data or self.current_symbol != symbol:
            return
        self.stock_data = data
        self.price_lbl.setText(fmt(data["price"]))
        hist_prices = [h["price"] for h in data.get("history", [])]
        if hist_prices:
            self.chart_widget.set_data(hist_prices)
        self._update_total_cost()

    def refresh_user_data(self):
        user = self.get_current_user()
        if not user or not self.current_symbol:
            self.user_holdings_lbl.setText("Log in to trade stock.")
            return

        portfolio = PortfolioService.get_user_portfolio(user["id"])
        holdings = [h for h in portfolio["holdings"] if h["symbol"] == self.current_symbol]
        qty = holdings[0]["quantity"] if holdings else 0.0
        avg_price = holdings[0]["average_buy_price"] if holdings else 0.0

        self.user_holdings_lbl.setText(
            f"Your Holdings: {qty} shares (Avg. Buy: {fmt(avg_price)})"
        )

        # Load transactions
        txns = StockService.get_user_transactions(user["id"], self.current_symbol)
        self.txn_table.setRowCount(len(txns))
        for r, t in enumerate(txns):
            self.txn_table.setItem(r, 0, QTableWidgetItem(t["type"].upper()))
            self.txn_table.setItem(r, 1, QTableWidgetItem(str(t["quantity"])))
            self.txn_table.setItem(r, 2, QTableWidgetItem(fmt(t["price"])))

    def update_stock_tick(self, data: dict):
        if self.current_symbol and data.get("symbol") == self.current_symbol:
            new_price = data.get("price", 0.0)
            self.price_lbl.setText(fmt(new_price))
            self.chart_widget.add_point(new_price)
            if self.stock_data:
                self.stock_data["price"] = new_price
            self._update_total_cost()

    def _update_total_cost(self):
        if not self.stock_data:
            return
        try:
            qty = float(self.qty_input.text())
            total = qty * self.stock_data["price"]
            self.total_cost_lbl.setText(f"Estimated Total: {fmt(total)}")
        except ValueError:
            self.total_cost_lbl.setText(f"Estimated Total: {fmt(0)}")

    def _handle_buy(self):
        user = self.get_current_user()
        if not user:
            QMessageBox.warning(self, "Auth Required", "Please log in to trade.")
            return

        try:
            qty = float(self.qty_input.text())
            res = StockService.buy_stock(user["id"], self.current_symbol, qty)
            if res["status"] == "success":
                QMessageBox.information(self, "Success", res["message"])
                self.refresh_user_data()
                self.trade_executed.emit()
            else:
                QMessageBox.warning(self, "Trade Failed", res["message"])
        except ValueError:
            QMessageBox.warning(self, "Input Error", "Please enter a valid numeric quantity.")

    def _fetch_stock_news(self):
        if not self.current_symbol:
            return
        self.stock_news_output.setPlainText(
            f"Searching internet & asking Gemini about {self.current_symbol}..."
        )
        self.btn_stock_news.setEnabled(False)
        self._news_worker = BackgroundTask(NewsService.fetch_and_explain, self.current_symbol, parent=self)
        self._news_worker.finished_ok.connect(self._on_stock_news_ready)
        self._news_worker.failed.connect(self._on_stock_news_failed)
        self._news_worker.start()

    def _on_stock_news_ready(self, result: dict):
        self.btn_stock_news.setEnabled(True)
        exp = result.get("explanation") or {}
        lines = [
            f"AI ({exp.get('provider', 'n/a')}/{exp.get('model', 'n/a')}) | "
            f"Sentiment: {exp.get('sentiment', 'n/a')} | Impact: {exp.get('impact', 'n/a')}",
            exp.get("summary", ""),
        ]
        for pt in exp.get("key_points") or []:
            lines.append(f"• {pt}")
        items = result.get("items") or []
        if items:
            lines.append("")
            lines.append("Headlines:")
            for it in items[:4]:
                lines.append(f"- {it.get('title', '')}")
        sources = exp.get("sources") or []
        if sources:
            lines.append("")
            lines.append("Web sources:")
            for src in sources[:4]:
                lines.append(f"• {src.get('title', src.get('url', ''))}: {src.get('url', '')}")
        self.stock_news_output.setPlainText("\n".join(lines))

    def _on_stock_news_failed(self, err: str):
        self.btn_stock_news.setEnabled(True)
        self.stock_news_output.setPlainText(f"Could not fetch live news: {err}")

    def _handle_sell(self):
        user = self.get_current_user()
        if not user:
            QMessageBox.warning(self, "Auth Required", "Please log in to trade.")
            return

        try:
            qty = float(self.qty_input.text())
            res = StockService.sell_stock(user["id"], self.current_symbol, qty)
            if res["status"] == "success":
                QMessageBox.information(self, "Success", res["message"])
                self.refresh_user_data()
                self.trade_executed.emit()
            else:
                QMessageBox.warning(self, "Trade Failed", res["message"])
        except ValueError:
            QMessageBox.warning(self, "Input Error", "Please enter a valid numeric quantity.")

    def _fetch_stock_news(self):
        if not self.current_symbol:
            return
        self.stock_news_output.setPlainText(
            f"Searching internet & asking Gemini about {self.current_symbol}..."
        )
        self.btn_stock_news.setEnabled(False)
        self._news_worker = BackgroundTask(NewsService.fetch_and_explain, self.current_symbol, parent=self)
        self._news_worker.finished_ok.connect(self._on_stock_news_ready)
        self._news_worker.failed.connect(self._on_stock_news_failed)
        self._news_worker.start()

    def _on_stock_news_ready(self, result: dict):
        self.btn_stock_news.setEnabled(True)
        exp = result.get("explanation") or {}
        lines = [
            f"AI ({exp.get('provider', 'n/a')}/{exp.get('model', 'n/a')}) | "
            f"Sentiment: {exp.get('sentiment', 'n/a')} | Impact: {exp.get('impact', 'n/a')}",
            exp.get("summary", ""),
        ]
        for pt in exp.get("key_points") or []:
            lines.append(f"• {pt}")
        items = result.get("items") or []
        if items:
            lines.append("")
            lines.append("Headlines:")
            for it in items[:4]:
                lines.append(f"- {it.get('title', '')}")
        sources = exp.get("sources") or []
        if sources:
            lines.append("")
            lines.append("Web sources:")
            for src in sources[:4]:
                lines.append(f"• {src.get('title', src.get('url', ''))}: {src.get('url', '')}")
        self.stock_news_output.setPlainText("\n".join(lines))

    def _on_stock_news_failed(self, err: str):
        self.btn_stock_news.setEnabled(True)
        self.stock_news_output.setPlainText(f"Could not fetch live news: {err}")
