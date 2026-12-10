import sys
import logging
from pathlib import Path

# Ensure desktop root directory is on python path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QStackedWidget
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QSystemTrayIcon, QDialog, QTextEdit, QPushButton, QLabel

from config import APP_NAME, APP_VERSION
from database.seed import seed_database
from services.simulation_service import SimulationWorker
from services.equity_service import EquityService
from services.notification_service import NotificationService
from services.portfolio_service import PortfolioService
from utils.money import fmt, get_currency, set_currency
from ui.styles.qss_styles import DARK_THEME_QSS, LIGHT_THEME_QSS

from ui.components.sidebar import Sidebar
from ui.components.navbar import Navbar

from ui.views.dashboard_view import DashboardView
from ui.views.admin_view import AdminView
from ui.views.news_view import NewsView
from ui.views.portfolio_view import PortfolioView
from ui.views.leaderboard_view import LeaderboardView
from ui.views.agents_view import AgentsView
from ui.views.ai_lab_view import AILabView
from ui.views.automation_view import AutomationView
from ui.views.risk_lab_view import RiskLabView
from ui.views.stock_detail_view import StockDetailView
from ui.views.auth_view import AuthView

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)

class FinSightMainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.resize(1280, 800)
        self.setMinimumSize(1024, 650)

        self.current_user = None
        self._tray = None

        # Main Layout container
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)

        root_layout = QHBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Navigation Sidebar
        self.sidebar = Sidebar(self)
        root_layout.addWidget(self.sidebar)

        # Right Content Container
        right_container = QWidget(self)
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        # 2. Header Navbar
        self.navbar = Navbar(self)
        right_layout.addWidget(self.navbar)

        # 3. Main Views Stacked Widget
        self.view_stack = QStackedWidget(self)
        right_layout.addWidget(self.view_stack, stretch=1)

        root_layout.addWidget(right_container, stretch=1)

        # Initialize Views
        self.dashboard_view = DashboardView(self)
        self.admin_view = AdminView(self)
        self.news_view = NewsView(self)
        self.portfolio_view = PortfolioView(self._get_current_user, self)
        self.leaderboard_view = LeaderboardView(self)
        self.agents_view = AgentsView(self)
        self.ai_lab_view = AILabView(self)
        self.automation_view = AutomationView(self._get_current_user, self)
        self.risk_lab_view = RiskLabView(self._get_current_user, self)
        self.stock_detail_view = StockDetailView(self._get_current_user, self)
        self.auth_view = AuthView(self)

        # Add views to stack in order matching Sidebar index
        self.view_stack.addWidget(self.dashboard_view)    # Index 0
        self.view_stack.addWidget(self.admin_view)        # Index 1
        self.view_stack.addWidget(self.news_view)         # Index 2
        self.view_stack.addWidget(self.portfolio_view)    # Index 3
        self.view_stack.addWidget(self.leaderboard_view)  # Index 4
        self.view_stack.addWidget(self.agents_view)       # Index 5
        self.view_stack.addWidget(self.ai_lab_view)       # Index 6
        self.view_stack.addWidget(self.automation_view)   # Index 7
        self.view_stack.addWidget(self.risk_lab_view)     # Index 8
        self.view_stack.addWidget(self.stock_detail_view) # Index 9 (hidden page)
        self.view_stack.addWidget(self.auth_view)         # Index 10 (hidden page)

        # Pages that are not in the sidebar are addressed by their real index
        self.stock_detail_index = self.view_stack.indexOf(self.stock_detail_view)
        self.auth_index = self.view_stack.indexOf(self.auth_view)

        # Connect Signals
        self.sidebar.nav_changed.connect(self._on_sidebar_nav)
        self.navbar.theme_toggled.connect(self._on_theme_toggled)
        self.navbar.login_requested.connect(lambda: self._switch_to_view(self.auth_index, "Authentication"))
        self.navbar.logout_requested.connect(self._on_logout)
        self.navbar.notifications_requested.connect(self._show_notifications)
        self.navbar.currency_toggled.connect(self._on_currency_changed)
        self.navbar.set_currency_label(get_currency())

        self.dashboard_view.stock_selected.connect(self._open_stock_detail)
        self.portfolio_view.stock_selected.connect(self._open_stock_detail)
        self.portfolio_view.portfolio_updated.connect(self._update_user_header)
        self.stock_detail_view.back_requested.connect(lambda: self._switch_to_view(0, "Dashboard"))
        self.portfolio_view.portfolio_updated.connect(self.risk_lab_view.refresh_risk)

        self.auth_view.user_authenticated.connect(self._on_user_authenticated)

        # Start Stock Price Simulation Worker Thread
        self.sim_worker = SimulationWorker(self)
        self.sim_worker.stock_updated.connect(self._on_stock_tick)
        self.sim_worker.mode_changed.connect(self._on_feed_mode_changed)
        self.sim_worker.automation_events.connect(self._on_automation_events)
        self.sim_worker.start()
        self._on_feed_mode_changed(self.sim_worker.mode)

        # Apply default dark theme
        self.setStyleSheet(DARK_THEME_QSS)

    def _get_current_user(self):
        return self.current_user

    def _on_sidebar_nav(self, index: int, name: str):
        title = self.sidebar.NAV_ITEMS[index][0] if index < len(self.sidebar.NAV_ITEMS) else "FinSight"
        self._switch_to_view(index, title)

        # Accept either the sidebar key ("risk_lab") or its label ("Risk Lab")
        key = name
        for label, nav_key in self.sidebar.NAV_ITEMS:
            if name in (label, nav_key):
                key = nav_key
                break

        # Refresh specific view data on switch (keyed by sidebar name, not index)
        if key == "portfolio":
            self.portfolio_view.refresh_portfolio()
        elif key == "leaderboard":
            self.leaderboard_view.load_leaderboard()
        elif key == "agents":
            self.agents_view.load_agents()
        elif key == "news":
            self.news_view.load_news_feed()
            self.news_view.ensure_live_news_loaded()
        elif key == "ai_lab":
            self.ai_lab_view.refresh_audit()
            self.ai_lab_view.refresh_providers()
        elif key == "automation":
            self.automation_view.refresh_all()
        elif key == "risk_lab":
            self.risk_lab_view.refresh_risk()

    def _switch_to_view(self, index: int, title: str):
        self.view_stack.setCurrentIndex(index)
        self.navbar.set_view_title(title)
        if index < len(self.sidebar.NAV_ITEMS):
            self.sidebar.set_active_index(index)

    def _open_stock_detail(self, symbol: str):
        self.stock_detail_view.load_stock_symbol(symbol)
        self._switch_to_view(self.stock_detail_index, f"Stock Detail - {symbol}")

    def _on_stock_tick(self, data: dict):
        self.dashboard_view.update_stock_tick(data)
        self.stock_detail_view.update_stock_tick(data)

    def _on_automation_events(self, events: list):
        """Stop-loss / take-profit / limit orders and price alerts fired."""
        for event in events:
            text = event.get("message", "")
            logger.info("Automation event: %s", text)
            self._notify("FinSight automation", text)
        self._update_user_header()
        if events:
            self.portfolio_view.refresh_portfolio()
            self._update_user_header()

    def _notify(self, title: str, message: str):
        """Desktop notification (tray icon when available, status bar otherwise)."""
        try:
            if self._tray is None:
                self._tray = QSystemTrayIcon(self)
            self._tray.showMessage(title, message, QSystemTrayIcon.Information, 5000)
        except Exception:  # noqa: BLE001 - tray may be unavailable (headless/offscreen)
            pass
        self.statusBar().showMessage(f"{title}: {message}", 8000)

    def _on_feed_mode_changed(self, mode: str):
        """Live quotes vs simulated feed badge in dashboard and admin views."""
        self.dashboard_view.set_data_source(mode)
        self.admin_view.set_data_source(mode)

    def _on_user_authenticated(self, user_dict: dict):
        self.current_user = user_dict
        try:
            EquityService.snapshot(user_dict["id"], force=True)
        except Exception as exc:  # noqa: BLE001 - never block login for a snapshot
            logger.warning("Equity snapshot failed: %s", exc)
        self._update_user_header()
        self.portfolio_view.refresh_portfolio()
        self.automation_view.refresh_all()
        self._switch_to_view(0, "Dashboard")

    def _on_logout(self):
        self.current_user = None
        self._update_user_header()
        self._switch_to_view(0, "Dashboard")

    def _update_user_header(self):
        net_worth = 100000.0
        if self.current_user:
            port = PortfolioService.get_user_portfolio(self.current_user["id"])
            net_worth = port["total_net_worth"]
        self.navbar.update_user_info(self.current_user, net_worth)
        user_id = self.current_user["id"] if self.current_user else None
        self.navbar.set_unread_count(NotificationService.unread_count(user_id))

    def _show_notifications(self):
        """Notification inbox: alerts, order triggers, copy-trades, scenarios."""
        user_id = self.current_user["id"] if self.current_user else None
        rows = NotificationService.recent(user_id, limit=60)

        dialog = QDialog(self)
        dialog.setWindowTitle("Notifications")
        dialog.resize(720, 520)
        layout = QVBoxLayout(dialog)

        if not rows:
            layout.addWidget(QLabel("No notifications yet.", dialog))
        else:
            text = QTextEdit(dialog)
            text.setReadOnly(True)
            lines = []
            for row in rows:
                flag = "" if row["is_read"] else "* "
                lines.append(f"{flag}[{row['created_at']}] {row['title']}")
                if row["message"]:
                    lines.append(f"    {row['message']}")
                lines.append("")
            text.setPlainText("\n".join(lines))
            layout.addWidget(text, stretch=1)

        btn_row = QHBoxLayout()
        btn_read = QPushButton("Mark all read", dialog)
        btn_read.setProperty("class", "btn-primary")

        def mark_read():
            NotificationService.mark_all_read(user_id)
            self._update_user_header()
            dialog.accept()

        btn_read.clicked.connect(mark_read)
        btn_row.addWidget(btn_read)
        btn_row.addStretch()
        close_btn = QPushButton("Close", dialog)
        close_btn.clicked.connect(dialog.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        dialog.exec()

    def _on_currency_changed(self, mode: str):
        """Switch every price display between USD and INR."""
        set_currency(mode)
        self._update_user_header()
        self.dashboard_view.load_stocks()
        self.portfolio_view.refresh_portfolio()
        self.leaderboard_view.load_leaderboard()
        self.automation_view.refresh_all()
        self.risk_lab_view.refresh_risk()
        if self.stock_detail_view.current_symbol:
            self.stock_detail_view.load_stock_symbol(self.stock_detail_view.current_symbol)

    def _on_theme_toggled(self, is_dark: bool):
        if is_dark:
            self.setStyleSheet(DARK_THEME_QSS)
            self.stock_detail_view.chart_widget.set_theme(True)
        else:
            self.setStyleSheet(LIGHT_THEME_QSS)
            self.stock_detail_view.chart_widget.set_theme(False)

    def closeEvent(self, event):
        """Clean shutdown of the price feed thread when closing window."""
        self.sim_worker.stop()
        # stop() wakes the worker immediately, so this returns in milliseconds
        if not self.sim_worker.wait(5000):
            logger.warning("Price feed thread did not stop in time, forcing termination")
            self.sim_worker.terminate()
            self.sim_worker.wait(1000)
        super().closeEvent(event)


def main():
    logger.info("Bootstrapping FinSight PySide6 Desktop Application...")

    # 1. Initialize DB and seed initial data if needed
    seed_database()

    # 2. Start Qt Application
    app = QApplication(sys.argv)
    window = FinSightMainWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
