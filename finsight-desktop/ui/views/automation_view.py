from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTableWidget,
    QTableWidgetItem, QHeaderView, QTabWidget, QComboBox, QMessageBox, QDoubleSpinBox
)
from PySide6.QtCore import Qt

from services.agent_service import AgentService
from services.automation_service import ALERT_DIRECTIONS, ORDER_TYPES, AlertService, OrderService
from services.copy_trade_service import CopyTradeService
from services.stock_service import StockService
from utils.money import fmt


class AutomationView(QWidget):
    """Automatic orders (stop-loss / take-profit / limit) and price alerts."""

    def __init__(self, current_user_func, parent=None):
        super().__init__(parent)
        self.get_current_user = current_user_func

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)

        title = QLabel("Automation - Orders & Alerts", self)
        title.setProperty("class", "page-title")
        sub = QLabel(
            "Orders fire automatically on every price tick; alerts raise a desktop notification when a level is hit",
            self,
        )
        sub.setStyleSheet("color: #94a3b8; font-size: 13px;")
        layout.addWidget(title)
        layout.addWidget(sub)
        layout.addSpacing(12)

        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_orders_tab(), "Auto Orders")
        self.tabs.addTab(self._build_alerts_tab(), "Price Alerts")
        self.tabs.addTab(self._build_copy_tab(), "Copy Trade")
        layout.addWidget(self.tabs, stretch=1)

        self.refresh_all()

    # ---------------------------------------------------------------- orders
    def _build_orders_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        form = QHBoxLayout()
        self.order_symbol = QComboBox(page)
        self.order_symbol.setEditable(True)
        self.order_symbol.addItems([s["symbol"] for s in StockService.get_all_stocks()])
        form.addWidget(QLabel("Symbol:", page))
        form.addWidget(self.order_symbol, stretch=2)

        self.order_type = QComboBox(page)
        for key, label in ORDER_TYPES.items():
            self.order_type.addItem(f"{key.replace('_', ' ').title()}", key)
        form.addWidget(self.order_type, stretch=2)

        self.order_trigger = QDoubleSpinBox(page)
        self.order_trigger.setMaximum(1_000_000)
        self.order_trigger.setDecimals(2)
        self.order_trigger.setValue(100.0)
        form.addWidget(QLabel("Trigger $:", page))
        form.addWidget(self.order_trigger)

        self.order_qty = QDoubleSpinBox(page)
        self.order_qty.setMaximum(1_000_000)
        self.order_qty.setDecimals(2)
        self.order_qty.setValue(1.0)
        form.addWidget(QLabel("Qty:", page))
        form.addWidget(self.order_qty)

        btn_place = QPushButton("Place Order", page)
        btn_place.setProperty("class", "btn-primary")
        btn_place.clicked.connect(self._place_order)
        form.addWidget(btn_place)
        layout.addLayout(form)

        self.orders_table = QTableWidget(0, 8, page)
        self.orders_table.setHorizontalHeaderLabels(
            ["ID", "Symbol", "Type", "Side", "Trigger", "Qty", "Status", "Note"]
        )
        self.orders_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.orders_table, stretch=1)

        btn_row = QHBoxLayout()
        btn_refresh = QPushButton("Refresh", page)
        btn_refresh.clicked.connect(self.refresh_orders)
        btn_row.addWidget(btn_refresh)
        btn_cancel = QPushButton("Cancel Selected Order", page)
        btn_cancel.setProperty("class", "btn-danger")
        btn_cancel.clicked.connect(self._cancel_order)
        btn_row.addWidget(btn_cancel)
        btn_row.addStretch()
        layout.addLayout(btn_row)
        return page

    def _place_order(self):
        user = self.get_current_user()
        if not user:
            QMessageBox.warning(self, "Login Required", "Please log in to place orders.")
            return
        res = OrderService.create_order(
            user["id"],
            self.order_symbol.currentText(),
            self.order_type.currentData(),
            self.order_trigger.value(),
            self.order_qty.value(),
        )
        if res["status"] == "success":
            QMessageBox.information(self, "Order Placed", res["message"])
            self.refresh_orders()
        else:
            QMessageBox.warning(self, "Order Failed", res["message"])

    def _cancel_order(self):
        user = self.get_current_user()
        if not user:
            return
        row = self.orders_table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "No Selection", "Select an order in the table first.")
            return
        item = self.orders_table.item(row, 0)
        if item is None:
            return
        order_id = int(item.text())
        res = OrderService.cancel_order(order_id, user["id"])
        QMessageBox.information(self, "Order", res["message"])
        self.refresh_orders()

    def refresh_orders(self):
        user = self.get_current_user()
        rows = OrderService.list_orders(user["id"]) if user else []
        self.orders_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            values = [
                row["id"], row["symbol"], row["order_type"].replace("_", " "), row["side"],
                f"${row['trigger_price']:,.2f}", f"{row['quantity']:g}", row["status"],
                (row["note"] or "")[:70],
            ]
            for c, value in enumerate(values):
                self.orders_table.setItem(r, c, QTableWidgetItem(str(value)))

    # ---------------------------------------------------------------- alerts
    def _build_alerts_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        form = QHBoxLayout()
        self.alert_symbol = QComboBox(page)
        self.alert_symbol.setEditable(True)
        self.alert_symbol.addItems([s["symbol"] for s in StockService.get_all_stocks()])
        form.addWidget(QLabel("Symbol:", page))
        form.addWidget(self.alert_symbol, stretch=2)

        self.alert_direction = QComboBox(page)
        for key, label in ALERT_DIRECTIONS.items():
            self.alert_direction.addItem(key.title(), key)
        form.addWidget(self.alert_direction, stretch=1)

        self.alert_price = QDoubleSpinBox(page)
        self.alert_price.setMaximum(1_000_000)
        self.alert_price.setDecimals(2)
        self.alert_price.setValue(100.0)
        form.addWidget(QLabel("Target $:", page))
        form.addWidget(self.alert_price)

        btn = QPushButton("Create Alert", page)
        btn.setProperty("class", "btn-primary")
        btn.clicked.connect(self._create_alert)
        form.addWidget(btn)
        layout.addLayout(form)

        self.alerts_table = QTableWidget(0, 6, page)
        self.alerts_table.setHorizontalHeaderLabels(
            ["ID", "Symbol", "Direction", "Target", "Status", "Triggered at"]
        )
        self.alerts_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.alerts_table, stretch=1)

        btn_row = QHBoxLayout()
        btn_refresh = QPushButton("Refresh", page)
        btn_refresh.clicked.connect(self.refresh_alerts)
        btn_row.addWidget(btn_refresh)
        btn_cancel = QPushButton("Cancel Selected Alert", page)
        btn_cancel.setProperty("class", "btn-danger")
        btn_cancel.clicked.connect(self._cancel_alert)
        btn_row.addWidget(btn_cancel)
        btn_row.addStretch()
        layout.addLayout(btn_row)
        return page

    def _create_alert(self):
        user = self.get_current_user()
        if not user:
            QMessageBox.warning(self, "Login Required", "Please log in to create alerts.")
            return
        res = AlertService.create_alert(
            user["id"], self.alert_symbol.currentText(), self.alert_direction.currentData(), self.alert_price.value()
        )
        if res["status"] == "success":
            QMessageBox.information(self, "Alert Created", res["message"])
            self.refresh_alerts()
        else:
            QMessageBox.warning(self, "Alert Failed", res["message"])

    def _cancel_alert(self):
        user = self.get_current_user()
        if not user:
            return
        row = self.alerts_table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "No Selection", "Select an alert in the table first.")
            return
        item = self.alerts_table.item(row, 0)
        if item is None:
            return
        alert_id = int(item.text())
        res = AlertService.cancel_alert(alert_id, user["id"])
        QMessageBox.information(self, "Alert", res["message"])
        self.refresh_alerts()

    def refresh_alerts(self):
        user = self.get_current_user()
        rows = AlertService.list_alerts(user["id"]) if user else []
        self.alerts_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            values = [
                row["id"], row["symbol"], row["direction"], f"${row['target_price']:,.2f}",
                row["status"], row["triggered_at"] or "-",
            ]
            for c, value in enumerate(values):
                self.alerts_table.setItem(r, c, QTableWidgetItem(str(value)))

    def _build_copy_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        note = QLabel(
            "Follow an AI agent - every BUY/SELL it makes is mirrored into your portfolio, "
            "capped by the amount below.",
            page,
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #94a3b8; font-size: 12px;")
        layout.addWidget(note)

        form = QHBoxLayout()
        self.copy_agent = QComboBox(page)
        for agent in AgentService.get_all_agents():
            self.copy_agent.addItem(f"{agent['name']} ({agent['model']})", agent["id"])
        form.addWidget(QLabel("Agent:", page))
        form.addWidget(self.copy_agent, stretch=3)

        self.copy_max = QDoubleSpinBox(page)
        self.copy_max.setMaximum(1_000_000)
        self.copy_max.setDecimals(0)
        self.copy_max.setValue(5000)
        form.addWidget(QLabel("Max $ per trade:", page))
        form.addWidget(self.copy_max)

        btn_follow = QPushButton("Follow / Copy Trade", page)
        btn_follow.setProperty("class", "btn-primary")
        btn_follow.clicked.connect(self._follow_agent)
        form.addWidget(btn_follow)

        btn_pause = QPushButton("Pause", page)
        btn_pause.clicked.connect(self._pause_copy)
        form.addWidget(btn_pause)
        layout.addLayout(form)

        self.copy_table = QTableWidget(0, 6, page)
        self.copy_table.setHorizontalHeaderLabels(
            ["Agent", "Model", "Status", "Max per trade", "Mirrored trades", "Last mirror"]
        )
        self.copy_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.copy_table, stretch=1)

        btn_refresh = QPushButton("Refresh", page)
        btn_refresh.clicked.connect(self.refresh_copy)
        layout.addWidget(btn_refresh)
        return page

    def _follow_agent(self):
        user = self.get_current_user()
        if not user:
            QMessageBox.warning(self, "Login Required", "Please log in to copy-trade an agent.")
            return
        agent_id = self.copy_agent.currentData()
        if agent_id is None:
            QMessageBox.warning(self, "No Agents", "Create an AI agent first.")
            return
        res = CopyTradeService.follow(user["id"], agent_id, self.copy_max.value())
        if res["status"] == "success":
            QMessageBox.information(self, "Copy Trade", res["message"])
            self.refresh_copy()
        else:
            QMessageBox.warning(self, "Copy Trade", res["message"])

    def _pause_copy(self):
        user = self.get_current_user()
        if not user:
            return
        agent_id = self.copy_agent.currentData()
        if agent_id is None:
            return
        res = CopyTradeService.unfollow(user["id"], agent_id)
        QMessageBox.information(self, "Copy Trade", res["message"])
        self.refresh_copy()

    def refresh_copy(self):
        user = self.get_current_user()
        rows = CopyTradeService.list_followed(user["id"]) if user else []
        self.copy_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            values = [
                row["agent_name"], row["model"], row["status"], fmt(row["max_per_trade"]),
                row["mirrored_trades"], row["last_mirror_at"],
            ]
            for c, value in enumerate(values):
                self.copy_table.setItem(r, c, QTableWidgetItem(str(value)))

    def _refresh_dropdowns(self):
        symbols = [s["symbol"] for s in StockService.get_all_stocks()]
        for combo in (self.order_symbol, self.alert_symbol):
            current = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(symbols)
            if current:
                combo.setCurrentText(current)
            combo.blockSignals(False)

        selected_agent = self.copy_agent.currentData()
        self.copy_agent.blockSignals(True)
        self.copy_agent.clear()
        for agent in AgentService.get_all_agents():
            self.copy_agent.addItem(f"{agent['name']} ({agent['model']})", agent["id"])
        if selected_agent is not None:
            idx = self.copy_agent.findData(selected_agent)
            if idx >= 0:
                self.copy_agent.setCurrentIndex(idx)
        self.copy_agent.blockSignals(False)

    def refresh_all(self):
        self._refresh_dropdowns()
        self.refresh_orders()
        self.refresh_alerts()
        self.refresh_copy()
