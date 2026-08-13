"""
Ground Truth Expansion Script for PII Redaction Tool.

Extracts a diverse set of paragraphs from the Red Herring Prospectus
to create a more representative ground truth sample for evaluation.

The reviewer correctly noted that the original 30-paragraph sample was
biased toward contact-info paragraphs. This script samples from:
  - Financial text (to catch false positives on jargon)
  - Legal boilerplate (section headers, disclaimers)
  - Table content (promoter lists, registrar info)
  - Paragraphs with known PII (names, emails, phones)
  - Paragraphs with NO PII (to verify true negatives)

Usage:
    python expand_ground_truth.py

Output:
    ground_truth_expanded.json — candidates for human review/annotation
"""

import json
import os
import random
import re
from typing import List, Dict, Set

from docx import Document

from config import INPUT_FILE, BASE_DIR
from pii_detector import create_analyzer, detect_pii
from document_handler import extract_segments


def categorize_paragraph(text: str) -> str:
    """Categorize a paragraph into broad content types."""
    text_lower = text.lower()

    # Contact info
    if any(kw in text_lower for kw in
           ["email", "e-mail", "telephone", "phone", "contact person",
            "website", "www.", "@"]):
        return "contact_info"

    # Financial data
    if any(kw in text_lower for kw in
           ["crore", "lakhs", "revenue", "profit", "ebitda", "roe",
            "eps", "cagr", "fy20", "fy21", "fy22", "fy23", "fy24",
            "fy25", "turnover", "margin", "net worth"]):
        return "financial"

    # Legal/regulatory
    if any(kw in text_lower for kw in
           ["sebi", "act", "regulation", "section", "pursuant",
            "compliance", "shall", "herein", "hereto", "thereof",
            "notwithstanding"]):
        return "legal"

    # Names / promoters
    if any(kw in text_lower for kw in
           ["promoter", "director", "chairman", "hegde", "shetty",
            "malvadkar", "joshi"]):
        return "people"

    # Risk factors
    if any(kw in text_lower for kw in
           ["risk", "adverse", "uncertainty", "may not",
            "no assurance", "could"]):
        return "risk_factor"

    # Addresses
    if any(kw in text_lower for kw in
           ["registered office", "corporate office", "address",
            "village", "taluka", "district", "floor", "tower"]):
        return "address"

    # Definitions
    if any(kw in text_lower for kw in
           ["means", "refers to", "shall mean", "defined as"]):
        return "definition"

    return "other"


def sample_diverse_paragraphs(
    segments, n_per_category: int = 10
) -> List[dict]:
    """
    Sample paragraphs from each content category to ensure diversity.
    """
    categorized: Dict[str, List[dict]] = {}

    for seg in segments:
        text = seg.full_text.strip()
        if not text or len(text) < 20:
            continue

        category = categorize_paragraph(text)
        if category not in categorized:
            categorized[category] = []

        categorized[category].append({
            "text": text,
            "source": seg.source,
            "source_index": seg.source_index,
        })

    # Sample from each category
    samples = []
    for category, paragraphs in categorized.items():
        # Take up to n_per_category from each
        n = min(n_per_category, len(paragraphs))
        selected = random.sample(paragraphs, n)
        for s in selected:
            s["category"] = category
        samples.extend(selected)

    return samples


def auto_annotate(samples: List[dict], analyzer) -> List[dict]:
    """
    Run PII detection on each sample and create auto-annotations.
    These are CANDIDATES that should be human-reviewed.
    """
    annotated = []

    for i, sample in enumerate(samples):
        if (i + 1) % 10 == 0:
            print(f"  Auto-annotating {i + 1}/{len(samples)}...")

        entities = detect_pii(analyzer, sample["text"])

        auto_entities = []
        for e in entities:
            auto_entities.append({
                "start": e.start,
                "end": e.end,
                "text": e.text,
                "type": e.entity_type,
                "score": round(e.score, 4),
                "auto_detected": True,  # Flag: needs human review
            })

        annotated.append({
            "source_index": list(sample["source_index"]),
            "category": sample["category"],
            "text": sample["text"],
            "entities": auto_entities,
            "human_reviewed": False,  # Flag: not yet reviewed
        })

    return annotated


def main():
    random.seed(42)  # Reproducible sampling

    print("Loading document...")
    doc = Document(INPUT_FILE)

    print("Extracting segments...")
    segments = extract_segments(doc)
    print(f"  {len(segments)} total segments")

    print("Sampling diverse paragraphs...")
    samples = sample_diverse_paragraphs(segments, n_per_category=12)
    print(f"  Selected {len(samples)} paragraphs across categories:")

    # Print category distribution
    from collections import Counter
    cats = Counter(s["category"] for s in samples)
    for cat, count in sorted(cats.items()):
        print(f"    {cat}: {count}")

    print("\nInitializing PII detector...")
    analyzer = create_analyzer()

    print("Auto-annotating (for human review)...")
    annotated = auto_annotate(samples, analyzer)

    # Save
    output_path = os.path.join(BASE_DIR, "ground_truth_expanded.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(annotated, f, indent=2, ensure_ascii=False)
    print(f"\nSaved {len(annotated)} annotated samples to: {output_path}")

    # Also merge with existing ground truth
    existing_gt_path = os.path.join(BASE_DIR, "ground_truth_sample.json")
    if os.path.exists(existing_gt_path):
        with open(existing_gt_path, "r", encoding="utf-8") as f:
            existing = json.load(f)
        print(f"Existing ground truth has {len(existing)} samples")

        # Merge: keep existing (human-reviewed) + add new diverse samples
        # Mark existing as human-reviewed
        for sample in existing:
            sample["human_reviewed"] = True
            sample["category"] = categorize_paragraph(sample["text"])

        # Avoid duplicating paragraphs already in existing GT
        existing_texts = {s["text"][:80] for s in existing}
        new_samples = [
            s for s in annotated
            if s["text"][:80] not in existing_texts
        ]

        merged = existing + new_samples
        merged_path = os.path.join(BASE_DIR, "ground_truth_merged.json")
        with open(merged_path, "w", encoding="utf-8") as f:
            json.dump(merged, f, indent=2, ensure_ascii=False)
        print(f"Merged ground truth ({len(merged)} samples): {merged_path}")
        print(f"  {len(existing)} human-reviewed + {len(new_samples)} new (need review)")

    # Print summary of detected entity types
    all_types = Counter()
    for s in annotated:
        for e in s["entities"]:
            all_types[e["type"]] += 1

    print(f"\nEntity type distribution in expanded sample:")
    for etype, count in sorted(all_types.items()):
        print(f"  {etype}: {count}")

    print("\n*** IMPORTANT: Auto-annotations need human review! ***")
    print("Open the JSON file and verify each entity is correct.")
    print("Set 'human_reviewed' to true after reviewing each sample.")


if __name__ == "__main__":
    main()
