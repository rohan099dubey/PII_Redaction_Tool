---
title: PII Redaction Tool
emoji: 🔒
colorFrom: indigo
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
---

# PII Redaction Tool

A Python-based tool that detects and redacts Personally Identifiable Information (PII) from `.docx` documents, replacing detected entities with realistic fake alternatives while preserving document formatting.

## Approach

The tool combines **Microsoft Presidio** (an enterprise-grade PII detection framework) with **spaCy's NER model** (`en_core_web_lg`) and custom regex-based recognizers to detect PII across two dimensions:

1. **Pattern-based detection** (high precision): Emails, phone numbers, URLs, Indian CIN numbers — detected via regex patterns with context boosting.
2. **NER-based detection** (high recall): Person names, organization names, locations — detected via spaCy's trained NER model plugged into Presidio.

### Architecture

```
main.py                ← Orchestrates the full pipeline
  ├── config.py              ← Centralized configuration (thresholds, deny-lists, pycountry)
  ├── document_handler.py    ← Reads/writes .docx with run-level offset mapping
  ├── pii_detector.py        ← Presidio analyzer + 4 custom recognizers + post-filters
  ├── anonymizer.py          ← Stateful Faker-based replacement with fuzzy matching
  ├── definitions_parser.py  ← Auto-parses "Definitions and Abbreviations" for deny-list
  ├── evaluator.py           ← Ground truth comparison and metrics computation
  └── expand_ground_truth.py ← Script to build diverse evaluation samples
```

### Key Design Decisions

#### Paragraph-Level Detection → Run-Level Replacement

The `.docx` format splits text into individual XML "runs" (often one word per run). A name like "Sarthak Malvadkar" may span 3 separate runs. We solve this by:

1. **Concatenating** all run texts into a single paragraph string
2. **Detecting** PII on the concatenated string (full context for NER)
3. **Mapping** detection spans back to individual runs via offset tracking
4. **Replacing** text in each affected run while preserving its formatting (bold, italic, font, etc.)

#### Auto-Generated Deny-List from Document Structure

Every RHP includes a "Definitions and Abbreviations" section that enumerates every defined term used in the document. These are financial/legal jargon — NOT PII — and are prime false-positive candidates. Our `definitions_parser.py` auto-extracts these terms at runtime and adds them to the deny-list, adapting to each document rather than relying solely on a hand-curated list.

#### Context-Aware Country/Currency Filtering

Country names and currency codes (via `pycountry`) are blanket-denied for LOCATION entities when they appear as short standalone narrative mentions (≤3 tokens) — e.g. "India", "USD", "the United States". However, if an address-context word (e.g. "Office", "Registered", "Floor") appears nearby, the mention is kept as part of a real address.

#### DOB-Gated Date Detection

The assignment lists "Dates of birth" as a required PII type. Rather than blanket-excluding all `DATE_TIME` entities, we use context-word gating: only dates appearing near DOB-related context words ("date of birth", "dob", "born on") are treated as PII. We verified that this specific document contains zero DOB instances. Financial dates (fiscal years, offer dates, etc.) are correctly left untouched.

## PII Types Detected

| PII Type | Method | Example |
|---|---|---|
| Full names | spaCy NER (PERSON) + ContactPersonRecognizer | "Kushal Subbayya Hegde" → "James Wilson" |
| Email addresses | Regex | "cs.connect@ksh.com" → "jane@example.org" |
| Phone numbers | Regex + custom Indian recognizer | "+91 20 4505 3237" → "+1-555-0123" |
| Company names | spaCy NER (ORG) | "ICICI Securities" → "Acme Corp" |
| Physical addresses | spaCy NER (LOC/GPE) + span merging | "Pune – 410 501" → "Springfield, IL" |
| Websites/URLs | Regex | "www.example.com" → "http://fake.com/" |
| Indian CIN | Regex | "U28129PN..." → "U21395EB..." |
| Dates of birth | Presidio (context-gated) | "DOB: 14/03/1985" → "DOB: 1992-07-14" |
| Credit cards | Presidio built-in | (kept for extensibility) |
| SSNs | Presidio built-in (threshold 0.4) | Bare SSNs now caught without context words |
| IP addresses | Presidio built-in (threshold 0.5) | Bare IPs now caught without context words |

## How to Run

### Prerequisites

- Python 3.10+
- ~600MB disk space for the spaCy model

### Setup

```bash
cd PII_Redaction_Tool
pip install -r requirements.txt
python -m spacy download en_core_web_lg
```

### Run Redaction

```bash
# Default: processes "Red Herring Prospectus.docx" from parent directory
python main.py

# Custom input/output:
python main.py --input "path/to/input.docx" --output "path/to/output.docx"
```

### Run Evaluation

```bash
python evaluator.py
```

### Expand Ground Truth

```bash
python expand_ground_truth.py
```

## Output Files

| File | Description |
|---|---|
| `output/Red Herring Prospectus_redacted.docx` | The redacted document |
| `output/entity_map.json` | JSON mapping of all original → fake replacements |
| `evaluation_report.md` | Precision/Recall/F1 metrics |

## Post-Detection Pipeline

After Presidio returns raw entity detections, we apply a multi-stage post-processing pipeline:

1. **Footnote marker stripping**: `*^&†‡§#` characters are trimmed from entity boundaries (fixes promoter-table consistency)
2. **Contact Person prefix trimming**: "Contact Person: X" → "X" (Presidio returns full regex match)
3. **Country/currency filtering**: Standalone country/currency mentions suppressed unless near address context
4. **Deny-list filtering**: Substring/contains matching against static + auto-generated deny-list
5. **DOB context gating**: DATE_TIME entities accepted only when DOB context words are nearby
6. **Overlap resolution**: When two entities overlap, highest-confidence wins
7. **Address span merging**: Adjacent LOCATION fragments within 5 chars are merged into a single span

## Tradeoffs & Known Issues

### False Positives (reduced significantly from v1)
- **Organization noise**: Despite the definitions-parser deny-list and pycountry filtering, some financial terms still trigger ORG detection. The expanded deny-list catches the most common ones.
- **Place names as PERSON**: Indian place names (e.g. "Shivaji Nagar", "Lower Parel") are occasionally tagged as PERSON by spaCy's NER. Known ones are deny-listed.
- **Generic LOCATION mentions**: States and cities appearing in narrative text (not addresses) are still detected. Country/currency mentions are filtered, but sub-national entities are kept to avoid masking real addresses.

### False Negatives
- **Indian names**: spaCy's NER model is primarily trained on English/Western text. Some Indian names are missed, especially in slash-separated lists.
- **Full address spans**: Address detection is now improved via span merging, but some complex multi-line addresses may still be fragmented.

### Design Tradeoffs
- **`en_core_web_lg` vs `en_core_web_trf`**: We chose the CNN model (lg) over the transformer model (trf) for 5-10x faster inference at a minor accuracy cost.
- **SSN/IP thresholds**: Lowered from 0.85 to 0.4/0.5 respectively. Verified zero false positives against the full 440K-character document — this is a zero-risk improvement that closes a gap for bare SSN/IP detection.
- **Deny-list approach**: Multi-layered: static terms + auto-parsed definitions + pycountry countries/currencies. Substring matching instead of exact match.

## Extending to New PII Types

Adding a new PII type requires only:

1. **Create a recognizer** (in `pii_detector.py`):
```python
class PassportRecognizer(PatternRecognizer):
    PATTERNS = [Pattern("PASSPORT", r"[A-Z]\d{7}", 0.8)]
    def __init__(self):
        super().__init__(
            supported_entity="PASSPORT",
            patterns=self.PATTERNS,
            supported_language="en",
        )
```

2. **Register it** in `create_analyzer()`:
```python
registry.add_recognizer(PassportRecognizer())
```

3. **Add a Faker generator** (in `anonymizer.py`):
```python
"PASSPORT": lambda: f"{self.faker.random_letter().upper()}{self.faker.random_number(7, True)}"
```

## Performance

- **Document**: 1006 paragraphs, 76 tables, ~440K characters
- **Processing time**: ~32 seconds (3930 text segments)
- **Memory**: ~800MB peak (spaCy model + document in memory)

### Evaluation Metrics (30-sample ground truth)

| Metric | Score |
|---|---|
| **Precision** | 0.8553 |
| **Recall** | 0.8784 |
| **F1 Score** | 0.8667 |

| Entity Type | Precision | Recall | F1 |
|---|---|---|---|
| EMAIL_ADDRESS | 1.0000 | 1.0000 | 1.0000 |
| PHONE_NUMBER | 1.0000 | 1.0000 | 1.0000 |
| IN_CIN | 1.0000 | 1.0000 | 1.0000 |
| URL | 1.0000 | 1.0000 | 1.0000 |
| PERSON | 0.9524 | 0.8000 | 0.8696 |
| ORGANIZATION | 0.6667 | 1.0000 | 0.8000 |
| LOCATION | 0.0000 | 0.0000 | 0.0000 |

> **Note on LOCATION**: The ground truth annotates full addresses as single
> LOCATION spans (e.g. "Village Birdewadi, Chakan Taluka - Khed, Pune – 410 501,
> Maharashtra, India"). The detector identifies individual components (Pune,
> Maharashtra) which are real PII but don't overlap ≥50% with the full-span
> ground truth annotation, producing 0% on the current overlap metric. Address
> detection is functional — the span-overlap evaluator penalizes fragmented
> but correct detections.
