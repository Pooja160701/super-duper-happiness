from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any


# Relevance scale:
# 0 = irrelevant
# 1 = contextual / weak evidence
# 2 = useful partial evidence
# 3 = direct evidence answering part or all of the query
#
# These are provisional automated labels, never human judgments.

RULES: dict[str, dict[str, Any]] = {
    "constitution_preamble_01": {
        "direct": [
            r"\bpreamble\b",
            r"\bsovereign\b",
            r"\bsocialist\b",
            r"\bsecular\b",
            r"\bdemocratic republic\b",
            r"\bfraternity\b",
            r"\bliberty\b",
            r"\bequality of status\b",
        ],
        "context": [
            r"\bconstitution of india\b",
            r"\bpeople of india\b",
            r"\bjustice\b",
            r"\bunity and integrity\b",
        ],
        "required_direct": [
            r"\bpreamble\b",
            r"\bsovereign\b",
            r"\bdemocratic republic\b",
        ],
    },
    "constitution_rights_01": {
        "categories": [
            r"\bright to equality\b",
            r"\bright to freedom\b",
            r"\bright against exploitation\b",
            r"\bright to freedom of religion\b",
            r"\bcultural and educational rights\b",
            r"\bright to constitutional remedies\b",
        ],
        "context": [
            r"\bpart iii\b",
            r"\bfundamental rights\b",
            r"\barticle\s+(?:12|13|14|15|16|17|18|19|20|21|21a|22|23|24|25|26|27|28|29|30|32)\b",
        ],
    },
    "constitution_duties_01": {
        "direct": [
            r"\b51a\b",
            r"\bfundamental duties\b",
            r"\bnational flag\b",
            r"\bnational anthem\b",
            r"\bscientific temper\b",
            r"\bpublic property\b",
            r"\bcommon brotherhood\b",
        ],
        "context": [
            r"\bpart iva\b",
            r"\bduty of every citizen\b",
            r"\bsovereignty\b",
            r"\bconstitution of india\b",
        ],
        "required_direct": [
            r"\b51a\b",
            r"\bfundamental duties\b",
        ],
    },
    "constitution_citizenship_01": {
        "direct": [
            r"\bcitizenship at the commencement\b",
            r"\barticle\s+5\b",
            r"\barticle\s+6\b",
            r"\bdomicile\b",
            r"\bmigrated to india from pakistan\b",
            r"\barticle\s+8\b",
            r"\barticle\s+9\b",
            r"\barticle\s+10\b",
            r"\barticle\s+11\b",
        ],
        "context": [
            r"\bpart ii\b",
            r"\bcitizenship\b",
            r"\bcommencement of this constitution\b",
        ],
        "required_direct": [
            r"\bcitizenship\b",
            r"\barticle\s+[5-9]\b|\barticle\s+10\b|\barticle\s+11\b",
        ],
    },
    "epa_ocr_01": {
        "direct": [
            r"\bdear commissioner\b",
            r"\blead and copper rule\b",
            r"\bsafe drinking water\b",
            r"\brespond in writing\b",
            r"\bwithin the next 30 days\b",
            r"\bstate drinking water program\b",
            r"\brequested action\b",
            r"\bnear-term action\b",
            r"\bcorrosion control\b",
            r"\blead service lines\b",
        ],
        "context": [
            r"\benvironmental protection agency\b",
            r"\bepa\b",
            r"\bcommissioner\b",
            r"\bflint\b",
            r"\bdrinking water\b",
        ],
    },
    "tables_01": {
        "direct": [
            r"\btotal income\b",
            r"\btotal costs\b",
            r"\bsurplus\b",
            r"\byear-end statement\b",
            r"\bfinancial statement\b",
        ],
        "context": [
            r"\bnon-current assets\b",
            r"\bcurrent assets\b",
            r"\bcurrent liabilities\b",
            r"\btable\s+\d+\b",
            r"\b2010\b",
            r"\b2011\b",
        ],
        "required_direct": [
            r"\btotal income\b",
            r"\btotal costs\b",
            r"\bsurplus\b",
        ],
    },
}


def normalize(value: Any) -> str:
    text = str(value or "").lower()
    text = text.replace("\u2019", "'").replace("\u201c", '"')
    text = text.replace("\u201d", '"').replace("\u2013", "-")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def matches_any(text: str, patterns: list[str]) -> list[str]:
    return [pattern for pattern in patterns if re.search(pattern, text)]


def matches_required(text: str, patterns: list[str]) -> bool:
    return all(re.search(pattern, text) for pattern in patterns)


def get_query_id(record: dict[str, Any]) -> str:
    return str(record.get("query_id", "unknown"))


def get_candidates(record: dict[str, Any]) -> list[dict[str, Any]]:
    candidates = record.get("candidates", [])
    return candidates if isinstance(candidates, list) else []


def score_candidate(
    query_id: str,
    candidate: dict[str, Any],
) -> tuple[int, str, list[str], str]:
    content = normalize(candidate.get("content", ""))
    if not content:
        return 0, "empty candidate content", [], "low"

    rule = RULES.get(query_id)
    if not rule:
        return 0, "no query-specific rule configured", [], "low"

    direct_patterns = rule.get("direct", [])
    context_patterns = rule.get("context", [])

    direct_hits = matches_any(content, direct_patterns)
    context_hits = matches_any(content, context_patterns)

    if query_id == "constitution_rights_01":
        category_hits = matches_any(content, rule["categories"])

        # A chunk containing a named Fundamental Rights category is
        # useful evidence, but a single category cannot answer all six.
        if len(category_hits) >= 2:
            return (
                3,
                "Multiple Fundamental Rights categories explicitly identified",
                category_hits,
                "high",
            )

        if len(category_hits) == 1:
            return (
                2,
                "One Fundamental Rights category explicitly identified; incomplete answer",
                category_hits,
                "high",
            )

        if (
            re.search(r"\bfundamental rights\b", content)
            and re.search(r"\bpart iii\b", content)
        ):
            return (
                1,
                "Identifies Part III but does not identify the six categories",
                ["Part III", "Fundamental Rights"],
                "medium",
            )

        if context_hits:
            return (
                1,
                "Contextual reference to Part III or an article",
                context_hits,
                "medium",
            )

        return 0, "No relevant Fundamental Rights category found", [], "high"

    if query_id == "epa_ocr_01":
        purpose_hits = matches_any(
            content,
            [
                r"\bprotecting public health\b",
                r"\bsafety of our nation's drinking water\b",
                r"\bstrengthen our safe drinking water programs\b",
                r"\baddress risks from lead\b",
            ],
        )
        recipient_hits = matches_any(
            content,
            [
                r"\bdear commissioner\b",
                r"\bcommissioner\b",
                r"\bstate drinking water program\b",
            ],
        )
        action_hits = matches_any(
            content,
            [
                r"\brespond in writing\b",
                r"\bwithin the next 30 days\b",
                r"\bnear-term action\b",
                r"\bconfirm that the state's protocols\b",
                r"\bpost on their public website\b",
                r"\bcorrosion control\b",
                r"\blead service lines\b",
            ],
        )

        components = []
        if purpose_hits:
            components.append("purpose")
        if recipient_hits:
            components.append("recipient")
        if action_hits:
            components.append("requested action")

        evidence = purpose_hits + recipient_hits + action_hits

        if len(components) >= 2:
            return (
                3,
                "Direct evidence for " + ", ".join(components),
                evidence,
                "high",
            )

        if len(components) == 1:
            return (
                2,
                "Direct evidence for " + components[0] + "; other letter details are elsewhere",
                evidence,
                "high",
            )

        if context_hits:
            return (
                1,
                "General EPA or drinking-water context only",
                context_hits,
                "medium",
            )

        return 0, "No relevant letter evidence found", [], "high"

    if query_id == "tables_01":
        has_totals = matches_required(
            content,
            [
                r"\btotal income\b",
                r"\btotal costs\b",
                r"\bsurplus\b",
            ],
        )

        if has_totals:
            return (
                3,
                "Contains the financial statement totals and their row labels",
                direct_hits,
                "high",
            )

        if (
            re.search(r"\bfinancial statement\b", content)
            or re.search(r"\byear-end financial\b", content)
        ):
            return (
                2,
                "Contains a financial statement but not all requested totals",
                direct_hits + context_hits,
                "high",
            )

        if (
            re.search(r"\bassets\b", content)
            or re.search(r"\bliabilities\b", content)
        ):
            return (
                1,
                "Financial table context without the requested totals",
                context_hits,
                "medium",
            )

        if re.search(r"\btable\s+\d+\b", content):
            return (
                1,
                "Contains a table but no matching financial totals",
                context_hits,
                "medium",
            )

        return 0, "No financial statement evidence found", [], "high"

    if query_id == "constitution_preamble_01":
        if (
            matches_required(content, rule["required_direct"])
            and re.search(r"\bpreamble\b", content)
        ):
            return (
                3,
                "Contains the Preamble and India's constitutional nature",
                direct_hits,
                "high",
            )

        if (
            re.search(r"\bpreamble\b", content)
            or re.search(r"\bsovereign\b", content)
            or re.search(r"\bdemocratic republic\b", content)
        ):
            return (
                2,
                "Direct Preamble-related evidence, but incomplete",
                direct_hits,
                "high",
            )

        if context_hits:
            return (
                1,
                "General constitutional context; not direct Preamble evidence",
                context_hits,
                "medium",
            )

        return 0, "No Preamble evidence found", [], "high"

    if query_id == "constitution_duties_01":
        if matches_required(content, rule["required_direct"]):
            return (
                3,
                "Contains Article 51A and the Fundamental Duties heading",
                direct_hits,
                "high",
            )

        if (
            re.search(r"\b51a\b", content)
            or re.search(r"\bfundamental duties\b", content)
        ):
            return (
                3,
                "Direct Article 51A or Fundamental Duties evidence",
                direct_hits,
                "high",
            )

        if context_hits:
            return (
                1,
                "General constitutional context, not the requested duties",
                context_hits,
                "medium",
            )

        return 0, "No Article 51A evidence found", [], "high"

    if query_id == "constitution_citizenship_01":
        if (
            re.search(r"\bcitizenship at the commencement\b", content)
            and re.search(r"\barticle\s+5\b", content)
        ):
            return (
                3,
                "Direct evidence for citizenship at commencement under Article 5",
                direct_hits,
                "high",
            )

        if (
            re.search(r"\barticle\s+6\b", content)
            and re.search(r"\bmigrat", content)
        ):
            return (
                3,
                "Direct evidence for citizenship provisions concerning migration under Article 6",
                direct_hits,
                "high",
            )

        if (
            re.search(r"\barticle\s+(?:8|9|10|11)\b", content)
            and re.search(r"\bcitizenship\b", content)
        ):
            return (
                2,
                "Relevant supplementary citizenship provision",
                direct_hits,
                "high",
            )

        if context_hits:
            return (
                1,
                "Citizenship section context without substantive provisions",
                context_hits,
                "medium",
            )

        return 0, "No relevant citizenship provision found", [], "high"

    return 0, "No matching scoring rule", [], "low"


def fingerprint(candidate: dict[str, Any]) -> str:
    content = normalize(candidate.get("content", ""))
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    records = []

    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue

            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSON on line {line_number}: {exc}"
                ) from exc

            if not isinstance(record, dict):
                raise ValueError(
                    f"Line {line_number} must contain a JSON object"
                )

            records.append(record)

    return records



def label_records(
    records: list[dict[str, Any]],
    existing_reviews: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], Counter]:
    output_records = []
    review_rows = []
    distribution: Counter = Counter()

    existing_reviews = existing_reviews or []
    human_scores = {
        (
            item.get("query_id"),
            item.get("rank"),
            item.get("chunk_id"),
        ): {
            "human_relevance": item.get("human_relevance"),
            "human_notes": item.get("human_notes", ""),
        }
        for item in existing_reviews
    }

    for record in records:
        query_id = get_query_id(record)
        output_record = dict(record)
        output_candidates = []
        seen: dict[str, str] = {}

        for candidate in get_candidates(record):
            labeled = dict(candidate)

            score, reason, evidence, confidence = score_candidate(
                query_id,
                candidate,
            )

            digest = fingerprint(candidate)
            duplicate_of = seen.get(digest)

            if duplicate_of is None:
                seen[digest] = str(candidate.get("chunk_id", "unknown"))

            labeled.update({
                "relevance": score,
                "provisional_relevance": score,
                "label_source": "automated_query_specific",
                "label_reason": reason,
                "label_evidence": evidence,
                "label_confidence": confidence,
                "duplicate_content": duplicate_of is not None,
                "duplicate_of_chunk_id": duplicate_of,
                "content_fingerprint": digest,
                "requires_human_review": (
                    confidence != "high"
                    or score in (1, 2)
                    or duplicate_of is not None
                ),
            })

            output_candidates.append(labeled)
            distribution[score] += 1

            identity = (
                query_id,
                candidate.get("rank"),
                candidate.get("chunk_id"),
            )
            previous = human_scores.get(identity, {})

            # Export ALL candidates so ranking metrics retain the
            # original complete candidate list and rank positions.
            review_rows.append({
                "query_id": query_id,
                "question": record.get("question", ""),
                "rank": candidate.get("rank"),
                "chunk_id": candidate.get("chunk_id"),
                "document": candidate.get("document"),
                "page": candidate.get("page"),
                "page_end": candidate.get("page_end"),
                "content": candidate.get("content", ""),
                "provisional_relevance": score,
                "confidence": confidence,
                "reason": reason,
                "evidence": evidence,
                "duplicate_content": duplicate_of is not None,
                "duplicate_of_chunk_id": duplicate_of,
                "requires_human_review": labeled["requires_human_review"],
                "human_relevance": previous.get("human_relevance"),
                "human_notes": previous.get("human_notes", ""),
            })

        output_record["candidates"] = output_candidates
        output_record["evaluation_label_type"] = "provisional_automated"
        output_record["labeling_method"] = "query_specific_rules_v2"
        output_records.append(output_record)

    return output_records, review_rows, distribution


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(
                json.dumps(record, ensure_ascii=False) + "\n"
            )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Query-specific provisional relevance labeling."
    )
    parser.add_argument(
        "--input",
        default="experiments/datasets/phase3_human_judgments.jsonl",
    )
    parser.add_argument(
        "--output",
        default="experiments/datasets/phase3_provisional_judgments.jsonl",
    )
    parser.add_argument(
        "--review-output",
        default="experiments/datasets/phase3_manual_review.jsonl",
    )
    args = parser.parse_args()

    input_path = Path(args.input)
    output_path = Path(args.output)
    review_path = Path(args.review_output)

    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    if input_path.resolve() == output_path.resolve():
        raise ValueError("Input and output paths must be different")

    records = load_jsonl(input_path)

    existing_reviews = (
        load_jsonl(review_path) if review_path.exists() else []
    )

    labeled, review_rows, distribution = label_records(
        records,
        existing_reviews,
    )

    write_jsonl(output_path, labeled)
    write_jsonl(review_path, review_rows)

    query_count = len(labeled)
    candidate_count = sum(
        len(get_candidates(record))
        for record in labeled
    )

    duplicate_count = sum(
        1
        for record in labeled
        for candidate in get_candidates(record)
        if candidate.get("duplicate_content")
    )

    print(f"Input: {input_path}")
    print(f"Output: {output_path}")
    print(f"Manual review: {review_path}")
    print(f"Queries: {query_count}")
    print(f"Candidates labeled: {candidate_count}")
    print(f"Duplicate candidates flagged: {duplicate_count}")
    print(f"Candidates requiring human review: {len(review_rows)}")
    print("Provisional relevance distribution:")

    for score in range(4):
        print(f"  {score}: {distribution[score]}")

    print("\nIMPORTANT:")
    print("Labels are automated provisional judgments.")
    print("Do not treat them as human ground truth.")


if __name__ == "__main__":
    main()
