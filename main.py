"""
PII Redaction Tool — Main Entry Point

Reads a .docx document, detects all personally identifiable information (PII),
replaces each entity with a realistic fake alternative (consistent across the
entire document), and saves the redacted output.

Usage:
    python main.py
    python main.py --input "path/to/input.docx" --output "path/to/output.docx"
"""

import argparse
import time

from docx import Document

from config import INPUT_FILE, OUTPUT_FILE, ENTITY_MAP_FILE
from document_handler import extract_segments, apply_replacements, save_document
from pii_detector import create_analyzer, detect_pii
from anonymizer import EntityMapper


# ---------------------------------------------------------------------------
# Core pipeline
# ---------------------------------------------------------------------------

def redact_document(input_path: str, output_path: str) -> None:
    """
    Full pipeline: Load → Extract → Detect → Replace → Save.
    """
    # ---- 1. Load ----
    print(f"[1/5] Loading document: {input_path}")
    doc = Document(input_path)

    # ---- 2. Extract ----
    print("[2/5] Extracting text segments...")
    segments = extract_segments(doc)
    print(f"       Found {len(segments)} text segments "
          f"(paragraphs + table cells)")

    # ---- 3. Initialise detector + mapper ----
    print("[3/5] Initializing PII detector (loading spaCy model)...")
    analyzer = create_analyzer()
    mapper = EntityMapper(seed=42)

    # ---- 4. Detect & replace ----
    print("[4/5] Detecting and replacing PII...")
    total_entities = 0

    for i, segment in enumerate(segments):
        # Progress every 100 segments
        if (i + 1) % 100 == 0 or i == len(segments) - 1:
            print(f"       Processing segment {i + 1}/{len(segments)}...")

        entities = detect_pii(analyzer, segment.full_text)
        if not entities:
            continue

        # Build the replacement list for this segment
        replacements = []
        for entity in entities:
            fake = mapper.get_replacement(entity.text, entity.entity_type)
            replacements.append((entity.start, entity.end, fake))

        apply_replacements(segment, replacements)
        total_entities += len(entities)

    print(f"       Total entities redacted: {total_entities}")

    # ---- 5. Save ----
    print(f"[5/5] Saving redacted document: {output_path}")
    save_document(doc, output_path)

    mapper.save_map(ENTITY_MAP_FILE)
    print(f"       Entity map saved: {ENTITY_MAP_FILE}")

    # Summary
    stats = mapper.get_stats()
    print("\n--- Redaction Summary ---")
    print(f"Total unique entities: {stats['total_unique_entities']}")
    for entity_type, count in sorted(stats["by_type"].items()):
        print(f"  {entity_type}: {count}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="PII Redaction Tool — replace PII in .docx files with "
                    "realistic fake alternatives.",
    )
    parser.add_argument(
        "--input", "-i",
        default=INPUT_FILE,
        help="Path to input .docx file (default: Red Herring Prospectus.docx)",
    )
    parser.add_argument(
        "--output", "-o",
        default=OUTPUT_FILE,
        help="Path to output redacted .docx file",
    )
    args = parser.parse_args()

    start_time = time.time()
    redact_document(args.input, args.output)
    elapsed = time.time() - start_time
    print(f"\nCompleted in {elapsed:.1f} seconds")


if __name__ == "__main__":
    main()
