from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QTextEdit,
    QPushButton, QScrollArea, QMessageBox, QFrame, QDialog, QTabWidget, QSplitter
)
from PySide6.QtCore import Qt
from database.connection import get_db
from database.models import NewsEvent
from services.agent_orchestrator import AgentOrchestrator
from services.llm_service import LLMService
from services.news_service import NewsService
from services.timeline_service import TimelineService
from ui.components.api_key_dialog import ApiKeyDialog
from utils.async_worker import BackgroundTask


class NewsView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._worker = None
        self._last_brief = None
        self._auto_loaded = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        # Header Row
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(4)
        t = QLabel("Market News & AI Agent Reactions", self)
        t.setProperty("class", "page-title")
        sub = QLabel("Search live internet news with Gemini Google Search, or broadcast news to AI agents", self)
        sub.setStyleSheet("color: #94a3b8;")
        title_box.addWidget(t)
        title_box.addWidget(sub)
        header.addLayout(title_box)

        layout.addLayout(header)

        # Gemini API Key notice banner (shown when GEMINI_API_KEY is missing)
        self.gemini_banner = QFrame(self)
        self.gemini_banner.setProperty("class", "card-panel")
        gb_layout = QHBoxLayout(self.gemini_banner)
        gb_layout.setContentsMargins(14, 10, 14, 10)
        gb_layout.setSpacing(12)
        gb_lbl = QLabel(
            "⚠️ GEMINI_API_KEY is not set in .env — add your Gemini API key to enable online LLM Google Search news.",
            self.gemini_banner,
        )
        gb_lbl.setWordWrap(True)
        gb_layout.addWidget(gb_lbl, stretch=1)
        btn_set_key = QPushButton("🔑 Set Gemini API Key", self.gemini_banner)
        btn_set_key.setProperty("class", "btn-primary")
        btn_set_key.setMinimumHeight(36)
        btn_set_key.clicked.connect(self._open_key_dialog)
        gb_layout.addWidget(btn_set_key)
        layout.addWidget(self.gemini_banner)
        self._refresh_gemini_banner()

        # Spacious tabbed workspace so search results, broadcast form, and feed never squeeze each other
        self.tabs = QTabWidget(self)
        layout.addWidget(self.tabs, stretch=1)

        # ---------------- Tab 1: Live Internet News & AI ----------------
        tab_live = QWidget(self.tabs)
        tl = QVBoxLayout(tab_live)
        tl.setContentsMargins(12, 12, 12, 12)
        tl.setSpacing(12)

        q_card = QFrame(tab_live)
        q_card.setProperty("class", "card-panel")
        ql = QVBoxLayout(q_card)
        ql.setContentsMargins(16, 14, 16, 14)
        ql.setSpacing(10)

        lbl_q = QLabel("🔎 Live Internet News & Gemini AI Explanation", q_card)
        lbl_q.setStyleSheet("font-size: 15px; font-weight: bold;")
        ql.addWidget(lbl_q)
        ql.addWidget(QLabel(
            "Enter any stock symbol (AAPL, TSLA, RELIANCE.NS) or market topic (e.g. 'Indian stock market today') "
            "to search the internet and explain via online LLM (Gemini Google Search).", q_card
        ))

        q_row = QHBoxLayout()
        q_row.setSpacing(10)
        self.news_symbol_input = QLineEdit(q_card)
        self.news_symbol_input.setMinimumHeight(40)
        self.news_symbol_input.setPlaceholderText("Symbol or topic, e.g. AAPL, RELIANCE.NS, or market today")
        self.news_symbol_input.returnPressed.connect(self._handle_fetch_stock_news)
        q_row.addWidget(self.news_symbol_input, stretch=3)

        self.btn_fetch_news = QPushButton("Search & Explain", q_card)
        self.btn_fetch_news.setProperty("class", "btn-primary")
        self.btn_fetch_news.setMinimumHeight(40)
        self.btn_fetch_news.clicked.connect(self._handle_fetch_stock_news)
        q_row.addWidget(self.btn_fetch_news, stretch=1)

        self.btn_market_brief = QPushButton("🌐 Live Market Brief", q_card)
        self.btn_market_brief.setProperty("class", "btn-secondary")
        self.btn_market_brief.setMinimumHeight(40)
        self.btn_market_brief.clicked.connect(self._handle_market_brief)
        q_row.addWidget(self.btn_market_brief, stretch=1)

        btn_timeline = QPushButton("Impact Timeline", q_card)
        btn_timeline.setProperty("class", "btn-secondary")
        btn_timeline.setMinimumHeight(40)
        btn_timeline.clicked.connect(self._show_timeline)
        q_row.addWidget(btn_timeline, stretch=1)
        ql.addLayout(q_row)

        self.news_output = QTextEdit(q_card)
        self.news_output.setReadOnly(True)
        self.news_output.setMinimumHeight(260)
        self.news_output.setPlaceholderText(
            "News headlines and the AI explanation will appear here."
        )
        ql.addWidget(self.news_output, stretch=1)

        tl.addWidget(q_card, stretch=1)
        self.tabs.addTab(tab_live, "🔎 Live Internet News & AI")

        # ---------------- Tab 2: Broadcast & Past Reactions ----------------
        tab_broadcast = QWidget(self.tabs)
        tb = QVBoxLayout(tab_broadcast)
        tb.setContentsMargins(12, 12, 12, 12)
        tb.setSpacing(12)

        splitter = QSplitter(Qt.Vertical, tab_broadcast)

        # Broadcast Form Panel
        form_card = QFrame(splitter)
        form_card.setProperty("class", "card-panel")
        fl = QVBoxLayout(form_card)
        fl.setContentsMargins(16, 14, 16, 14)
        fl.setSpacing(10)

        form_title = QLabel("📢 Broadcast News Event to Market & AI Agents", form_card)
        form_title.setStyleSheet("font-size: 16px; font-weight: bold;")
        fl.addWidget(form_title)

        fl.addWidget(QLabel("News Headline:", form_card))
        self.headline_input = QLineEdit(form_card)
        self.headline_input.setMinimumHeight(40)
        self.headline_input.setPlaceholderText("e.g. Federal Reserve Announces Surprise Rate Cut of 50 bps")
        fl.addWidget(self.headline_input)

        fl.addWidget(QLabel("News Details / Content:", form_card))
        self.content_input = QTextEdit(form_card)
        self.content_input.setPlaceholderText("Detailed breakdown of market news...")
        self.content_input.setMinimumHeight(90)
        fl.addWidget(self.content_input, stretch=1)

        btn_broadcast = QPushButton("🚀 Broadcast News & Trigger AI Agents", form_card)
        btn_broadcast.setProperty("class", "btn-primary")
        btn_broadcast.setMinimumHeight(42)
        btn_broadcast.clicked.connect(self._handle_broadcast)
        fl.addWidget(btn_broadcast)

        splitter.addWidget(form_card)

        # Scrollable News Feed List
        feed_panel = QWidget(splitter)
        fp_layout = QVBoxLayout(feed_panel)
        fp_layout.setContentsMargins(0, 8, 0, 0)
        fp_layout.setSpacing(8)
        fp_hdr = QLabel("Past News Events & AI Reactions", feed_panel)
        fp_hdr.setStyleSheet("font-size: 14px; font-weight: 600;")
        fp_layout.addWidget(fp_hdr)

        scroll = QScrollArea(feed_panel)
        scroll.setWidgetResizable(True)
        scroll.setMinimumHeight(180)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        self.feed_container = QWidget()
        self.feed_layout = QVBoxLayout(self.feed_container)
        self.feed_layout.setContentsMargins(0, 0, 0, 0)
        self.feed_layout.setSpacing(12)

        scroll.setWidget(self.feed_container)
        fp_layout.addWidget(scroll, stretch=1)

        splitter.addWidget(feed_panel)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)

        tb.addWidget(splitter, stretch=1)
        self.tabs.addTab(tab_broadcast, "📢 Broadcast & Agent Reactions")

        self.load_news_feed()

    # ------------------------------------------------------- stock news + LLM
    def _refresh_gemini_banner(self):
        self.gemini_banner.setVisible(not bool(LLMService._get_key("gemini")))

    def _open_key_dialog(self):
        dlg = ApiKeyDialog(self)
        if dlg.exec():
            self._refresh_gemini_banner()
            self._handle_market_brief()

    def ensure_live_news_loaded(self):
        self._refresh_gemini_banner()
        if not self._auto_loaded and not self.news_output.toPlainText().strip():
            self._auto_loaded = True
            self._handle_market_brief()

    def _set_busy(self, busy: bool):
        self.btn_fetch_news.setEnabled(not busy)
        self.btn_market_brief.setEnabled(not busy)

    def _handle_fetch_stock_news(self):
        query = self.news_symbol_input.text().strip()
        if not query:
            QMessageBox.warning(self, "Input Error", "Please enter a stock symbol or market topic.")
            return

        self.news_output.setPlainText(f"Searching the internet for '{query}' and asking Gemini...")
        self._set_busy(True)
        self._worker = BackgroundTask(NewsService.fetch_and_explain, query, parent=self)
        self._worker.finished_ok.connect(self._on_fetch_news_done)
        self._worker.failed.connect(self._on_news_failed)
        self._worker.start()

    def _on_fetch_news_done(self, result: dict):
        self._set_busy(False)
        self.news_output.setPlainText(self._format_news_result(result))

    def _handle_market_brief(self):
        query = self.news_symbol_input.text().strip()
        self.news_output.setPlainText("Searching internet & running Gemini Google Search for live market brief...")
        self._set_busy(True)
        self._worker = BackgroundTask(NewsService.fetch_live_market_brief, query=query, parent=self)
        self._worker.finished_ok.connect(self._on_market_brief_done)
        self._worker.failed.connect(self._on_news_failed)
        self._worker.start()

    def _on_market_brief_done(self, brief: dict):
        self._set_busy(False)
        self._last_brief = brief
        self.news_output.setPlainText(NewsService.format_brief(brief))
        if brief.get("headline") and not self.headline_input.text().strip():
            self.headline_input.setText(brief["headline"])
            self.content_input.setPlainText(brief.get("summary", ""))

    def _on_news_failed(self, err: str):
        self._set_busy(False)
        self.news_output.setPlainText(f"Could not fetch news: {err}")

    @staticmethod
    def _format_news_result(result: dict) -> str:
        lines = []
        source = result.get("source", "")
        source_text = "live internet feed" if source == "live" else "local database events"
        lines.append(f"NEWS SOURCE: {source_text}")
        lines.append("")

        items = result.get("items") or []
        if items:
            for idx, item in enumerate(items, start=1):
                title = item.get("title", "")
                publisher = item.get("publisher", "")
                published = item.get("published", "")
                meta = " · ".join(part for part in (publisher, published) if part)
                lines.append(f"{idx}. {title}")
                if meta:
                    lines.append(f"   {meta}")
                if item.get("summary"):
                    summary = item["summary"].strip().replace("\n", " ")
                    lines.append(f"   {summary[:300]}")
                if item.get("link"):
                    lines.append(f"   {item['link']}")
                lines.append("")
        else:
            lines.append("No RSS/feed headlines matched locally; relying on Gemini web search below.")
            lines.append("")

        explanation = result.get("explanation") or {}
        lines.append("AI EXPLANATION")
        lines.append(f"Provider: {explanation.get('provider', 'n/a')} ({explanation.get('model', 'n/a')})")
        lines.append(f"Sentiment: {explanation.get('sentiment', 'n/a')}   Impact: {explanation.get('impact', 'n/a')}")
        lines.append("")
        lines.append(explanation.get("summary", ""))

        points = explanation.get("key_points") or []
        if points:
            lines.append("")
            lines.append("Key points:")
            for point in points:
                lines.append(f"• {point}")

        sources = explanation.get("sources") or []
        if sources:
            lines.append("")
            lines.append("Web sources (Gemini Google Search):")
            for src in sources[:6]:
                lines.append(f"• {src.get('title', src.get('url', ''))}: {src.get('url', '')}")

        return "\n".join(lines)

    # ------------------------------------------------------ impact timeline
    def _show_timeline(self):
        events = TimelineService.recent(limit=1)
        if not events:
            QMessageBox.information(self, "No News", "Broadcast a news event first to build a timeline.")
            return

        data = TimelineService.build(events[0]["id"])
        if data.get("status") != "success":
            QMessageBox.warning(self, "Timeline", data.get("message", "Could not build timeline."))
            return

        lines = [
            f"NEWS: {data['news']['headline']}",
            f"Time: {data['news']['time']}",
            "",
            "AI AGENT REACTIONS",
        ]
        if data["reactions"]:
            for reaction in data["reactions"]:
                lines.append(f"  - {reaction['agent']} ({reaction['sentiment']}): {reaction['action']}")
                if reaction["insight"]:
                    lines.append(f"      {reaction['insight'][:180]}")
        else:
            lines.append("  No agent reactions recorded for this event.")

        lines.append("")
        lines.append("TRADES THAT FOLLOWED")
        if data["trades"]:
            for trade in data["trades"]:
                lines.append(
                    f"  {trade['time']}  {trade['who']} {trade['type']} {trade['quantity']:g} "
                    f"{trade['symbol']} @ ${trade['price']:,.2f}"
                )
        else:
            lines.append("  No trades in the 10 minute window after the news.")

        lines.append("")
        lines.append("PRICE IMPACT")
        if data["impact"]:
            for impact in data["impact"]:
                lines.append(
                    f"  {impact['symbol']}: ${impact['before']:,.2f} -> ${impact['after']:,.2f} "
                    f"({impact['change_pct']:+.2f}%)"
                )
        else:
            lines.append("  Not enough price history around the event yet.")

        dialog = QDialog(self)
        dialog.setWindowTitle("News Impact Timeline")
        dialog.resize(720, 560)
        dlg_layout = QVBoxLayout(dialog)
        text = QTextEdit(dialog)
        text.setReadOnly(True)
        text.setPlainText("\n".join(lines))
        dlg_layout.addWidget(text)
        close_btn = QPushButton("Close", dialog)
        close_btn.clicked.connect(dialog.accept)
        dlg_layout.addWidget(close_btn)
        dialog.exec()

    # ------------------------------------------------------------- news feed
    def load_news_feed(self):
        # Clear feed items
        for i in reversed(range(self.feed_layout.count())):
            w = self.feed_layout.itemAt(i).widget()
            if w:
                w.deleteLater()

        with get_db() as db:
            news_list = (
                db.query(NewsEvent)
                .order_by(NewsEvent.created_at.desc())
                .limit(20)
                .all()
            )

            for news in news_list:
                item_card = QFrame(self.feed_container)
                item_card.setProperty("class", "card-panel")
                il = QVBoxLayout(item_card)

                h_row = QHBoxLayout()
                h_lbl = QLabel(f"📰 {news.headline}", item_card)
                h_lbl.setStyleSheet("font-size: 16px; font-weight: bold;")
                h_row.addWidget(h_lbl)

                h_row.addStretch()

                time_str = news.created_at.strftime("%Y-%m-%d %H:%M:%S") if news.created_at else ""
                t_lbl = QLabel(time_str, item_card)
                t_lbl.setStyleSheet("color: #64748b; font-size: 11px;")
                h_row.addWidget(t_lbl)
                il.addLayout(h_row)

                c_lbl = QLabel(news.content, item_card)
                c_lbl.setWordWrap(True)
                c_lbl.setStyleSheet("color: #94a3b8; font-size: 13px; margin: 6px 0;")
                il.addWidget(c_lbl)

                il.addSpacing(8)

                # Reactions section
                if news.reactions:
                    il.addWidget(QLabel("AI Agent Reactions:", item_card))
                    for rx in news.reactions:
                        rx_box = QFrame(item_card)
                        rx_box.setStyleSheet(
                            "background-color: #0f172a; border-radius: 8px; padding: 10px; margin-top: 4px;"
                        )
                        rl = QVBoxLayout(rx_box)

                        agent_name = rx.agent.name if rx.agent else "AI Agent"
                        r_hdr = QHBoxLayout()
                        r_hdr.addWidget(QLabel(f"🤖 <b>{agent_name}</b>", rx_box))

                        sent_lbl = QLabel(f"Sentiment: {rx.market_sentiment}", rx_box)
                        sent_lbl.setStyleSheet("color: #10b981; font-weight: 600;")
                        r_hdr.addWidget(sent_lbl)

                        r_hdr.addStretch()
                        r_hdr.addWidget(QLabel(f"<b>Action:</b> {rx.actions_taken}", rx_box))
                        rl.addLayout(r_hdr)

                        insight_lbl = QLabel(f"<i>\"{rx.insight}\"</i>", rx_box)
                        insight_lbl.setStyleSheet("color: #cbd5e1; margin-top: 4px;")
                        rl.addWidget(insight_lbl)

                        il.addWidget(rx_box)

                self.feed_layout.addWidget(item_card)

    def _handle_broadcast(self):
        headline = self.headline_input.text().strip()
        content = self.content_input.toPlainText().strip()

        if not headline or not content:
            QMessageBox.warning(self, "Input Error", "Please provide both news headline and content.")
            return

        res = AgentOrchestrator.trigger_news_event(headline, content)
        if res["status"] == "success":
            QMessageBox.information(self, "Broadcast Success", res["message"])
            self.headline_input.clear()
            self.content_input.clear()
            self.load_news_feed()
        else:
            QMessageBox.warning(self, "Broadcast Error", res["message"])
