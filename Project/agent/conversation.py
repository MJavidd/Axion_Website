"""
Conversation manager — handles multi-turn state and safe data collection for case escalation.
"""

import json
import re
from openai import OpenAI
from config import OPENAI_API_KEY, OPENAI_MODEL, DEPARTMENTS
from agent.prompts import SYSTEM_PROMPT_CASE_COLLECTOR, SYSTEM_PROMPT_ANSWER, CHITCHAT_RESPONSES
from agent.classifier import contains_sensitive_data
from agent.language import (
    detect_language,
    detect_language_from_history,
    language_instruction,
    t,
)
from rag.retriever import retrieve, format_context

client = OpenAI(api_key=OPENAI_API_KEY)

# Required fields for each department (UI / prompts)
DEPARTMENT_FIELDS = {
    "Digital Banking": [
        "Full name",
        "Phone number",
        "Description of the issue (e.g., what happens when you try to log in, any error messages)",
        "Device type (Android/iPhone/Computer)",
    ],
    "Card Operations": [
        "Full name",
        "Phone number",
        "Last 4 digits of your card",
        "Description of the issue (e.g., failed payment, blocked card)",
    ],
    "Transfers & Payments": [
        "Full name",
        "Phone number",
        "Transaction amount",
        "Transaction date",
        "Description of the issue (e.g., transfer failed, money deducted)",
    ],
    "Loans & Applications": [
        "Full name",
        "Phone number",
        "Loan application number (if available)",
        "Description of the issue",
    ],
    "Customer Service": [
        "Full name",
        "Phone number",
        "Branch name or location (if applicable)",
        "Description of your complaint",
    ],
}

# Minimum structured fields required before creating a case (reliable, not LLM-dependent)
DEPARTMENT_REQUIRED_KEYS = {
    "Digital Banking": ["customer_name", "phone", "issue_description"],
    "Card Operations": ["customer_name", "phone", "card_last4", "issue_description"],
    "Transfers & Payments": [
        "customer_name",
        "phone",
        "transaction_amount",
        "transaction_date",
        "issue_description",
    ],
    "Loans & Applications": ["customer_name", "phone", "issue_description"],
    "Customer Service": ["customer_name", "phone", "issue_description"],
}

CANCEL_KEYWORDS = (
    "cancel", "stop", "never mind", "nevermind", "no need", "don't need",
    "resolved", "fixed", "düzeldi", "həll olundu", "ehtiyac yoxdur", "ləğv",
)

KEY_LABELS = {
    "customer_name": "Full name",
    "phone": "Phone number",
    "card_last4": "Last 4 digits of card",
    "transaction_amount": "Transaction amount",
    "transaction_date": "Transaction date",
    "issue_description": "Description of the issue",
}


def _field_present(value) -> bool:
    if value is None:
        return False
    s = str(value).strip().lower()
    return s not in ("", "null", "none", "n/a", "unknown")


def normalize_extracted(raw: dict) -> dict:
    """Clean extracted dict and apply light regex hints from values."""
    out = {}
    for key in (
        "customer_name",
        "phone",
        "card_last4",
        "transaction_amount",
        "transaction_date",
        "issue_description",
    ):
        val = raw.get(key) if raw else None
        if _field_present(val):
            out[key] = str(val).strip()

    if out.get("card_last4"):
        digits = re.sub(r"\D", "", out["card_last4"])
        if len(digits) >= 4:
            out["card_last4"] = digits[-4:]

    if out.get("phone"):
        digits = re.sub(r"\D", "", out["phone"])
        if len(digits) >= 7:
            out["phone"] = digits

    return out


def is_case_ready(extracted: dict, department: str) -> bool:
    keys = DEPARTMENT_REQUIRED_KEYS.get(
        department, DEPARTMENT_REQUIRED_KEYS["Customer Service"]
    )
    return all(_field_present(extracted.get(k)) for k in keys)


def missing_field_keys(extracted: dict, department: str) -> list[str]:
    keys = DEPARTMENT_REQUIRED_KEYS.get(
        department, DEPARTMENT_REQUIRED_KEYS["Customer Service"]
    )
    return [k for k in keys if not _field_present(extracted.get(k))]


def extracted_to_collected_labels(extracted: dict) -> dict:
    return {
        KEY_LABELS[k]: v
        for k, v in extracted.items()
        if k in KEY_LABELS and _field_present(v)
    }


def resolve_language(history: list, user_message: str, session_lang: str | None = None) -> str:
    detected = detect_language_from_history(history, user_message)
    if len(user_message.strip()) < 8 and session_lang:
        return session_lang
    return detected


def build_case_ready_message(lang: str) -> str:
    return t("case_ready", lang)


def build_collecting_fallback(extracted: dict, department: str, lang: str) -> str:
    missing = missing_field_keys(extracted, department)
    labels = [KEY_LABELS.get(k, k) for k in missing]
    return t("collecting_prefix", lang) + ", ".join(labels) + "."


def is_cancelled_message(user_message: str) -> bool:
    lower = user_message.lower().strip()
    return any(kw in lower for kw in CANCEL_KEYWORDS)


def answer_question(user_message: str, history: list, lang: str = "en") -> str:
    """Answer a factual question using RAG-retrieved knowledge base context."""
    chunks = retrieve(user_message)
    context = format_context(chunks)

    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT_ANSWER.format(
                user_message=user_message,
                context=context,
                language_instruction=language_instruction(lang),
            ),
        }
    ]

    for turn in history[-8:]:
        messages.append(turn)

    messages.append({"role": "user", "content": user_message})

    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=messages,
        temperature=0.4,
        max_tokens=500,
    )

    return response.choices[0].message.content


def handle_chitchat(user_message: str, lang: str = "en") -> str:
    """Handle greetings and small talk."""
    pack = CHITCHAT_RESPONSES.get(lang) or CHITCHAT_RESPONSES["en"]
    msg_lower = user_message.lower()
    if any(w in msg_lower for w in ["hello", "hi", "hey", "salam", "good morning", "good afternoon", "привет", "здравствуй"]):
        return pack["greeting"]
    if any(w in msg_lower for w in ["thank", "thanks", "teşekkür", "sağ ol", "təşəkkür", "спасибо"]):
        return pack["thanks"]
    if any(w in msg_lower for w in ["bye", "goodbye", "see you", "exit", "sağol", "пока"]):
        return pack["goodbye"]
    return pack["default"]


def collect_case_info(
    user_message: str,
    department: str,
    collected_info: dict,
    history: list,
    lang: str = "en",
) -> tuple[str, dict, bool, bool, dict]:
    """
    Continue collecting case information from the user.

    Returns:
        (assistant_reply, updated_collected_info, is_complete, is_cancelled, extracted_fields)
    """
    if contains_sensitive_data(user_message):
        return t("security_warning", lang), collected_info, False, False, {}

    if is_cancelled_message(user_message):
        return t("cancelled", lang), {}, False, True, {}

    current_history = history + [{"role": "user", "content": user_message}]
    extracted = normalize_extracted(extract_case_fields(current_history, department))
    updated_info = extracted_to_collected_labels(extracted)

    # All required fields present — skip slow LLM call, create case immediately
    if is_case_ready(extracted, department):
        return build_case_ready_message(lang), updated_info, True, False, extracted

    required_fields = DEPARTMENT_FIELDS.get(department, DEPARTMENT_FIELDS["Customer Service"])
    fields_text = "\n".join(f"- {f}" for f in required_fields)
    collected_text = (
        "\n".join(f"- {k}: {v}" for k, v in updated_info.items())
        if updated_info
        else "None yet"
    )

    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT_CASE_COLLECTOR.format(
                department=department,
                required_fields=fields_text,
                collected_info=collected_text,
                language_instruction=language_instruction(lang),
            ),
        }
    ]
    for turn in history[-6:]:
        messages.append(turn)
    messages.append({"role": "user", "content": user_message})

    try:
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=messages,
            temperature=0.2,
            max_tokens=400,
            response_format={"type": "json_object"},
        )
        res_data = json.loads(response.choices[0].message.content)
        reply = (res_data.get("reply") or "").strip()
        status = (res_data.get("status") or "collecting").lower()
    except Exception as e:
        print(f"[WARN] Case collector LLM error: {e}")
        reply = ""
        status = "collecting"

    is_complete = is_case_ready(extracted, department) or status == "ready"
    if is_complete:
        reply = reply or build_case_ready_message(lang)
    else:
        reply = reply or build_collecting_fallback(extracted, department, lang)

    return reply, updated_info, is_complete, False, extracted


def extract_case_fields(history: list, department: str) -> dict:
    """Extract structured case fields from conversation history (single LLM call)."""
    conversation_text = "\n".join(
        f"{t['role'].upper()}: {t['content']}" for t in history[-12:]
    )

    prompt = f"""Extract customer support case fields from this conversation.
Return ONLY valid JSON with these keys (use null if not found):
{{
  "customer_name": "...",
  "phone": "...",
  "card_last4": "...",
  "transaction_amount": "...",
  "transaction_date": "...",
  "issue_description": "..."
}}

Department: {department}
Rules: phone as digits only if possible; card_last4 exactly 4 digits; combine issue details into issue_description.

Conversation:
{conversation_text}
"""

    try:
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=250,
            response_format={"type": "json_object"},
        )
        return json.loads(response.choices[0].message.content)
    except Exception as e:
        print(f"[WARN] Field extraction error: {e}")
        return {}
