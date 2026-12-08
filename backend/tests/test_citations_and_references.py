import httpx

from app.core.config import settings
from app.modules.citations import analyze_citations_and_references, verify_doi_with_crossref


def test_numeric_citations_matching_duplicate_incomplete_and_unused_refs() -> None:
    content = {
        "paragraphs": [
            {"index": 0, "text": "Introduction", "is_heading": True, "heading_level": 1},
            {"index": 1, "text": "Prior work [1] and recent benchmarks [2, 3] show strong results, unlike [9]. Note Figure 1 in 2024.", "is_heading": False},
            {"index": 2, "text": "References", "is_heading": True, "heading_level": 1},
            {"index": 3, "text": "[1] Smith, A. (2020). Neural Parsing. ACL. 10.1000/xyz123", "is_heading": False},
            {"index": 4, "text": "[2] Doe, B. (2021). Graph Models. NeurIPS.", "is_heading": False},
            {"index": 5, "text": "[3] Doe, B. (2021). Graph Models. NeurIPS.", "is_heading": False},
            {"index": 6, "text": "[4] Incomplete entry without year.", "is_heading": False},
        ]
    }
    cite_res, ref_res, findings = analyze_citations_and_references(content)
    assert cite_res["detected_style"] == "numeric"
    assert cite_res["unmatched_citations_count"] == 1  # [9]
    assert ref_res["references"][0]["doi"] == "10.1000/xyz123"
    assert len(ref_res["duplicate_references"]) == 1
    assert ref_res["incomplete_references_count"] == 1
    assert ref_res["unused_references_count"] == 1  # [4]
    assert any(f["finding_id"] == "cite-unmatched-in-text" and f["status"] == "ISSUE" for f in findings)
    assert any(f["finding_id"] == "ref-duplicate-entries" and f["status"] == "ISSUE" for f in findings)


def test_author_year_citations_matching() -> None:
    content = {
        "paragraphs": [
            {"index": 0, "text": "Introduction", "is_heading": True, "heading_level": 1},
            {"index": 1, "text": "As shown by Smith (2020) and recent studies (Lee et al., 2021; Patel, 2022), models improve.", "is_heading": False},
            {"index": 2, "text": "References", "is_heading": True, "heading_level": 1},
            {"index": 3, "text": "Smith, A. (2020). Paper One. Journal A.", "is_heading": False},
            {"index": 4, "text": "Lee, K., & Tan, M. (2021). Paper Two. Conf B.", "is_heading": False},
            {"index": 5, "text": "Patel, R. (2022). Paper Three. Conf C.", "is_heading": False},
        ]
    }
    cite_res, ref_res, findings = analyze_citations_and_references(content)
    assert cite_res["detected_style"] == "author_year"
    assert cite_res["total_in_text_citations"] == 3
    assert cite_res["unmatched_citations_count"] == 0
    assert ref_res["unused_references_count"] == 0
    assert any(f["finding_id"] == "cite-all-matched" and f["status"] == "PASS" for f in findings)


def test_crossref_verification_mocked_success_and_failure(monkeypatch) -> None:
    monkeypatch.setattr(settings, "CROSSREF_ENABLED", True)

    def handler(request: httpx.Request) -> httpx.Response:
        if "10.1000/valid" in str(request.url):
            return httpx.Response(200, json={"message": {"title": ["Verified External Title"]}})
        if "10.1000/missing" in str(request.url):
            return httpx.Response(404)
        raise httpx.ReadTimeout("timeout")

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        ok = verify_doi_with_crossref("10.1000/valid", client=client)
        assert ok["verification_status"] == "verified_externally"
        assert ok["external_title"] == "Verified External Title"

        not_found = verify_doi_with_crossref("10.1000/missing", client=client)
        assert not_found["verification_status"] == "not_externally_verified"

        err = verify_doi_with_crossref("10.1000/timeout", client=client)
        assert err["verification_status"] == "verification_unavailable"
