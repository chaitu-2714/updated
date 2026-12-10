from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QMessageBox, QInputDialog
)
from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import QDialog, QTextEdit, QFileDialog

import pyqtgraph as pg

from services.equity_service import EquityService
from services.portfolio_service import PortfolioService
from services.stock_service import StockService
from services.tax_service import TaxService
from utils.money import fmt

class PortfolioView(QWidget):
    stock_selected = Signal(str)
    portfolio_updated = Signal()

    def __init__(self, current_user_func, parent=None):
        super().__init__(parent)
        self.get_current_user = current_user_func

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)

        # Title row with tax report button
        header = QHBoxLayout()
        title = QLabel("User Financial Portfolio", self)
        title.setProperty("class", "page-title")
        header.addWidget(title)
        header.addStretch()

        self.btn_tax = QPushButton("Tax / Realized P&L", self)
        self.btn_tax.setProperty("class", "btn-secondary")
        self.btn_tax.clicked.connect(self._open_tax_dialog)
        header.addWidget(self.btn_tax)

        self.btn_equity = QPushButton("Refresh Equity Curve", self)
        self.btn_equity.setProperty("class", "btn-secondary")
        self.btn_equity.clicked.connect(lambda: self._update_equity_chart(force=True))
        header.addWidget(self.btn_equity)

        layout.addLayout(header)
        layout.addSpacing(10)

        # Net worth history chart
        self.equity_plot = pg.PlotWidget(self)
        self.equity_plot.setBackground("#0b1220")
        self.equity_plot.showGrid(x=True, y=True, alpha=0.2)
        self.equity_plot.setMaximumHeight(150)
        self.equity_plot.setMinimumHeight(120)
        layout.addWidget(self.equity_plot)
        layout.addSpacing(10)

        # Financial Summary Cards Row
        summary_row = QHBoxLayout()
        self.balance_lbl = self._create_card("Cash Balance", "$100,000.00", summary_row)
        self.port_val_lbl = self._create_card("Portfolio Valuation", "$0.00", summary_row)
        self.net_worth_lbl = self._create_card("Total Net Worth", "$100,000.00", summary_row)
        self.pnl_lbl = self._create_card("Total Profit / Loss", "$0.00", summary_row)
        layout.addLayout(summary_row)

        layout.addSpacing(20)

        # Holdings Table Header
        h_title = QLabel("Active Stock Holdings", self)
        h_title.setStyleSheet("font-size: 16px; font-weight: bold;")
        layout.addWidget(h_title)

        self.holdings_table = QTableWidget(0, 8, self)
        self.holdings_table.setHorizontalHeaderLabels([
            "Symbol", "Company Name", "Shares Owned", "Avg Buy Price",
            "Current Price", "Market Value", "P&L (%)", "Quick Action"
        ])
        self.holdings_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.holdings_table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeToContents)
        self.holdings_table.verticalHeader().setDefaultSectionSize(46)
        layout.addWidget(self.holdings_table, stretch=1)

        layout.addSpacing(15)

        # Transactions Log Table Header
        t_title = QLabel("Transaction Audit Log", self)
        t_title.setStyleSheet("font-size: 16px; font-weight: bold;")
        layout.addWidget(t_title)

        self.txn_table = QTableWidget(0, 5, self)
        self.txn_table.setHorizontalHeaderLabels([
            "Timestamp", "Stock Symbol", "Type", "Quantity", "Price"
        ])
        self.txn_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.txn_table, stretch=1)

    def _create_card(self, label: str, default_val: str, parent_layout: QHBoxLayout) -> QLabel:
        card = QWidget(self)
        card.setProperty("class", "card-panel")
        l = QVBoxLayout(card)
        t = QLabel(label, card)
        t.setStyleSheet("color: #94a3b8; font-size: 12px;")
        v = QLabel(default_val, card)
        v.setStyleSheet("font-size: 18px; font-weight: bold;")
        l.addWidget(t)
        l.addWidget(v)
        parent_layout.addWidget(card)
        return v

    def refresh_portfolio(self):
        user = self.get_current_user()
        if not user:
            self.balance_lbl.setText(fmt(0))
            self.port_val_lbl.setText(fmt(0))
            self.net_worth_lbl.setText(fmt(0))
            self.pnl_lbl.setText(fmt(0))
            self.holdings_table.setRowCount(0)
            self.txn_table.setRowCount(0)
            self.equity_plot.clear()
            return

        port = PortfolioService.get_user_portfolio(user["id"])
        self.balance_lbl.setText(fmt(port["balance"]))
        self.port_val_lbl.setText(fmt(port["total_portfolio_value"]))
        self.net_worth_lbl.setText(fmt(port["total_net_worth"]))

        pnl = port["total_pnl"]
        if pnl >= 0:
            self.pnl_lbl.setText("+" + fmt(pnl))
            self.pnl_lbl.setStyleSheet("font-size: 18px; font-weight: bold; color: #10b981;")
        else:
            self.pnl_lbl.setText("-" + fmt(abs(pnl)))
            self.pnl_lbl.setStyleSheet("font-size: 18px; font-weight: bold; color: #ef4444;")

        self._update_equity_chart()

        # Populate Holdings (reset rows first so old cell widgets are destroyed)
        holdings = port["holdings"]
        self.holdings_table.setRowCount(0)
        self.holdings_table.setRowCount(len(holdings))
        for r, h in enumerate(holdings):
            self.holdings_table.setItem(r, 0, QTableWidgetItem(h["symbol"]))
            self.holdings_table.setItem(r, 1, QTableWidgetItem(h["name"]))
            self.holdings_table.setItem(r, 2, QTableWidgetItem(str(h["quantity"])))
            self.holdings_table.setItem(r, 3, QTableWidgetItem(fmt(h["average_buy_price"])))
            self.holdings_table.setItem(r, 4, QTableWidgetItem(fmt(h["current_price"])))
            self.holdings_table.setItem(r, 5, QTableWidgetItem(fmt(h["current_value"])))

            pnl_item = QTableWidgetItem(f"{h['pnl_percent']:.2f}% ({fmt(h['pnl'])})")
            if h["pnl"] >= 0:
                pnl_item.setForeground(Qt.green)
            else:
                pnl_item.setForeground(Qt.red)
            self.holdings_table.setItem(r, 6, pnl_item)

            btn_sell = QPushButton("Sell", self)
            btn_sell.setFixedHeight(28)
            btn_sell.setProperty("class", "btn-danger")
            btn_sell.clicked.connect(lambda _, sym=h["symbol"], max_q=h["quantity"]: self._sell_holding(sym, max_q))
            self.holdings_table.setCellWidget(r, 7, btn_sell)

        # Populate Transactions
        txns = StockService.get_user_transactions(user["id"])
        self.txn_table.setRowCount(0)
        self.txn_table.setRowCount(len(txns))
        for r, t in enumerate(txns):
            self.txn_table.setItem(r, 0, QTableWidgetItem(t["timestamp"]))
            self.txn_table.setItem(r, 1, QTableWidgetItem(t["symbol"]))
            self.txn_table.setItem(r, 2, QTableWidgetItem(t["type"].upper()))
            self.txn_table.setItem(r, 3, QTableWidgetItem(str(t["quantity"])))
            self.txn_table.setItem(r, 4, QTableWidgetItem(fmt(t["price"])))

    def _update_equity_chart(self, force: bool = False):
        user = self.get_current_user()
        if not user:
            return
        EquityService.snapshot(user["id"], force=force)
        history = EquityService.history(user["id"], limit=200)
        self.equity_plot.clear()
        if len(history) < 2:
            return
        values = [point["net_worth"] for point in history]
        self.equity_plot.plot(values, pen=pg.mkPen("#10b981", width=2))
        stats = EquityService.drawdown(user["id"])
        self.equity_plot.setTitle(
            f"Net worth history - max drawdown {stats['max_drawdown']:.1f}%",
            color="#94a3b8",
            size="9pt",
        )

    def _open_tax_dialog(self):
        user = self.get_current_user()
        if not user:
            QMessageBox.warning(self, "Login Required", "Please log in to see the realised P&L report.")
            return

        data = TaxService.realized_pnl(user["id"])
        summary = data["summary"]

        dialog = QDialog(self)
        dialog.setWindowTitle("Realized P&L (FIFO) - STCG / LTCG")
        dialog.resize(880, 560)
        dlg_layout = QVBoxLayout(dialog)

        head = QLabel(
            f"Realized: {fmt(summary['realized_total'])}   |   STCG: {fmt(summary['stcg'])}   |   "
            f"LTCG: {fmt(summary['ltcg'])}   |   {summary['sells']} sells "
            f"({summary['wins']} wins / {summary['losses']} losses)",
            dialog,
        )
        head.setWordWrap(True)
        dlg_layout.addWidget(head)

        table = QTableWidget(0, 9, dialog)
        table.setHorizontalHeaderLabels(
            ["Date", "Symbol", "Qty", "Sell", "Cost basis", "Proceeds", "Gain", "Days held", "Bucket"]
        )
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(8, QHeaderView.ResizeToContents)
        rows = data["rows"]
        table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            values = [
                row["date"], row["symbol"], f"{row['quantity']:g}", fmt(row["sell_price"]),
                fmt(row["cost_basis"]), fmt(row["proceeds"]), fmt(row["gain"]),
                row["holding_days"], row["bucket"],
            ]
            for c, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if c == 6:
                    cell.setForeground(Qt.green if row["gain"] >= 0 else Qt.red)
                table.setItem(r, c, cell)
        dlg_layout.addWidget(table, stretch=1)

        if not rows:
            dlg_layout.addWidget(QLabel("No realised trades yet - sell something to build this report.", dialog))

        btn_row = QHBoxLayout()
        btn_export = QPushButton("Export CSV", dialog)
        btn_export.setProperty("class", "btn-primary")

        def export():
            path, _ = QFileDialog.getSaveFileName(dialog, "Save tax report", "realized_pnl.csv", "CSV files (*.csv)")
            if not path:
                return
            res = TaxService.export_csv(user["id"], path)
            QMessageBox.information(dialog, "Export", res["message"])

        btn_export.clicked.connect(export)
        btn_row.addWidget(btn_export)
        btn_row.addStretch()
        close_btn = QPushButton("Close", dialog)
        close_btn.clicked.connect(dialog.accept)
        btn_row.addWidget(close_btn)
        dlg_layout.addLayout(btn_row)

        dialog.exec()

    def _sell_holding(self, symbol: str, max_qty: float):
        user = self.get_current_user()
        if not user:
            return

        qty, ok = QInputDialog.getDouble(
            self, "Sell Shares", f"Enter quantity of {symbol} to sell (Max {max_qty}):",
            value=max_qty, minValue=min(0.01, max_qty), maxValue=max_qty, decimals=4
        )
        if ok and qty > 0:
            res = StockService.sell_stock(user["id"], symbol, qty)
            if res["status"] == "success":
                QMessageBox.information(self, "Success", res["message"])
                self.refresh_portfolio()
                self.portfolio_updated.emit()
            else:
                QMessageBox.warning(self, "Error", res["message"])
