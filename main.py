"""
PII Redaction Tool — Main Entry Point

Reads a .docx document, detects all personally identifiable information (PII),
replaces each entity with a realistic fake alternative OR blacked-out bars
(consistent across the entire document), and saves the redacted output.

Usage:
    python main.py
    python main.py --input "path/to/input.docx" --output "path/to/output.docx"
    python main.py --mode blackout
"""

import argparse
import time
from typing import Callable, Optional

from docx import Document

from config import INPUT_FILE, OUTPUT_FILE, ENTITY_MAP_FILE
from document_handler import (
    extract_segments, apply_replacements, apply_blackout_formatting,
    save_document,
)
from pii_detector import create_analyzer, detect_pii
from anonymizer import EntityMapper, BlackoutMapper
from definitions_parser import extract_definitions


# ---------------------------------------------------------------------------
# Redaction modes
# ---------------------------------------------------------------------------

MODES = {
    "fake":     "Fake Replacement — replaces PII with realistic fake alternatives",
    "blackout": "Blacked Out — replaces PII with solid █████ bars",
}


# ---------------------------------------------------------------------------
# Core pipeline (callable from both CLI and web app)
# ---------------------------------------------------------------------------

def redact_document(
    input_path: str,
    output_path: str,
    mode: str = "fake",
    entity_map_path: Optional[str] = None,
    progress_callback: Optional[Callable] = None,
) -> dict:
    """
    Full pipeline: Load → Extract Definitions → Extract Segments →
    Detect → Replace → Save.

    Args:
        input_path:        Path to input .docx file.
        output_path:       Path to output redacted .docx file.
        mode:              "fake" or "blackout".
        entity_map_path:   Path to save entity map JSON (optional).
        progress_callback: Optional callable(fraction, description) for
                           progress updates (used by web UI).

    Returns:
        dict with keys: total_entities, unique_entities, by_type, elapsed
    """
    def _progress(fraction, desc=""):
        if progress_callback:
            progress_callback(fraction, desc)

    # ---- 1. Load ----
    _progress(0.0, "Loading document...")
    doc = Document(input_path)

    # ---- 2. Parse definitions section for auto deny-list ----
    _progress(0.05, "Parsing definitions section...")
    definition_terms = extract_definitions(doc)

    # ---- 3. Extract ----
    _progress(0.10, "Extracting text segments...")
    segments = extract_segments(doc)

    # ---- 4. Initialise detector + mapper ----
    _progress(0.15, "Initializing PII detector...")
    analyzer = create_analyzer()

    if mode == "blackout":
        mapper = BlackoutMapper()
    else:
        mapper = EntityMapper(seed=42)

    # ---- 5. Detect & replace ----
    total_entities = 0
    n_segments = len(segments)

    for i, segment in enumerate(segments):
        fraction = 0.20 + (0.70 * (i / n_segments))
        if (i + 1) % 100 == 0 or i == n_segments - 1:
            _progress(fraction, f"Processing segment {i + 1}/{n_segments}...")

        entities = detect_pii(
            analyzer,
            segment.full_text,
            extra_deny_terms=definition_terms if definition_terms else None,
        )
        if not entities:
            continue

        # Build the replacement list for this segment
        replacements = []
        for entity in entities:
            fake = mapper.get_replacement(entity.text, entity.entity_type)
            replacements.append((entity.start, entity.end, fake))

        apply_replacements(segment, replacements)

        # Apply blackout formatting if in blackout mode
        if mode == "blackout":
            apply_blackout_formatting(segment)

        total_entities += len(entities)

    # ---- 6. Save ----
    _progress(0.92, "Saving redacted document...")
    save_document(doc, output_path)

    map_path = entity_map_path or ENTITY_MAP_FILE
    mapper.save_map(map_path)

    _progress(1.0, "Done!")

    stats = mapper.get_stats()
    return {
        "total_entities": total_entities,
        "unique_entities": stats["total_unique_entities"],
        "by_type": stats["by_type"],
        "definitions_count": len(definition_terms) if definition_terms else 0,
        "segments_count": n_segments,
        "entity_map_path": map_path,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="PII Redaction Tool — replace PII in .docx files with "
                    "realistic fake alternatives or blacked-out bars.",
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
    parser.add_argument(
        "--mode", "-m",
        choices=list(MODES.keys()),
        default="fake",
        help="Redaction mode: 'fake' (realistic fakes) or 'blackout' (█████ bars)",
    )
    args = parser.parse_args()

    print(f"Mode: {MODES[args.mode]}")

    start_time = time.time()

    def cli_progress(fraction, desc):
        if desc:
            print(f"  [{fraction*100:5.1f}%] {desc}")

    result = redact_document(
        args.input, args.output,
        mode=args.mode,
        progress_callback=cli_progress,
    )
    elapsed = time.time() - start_time

    print(f"\n--- Redaction Summary ---")
    print(f"Total entities redacted: {result['total_entities']}")
    print(f"Total unique entities: {result['unique_entities']}")
    for entity_type, count in sorted(result["by_type"].items()):
        print(f"  {entity_type}: {count}")
    print(f"Entity map saved: {result['entity_map_path']}")
    print(f"\nCompleted in {elapsed:.1f} seconds")


if __name__ == "__main__":
    main()
