# AccessBank AI Customer Support Agent

An intelligent, multilingual customer support assistant for **AccessBank Azerbaijan**. The app answers banking questions from a curated knowledge base, detects real customer issues, collects safe case details in conversation, persists cases to a database, and escalates them to the correct department via Gmail.

**Assistant name:** Aria  
**Stack:** Flask · OpenAI (GPT-4o-mini + embeddings) · FAISS · SQLAlchemy · Gmail SMTP

---

## Table of Contents

- [Features](#features)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Configuration](#configuration)
- [Running the Application](#running-the-application)
- [Usage Guide](#usage-guide)
- [API Reference](#api-reference)
- [Departments & Case Fields](#departments--case-fields)
- [Security & Data Handling](#security--data-handling)
- [Knowledge Base (RAG)](#knowledge-base-rag)
- [Email Escalation](#email-escalation)
- [Troubleshooting](#troubleshooting)
- [Development Notes](#development-notes)
- [License](#license)

---

## Features

| Capability | Description |
|------------|-------------|
| **RAG Q&A** | Answers factual questions using semantic search over `knowledge/accessbank_kb.json` |
| **Intent classification** | Routes messages as `QUESTION`, `ISSUE`, or `CHITCHAT` |
| **Department routing** | Assigns issues to one of five bank departments |
| **Multi-turn case collection** | Gathers name, phone, card last 4, amounts, dates, and issue description in the user's language |
| **Sensitive data guard** | Blocks PIN, CVV, OTP, full card numbers, and passwords |
| **Case management** | SQLite-backed cases with IDs like `AB-2026-00001` |
| **Email escalation** | HTML + plain-text emails via Gmail App Password (SMTP) |
| **Multilingual support** | Azerbaijani, English, Russian, and mixed conversation |
| **Web UI** | Chat interface, case tracking tab, department alerts, and status toasts |

---

## Architecture

```mermaid
flowchart TB
    subgraph Frontend
        UI[index.html + chat.js]
    end

    subgraph Backend["Flask (app.py)"]
        API["/api/chat"]
        Cases["/api/cases"]
    end

    subgraph Agent
        CLS[classifier.py]
        CONV[conversation.py]
    end

    subgraph RAG
        EMB[embedder.py]
        RET[retriever.py]
        KB[(accessbank_kb.json)]
        FAISS[(faiss_index)]
    end

    subgraph Storage
        DB[(SQLite)]
    end

    subgraph Email
        GMAIL[gmail_client.py]
        SMTP[Gmail SMTP]
    end

    UI -->|POST /api/chat| API
    API --> CLS
    API --> CONV
    CONV --> RET
    RET --> FAISS
    EMB --> KB
    EMB --> FAISS
    API --> DB
    API --> GMAIL
    GMAIL --> SMTP
    UI --> Cases
    Cases --> DB
```

### Conversation flow

1. User sends a message → intent is classified.
2. **QUESTION** → RAG retrieval + GPT answer.
3. **CHITCHAT** → canned or short friendly replies.
4. **ISSUE** → session enters `collecting` state; Aria asks for required fields per department.
5. When status is `ready` → case is saved, conversation is stored, escalation email is sent.
6. User can track the case under **My Cases** and update status (demo).

---

## Project Structure

```
tet/
├── app.py                      # Flask app, routes, session & case orchestration
├── config.py                   # Environment variables, departments, paths
├── requirements.txt
├── .env.example                # Template for secrets (copy to .env)
│
├── agent/
│   ├── classifier.py           # Intent + department classification
│   ├── conversation.py         # RAG answers, case collection, field extraction
│   └── prompts.py              # System prompts for classifier, collector, RAG
│
├── rag/
│   ├── embedder.py             # Build/load FAISS index from knowledge base
│   └── retriever.py            # Semantic search over embedded chunks
│
├── email_service/
│   └── gmail_client.py         # Translate, build, and send escalation emails
│
├── database/
│   └── models.py               # SQLAlchemy Case & Message models
│
├── knowledge/
│   └── accessbank_kb.json      # Curated AccessBank FAQ / policy chunks
│
├── templates/
│   └── index.html              # Main web UI
│
└── static/
    ├── css/style.css
    └── js/chat.js              # Chat UI, API calls, case panel
```

---

## Prerequisites

- **Python 3.10+** (3.11 recommended)
- **OpenAI API key** with access to `gpt-4o-mini` and `text-embedding-3-small`
- **Gmail account** with [App Password](https://myaccount.google.com/apppasswords) enabled (2-Step Verification required)
- Internet access for OpenAI and Gmail SMTP

---

## Installation

### 1. Clone or download the project

```bash
cd c:\Users\javid\Desktop\tet
```

### 2. Create a virtual environment (recommended)

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

On macOS/Linux:

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

```bash
copy .env.example .env
```

Edit `.env` and set your values (see [Configuration](#configuration)).

---

## Configuration

Create a `.env` file in the project root (never commit real secrets to git).

| Variable | Required | Description |
|----------|----------|-------------|
| `OPENAI_API_KEY` | Yes | OpenAI API key for chat and embeddings |
| `GMAIL_SENDER_EMAIL` | Yes | Gmail address used to send escalation emails |
| `GMAIL_APP_PASSWORD` | Yes | 16-character Gmail App Password (spaces optional) |
| `ESCALATION_RECIPIENT_EMAIL` | No | Inbox for all case escalations (default: `axion.support@sharklasers.com`) |
| `FLASK_SECRET_KEY` | No | Flask session secret (default: dev key) |
| `FLASK_DEBUG` | No | `True` or `False` (default: `False`) |
| `DATABASE_URL` | No | SQLAlchemy URL (default: `sqlite:///accessbank_cases.db`) |

### Gmail App Password setup

1. Enable **2-Step Verification** on your Google account.
2. Go to [Google App Passwords](https://myaccount.google.com/apppasswords).
3. Create an app password for **Mail**.
4. Paste the 16-character password into `GMAIL_APP_PASSWORD` in `.env`.

### Escalation email recipient

All case escalation emails are sent to **`ESCALATION_RECIPIENT_EMAIL`** (default: `axion.support@sharklasers.com`). The department name still appears in the subject and body for routing context; change the address in `.env` without editing code.

---

## Running the Application

```bash
python app.py
```

The server starts on **http://127.0.0.1:5000** (host `0.0.0.0`, port `5000`).

On first startup you should see:

```
[*] Starting AccessBank AI Support Agent...
[*] Initializing database...
[*] Loading RAG knowledge base...
[OK] AccessBank AI Support Agent ready!
```

Open the URL in a browser. The FAISS index is built automatically on first run if `rag/faiss_index` does not exist (requires OpenAI API calls).

### Health check

```bash
curl http://127.0.0.1:5000/health
```

Expected response:

```json
{"status": "ok", "service": "AccessBank AI Support Agent", "version": "1.0.0"}
```

---

## Usage Guide

### Asking questions

Examples:

- "What are AccessBank's working hours?"
- "How do I block a lost card?"
- "Kartım bloklanıb, nə etməliyəm?"

Aria retrieves relevant knowledge chunks and answers in the same language you use.

### Reporting an issue

Examples:

- "My card payment failed yesterday"
- "Transfer went through but money was deducted"
- "I can't log in to myAccess app"

The UI shows which **department** will handle the case. Aria then collects required details (varies by department). When everything is collected, you receive a **case ID** (e.g. `AB-2026-00004`) and an escalation email is sent.

### Cancelling a case

During collection, you can say you want to stop (e.g. "cancel", "problem fixed", "düzeldi"). The session resets without creating a case.

### Tracking cases

Use the **My Cases** tab to list recent cases, open details, and update status (`Open`, `Pending`, `Resolved`, `Closed`).

---

## API Reference

### `POST /api/chat`

Main chat endpoint.

**Request body:**

```json
{
  "message": "My card was declined",
  "session_id": "optional-uuid"
}
```

**Response fields (varies by state):**

| Field | Type | Description |
|-------|------|-------------|
| `reply` | string | Assistant message |
| `session_id` | string | Conversation session ID |
| `intent` | string | `QUESTION`, `ISSUE`, or `CHITCHAT` |
| `collecting` | boolean | True while gathering case info |
| `case_created` | boolean | True when a case was saved |
| `case_id` | string | e.g. `AB-2026-00001` |
| `department` | string | Routed department name |
| `email_sent` | boolean | Whether escalation email succeeded |
| `email_error` | string | Error message if email failed |
| `status_badge` | string | UI hint: `issue_detected`, `collecting`, `case_created`, etc. |

### `GET /api/case/<case_id>`

Returns case details and department metadata.

### `GET /api/cases`

Lists up to 50 most recent cases (demo admin view).

### `POST /api/case/<case_id>/status`

**Body:** `{ "status": "Open" | "Pending" | "Resolved" | "Closed" }`

### `GET /api/departments`

Returns department config (icons, colors, descriptions).

### `POST /api/session/reset`

**Body:** `{ "session_id": "..." }` — clears in-memory conversation state.

### `GET /health`

Service health check.

---

## Departments & Case Fields

| Department | Typical issues | Fields collected |
|------------|------------------|------------------|
| **Digital Banking** | Login, OTP, app errors | Full name, phone, issue description, device type |
| **Card Operations** | Declined/blocked card, lost card | Full name, phone, last 4 card digits, issue description |
| **Transfers & Payments** | Failed/delayed transfers | Full name, phone, amount, date, issue description |
| **Loans & Applications** | Loan status, documents | Full name, phone, application number (if any), issue description |
| **Customer Service** | Branch complaints, general service | Full name, phone, branch/location, complaint description |

Structured fields are extracted with GPT from the full conversation history when a case is created.

---

## Security & Data Handling

### Never collected or requested

- Full 16-digit card number  
- PIN / passcode  
- CVV / CVC  
- OTP codes  
- Internet banking or app passwords  

### Safe to share (for support)

- Full name  
- Registered phone number  
- **Last 4 digits** of card  
- Transaction date and amount (not OTP)  

The classifier and `contains_sensitive_data()` warn users if they accidentally share sensitive credentials.

### Production recommendations

- Use HTTPS in production (reverse proxy: nginx, Caddy, etc.).
- Rotate `FLASK_SECRET_KEY` and API keys regularly.
- Store `.env` outside version control; use a secrets manager in deployment.
- Restrict `/api/cases` and status updates behind authentication.
- Point department emails to real operational inboxes.

---

## Knowledge Base (RAG)

- **Source:** `knowledge/accessbank_kb.json` — JSON array of `{ id, category, title, content }` chunks.
- **Embeddings:** OpenAI `text-embedding-3-small`.
- **Index:** FAISS (cosine similarity via L2 on normalized vectors), cached under `rag/faiss_index`.
- **Retrieval:** Top-K chunks (default `TOP_K_RESULTS = 4` in `config.py`) are injected into the answer prompt.

To refresh the index after editing the JSON file, delete the `rag/faiss_index` folder and restart the app.

---

## Email Escalation

When a case is created, `send_escalation_email()` in `email_service/gmail_client.py`:

1. Detects language from the issue description and translates email labels via GPT.
2. Builds plain-text and HTML messages with case ID, customer details, and issue summary.
3. Sends via **Gmail SMTP** (`smtp.gmail.com:465`, SSL).
4. Stores a tracking hash in `cases.email_message_id` on success.

Check the terminal for:

- `[OK] Escalation email sent for case AB-2026-00001 to ...`
- `[ERR] Email send failed: ...`

If the case is created but email fails, the UI shows a warning toast with `email_error`.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| Case created, no email | SMTP/auth or template error | Check terminal for `[ERR] Email send failed`; verify `GMAIL_*` in `.env` |
| `535 Authentication failed` | Wrong App Password | Regenerate App Password; update `.env`; restart app |
| No answer / generic errors | Missing/invalid `OPENAI_API_KEY` | Set key in `.env`; check OpenAI billing/limits |
| Slow first startup | Building FAISS index | Normal once; index is cached afterward |
| `Connection error` in UI | Flask not running | Run `python app.py`; use correct port |
| Email in spam | Gmail filtering | Check Spam/Promotions; use a dedicated support sender |
| Debug output in terminal | `collect_case_info` debug prints | Expected during development; remove prints for production |

### Test email manually

```bash
python -c "from email_service.gmail_client import send_escalation_email; print(send_escalation_email({'case_id':'AB-TEST','department':'Card Operations','customer_name':'Test','phone':'+994501234567','card_last4':'1234','issue_summary':'Test','issue_description':'Test issue'}))"
```

---

## Development Notes

### Key modules

- **`app.py`** — Session state machine: `idle` → `collecting` → case creation.
- **`agent/conversation.py`** — `collect_case_info()`, `extract_case_fields()`, RAG answers.
- **`agent/classifier.py`** — Intent/department JSON classification.
- **`email_service/gmail_client.py`** — Translation, MIME multipart, SMTP send.

### Models

- **`Case`** — One row per escalated issue; `email_message_id` set when mail succeeds.
- **`Message`** — Full chat transcript linked to `case_id`.

### Extending the project

- Add FAQ entries to `knowledge/accessbank_kb.json`, then rebuild FAISS.
- Add departments in `config.py` and matching fields in `DEPARTMENT_FIELDS` in `conversation.py`.
- Customize prompts in `agent/prompts.py`.
- Wire real department inboxes in `DEPARTMENTS` email fields.

### Dependencies note

`google-auth` and `google-api-python-client` are listed for optional Gmail API expansion; the current implementation uses **SMTP + App Password** only.

---

## License

This project was built as a hackathon/demo for AccessBank Azerbaijan AI customer support. Adjust licensing terms as required for your organization.

---

## Quick Start Checklist

- [ ] Python 3.10+ installed  
- [ ] `pip install -r requirements.txt`  
- [ ] `.env` created from `.env.example`  
- [ ] `OPENAI_API_KEY` set  
- [ ] Gmail App Password configured  
- [ ] `python app.py`  
- [ ] Open http://127.0.0.1:5000  
- [ ] Test a question and an issue escalation  

For questions or issues, check server logs first — most failures (OpenAI, SMTP, missing env vars) are printed with `[ERR]` or `[WARN]` prefixes.
