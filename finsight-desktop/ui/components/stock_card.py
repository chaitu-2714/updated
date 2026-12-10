from PySide6.QtWidgets import QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
from PySide6.QtCore import Signal, Qt

from utils.money import fmt

class StockCard(QFrame):
    # Emits stock symbol when clicked or when "Trade" is clicked
    stock_selected = Signal(str)

    def __init__(self, stock_data: dict, parent=None):
        super().__init__(parent)
        self.stock_data = stock_data
        self.symbol = stock_data.get("symbol", "")

        self.setProperty("class", "stock-card")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(168)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)

        # Header row: Symbol & Sector Badge
        header = QHBoxLayout()
        self.symbol_lbl = QLabel(self.symbol, self)
        self.symbol_lbl.setStyleSheet("font-size: 16px; font-weight: bold;")
        header.addWidget(self.symbol_lbl)

        header.addStretch()

        self.sector_lbl = QLabel(stock_data.get("sector", "General"), self)
        self.sector_lbl.setStyleSheet(
            "background-color: #334155; color: #94a3b8; padding: 2px 8px; "
            "border-radius: 6px; font-size: 11px; font-weight: 500;"
        )
        header.addWidget(self.sector_lbl)
        layout.addLayout(header)

        # Stock Name
        self.name_lbl = QLabel(stock_data.get("name", ""), self)
        self.name_lbl.setStyleSheet("color: #94a3b8; font-size: 12px;")
        layout.addWidget(self.name_lbl)

        layout.addSpacing(10)

        # Price row & Change %
        price_row = QHBoxLayout()
        self.price_lbl = QLabel(fmt(stock_data.get("price", 0.0)), self)
        self.price_lbl.setStyleSheet("font-size: 20px; font-weight: bold;")
        price_row.addWidget(self.price_lbl)

        price_row.addStretch()

        self.change_lbl = QLabel("+0.00%", self)
        self.change_lbl.setProperty("class", "positive")
        price_row.addWidget(self.change_lbl)

        layout.addLayout(price_row)

        layout.addSpacing(10)

        # Quick Action Button
        self.trade_btn = QPushButton("View & Trade", self)
        self.trade_btn.setProperty("class", "btn-primary")
        self.trade_btn.clicked.connect(self._on_click)
        layout.addWidget(self.trade_btn)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        self._on_click()

    def _on_click(self):
        self.stock_selected.emit(self.symbol)

    def update_price(self, new_price: float, change_pct: float):
        self.price_lbl.setText(fmt(new_price))
        if change_pct >= 0:
            self.change_lbl.setText(f"+{change_pct:.2f}%")
            self.change_lbl.setProperty("class", "positive")
        else:
            self.change_lbl.setText(f"{change_pct:.2f}%")
            self.change_lbl.setProperty("class", "negative")
        self.change_lbl.setStyle(self.change_lbl.style())
