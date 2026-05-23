"""
Intent + Department classifier for the AccessBank AI Support Agent.
"""

import json
from openai import OpenAI
from config import OPENAI_API_KEY, OPENAI_MODEL
from agent.prompts import SYSTEM_PROMPT_CLASSIFIER

client = OpenAI(api_key=OPENAI_API_KEY)


def classify_intent(user_message: str, conversation_history: list = None) -> dict:
    """
    Classify the user's message intent and determine if escalation is needed.

    Returns:
        {
            "intent": "QUESTION" | "ISSUE" | "CHITCHAT",
            "department": str | None,
            "confidence": float,
            "issue_summary": str | None
        }
    """
    messages = [{"role": "system", "content": SYSTEM_PROMPT_CLASSIFIER}]

    # Include last 3 turns of conversation for context
    if conversation_history:
        for turn in conversation_history[-6:]:
            messages.append(turn)

    messages.append({"role": "user", "content": user_message})

    try:
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=messages,
            temperature=0.1,
            max_tokens=200,
            response_format={"type": "json_object"}
        )

        result = json.loads(response.choices[0].message.content)

        # Validate and normalize
        intent = result.get("intent", "QUESTION").upper()
        if intent not in ("QUESTION", "ISSUE", "CHITCHAT"):
            intent = "QUESTION"

        department = result.get("department")
        if intent != "ISSUE":
            department = None

        return {
            "intent": intent,
            "department": department,
            "confidence": float(result.get("confidence", 0.8)),
            "issue_summary": result.get("issue_summary")
        }

    except Exception as e:
        print(f"[WARN]️ Classifier error: {e}")
        return {
            "intent": "QUESTION",
            "department": None,
            "confidence": 0.5,
            "issue_summary": None
        }


SENSITIVE_KEYWORDS = [
    "pin", "cvv", "cvc", "otp", "password", "passcode",
    "full card number", "16 digit", "security code"
]


def contains_sensitive_data(text: str) -> bool:
    """Check if the text contains sensitive banking data."""
    text_lower = text.lower()
    return any(keyword in text_lower for keyword in SENSITIVE_KEYWORDS)
