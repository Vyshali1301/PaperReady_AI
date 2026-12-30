from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from app.modules.nlp.text_utils import count_words, normalize_whitespace

RELEVANT_LINK_KEYWORDS = (
    "cfp",
    "call-for-papers",
    "call_for_papers",
    "dates",
    "important-dates",
    "deadline",
    "submission",
    "author",
    "guideline",
    "instruction",
    "format",
    "template",
    "track",
    "topic",
    "camera",
)


@dataclass(frozen=True)
class ParsedConferencePage:
    """Normalized semantic content extracted from a conference HTML page."""

    url: str
    page_type: str
    page_title: str | None
    headings: list[str]
    text_blocks: list[str]
    table_rows: list[list[str]]
    discovered_links: list[tuple[str, str]]  # (url, page_type)
    visible_word_count: int
    is_likely_js_rendered: bool
    limitations: list[str]
    template_links: tuple[tuple[str, str], ...] = ()  # (url, label)


def classify_page_type(url: str, link_text: str = "") -> str:
    """Infer conference page category from URL path and anchor text."""
    combined = f"{url} {link_text}".lower()
    if any(k in combined for k in ("date", "deadline", "timeline", "schedule")):
        return "dates"
    if any(k in combined for k in ("format", "template", "style", "latex", "word")):
        return "formatting"
    if any(k in combined for k in ("guideline", "instruction", "author", "submit", "submission")):
        return "guidelines"
    if any(k in combined for k in ("cfp", "call-for-papers", "call_for_papers", "call for papers")):
        return "cfp"
    if any(k in combined for k in ("track", "topic", "area")):
        return "tracks"
    return "homepage"


def parse_conference_html(
    *,
    url: str,
    html: str,
    page_type: str | None = None,
) -> ParsedConferencePage:
    """Parse HTML safely into normalized text blocks, tables, and relevant same-origin links."""
    soup = BeautifulSoup(html or "", "html.parser")

    has_spa_root = bool(soup.select("#root, #app, #__next"))

    for tag in soup(["script", "style", "noscript", "iframe", "svg"]):
        tag.decompose()

    title_tag = soup.find("title")
    page_title = normalize_whitespace(title_tag.get_text(" ", strip=True)) if title_tag else None
    if page_title == "":
        page_title = None

    headings: list[str] = []
    text_blocks: list[str] = []
    seen_blocks: set[str] = set()

    for el in soup.find_all(["h1", "h2", "h3", "h4", "p", "li"]):
        # Skip list items inside nav/footer if very short navigation links
        if el.find_parent(["nav", "footer"]) and count_words(el.get_text(" ", strip=True)) <= 3:
            continue
        text = normalize_whitespace(el.get_text(" ", strip=True))
        if not text:
            continue
        if el.name in ("h1", "h2", "h3", "h4"):
            headings.append(text)
        if text not in seen_blocks:
            seen_blocks.add(text)
            text_blocks.append(text)

    table_rows: list[list[str]] = []
    for tr in soup.find_all("tr"):
        cells = [
            normalize_whitespace(cell.get_text(" ", strip=True))
            for cell in tr.find_all(["th", "td"])
        ]
        cells = [c for c in cells if c]
        if cells:
            table_rows.append(cells)
            joined = " | ".join(cells)
            if joined not in seen_blocks:
                seen_blocks.add(joined)
                text_blocks.append(joined)

    # Discover relevant same-origin links and downloadable template links
    base_parts = urlsplit(url)
    base_host = (base_parts.hostname or "").lower()
    discovered_links: list[tuple[str, str]] = []
    template_links: list[tuple[str, str]] = []
    seen_links: set[str] = {url}
    seen_templates: set[str] = set()

    for anchor in soup.find_all("a", href=True):
        href = anchor["href"].strip()
        if not href or href.startswith(("#", "mailto:", "javascript:", "tel:")):
            continue
        resolved = urljoin(url, href).split("#")[0]
        parts = urlsplit(resolved)
        if parts.scheme.lower() not in ("http", "https"):
            continue
        anchor_text = normalize_whitespace(anchor.get_text(" ", strip=True))
        combined = f"{resolved} {anchor_text}".lower()
        lower_path = (parts.path or "").lower()

        if lower_path.endswith((".docx", ".dotx", ".pdf", ".zip", ".tex")):
            if any(
                kw in combined
                for kw in ("template", "format", "style", "author", "ieee", "acm", "springer", "lncs", "kit")
            ) and resolved not in seen_templates:
                seen_templates.add(resolved)
                template_links.append((resolved, anchor_text or resolved.rsplit("/", 1)[-1]))
            continue

        if (parts.hostname or "").lower() != base_host:
            continue
        if resolved in seen_links:
            continue
        if lower_path.endswith((".doc", ".png", ".jpg", ".jpeg")):
            continue

        if any(kw in combined for kw in RELEVANT_LINK_KEYWORDS):
            seen_links.add(resolved)
            discovered_links.append((resolved, classify_page_type(resolved, anchor_text)))

    full_visible_text = " ".join(text_blocks)
    visible_words = count_words(full_visible_text)
    is_js_spa = (has_spa_root and visible_words < 80) or visible_words < 20

    limitations: list[str] = []
    if is_js_spa:
        limitations.append(
            f"Page '{url}' has minimal static HTML ({visible_words} words) and may rely on JavaScript rendering; dynamic content was not executed."
        )

    return ParsedConferencePage(
        url=url,
        page_type=page_type or classify_page_type(url),
        page_title=page_title,
        headings=headings,
        text_blocks=text_blocks,
        table_rows=table_rows,
        discovered_links=discovered_links,
        visible_word_count=visible_words,
        is_likely_js_rendered=is_js_spa,
        limitations=limitations,
        template_links=tuple(template_links),
    )
