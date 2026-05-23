"""
AccessBank AI Customer Support Agent — Flask Backend
Main application entry point with all API routes.
"""

import uuid
from datetime import datetime
from flask import Flask, request, jsonify, render_template, session
from flask_cors import CORS

from config import FLASK_SECRET_KEY, FLASK_DEBUG, DEPARTMENTS
from rag.embedder import get_or_build_index
from rag.retriever import init_retriever
from agent.classifier import classify_intent
from agent.conversation import (
    answer_question,
    handle_chitchat,
    collect_case_info,
    extract_case_fields,
    normalize_extracted,
    resolve_language,
)
from database.models import init_db, SessionLocal, Case, Message, generate_case_id
from email_service.gmail_client import send_escalation_email

# ── App Setup ──────────────────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = FLASK_SECRET_KEY
CORS(app, supports_credentials=True)

# In-memory session store for conversation state
# {session_id: {"history": [], "state": "idle"|"collecting", "department": str, "collected": {}}}
_sessions = {}


def get_session(session_id: str) -> dict:
    if session_id not in _sessions:
        _sessions[session_id] = {
            "history": [],
            "state": "idle",
            "department": None,
            "collected": {},
            "issue_summary": None,
            "last_extracted": None,
            "language": "en",
        }
    return _sessions[session_id]


def _json_chat_response(session_id: str, lang: str, **extra):
    payload = {"session_id": session_id, "language": lang, **extra}
    if extra.get("case_created") and extra.get("case_id"):
        payload["start_new_chat"] = True
    return jsonify(payload)


# ── Startup ────────────────────────────────────────────────────────────────────
print("\n[*] Starting AccessBank AI Support Agent...")
print("[*] Initializing database...")
init_db()

print("[*] Loading RAG knowledge base...")
index, chunks = get_or_build_index()
init_retriever(index, chunks)

print("[OK] AccessBank AI Support Agent ready!\n")


# ── Routes ─────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/health")
def health():
    return jsonify({"status": "ok", "service": "AccessBank AI Support Agent", "version": "1.0.0"})


@app.route("/api/chat", methods=["POST"])
def chat():
    """
    Main chat endpoint. Handles the full conversation flow:
    1. Classify intent (QUESTION / ISSUE / CHITCHAT)
    2. Route to appropriate handler
    3. Manage case creation when all info is collected
    """
    try:
        return _handle_chat()
    except Exception as e:
        print(f"[ERR] /api/chat failed: {e}")
        return jsonify({"error": "Server error. Please try again.", "reply": None}), 500


def _handle_chat():
    data = request.get_json() or {}
    user_message = (data.get("message") or "").strip()
    session_id = data.get("session_id") or str(uuid.uuid4())

    if not user_message:
        return jsonify({"error": "Message cannot be empty"}), 400

    sess = get_session(session_id)
    history = sess["history"]
    lang = resolve_language(history, user_message, sess.get("language"))
    sess["language"] = lang

    # ── State: Currently collecting case info ──────────────────────────────────
    if sess["state"] == "collecting":
        reply, updated_collected, is_complete, is_cancelled, extracted = collect_case_info(
            user_message=user_message,
            department=sess["department"],
            collected_info=sess["collected"],
            history=history,
            lang=lang,
        )
        sess["collected"] = updated_collected
        sess["last_extracted"] = extracted

        if not reply:
            reply = "Thank you. Please continue with the details requested above."

        history.append({"role": "user", "content": user_message})
        history.append({"role": "assistant", "content": reply})

        if is_cancelled:
            sess["state"] = "idle"
            sess["department"] = None
            sess["collected"] = {}
            sess["issue_summary"] = None
            return _json_chat_response(
                session_id, lang,
                reply=reply, intent="ISSUE", collecting=False, status_badge="cancelled",
            )

        if is_complete:
            result = create_and_escalate_case(
                sess, history, session_id, extracted=sess.get("last_extracted")
            )
            sess["state"] = "idle"
            sess["department"] = None
            sess["collected"] = {}
            sess["issue_summary"] = None
            sess["last_extracted"] = None

            if result.get("case_id") and not result.get("email_sent"):
                reply = (
                    f"{reply}\n\n"
                    f"Case ID: **{result['case_id']}** — "
                    f"saved, but email could not be sent. "
                    f"{result.get('email_error') or 'Check server logs.'}"
                )

            return _json_chat_response(
                session_id, lang,
                reply=reply, intent="ISSUE",
                case_created=bool(result.get("case_id")),
                case_id=result.get("case_id"),
                department=result.get("department"),
                email_sent=result.get("email_sent", False),
                email_error=result.get("email_error"),
                status_badge="case_created",
            )

        dept_info = DEPARTMENTS.get(sess["department"], {})
        return _json_chat_response(
            session_id, lang,
            reply=reply, intent="ISSUE", collecting=True,
            department=sess["department"],
            department_icon=dept_info.get("icon", "[BANK]"),
            department_color=dept_info.get("color", "#3b82f6"),
            status_badge="collecting",
        )

    # ── State: Idle — classify new message ────────────────────────────────────
    classification = classify_intent(user_message, history)
    intent = classification["intent"]

    history.append({"role": "user", "content": user_message})

    if intent == "CHITCHAT":
        reply = handle_chitchat(user_message, lang=lang)
        history.append({"role": "assistant", "content": reply})
        return _json_chat_response(session_id, lang, reply=reply, intent="CHITCHAT", status_badge=None)

    elif intent == "QUESTION":
        reply = answer_question(user_message, history[:-1], lang=lang)
        history.append({"role": "assistant", "content": reply})
        return _json_chat_response(session_id, lang, reply=reply, intent="QUESTION", status_badge=None)

    elif intent == "ISSUE":
        department = classification["department"] or "Customer Service"
        issue_summary = classification.get("issue_summary", "Banking issue reported")
        dept_info = DEPARTMENTS.get(department, {})

        # Switch to collecting state
        sess["state"] = "collecting"
        sess["department"] = department
        sess["issue_summary"] = issue_summary
        sess["collected"] = {}

        reply, _, is_complete, is_cancelled, extracted = collect_case_info(
            user_message=user_message,
            department=department,
            collected_info={},
            history=history[:-1],
            lang=lang,
        )
        sess["last_extracted"] = extracted

        if not reply:
            reply = "I understand you have an issue. Please share the details requested so I can escalate this to our team."

        history.append({"role": "assistant", "content": reply})

        if is_cancelled:
            # If cancellation happens immediately
            sess["state"] = "idle"
            sess["department"] = None
            sess["collected"] = {}
            sess["issue_summary"] = None

            return _json_chat_response(
                session_id, lang,
                reply=reply, intent="ISSUE", collecting=False, status_badge="cancelled",
            )

        if is_complete:
            result = create_and_escalate_case(
                sess, history, session_id, extracted=sess.get("last_extracted")
            )
            sess["state"] = "idle"
            sess["department"] = None
            sess["collected"] = {}
            sess["issue_summary"] = None
            sess["last_extracted"] = None

            return _json_chat_response(
                session_id, lang,
                reply=reply, intent="ISSUE",
                case_created=bool(result.get("case_id")),
                case_id=result.get("case_id"),
                department=result.get("department"),
                email_sent=result.get("email_sent", False),
                email_error=result.get("email_error"),
                status_badge="case_created",
            )

        return _json_chat_response(
            session_id, lang,
            reply=reply, intent="ISSUE", department=department,
            department_icon=dept_info.get("icon", "[BANK]"),
            department_color=dept_info.get("color", "#3b82f6"),
            collecting=True, status_badge="issue_detected",
        )

    return _json_chat_response(
        session_id, lang,
        reply="I'm sorry, I didn't understand that. Could you rephrase?",
        intent="UNKNOWN",
    )


def create_and_escalate_case(
    sess: dict, history: list, session_id: str, extracted: dict | None = None
) -> dict:
    """Create a support case in DB and send escalation email."""
    db = SessionLocal()
    try:
        extracted = normalize_extracted(
            extracted or extract_case_fields(history, sess["department"])
        )

        case_id = generate_case_id(db)
        case = Case(
            case_id=case_id,
            department=sess["department"],
            status="Open",
            customer_name=extracted.get("customer_name"),
            phone=extracted.get("phone"),
            card_last4=extracted.get("card_last4"),
            transaction_amount=extracted.get("transaction_amount"),
            transaction_date=extracted.get("transaction_date"),
            issue_summary=sess.get("issue_summary", "Banking issue"),
            issue_description=extracted.get("issue_description"),
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        db.add(case)
        db.flush()

        # Save conversation messages
        for turn in history:
            msg = Message(
                case_id=case_id,
                role=turn["role"],
                content=turn["content"]
            )
            db.add(msg)

        # Send escalation email
        case_data = {
            "case_id": case_id,
            "department": sess["department"],
            "customer_name": extracted.get("customer_name"),
            "phone": extracted.get("phone"),
            "card_last4": extracted.get("card_last4"),
            "transaction_amount": extracted.get("transaction_amount"),
            "transaction_date": extracted.get("transaction_date"),
            "issue_summary": sess.get("issue_summary", "Banking issue"),
            "issue_description": extracted.get("issue_description"),
        }
        email_result = send_escalation_email(case_data)

        if email_result["success"]:
            case.email_message_id = email_result["message_id"]

        db.commit()

        return {
            "case_id": case_id,
            "department": sess["department"],
            "email_sent": email_result["success"],
            "email_error": email_result.get("error")
        }

    except Exception as e:
        db.rollback()
        print(f"[ERR] Case creation error: {e}")
        return {"case_id": None, "department": sess["department"], "email_sent": False}
    finally:
        db.close()


@app.route("/api/case/<case_id>", methods=["GET"])
def get_case(case_id: str):
    """Get case details and status by case ID."""
    db = SessionLocal()
    try:
        case = db.query(Case).filter(Case.case_id == case_id.upper()).first()
        if not case:
            return jsonify({"error": f"Case {case_id} not found"}), 404

        case_dict = case.to_dict()
        dept_info = DEPARTMENTS.get(case.department, {})
        case_dict["department_icon"] = dept_info.get("icon", "[BANK]")
        case_dict["department_color"] = dept_info.get("color", "#3b82f6")
        case_dict["department_description"] = dept_info.get("description", "")

        return jsonify(case_dict)
    finally:
        db.close()


@app.route("/api/cases", methods=["GET"])
def list_cases():
    """List all cases (admin view for demo)."""
    db = SessionLocal()
    try:
        cases = db.query(Case).order_by(Case.created_at.desc()).limit(50).all()
        result = []
        for c in cases:
            d = c.to_dict()
            dept_info = DEPARTMENTS.get(c.department, {})
            d["department_icon"] = dept_info.get("icon", "[BANK]")
            d["department_color"] = dept_info.get("color", "#3b82f6")
            result.append(d)
        return jsonify(result)
    finally:
        db.close()


@app.route("/api/case/<case_id>/status", methods=["POST"])
def update_case_status(case_id: str):
    """Update a case's status."""
    data = request.get_json()
    new_status = data.get("status")
    valid_statuses = ["Open", "Pending", "Resolved", "Closed"]

    if new_status not in valid_statuses:
        return jsonify({"error": f"Invalid status. Must be one of: {valid_statuses}"}), 400

    db = SessionLocal()
    try:
        case = db.query(Case).filter(Case.case_id == case_id.upper()).first()
        if not case:
            return jsonify({"error": f"Case {case_id} not found"}), 404

        case.status = new_status
        case.updated_at = datetime.utcnow()
        db.commit()
        return jsonify({"success": True, "case_id": case_id, "status": new_status})
    finally:
        db.close()


@app.route("/api/departments", methods=["GET"])
def get_departments():
    """Return department info for frontend."""
    return jsonify(DEPARTMENTS)


@app.route("/api/session/reset", methods=["POST"])
def reset_session():
    """Reset a conversation session."""
    data = request.get_json() or {}
    session_id = data.get("session_id")
    if session_id and session_id in _sessions:
        del _sessions[session_id]
    return jsonify({"success": True})


@app.route("/api/session/restore", methods=["POST"])
def restore_session():
    """Restore server session state when switching chats in the UI."""
    data = request.get_json() or {}
    session_id = data.get("session_id") or str(uuid.uuid4())
    sess = get_session(session_id)
    sess["history"] = data.get("history", [])
    sess["state"] = "idle" if data.get("closed") else data.get("state", "idle")
    sess["department"] = data.get("department")
    sess["issue_summary"] = data.get("issue_summary")
    sess["collected"] = data.get("collected", {})
    sess["language"] = data.get("language", "en")
    sess["last_extracted"] = None
    return jsonify({"success": True, "session_id": session_id})


if __name__ == "__main__":
    app.run(debug=FLASK_DEBUG, host="0.0.0.0", port=5000, threaded=True)
