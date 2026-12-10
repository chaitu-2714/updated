from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QMessageBox
)
from services.llm_service import LLMService


class ApiKeyDialog(QDialog):
    """Shared modal to save and test Gemini / OpenAI / Claude API keys in .env."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configure Online LLM API Keys (.env)")
        self.setFixedWidth(500)

        dl = QVBoxLayout(self)
        dl.addWidget(QLabel(
            "Paste your Gemini API key (free at aistudio.google.com/apikey) to enable "
            "live Google Search news & AI reasoning:", self
        ))

        dl.addWidget(QLabel("Gemini API Key (recommended for Google Search news):", self))
        self.gemini_in = QLineEdit(LLMService._get_key("gemini"), self)
        self.gemini_in.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        self.gemini_in.setPlaceholderText("AIza...")
        dl.addWidget(self.gemini_in)

        dl.addWidget(QLabel("OpenAI API Key (optional):", self))
        self.openai_in = QLineEdit(LLMService._get_key("openai"), self)
        self.openai_in.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        dl.addWidget(self.openai_in)

        dl.addWidget(QLabel("Anthropic Claude API Key (optional):", self))
        self.claude_in = QLineEdit(LLMService._get_key("claude"), self)
        self.claude_in.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        dl.addWidget(self.claude_in)

        btn_row = QHBoxLayout()
        btn_test = QPushButton("Test Gemini Key", self)
        btn_test.setProperty("class", "btn-secondary")
        btn_test.clicked.connect(self._test_gemini)

        btn_cancel = QPushButton("Cancel", self)
        btn_cancel.clicked.connect(self.reject)

        btn_save = QPushButton("Save Keys", self)
        btn_save.setProperty("class", "btn-primary")
        btn_save.clicked.connect(self._save)

        btn_row.addWidget(btn_test)
        btn_row.addStretch()
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_save)
        dl.addLayout(btn_row)

    def _test_gemini(self):
        res = LLMService.test_gemini_key(self.gemini_in.text())
        if res["status"] == "success":
            QMessageBox.information(self, "Gemini Verified", res["message"])
        else:
            QMessageBox.warning(self, "Gemini Test Failed", res["message"])

    def _save(self):
        path = LLMService.save_api_keys(
            self.gemini_in.text(), self.openai_in.text(), self.claude_in.text()
        )
        QMessageBox.information(self, "Saved", f"API keys saved to {path}")
        self.accept()
