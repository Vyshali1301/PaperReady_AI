import re

ABBREVIATIONS = (
    "fig.",
    "figs.",
    "eq.",
    "eqs.",
    "dr.",
    "prof.",
    "mr.",
    "mrs.",
    "ms.",
    "et al.",
    "e.g.",
    "i.e.",
    "vs.",
    "no.",
    "vol.",
    "pp.",
)

_ABBREV_PLACEHOLDER = "<DOT>"


def normalize_whitespace(text: str) -> str:
    """Collapse consecutive whitespace into single spaces."""
    return re.sub(r"\s+", " ", text).strip()


def tokenize_words(text: str) -> list[str]:
    """Extract alphanumeric/hyphenated word tokens from text."""
    return re.findall(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*", text)


def count_words(text: str) -> int:
    """Count word tokens in text."""
    return len(tokenize_words(text))


def split_sentences(text: str) -> list[str]:
    """Deterministically segment text into sentences while guarding common abbreviations."""
    cleaned = normalize_whitespace(text)
    if not cleaned:
        return []

    masked = cleaned
    for abbr in ABBREVIATIONS:
        pattern = re.compile(re.escape(abbr), re.IGNORECASE)
        masked = pattern.sub(lambda m: m.group(0).replace(".", _ABBREV_PLACEHOLDER), masked)

    # Protect decimal numbers like 0.95 or section refs like 1.2
    masked = re.sub(r"(\d)\.(\d)", rf"\1{_ABBREV_PLACEHOLDER}\2", masked)

    raw_parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(\[\"])", masked)
    sentences = [
        part.replace(_ABBREV_PLACEHOLDER, ".").strip()
        for part in raw_parts
        if part.strip()
    ]
    return sentences


def extract_ngrams(tokens: list[str], n: int) -> list[str]:
    """Return lowercased space-joined n-grams of length n."""
    if n <= 0 or len(tokens) < n:
        return []
    lowered = [t.lower() for t in tokens]
    return [" ".join(lowered[i : i + n]) for i in range(len(lowered) - n + 1)]
