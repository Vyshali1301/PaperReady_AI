from datetime import datetime, timezone

from app.modules.conference.deadline_extractor import extract_deadlines_from_page
from app.modules.conference.evidence_manager import (
    compute_changes_summary,
    consolidate_and_detect_conflicts,
)
from app.modules.conference.formatting_extractor import extract_formatting_from_page
from app.modules.conference.html_parser import parse_conference_html
from app.modules.conference.submission_extractor import extract_submission_requirements_from_page


def test_html_parser_detects_spa_and_strips_scripts() -> None:
    spa_html = "<html><head><title>JS Conf</title></head><body><div id='root'></div><script>alert(1)</script></body></html>"
    parsed = parse_conference_html(url="https://conf.example.org/", html=spa_html)
    assert parsed.is_likely_js_rendered is True
    assert parsed.limitations
    assert "alert(1)" not in " ".join(parsed.text_blocks)


def test_deadline_extractor_handles_explicit_time_ambiguous_tz_and_expiry() -> None:
    ref_time = datetime(2026, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
    html = """
    <html><head><title>Important Dates</title></head><body>
      <p>Paper submission deadline: June 15, 2026 at 23:59 AoE</p>
      <p>Abstract submission deadline: May 10, 2026 at 23:59 UTC</p>
      <p>Notification date: July 20 (year TBD)</p>
      <p>Camera-ready deadline: August 1, 2026 at 18:00 IST</p>
      <p>Registration deadline: August 10, 2026 at 18:00 India Standard Time IST</p>
    </body></html>
    """
    parsed = parse_conference_html(url="https://conf.example.org/dates", html=html)
    deadlines = extract_deadlines_from_page(parsed, reference_timestamp=ref_time, retrieved_at=ref_time)

    by_key = {d["requirement_key"]: d for d in deadlines}
    # June 15, 2026 23:59 AoE is June 16, 2026 11:59 UTC -> NOT expired at June 15 12:00 UTC!
    assert by_key["paper_submission_deadline"]["verification_status"] == "VERIFIED"
    # May 10, 2026 23:59 UTC is strictly before June 15 -> EXPIRED
    assert by_key["abstract_deadline"]["verification_status"] == "EXPIRED"
    # Missing year -> UNCERTAIN, normalized_value None
    assert by_key["notification_date"]["verification_status"] == "UNCERTAIN"
    assert by_key["notification_date"]["normalized_value"] is None
    # Ambiguous IST without context -> UNCERTAIN
    assert by_key["camera_ready_deadline"]["verification_status"] == "UNCERTAIN"
    # Explicit India Standard Time -> VERIFIED
    assert by_key["registration_deadline"]["verification_status"] == "VERIFIED"
    assert by_key["registration_deadline"]["normalized_value"]["timezone_offset_minutes"] == 330


def test_formatting_and_submission_extractors_and_conflict_detection() -> None:
    now = datetime(2026, 6, 1, 0, 0, 0, tzinfo=timezone.utc)
    html_a = """
    <html><head><title>CFP</title></head><body>
      <p>Manuscripts may be up to 8 pages in double-column IEEE format on US Letter paper.</p>
      <p>Submissions undergo double-blind review via OpenReview.</p>
      <p>Accepted papers will be indexed in Scopus.</p>
    </body></html>
    """
    html_b = """
    <html><head><title>Guidelines</title></head><body>
      <p>Manuscripts may be up to 10 pages in double-column IEEE format.</p>
    </body></html>
    """
    page_a = parse_conference_html(url="https://conf.example.org/cfp", html=html_a)
    page_b = parse_conference_html(url="https://conf.example.org/guidelines", html=html_b)

    cands = [
        *extract_formatting_from_page(page_a, retrieved_at=now),
        *extract_submission_requirements_from_page(page_a, retrieved_at=now),
        *extract_formatting_from_page(page_b, retrieved_at=now),
    ]
    consolidated = consolidate_and_detect_conflicts(cands)

    max_page_reqs = [r for r in consolidated if r["requirement_key"] == "max_page_count"]
    assert len(max_page_reqs) == 2
    assert all(r["verification_status"] == "CONFLICTING" for r in max_page_reqs)

    col_reqs = [r for r in consolidated if r["requirement_key"] == "column_layout"]
    assert len(col_reqs) == 1
    assert len(col_reqs[0]["evidence_items"]) == 2  # merged evidence from both pages!

    idx_reqs = [r for r in consolidated if r["requirement_key"] == "organizer_indexing_statement"]
    assert len(idx_reqs) == 1
    assert idx_reqs[0]["normalized_value"]["independently_verified"] is False

    diff = compute_changes_summary([], consolidated)
    assert "formatting.max_page_count" in diff["newly_conflicting"]
