from app.modules.ai_writing import AI_RISK_LABEL, analyze_writing_risk


def test_writing_risk_detects_patterns_without_ai_certainty_claims() -> None:
    content = {
        "paragraphs": [
            {"index": 0, "text": "Introduction", "is_heading": True, "heading_level": 1},
            {
                "index": 1,
                "text": (
                    "In today's rapidly evolving landscape, we delve into this problem. "
                    "Furthermore, the proposed method works well. "
                    "Moreover, the proposed method works well. "
                    "Additionally, the proposed method works well. "
                    "Furthermore, the proposed method always outperforms every baseline undoubtedly."
                ),
                "is_heading": False,
            },
            {
                "index": 2,
                "text": "The proposed method works well in the experiments conducted on standard datasets.",
                "is_heading": False,
            },
            {
                "index": 3,
                "text": "The proposed method works well across multiple evaluation benchmarks in our study.",
                "is_heading": False,
            },
        ]
    }
    risk_res, findings = analyze_writing_risk(content)
    assert risk_res["label"] == AI_RISK_LABEL
    assert risk_res["plagiarism_check_performed"] is False
    assert "ai_probability" not in risk_res
    assert risk_res["observations_count"] >= 3
    for obs in risk_res["observations"]:
        assert obs["supporting_text"]
        assert obs["alternative_explanations"]
        assert obs["limitations"]
    assert any(f["finding_id"] == "ai-writing-risk-indicators" for f in findings)
