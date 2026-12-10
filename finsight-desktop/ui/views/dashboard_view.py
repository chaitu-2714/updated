from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QComboBox,
    QScrollArea, QGridLayout, QPushButton, QTextEdit, QFrame, QMessageBox
)
from PySide6.QtCore import Signal, Qt, QTimer
from ui.components.stock_card import StockCard
from services.news_service import NewsService
from services.stock_service import StockService
from utils.async_worker import BackgroundTask

class DashboardView(QWidget):
    stock_selected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.stock_cards = {} # symbol -> StockCard
        self._news_worker = None
        self._sync_worker = None
        self._add_worker = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        # Header Row: Title & Primary Market News Button
        header = QHBoxLayout()
        header.setSpacing(12)
        title_box = QVBoxLayout()
        title_box.setSpacing(4)
        title = QLabel("Stock Market Dashboard", self)
        title.setProperty("class", "page-title")
        sub = QLabel("Live market prices with automatic fallback to simulation", self)
        sub.setStyleSheet("color: #94a3b8; font-size: 13px;")
        self.sub_lbl = sub
        title_box.addWidget(title)
        title_box.addWidget(sub)
        header.addLayout(title_box)

        header.addStretch()

        self.btn_sync_live = QPushButton("🔄 Sync Live Prices", self)
        self.btn_sync_live.setProperty("class", "btn-secondary")
        self.btn_sync_live.setMinimumHeight(38)
        self.btn_sync_live.clicked.connect(self._sync_live_prices)
        header.addWidget(self.btn_sync_live)

        self.btn_market_news = QPushButton("🌐 AI Market News", self)
        self.btn_market_news.setProperty("class", "btn-primary")
        self.btn_market_news.setMinimumHeight(38)
        self.btn_market_news.clicked.connect(self._fetch_market_news)
        header.addWidget(self.btn_market_news)

        layout.addLayout(header)

        # Toolbar Row: Search + Sector Filter + Add Live Stock
        live_bar = QHBoxLayout()
        live_bar.setSpacing(10)

        self.search_input = QLineEdit(self)
        self.search_input.setPlaceholderText("🔍 Filter stocks by symbol or name...")
        self.search_input.setMinimumHeight(38)
        self.search_input.textChanged.connect(self._filter_stocks)
        live_bar.addWidget(self.search_input, stretch=2)

        self.sector_combo = QComboBox(self)
        self.sector_combo.setMinimumHeight(38)
        self.sector_combo.addItems([
            "All Sectors", "Technology", "Finance", "Healthcare", "Energy",
            "Consumer", "Automotive", "Industrials", "Media"
        ])
        self.sector_combo.currentTextChanged.connect(self._filter_stocks)
        live_bar.addWidget(self.sector_combo, stretch=1)

        self.add_stock_input = QLineEdit(self)
        self.add_stock_input.setMinimumHeight(38)
        self.add_stock_input.setPlaceholderText("Add live stock (e.g. WIPRO.NS, Zomato, NVDA)")
        self.add_stock_input.returnPressed.connect(self._add_live_stock)
        live_bar.addWidget(self.add_stock_input, stretch=2)

        self.btn_add_live = QPushButton("+ Add Live Stock", self)
        self.btn_add_live.setProperty("class", "btn-secondary")
        self.btn_add_live.setMinimumHeight(38)
        self.btn_add_live.clicked.connect(self._add_live_stock)
        live_bar.addWidget(self.btn_add_live)

        layout.addLayout(live_bar)

        # Collapsible Live AI Market News Brief (online LLM + internet search)
        self.market_news_card = QFrame(self)
        self.market_news_card.setProperty("class", "card-panel")
        self.market_news_card.setVisible(False)
        mn_layout = QVBoxLayout(self.market_news_card)

        mn_hdr = QHBoxLayout()
        mn_hdr.addWidget(QLabel("🌐 Live AI Market News Brief (Gemini Web Search)", self.market_news_card))
        mn_hdr.addStretch()
        btn_hide = QPushButton("Hide", self.market_news_card)
        btn_hide.setProperty("class", "btn-secondary")
        btn_hide.clicked.connect(lambda: self.market_news_card.setVisible(False))
        mn_hdr.addWidget(btn_hide)
        mn_layout.addLayout(mn_hdr)

        self.market_news_output = QTextEdit(self.market_news_card)
        self.market_news_output.setReadOnly(True)
        self.market_news_output.setMaximumHeight(165)
        mn_layout.addWidget(self.market_news_output)

        layout.addWidget(self.market_news_card)
        layout.addSpacing(10)

        # Scrollable Grid of Stock Cards
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        self.grid_container = QWidget()
        self.grid_layout = QGridLayout(self.grid_container)
        self.grid_layout.setContentsMargins(0, 0, 0, 0)
        self.grid_layout.setSpacing(15)

        scroll.setWidget(self.grid_container)
        layout.addWidget(scroll)

        self.load_stocks()
        QTimer.singleShot(200, self._sync_live_prices)

    def load_stocks(self, highlight_symbol: str | None = None):
        """Fetch all stocks from database and populate stock cards grid."""
        stocks = StockService.get_all_stocks()
        if highlight_symbol:
            # Show the newly added/updated stock at the top so the user sees it immediately
            stocks.sort(key=lambda s: 0 if s["symbol"] == highlight_symbol else 1)

        # Properly remove old cards from grid_layout before adding replacements
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self.stock_cards.clear()

        cols = 3
        for idx, stock in enumerate(stocks):
            card = StockCard(stock, self)
            card.stock_selected.connect(self.stock_selected.emit)

            row = idx // cols
            col = idx % cols
            self.grid_layout.addWidget(card, row, col)
            self.stock_cards[stock["symbol"]] = card

    def set_data_source(self, mode: str):
        """Show whether prices are live market quotes or simulated."""
        if mode == "live":
            self.sub_lbl.setText("LIVE market data - real quotes from the market feed")
        else:
            self.sub_lbl.setText(
                "Simulated prices - live feed unavailable, retrying automatically in the background"
            )

    def update_stock_tick(self, data: dict):
        """Receive live price tick signal from SimulationWorker."""
        symbol = data.get("symbol")
        if symbol in self.stock_cards:
            self.stock_cards[symbol].update_price(
                data.get("price", 0.0),
                data.get("change_pct", 0.0)
            )

    def _filter_stocks(self):
        query = self.search_input.text().strip().lower()
        sector = self.sector_combo.currentText()

        stocks = StockService.get_all_stocks()

        # Hide / show cards
        for stock in stocks:
            symbol = stock["symbol"]
            name = stock["name"].lower()
            sec = stock["sector"]

            matches_query = (not query) or (query in symbol.lower() or query in name)
            matches_sector = (sector == "All Sectors") or (sec.lower() == sector.lower())

            if symbol in self.stock_cards:
                self.stock_cards[symbol].setVisible(matches_query and matches_sector)

    def _fetch_market_news(self):
        symbols = list(self.stock_cards.keys())
        query = self.search_input.text().strip()
        self.market_news_card.setVisible(True)
        self.market_news_output.setPlainText("Searching internet & asking Gemini for live market news...")
        self.btn_market_news.setEnabled(False)

        self._news_worker = BackgroundTask(
            NewsService.fetch_live_market_brief, symbols=symbols, query=query, parent=self
        )
        self._news_worker.finished_ok.connect(self._on_market_news_ready)
        self._news_worker.failed.connect(self._on_market_news_failed)
        self._news_worker.start()

    def _on_market_news_ready(self, brief: dict):
        self.btn_market_news.setEnabled(True)
        self.market_news_output.setPlainText(NewsService.format_brief(brief))

    def _on_market_news_failed(self, err: str):
        self.btn_market_news.setEnabled(True)
        self.market_news_output.setPlainText(f"Could not fetch live market news: {err}")

    def _sync_live_prices(self):
        if self._sync_worker is not None and self._sync_worker.isRunning():
            return
        self.btn_sync_live.setEnabled(False)
        self.btn_sync_live.setText("Syncing...")
        self._sync_worker = BackgroundTask(StockService.sync_all_live_stocks, parent=self)
        self._sync_worker.finished_ok.connect(self._on_live_sync_done)
        self._sync_worker.failed.connect(self._on_live_sync_failed)
        self._sync_worker.start()

    def _on_live_sync_done(self, res: dict):
        self.btn_sync_live.setEnabled(True)
        self.btn_sync_live.setText("🔄 Sync Live Prices")
        quotes = res.get("quotes") or {}
        for sym, quote in quotes.items():
            if sym in self.stock_cards and quote.get("price"):
                self.stock_cards[sym].update_price(
                    float(quote["price"]),
                    float(quote.get("change_pct", 0.0)),
                )
        if quotes:
            self.set_data_source("live")

    def _on_live_sync_failed(self, _err: str):
        self.btn_sync_live.setEnabled(True)
        self.btn_sync_live.setText("🔄 Sync Live Prices")

    def _add_live_stock(self):
        symbol = self.add_stock_input.text().strip()
        if not symbol:
            QMessageBox.warning(self, "Input Error", "Enter a stock ticker or company name (e.g. NVDA, Reliance, WIPRO.NS).")
            return
        self.btn_add_live.setEnabled(False)
        self.btn_add_live.setText("Fetching...")
        self._add_worker = BackgroundTask(StockService.add_or_sync_live_stock, symbol, parent=self)
        self._add_worker.finished_ok.connect(self._on_add_live_done)
        self._add_worker.failed.connect(self._on_add_live_failed)
        self._add_worker.start()

    def _on_add_live_done(self, res: dict):
        self.btn_add_live.setEnabled(True)
        self.btn_add_live.setText("+ Add Live Stock")
        if res.get("status") != "success":
            QMessageBox.warning(self, "Live Stock Error", res.get("message", "Could not fetch stock."))
            return
        self.add_stock_input.clear()
        self.search_input.clear()
        self.sector_combo.setCurrentIndex(0)
        sym = res.get("symbol")
        self.load_stocks(highlight_symbol=sym)
        stock = res.get("stock") or {}
        if sym in self.stock_cards and stock.get("price"):
            self.stock_cards[sym].update_price(float(stock["price"]), float(res.get("change_pct", 0.0)))
        self.set_data_source("live")
        QMessageBox.information(self, "Live Stock Ready", res.get("message", "Live stock updated."))

    def _on_add_live_failed(self, err: str):
        self.btn_add_live.setEnabled(True)
        self.btn_add_live.setText("+ Add Live Stock")
        QMessageBox.warning(self, "Live Stock Error", err)
