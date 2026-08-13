"""
Definitions Parser for PII Redaction Tool.

Parses the "Definitions and Abbreviations" section of a Red Herring
Prospectus (RHP) to automatically generate deny-list terms.

Every RHP includes a "Definitions and Abbreviations" section that spells
out every acronym and defined term used in the document. These terms are
financial/legal jargon — NOT PII — and are prime false-positive candidates
for ORG and PERSON detectors.

Parsing this section automatically is far more robust than maintaining a
hand-curated deny-list, because it adapts to each document.
"""

import re
from typing import Set

from docx import Document


def extract_definitions(doc: Document) -> Set[str]:
    """
    Extract defined terms from the "Definitions and Abbreviations" section.

    RHP definitions sections typically follow one of these formats:

    Format A (quoted term):
        "ASBA" means Application Supported by Blocked Amount...
        "BRLM" or "Book Running Lead Manager" means...

    Format B (bold term, rest is definition):
        ASBA                  Application Supported by Blocked Amount
        Book Running Lead     Nuvama Wealth Management Limited
        Manager

    Format C (table-based definitions):
        | Term | Definition |
        | ASBA | Application Supported by... |

    We extract the *term* portion (left-hand side) and add it to the
    deny-list in normalized form.

    Args:
        doc: A python-docx Document object (already loaded).

    Returns:
        A set of lowercase, stripped defined terms.
    """
    terms: Set[str] = set()

    # --- Step 1: Find the definitions section ---
    # Look for paragraphs containing "Definitions" or "Abbreviations" in their text
    # that appear to be section headers.
    in_definitions_section = False
    definitions_end_markers = {
        "forward-looking statements",
        "presentation of financial",
        "general information",
        "risk factors",
        "introduction",
        "summary of the offer",
        "the offer",
        "capital structure",
    }

    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        text_lower = text.lower()

        # Detect section header: "DEFINITIONS AND ABBREVIATIONS" or similar
        if not in_definitions_section:
            if ("definition" in text_lower and "abbreviation" in text_lower) or \
               (text_lower in ("definitions and abbreviations",
                                "definitions & abbreviations",
                                "definitions",
                                "abbreviations and definitions",
                                "glossary",
                                "glossary of terms")):
                in_definitions_section = True
                continue
            # Skip until we find the section
            continue

        # Detect end of section
        if any(marker in text_lower for marker in definitions_end_markers):
            # Check if this looks like a section header (short, possibly all caps)
            if len(text) < 100:
                break

        # --- Step 2: Extract terms from this paragraph ---
        if not text:
            continue

        # Format A: "TERM" means ... / "TERM" or "OTHER TERM" means ...
        quoted_terms = re.findall(r'"([^"]+)"', text)
        for qt in quoted_terms:
            # Only take the term part, not the definition
            # Terms are usually short (1-5 words)
            if len(qt.split()) <= 6:
                terms.add(qt.strip().lower())

        # Format B: BOLD TERM followed by definition text
        # Check if the paragraph starts with bold runs
        if paragraph.runs:
            bold_text = ""
            for run in paragraph.runs:
                if run.bold:
                    bold_text += run.text
                else:
                    break  # Stop at first non-bold run

            bold_text = bold_text.strip()
            if bold_text and len(bold_text.split()) <= 6:
                terms.add(bold_text.lower())

        # Simple heuristic: if the line is all-caps and short,
        # it's likely a term heading
        if text.isupper() and len(text.split()) <= 6 and len(text) < 60:
            terms.add(text.lower())

    # --- Step 3: Also scan tables for definitions ---
    # Some RHPs put definitions in a two-column table
    for table in doc.tables:
        # Check if this might be a definitions table
        # (first row header contains "Term" or "Abbreviation")
        if not table.rows:
            continue

        first_row_text = " ".join(
            cell.text.strip().lower() for cell in table.rows[0].cells
        )
        is_definitions_table = any(
            keyword in first_row_text
            for keyword in ("term", "abbreviation", "definition",
                            "glossary", "acronym")
        )

        if not is_definitions_table:
            continue

        # Extract terms from the first column (skip header row)
        for row in table.rows[1:]:
            if row.cells:
                term = row.cells[0].text.strip()
                if term and len(term.split()) <= 6:
                    terms.add(term.lower())

    # --- Step 4: Clean up ---
    # Remove empty strings and very short terms (1-2 chars can be too aggressive)
    terms = {t for t in terms if len(t) > 2}

    return terms


def extract_definitions_from_path(filepath: str) -> Set[str]:
    """
    Convenience wrapper: load a .docx file and extract defined terms.

    Args:
        filepath: Path to the .docx file.

    Returns:
        A set of lowercase defined terms.
    """
    doc = Document(filepath)
    return extract_definitions(doc)
