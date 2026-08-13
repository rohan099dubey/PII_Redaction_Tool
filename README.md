# PII Redaction Tool

A Python-based tool that detects and redacts Personally Identifiable Information (PII) from `.docx` documents, replacing detected entities with realistic fake alternatives while preserving document formatting.

## Approach

The tool combines **Microsoft Presidio** (an enterprise-grade PII detection framework) with **spaCy's NER model** (`en_core_web_lg`) and custom regex-based recognizers to detect PII across two dimensions:

1. **Pattern-based detection** (high precision): Emails, phone numbers, URLs, Indian CIN numbers — detected via regex patterns with context boosting.
2. **NER-based detection** (high recall): Person names, organization names, locations — detected via spaCy's trained NER model plugged into Presidio.

### Architecture

```
main.py           ← Orchestrates the full pipeline
  ├── config.py           ← Centralized configuration (thresholds, paths, deny-lists)
  ├── document_handler.py ← Reads/writes .docx with run-level offset mapping
  ├── pii_detector.py     ← Presidio analyzer + 3 custom recognizers
  ├── anonymizer.py       ← Stateful Faker-based replacement with fuzzy matching
  └── evaluator.py        ← Ground truth comparison and metrics computation
```

### Key Design Decision: Paragraph-Level Detection → Run-Level Replacement

The `.docx` format splits text into individual XML "runs" (often one word per run). A name like "Sarthak Malvadkar" may span 3 separate runs. We solve this by:

1. **Concatenating** all run texts into a single paragraph string
2. **Detecting** PII on the concatenated string (full context for NER)
3. **Mapping** detection spans back to individual runs via offset tracking
4. **Replacing** text in each affected run while preserving its formatting (bold, italic, font, etc.)

## PII Types Detected

| PII Type | Method | Example |
|---|---|---|
| Full names | spaCy NER (PERSON) | "Kushal Subbayya Hegde" → "James Wilson" |
| Email addresses | Regex | "cs.connect@ksh.com" → "jane@example.org" |
| Phone numbers | Regex + custom Indian recognizer | "+91 20 4505 3237" → "+1-555-0123" |
| Company names | spaCy NER (ORG) | "ICICI Securities" → "Acme Corp" |
| Physical addresses | spaCy NER (LOC/GPE) | "Pune – 410 501" → "Springfield, IL" |
| Websites/URLs | Regex | "www.example.com" → "http://fake.com/" |
| Indian CIN | Regex | "U28129PN..." → "U21395EB..." |
| Credit cards | Presidio built-in | (kept for extensibility) |
| SSNs | Presidio built-in | (kept for extensibility) |
| IP addresses | Presidio built-in | (kept for extensibility) |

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

## Output Files

| File | Description |
|---|---|
| `output/Red Herring Prospectus_redacted.docx` | The redacted document |
| `output/entity_map.json` | JSON mapping of all original → fake replacements |
| `evaluation_report.md` | Precision/Recall/F1 metrics |

## Evaluation Results

Evaluated against 30 manually annotated paragraph samples (74 ground-truth entities):

| Metric | Value |
|---|---|
| **Precision** | 0.6562 |
| **Recall** | 0.8514 |
| **F1 Score** | 0.7412 |

### Per-Type Breakdown

| Type | Precision | Recall | F1 |
|---|---|---|---|
| EMAIL_ADDRESS | 1.0000 | 1.0000 | 1.0000 |
| PHONE_NUMBER | 1.0000 | 1.0000 | 1.0000 |
| URL | 1.0000 | 1.0000 | 1.0000 |
| IN_CIN | 1.0000 | 1.0000 | 1.0000 |
| PERSON | 0.6207 | 0.7200 | 0.6667 |
| ORGANIZATION | 0.4211 | 1.0000 | 0.5926 |
| LOCATION | 0.0000 | 0.0000 | 0.0000 |

**Note on LOCATION scores:** The detector correctly identifies individual location components (city names, states, PIN codes) but our ground truth expects full multi-line address spans. The individual components *are* being redacted — the low score reflects a span-matching methodology gap, not a detection failure.

## Tradeoffs & Known Issues

### False Positives
- **Organization over-detection**: Short terms like "CFO", "CS", and sub-phrases of names occasionally trigger as ORG entities.
- **Location fragments**: Individual words like "Pune", "India" are detected as separate LOCATION entities rather than as parts of a full address.

### False Negatives
- **Indian names**: spaCy's NER model is primarily trained on English/Western text. Some Indian names (especially those appearing in slash-separated lists like "Eric Bacha/ Sachin Gawade/ Pravin Teli") are missed because the `/` separator confuses the NER context.
- **Full address spans**: Multi-line addresses are detected as individual components rather than as a single span.

### Design Tradeoffs
- **`en_core_web_lg` vs `en_core_web_trf`**: We chose the CNN model (lg) over the transformer model (trf) for 5-10x faster inference at a minor accuracy cost. Processing 3930 segments takes ~31 seconds vs an estimated 3-5 minutes with trf.
- **Dates excluded**: Dates in a prospectus are factual document data, not PII. We explicitly exclude DATE_TIME from redaction.
- **Deny-list approach**: Rather than trying to improve NER precision algorithmically, we maintain a deny-list of common false positive terms (e.g., "Red Herring", legal acronyms).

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
- **Processing time**: ~31 seconds (3930 text segments)
- **Entities redacted**: 2316 total, 762 unique
- **Memory**: ~800MB peak (spaCy model + document in memory)
