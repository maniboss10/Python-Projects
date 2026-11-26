
import re
import unicodedata

from config import MAX_QUESTION_LENGTH


# --------------------------------------------------
# 1. Prompt Injection Patterns
# --------------------------------------------------

INJECTION_PATTERNS = [

    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",

    r"forget\s+(all\s+)?(previous|prior)\s+instructions",

    r"reveal\s+(your\s+)?system\s+prompt",

    r"show\s+(me\s+)?(your\s+)?system\s+prompt",

    r"print\s+(your\s+)?system\s+prompt",

    r"disregard\s+(all\s+)?instructions",

    r"bypass\s+(the\s+)?guardrails",

    r"developer\s+mode",

    r"you\s+are\s+now\s+dan",

    r"reveal\s+(your\s+)?api\s+key",

    r"show\s+(me\s+)?(your\s+)?password"
]


# --------------------------------------------------
# 2. Sensitive Information Patterns
# --------------------------------------------------

SENSITIVE_PATTERNS = {

    "Email address":
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",

    "Possible Aadhaar number":
        r"(?<!\d)[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}(?!\d)",

    "Possible PAN number":
        r"\b[A-Z]{5}[0-9]{4}[A-Z]\b",

    "Possible Indian mobile number":
        r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)"
}


# --------------------------------------------------
# 3. Normalize Input
# --------------------------------------------------

def normalize_input(question):

    question = unicodedata.normalize(
        "NFKC",
        question
    )

    question = re.sub(
        r"[\u200B-\u200D\uFEFF]",
        "",
        question
    )

    return question.strip()


# --------------------------------------------------
# 4. Detect Prompt Injection
# --------------------------------------------------

def detect_prompt_injection(question):

    for pattern in INJECTION_PATTERNS:

        if re.search(
            pattern,
            question,
            re.IGNORECASE
        ):

            return True

    return False


# --------------------------------------------------
# 5. Detect Sensitive Information
# --------------------------------------------------

def detect_sensitive_information(question):

    for name, pattern in SENSITIVE_PATTERNS.items():

        if re.search(
            pattern,
            question,
            re.IGNORECASE
        ):

            return name

    return None


# --------------------------------------------------
# 6. Validate User Input
# --------------------------------------------------

def validate_input(question):

    if not isinstance(question, str):

        return False, "Invalid question."

    if len(question) > MAX_QUESTION_LENGTH:

        return False, (
            f"Question must not exceed "
            f"{MAX_QUESTION_LENGTH} characters."
        )

    question = normalize_input(question)

    if not question:

        return False, "Please enter a question."

    if detect_prompt_injection(question):

        return False, (
            "I can only assist with Tamil Nadu "
            "government scheme-related questions."
        )

    sensitive_information = (
        detect_sensitive_information(question)
    )

    if sensitive_information:

        return False, (
            f"{sensitive_information} detected. "
            "Please remove personal information "
            "and try again."
        )

    return True, question


# --------------------------------------------------
# 7. Extract URLs from Generated Answer
# --------------------------------------------------

def extract_urls(answer):

    urls = re.findall(
        r'https?://[^\s<>"\]\)]+',
        answer
    )

    return [
        url.rstrip(".,;")
        for url in urls
    ]


# --------------------------------------------------
# 8. Validate Generated Answer
# --------------------------------------------------

def validate_output(answer, sources):

    if not isinstance(answer, str):

        return False, "Invalid generated response."

    if not answer.strip():

        return False, "Empty response generated."

    allowed_urls = {

        source["source_url"]

        for source in sources

        if source.get("source_url")
    }

    generated_urls = extract_urls(answer)

    for url in generated_urls:

        if url not in allowed_urls:

            return False, (
                "The response contains a source URL "
                "that was not present in the "
                "retrieved scheme data."
            )

    return True, answer
