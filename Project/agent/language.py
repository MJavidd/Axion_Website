"""
Detect customer language from the latest message (not full history).
Avoids replying in Azerbaijani when the user switches to English.
"""

import re

CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")

# Azerbaijani-specific letters (not used in standard English)
AZ_CHAR_RE = re.compile(r"[əöüşğçƏÖÜŞĞÇ]", re.IGNORECASE)

# Only distinctly Azerbaijani words (avoid English overlaps like "problem", "card")
AZ_WORDS = frozenset(
    {
        "mən", "salam", "necə", "kömək", "zəhmət", "olmasa", "müraciət",
        "üçün", "yoxdur", "bütün", "hörmətli", "buyurun", "təşəkkür",
        "məlumat", "bloklanıb", "köçürmə", "kartım", "hesabım", "zəng",
        "günaydın", "axşamınız", "xahiş", "edirəm", "olacaq",
    }
)

RU_WORDS = frozenset(
    {
        "привет", "здравствуйте", "помогите", "проблема", "карта", "деньги",
        "перевод", "спасибо", "пожалуйста",
    }
)

RU_LATIN_WORDS = frozenset(
    {"privet", "pomogite", "spasibo", "zdravstvuyte", "pozhaluysta"}
)

EN_WORDS = frozenset(
    {
        "the", "what", "how", "when", "where", "please", "help", "issue",
        "transfer", "card", "blocked", "failed", "account", "password",
        "hello", "thanks", "thank", "my", "have", "need",
    }
)

EN_PHRASES = re.compile(
    r"\b(i'm|i am|don't|can't|won't|what is|how do|my card|my transfer|what are|how can)\b",
    re.I,
)

LANGUAGE_NAMES = {
    "en": "English",
    "az": "Azerbaijani",
    "ru": "Russian",
}


def detect_language(text: str, fallback: str = "en") -> str:
    """Detect language from a single message. Returns en | az | ru."""
    if not text or not str(text).strip():
        return fallback

    text = str(text).strip()

    if CYRILLIC_RE.search(text):
        return "ru"

    lower = text.lower()
    words = set(re.findall(r"[a-zəöüşğç']+", lower))

    az_score = 0
    en_score = 0

    if AZ_CHAR_RE.search(text):
        az_score += 6

    for w in words:
        if w in AZ_WORDS:
            az_score += 3
        if w in EN_WORDS:
            en_score += 2
        if w in RU_WORDS or w in RU_LATIN_WORDS:
            return "ru"

    if EN_PHRASES.search(lower):
        en_score += 4

    # Latin-only banking English phrases
    if re.search(r"\b(card|transfer|login|otp|branch|loan)\b", lower) and not AZ_CHAR_RE.search(text):
        en_score += 2

    if az_score > en_score and az_score >= 3:
        return "az"
    if en_score >= 2:
        return "en"
    if az_score >= 2:
        return "az"

    return fallback


def detect_language_from_history(history: list, current_message: str) -> str:
    """
    Prefer the current user message language.
    Only fall back to the previous user turn for very short replies (e.g. '1234', 'yes').
    """
    lang = detect_language(current_message, "en")

    if len(current_message.strip()) >= 20:
        return lang

    if AZ_CHAR_RE.search(current_message) or lang == "ru":
        return lang

    user_msgs = [t["content"] for t in history if t.get("role") == "user"]
    if len(current_message.strip()) < 12 and user_msgs:
        prev_lang = detect_language(user_msgs[-1], lang)
        # Short answer (phone, digits) — keep conversation language
        if re.fullmatch(r"[\d\s\+\-\.]{4,20}", current_message.strip()):
            return prev_lang
        if len(current_message.strip()) < 4:
            return prev_lang

    return lang


def language_instruction(lang: str) -> str:
    name = LANGUAGE_NAMES.get(lang, "English")
    return (
        f"CRITICAL LANGUAGE RULE: The customer is writing in {name}. "
        f"You MUST respond ONLY in {name}. "
        f"Never switch to another language, even if earlier turns used a different language."
    )


MESSAGES = {
    "case_ready": {
        "en": (
            "Thank you! I have all the details I need. "
            "Your case is being created now and our team will contact you shortly."
        ),
        "az": (
            "Təşəkkür edirik! Bütün məlumatları aldım. "
            "İndi müraciətiniz yaradılır və komandamız sizinlə əlaqə saxlayacaq."
        ),
        "ru": (
            "Спасибо! Я получил все необходимые данные. "
            "Ваше обращение создаётся, и наша команда свяжется с вами в ближайшее время."
        ),
    },
    "collecting_prefix": {
        "en": "To continue, please share the following: ",
        "az": "Davam etmək üçün zəhmət olmasa bu məlumatları göndərin: ",
        "ru": "Чтобы продолжить, пожалуйста, укажите следующее: ",
    },
    "security_warning": {
        "en": (
            "Please do not share your PIN, CVV, OTP, or full card number. "
            "Only the last 4 digits of your card are needed."
        ),
        "az": (
            "Zəhmət olmasa PIN, CVV, OTP və ya tam kart nömrənizi paylaşmayın. "
            "Yalnız kartın son 4 rəqəmi kifayətdir."
        ),
        "ru": (
            "Пожалуйста, не сообщайте PIN, CVV, OTP или полный номер карты. "
            "Достаточно последних 4 цифр карты."
        ),
    },
    "cancelled": {
        "en": "Case creation cancelled. Let me know if you need anything else.",
        "az": "Müraciət dayandırıldı. Başqa sualınız varsa, buyurun.",
        "ru": "Создание обращения отменено. Если нужна другая помощь — напишите.",
    },
}


def t(key: str, lang: str) -> str:
    block = MESSAGES.get(key, {})
    return block.get(lang) or block.get("en", "")
