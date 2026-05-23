import os
from dotenv import load_dotenv

load_dotenv()

# ── OpenAI ──────────────────────────────────────────────────────────────────
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = "gpt-4o-mini"
EMBEDDING_MODEL = "text-embedding-3-small"

# ── Gmail ────────────────────────────────────────────────────────────────────
GMAIL_SENDER_EMAIL = os.getenv("GMAIL_SENDER_EMAIL")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")
ESCALATION_RECIPIENT_EMAIL = os.getenv(
    "ESCALATION_RECIPIENT_EMAIL",
    "axion.support@sharklasers.com",
)

# ── Flask ─────────────────────────────────────────────────────────────────────
FLASK_SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "dev-secret-key")
FLASK_DEBUG = os.getenv("FLASK_DEBUG", "False").lower() == "true"

# ── Database ──────────────────────────────────────────────────────────────────
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///accessbank_cases.db")

# ── Department Email Mapping ──────────────────────────────────────────────────
DEPARTMENTS = {
    "Digital Banking": {
        "description": "Mobile app, internet banking, login, OTP, technical access issues",
        "icon": "💻",
        "color": "#3b82f6",
    },
    "Card Operations": {
        "description": "Card payments, blocked cards, failed card transactions, lost/stolen card",
        "icon": "💳",
        "color": "#8b5cf6",
    },
    "Transfers & Payments": {
        "description": "Failed transfers, delayed payments, deducted amount, payment confirmation",
        "icon": "🔄",
        "color": "#06b6d4",
    },
    "Loans & Applications": {
        "description": "Loan applications, loan status, required documents, repayment questions",
        "icon": "[BANK]",
        "color": "#10b981",
    },
    "Customer Service": {
        "description": "General service complaints, branch experience, queue/service issues",
        "icon": "🤝",
        "color": "#f59e0b",
    },
}

# ── FAISS Index ───────────────────────────────────────────────────────────────
FAISS_INDEX_PATH = "rag/faiss_index"
KNOWLEDGE_BASE_PATH = "knowledge/accessbank_kb.json"
TOP_K_RESULTS = 4

# ── Case ID ───────────────────────────────────────────────────────────────────
CASE_ID_PREFIX = "AB"
CASE_ID_YEAR = "2026"
