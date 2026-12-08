from collections import Counter
import re
import statistics
from typing import Any

from app.modules.nlp.text_utils import extract_ngrams, split_sentences, tokenize_words

AI_RISK_LABEL = "AI-writing risk indicators — not proof of AI authorship."

COMMON_LIMITATIONS = (
    "Stylistic patterns alone cannot determine authorship. "
    "This module is not a plagiarism detector and does not produce AI-authorship probabilities."
)

GENERIC_EXPRESSIONS = (
    "in today's rapidly evolving",
    "delve into",
    "plays a pivotal role",
    "tapestry of",
    "it is worth noting that",
    "a myriad of",
    "testament to",
    "unlock the potential",
)

TRANSITION_OPENERS = (
    "furthermore,",
    "moreover,",
    "additionally,",
    "consequently,",
    "in addition,",
)

ABSOLUTE_CLAIM_RE = re.compile(
    r"\b(undoubtedly|unquestionably|proves beyond doubt|always outperforms|everyone knows)\b",
    re.IGNORECASE,
)
HAS_CITATION_RE = re.compile(r"(\[\d+|\((?:[A-Z][A-Za-z'-]+.*?(?:19|20)\d{2})\))")


def analyze_writing_risk(
    extracted_content: dict[str, Any],
    *,
    structure_result: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """
    Run Module G (AI-Writing Risk Analysis Framework).

    Produces observable stylistic indicators with alternative explanations and
    explicit limitations. Never outputs AI authorship percentages.
    """
    paragraphs: list[dict[str, Any]] = extracted_content.get("paragraphs", [])
    observations: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []

    para_to_section: dict[int, str] = {}
    ref_indices: set[int] = set()
    if structure_result:
        for sec in structure_result.get("sections", []):
            start = sec.get("start_paragraph_index", 0)
            end = sec.get("end_paragraph_index", start)
            is_ref = sec.get("canonical_type") == "references"
            for idx in range(start, end + 1):
                para_to_section[idx] = sec.get("heading_text", "Document Body")
                if is_ref:
                    ref_indices.add(idx)

    all_sentence_lengths: list[int] = []
    ngram_locations: dict[str, list[tuple[int, str]]] = {}
    opener_counts: Counter[str] = Counter()
    transition_hits: list[tuple[int, str, str]] = []

    for para in paragraphs:
        p_idx = para.get("index", 0)
        if para.get("is_heading") or p_idx in ref_indices:
            continue
        text = (para.get("text") or "").strip()
        if not text:
            continue
        section = para_to_section.get(p_idx, "Document Body")
        lowered = text.lower()

        # 1. Generic / vague academic expressions
        for expr in GENERIC_EXPRESSIONS:
            if expr in lowered:
                observations.append(
                    {
                        "observation_id": f"wr-{len(observations) + 1}",
                        "pattern_type": "generic_expression",
                        "supporting_text": text[:220],
                        "section": section,
                        "paragraph_index": p_idx,
                        "why_flagged": f"Contains generic academic phrasing ('{expr}').",
                        "alternative_explanations": [
                            "Standard introductory rhetoric or non-native English academic phrasing.",
                        ],
                        "limitations": COMMON_LIMITATIONS,
                    }
                )

        # 2. Sentence-level patterns
        sentences = split_sentences(text)
        for sent in sentences:
            tokens = tokenize_words(sent)
            if len(tokens) >= 4:
                all_sentence_lengths.append(len(tokens))
            if len(tokens) >= 2:
                opener = f"{tokens[0].lower()} {tokens[1].lower()}"
                opener_counts[opener] += 1

            sent_lower = sent.lower()
            for trans in TRANSITION_OPENERS:
                if sent_lower.startswith(trans):
                    transition_hits.append((p_idx, section, sent[:160]))
                    break

            if ABSOLUTE_CLAIM_RE.search(sent) and not HAS_CITATION_RE.search(sent):
                observations.append(
                    {
                        "observation_id": f"wr-{len(observations) + 1}",
                        "pattern_type": "potentially_unsupported_claim",
                        "supporting_text": sent[:220],
                        "section": section,
                        "paragraph_index": p_idx,
                        "why_flagged": "Contains strong absolute claim phrasing without an accompanying in-text citation in the sentence.",
                        "alternative_explanations": [
                            "Claim may be supported by a citation in an adjacent sentence or by experimental results in this paper.",
                        ],
                        "limitations": COMMON_LIMITATIONS,
                    }
                )

        # 3. 4-gram phrase repetition tracking across paragraphs
        para_tokens = tokenize_words(text)
        for gram in set(extract_ngrams(para_tokens, 4)):
            ngram_locations.setdefault(gram, []).append((p_idx, section))

    # Flag repeated 4-grams appearing in >= 3 distinct paragraphs
    repeated_phrases = [
        (gram, locs) for gram, locs in ngram_locations.items() if len(locs) >= 3
    ]
    for gram, locs in repeated_phrases[:5]:
        first_p, first_sec = locs[0]
        observations.append(
            {
                "observation_id": f"wr-{len(observations) + 1}",
                "pattern_type": "repeated_phrase",
                "supporting_text": f"Phrase '{gram}' appears in {len(locs)} paragraphs.",
                "section": first_sec,
                "paragraph_index": first_p,
                "why_flagged": f"The 4-word phrase '{gram}' recurs across {len(locs)} separate paragraphs.",
                "alternative_explanations": [
                    "Domain-specific technical terminology, dataset names, or standardized experimental protocol phrasing.",
                ],
                "limitations": COMMON_LIMITATIONS,
            }
        )

    # Flag repetitive sentence openers (>= 4 occurrences)
    for opener, count in opener_counts.most_common(3):
        if count >= 4:
            observations.append(
                {
                    "observation_id": f"wr-{len(observations) + 1}",
                    "pattern_type": "repetitive_sentence_opening",
                    "supporting_text": f"Sentences starting with '{opener} ...' appear {count} times.",
                    "section": "Document Body",
                    "paragraph_index": None,
                    "why_flagged": f"Repeated sentence opening ('{opener}') occurs {count} times.",
                    "alternative_explanations": [
                        "Structured reporting of results or parallel experimental comparisons.",
                    ],
                    "limitations": COMMON_LIMITATIONS,
                }
            )

    # Flag over-concentrated transition openers (>= 4 occurrences)
    if len(transition_hits) >= 4:
        first_p, first_sec, sample_sent = transition_hits[0]
        observations.append(
            {
                "observation_id": f"wr-{len(observations) + 1}",
                "pattern_type": "repetitive_transitions",
                "supporting_text": sample_sent,
                "section": first_sec,
                "paragraph_index": first_p,
                "why_flagged": f"Formulaic transition openers ('Furthermore,', 'Moreover,', etc.) start {len(transition_hits)} sentences.",
                "alternative_explanations": [
                    "Formal academic transition style taught in technical writing courses.",
                ],
                "limitations": COMMON_LIMITATIONS,
            }
        )

    # Flag unusually uniform sentence lengths
    sentence_length_stats: dict[str, Any] = {
        "sentence_count": len(all_sentence_lengths),
        "mean_words": round(statistics.mean(all_sentence_lengths), 2) if all_sentence_lengths else 0.0,
        "stdev_words": round(statistics.stdev(all_sentence_lengths), 2) if len(all_sentence_lengths) >= 2 else 0.0,
    }
    if (
        len(all_sentence_lengths) >= 6
        and sentence_length_stats["mean_words"] >= 8.0
        and sentence_length_stats["stdev_words"] < 2.5
    ):
        observations.append(
            {
                "observation_id": f"wr-{len(observations) + 1}",
                "pattern_type": "uniform_sentence_length",
                "supporting_text": (
                    f"{len(all_sentence_lengths)} sentences with mean {sentence_length_stats['mean_words']} words "
                    f"and stdev {sentence_length_stats['stdev_words']} words."
                ),
                "section": "Document Body",
                "paragraph_index": None,
                "why_flagged": "Sentence lengths show low variance across the analyzed body text.",
                "alternative_explanations": [
                    "Concise technical style, heavily edited draft, or short templated manuscript.",
                ],
                "limitations": COMMON_LIMITATIONS,
            }
        )

    if observations:
        findings.append(
            {
                "module_name": "ai_writing",
                "finding_id": "ai-writing-risk-indicators",
                "status": "WARNING",
                "severity": "low",
                "short_description": f"Observed {len(observations)} stylistic writing-risk indicator(s) — not proof of AI authorship.",
                "detailed_explanation": "Observable lexical or structural patterns were flagged for author review. No AI authorship percentage is claimed.",
                "evidence": [obs["supporting_text"][:120] for obs in observations[:5]],
                "location": "Document Body",
                "confidence": "low",
                "limitations": COMMON_LIMITATIONS,
                "suggested_action": "Review flagged phrasing for clarity, specificity, and citation support.",
            }
        )
    else:
        findings.append(
            {
                "module_name": "ai_writing",
                "finding_id": "ai-writing-no-indicators",
                "status": "PASS",
                "severity": "info",
                "short_description": "No notable stylistic writing-risk indicators were triggered.",
                "detailed_explanation": "Analyzed body text did not trigger repetitive-pattern or generic-phrase thresholds.",
                "evidence": [f"analyzed_sentences={len(all_sentence_lengths)}"],
                "location": "Document Body",
                "confidence": "low",
                "limitations": COMMON_LIMITATIONS,
                "suggested_action": None,
            }
        )

    writing_risk_result = {
        "label": AI_RISK_LABEL,
        "plagiarism_check_performed": False,
        "sentence_length_stats": sentence_length_stats,
        "observations_count": len(observations),
        "observations": observations,
        "limitations": COMMON_LIMITATIONS,
    }

    return writing_risk_result, findings
