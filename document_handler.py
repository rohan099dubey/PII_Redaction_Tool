"""
Document Handler for PII Redaction Tool.

Reads .docx files, extracts text with offset mappings to XML runs,
and writes redacted text back while preserving all formatting
(bold, italic, font, size, color, underline).

Key challenge: Individual words are often split into separate XML runs.
Detection works on full paragraph text, but replacement must happen
at the run level.
"""

from dataclasses import dataclass
from typing import List, Optional, Tuple
from docx import Document
from docx.text.paragraph import Paragraph
import os


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class RunMapping:
    """Maps a run's text to its position in the concatenated paragraph text."""
    run: object           # The actual docx Run object (docx.text.run.Run)
    start: int            # Start offset in the concatenated text
    end: int              # End offset in the concatenated text
    original_text: str    # Original text of this run


@dataclass
class TextSegment:
    """
    One unit of text to process (a paragraph from either the body or a table cell).

    Attributes:
        full_text:     Concatenated text of all runs in the paragraph.
        run_mappings:  Offset map back to individual runs.
        paragraph:     Reference to the docx Paragraph object.
        source:        "paragraph" or "table".
        source_index:  (para_idx,) for body paragraphs, or
                       (table_idx, row_idx, cell_idx, para_idx) for table cells.
    """
    full_text: str
    run_mappings: List[RunMapping]
    paragraph: Paragraph
    source: str
    source_index: tuple


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------

def extract_segments(doc: Document) -> List[TextSegment]:
    """
    Extract all text segments (paragraphs and table cell paragraphs)
    from the document, each with offset mappings to their runs.
    """
    segments: List[TextSegment] = []

    # --- Body paragraphs ---
    for p_idx, paragraph in enumerate(doc.paragraphs):
        segment = _build_segment(paragraph, source="paragraph",
                                 source_index=(p_idx,))
        if segment:
            segments.append(segment)

    # --- Table cells (with deduplication for merged cells) ---
    for t_idx, table in enumerate(doc.tables):
        seen_cell_ids: set = set()
        for r_idx, row in enumerate(table.rows):
            for c_idx, cell in enumerate(row.cells):
                cell_id = id(cell._element)
                if cell_id in seen_cell_ids:
                    continue  # skip merged-cell duplicates
                seen_cell_ids.add(cell_id)

                for cp_idx, paragraph in enumerate(cell.paragraphs):
                    segment = _build_segment(
                        paragraph,
                        source="table",
                        source_index=(t_idx, r_idx, c_idx, cp_idx),
                    )
                    if segment:
                        segments.append(segment)

    return segments


def _build_segment(
    paragraph: Paragraph, source: str, source_index: tuple
) -> Optional[TextSegment]:
    """
    Build a TextSegment from a single paragraph, recording the offset
    mapping from each run's text to its position in the concatenated string.
    Returns None if the paragraph has no runs or only whitespace.
    """
    runs = paragraph.runs
    if not runs:
        return None

    mappings: List[RunMapping] = []
    offset = 0

    for run in runs:
        text = run.text
        mappings.append(RunMapping(
            run=run,
            start=offset,
            end=offset + len(text),
            original_text=text,
        ))
        offset += len(text)

    full_text = "".join(r.text for r in runs)

    if not full_text.strip():
        return None

    return TextSegment(
        full_text=full_text,
        run_mappings=mappings,
        paragraph=paragraph,
        source=source,
        source_index=source_index,
    )


# ---------------------------------------------------------------------------
# Replacement — the critical algorithm
# ---------------------------------------------------------------------------

def apply_replacements(
    segment: TextSegment,
    replacements: List[Tuple[int, int, str]],
) -> None:
    """
    Apply text replacements to a TextSegment's underlying docx runs,
    preserving all run-level formatting (bold, italic, font, etc.).

    Args:
        segment:      The TextSegment whose runs will be modified in-place.
        replacements: List of (start_offset, end_offset, replacement_text).
                      Offsets are relative to ``segment.full_text``.
    """
    if not replacements:
        return

    # Sort by start position
    replacements = sorted(replacements, key=lambda x: x[0])

    # --- Step 1: Build the new full text ---
    new_text = ""
    last_end = 0
    for start, end, replacement in replacements:
        new_text += segment.full_text[last_end:start]
        new_text += replacement
        last_end = end
    new_text += segment.full_text[last_end:]

    # --- Step 2: Build the old→new position map ---
    pos_map = _build_position_map(replacements)

    # --- Step 3: Update each run's text ---
    for mapping in segment.run_mappings:
        new_start = pos_map(mapping.start)
        new_end = pos_map(mapping.end)

        # Clamp to valid range
        new_start = max(0, min(new_start, len(new_text)))
        new_end = max(new_start, min(new_end, len(new_text)))

        mapping.run.text = new_text[new_start:new_end]


def _build_position_map(replacements: List[Tuple[int, int, str]]):
    """
    Return a function ``map_position(old_pos) -> new_pos`` that translates
    character offsets in the original text to positions in the new text
    after all replacements have been applied.

    Args:
        replacements: **sorted** list of (start, end, replacement_text).
    """
    # Pre-compute interval metadata
    intervals = []
    cumulative_shift = 0

    for start, end, replacement in replacements:
        original_span = end - start
        replacement_len = len(replacement)
        shift = replacement_len - original_span

        intervals.append({
            "old_start": start,
            "old_end": end,
            "shift_before": cumulative_shift,
            "replacement_len": replacement_len,
            "original_span": original_span,
        })
        cumulative_shift += shift

    total_shift = cumulative_shift

    def map_position(old_pos: int) -> int:
        """Map a character position in the original text to the new text."""
        for iv in intervals:
            if old_pos <= iv["old_start"]:
                # Before this replacement — apply accumulated prior shifts
                return old_pos + iv["shift_before"]
            elif old_pos >= iv["old_end"]:
                # After this replacement — keep checking subsequent intervals
                continue
            else:
                # Inside a replacement span — map proportionally
                if iv["original_span"] > 0:
                    progress = (old_pos - iv["old_start"]) / iv["original_span"]
                else:
                    progress = 0.0
                new_start = iv["old_start"] + iv["shift_before"]
                return new_start + int(progress * iv["replacement_len"])

        # After all replacements
        return old_pos + total_shift

    return map_position


# ---------------------------------------------------------------------------
# Blackout formatting
# ---------------------------------------------------------------------------

def apply_blackout_formatting(segment: TextSegment, bar_char: str = "█") -> None:
    """
    Apply black font + black highlight to any run containing bar characters.

    Call this AFTER apply_replacements() when in blackout mode.
    Produces solid black bars in the output .docx that are visually
    indistinguishable from traditional redaction.
    """
    from docx.shared import RGBColor
    from docx.enum.text import WD_COLOR_INDEX

    for mapping in segment.run_mappings:
        if bar_char in mapping.run.text:
            mapping.run.font.color.rgb = RGBColor(0, 0, 0)
            mapping.run.font.highlight_color = WD_COLOR_INDEX.BLACK


# ---------------------------------------------------------------------------
# Saving
# ---------------------------------------------------------------------------

def save_document(doc: Document, output_path: str) -> None:
    """Save the modified document to disk, creating directories as needed."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc.save(output_path)
