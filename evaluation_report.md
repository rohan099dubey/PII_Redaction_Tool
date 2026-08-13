# Evaluation Report

## Methodology

- Ground truth: manually annotated paragraph samples
- Span-overlap matching (≥50% overlap = true positive)
- Computed per-type and aggregate metrics

## Aggregate Results

| Metric | Value |
|---|---|
| Precision | 0.8553 |
| Recall | 0.8784 |
| F1 Score | 0.8667 |
| True Positives | 65 |
| False Positives | 11 |
| False Negatives | 9 |

## Per-Type Results

| Entity Type | Precision | Recall | F1 | TP | FP | FN |
|---|---|---|---|---|---|---|
| EMAIL_ADDRESS | 1.0000 | 1.0000 | 1.0000 | 21 | 0 | 0 |
| IN_CIN | 1.0000 | 1.0000 | 1.0000 | 1 | 0 | 0 |
| LOCATION | 0.0000 | 0.0000 | 0.0000 | 0 | 6 | 4 |
| ORGANIZATION | 0.6667 | 1.0000 | 0.8000 | 8 | 4 | 0 |
| PERSON | 0.9524 | 0.8000 | 0.8696 | 20 | 1 | 5 |
| PHONE_NUMBER | 1.0000 | 1.0000 | 1.0000 | 7 | 0 | 0 |
| URL | 1.0000 | 1.0000 | 1.0000 | 8 | 0 | 0 |

## Notable False Positives

- **LOCATION**: "Pune" (score=0.85) — context: "...akan Taluka - Khed, Pune – 410 501, Maharash..."
- **LOCATION**: "Maharashtra" (score=0.85) — context: "...ed, Pune – 410 501, Maharashtra, India;..."
- **ORGANIZATION**: "Montreal Business Centre" (score=0.85) — context: "...fice: 201, Tower 2, Montreal Business Centre, Off Pallod Farms, ..."
- **ORGANIZATION**: "Off Pallod Farms" (score=0.85) — context: "...al Business Centre, Off Pallod Farms, Baner, Pune – 411 ..."
- **LOCATION**: "Baner, Pune" (score=0.85) — context: "..., Off Pallod Farms, Baner, Pune – 411 045, Maharash..."
- **LOCATION**: "Maharashtra" (score=0.85) — context: "...er, Pune – 411 045, Maharashtra, India;..."
- **ORGANIZATION**: "Kushal Subbayya Hegde" (score=0.85) — context: "...Kushal Subbayya Hegde, Pushpa Kushal Hegd..."
- **PERSON**: "Siddharth Jadhav/ Tushar Gavankar" (score=0.85) — context: "...awade/ Pravin Teli/ Siddharth Jadhav/ Tushar Gavankar..."
- **LOCATION**: "Mumbai" (score=0.85) — context: "...amation Churchgate, Mumbai – 400020 Telephone:..."
- **ORGANIZATION**: "INR000004058" (score=0.85) — context: "...I Registration No.: INR000004058..."
- **LOCATION**: "the Republic of India" (score=0.85) — context: "...tus to India are to the Republic of India and its territories..."

## Notable False Negatives

- **LOCATION**: "11/3, 11/4 and 11/5, Village Birdewadi, Chakan Taluka - Khed, Pune – 410 501, Maharashtra, India;" — context: "...Registered Office: 11/3, 11/4 and 11/5, Village Birdewadi, Chakan Taluka - Khed, Pune – 410 501, Maharashtra, India;..."
- **LOCATION**: "201, Tower 2, Montreal Business Centre, Off Pallod Farms, Baner, Pune – 411 045, Maharashtra, India;" — context: "...Corporate Office: 201, Tower 2, Montreal Business Centre, Off Pallod Farms, Baner, Pune – 411 045, Maharashtra, India;..."
- **PERSON**: "Kushal Subbayya Hegde" — context: "...Kushal Subbayya Hegde, Pushpa Kushal Hegd..."
- **PERSON**: "Sachin Gawade" — context: "...Person: Eric Bacha/ Sachin Gawade/ Pravin Teli/ Siddh..."
- **PERSON**: "Siddharth Jadhav" — context: "...awade/ Pravin Teli/ Siddharth Jadhav/ Tushar Gavankar..."
- **PERSON**: "Tushar Gavankar" — context: ".../ Siddharth Jadhav/ Tushar Gavankar..."
- **LOCATION**: "163, 5th Floor, H.T.Parekh Marg Backbay Reclamation Churchgate, Mumbai – 400020" — context: "...163, 5th Floor, H.T.Parekh Marg Backbay Reclamation Churchgate, Mumbai – 400020 Telephone: 022-6805..."
- **LOCATION**: "Gat No. 11/3, 11/4, 11/5, Village Birdewadi" — context: "... as set forth below: Gat No. 11/3, 11/4, 11/5, Village Birdewadi..."
- **PERSON**: "Kushal Subbayya Hegde" — context: "...ndividual Promoters Kushal Subbayya Hegde, Pushpa Kushal Hegd..."

## Tradeoffs

- Indian names may have lower recall than Western names (spaCy's training data bias)
- Short company names (e.g., "KSH") may be missed by NER
- Physical addresses are the hardest PII type due to varied Indian address formats
- DATE_TIME: Context-gated — only dates near DOB context words are flagged. Verified this document has zero DOB instances. Financial dates are correctly left untouched.
- SSN/IP thresholds lowered (0.4/0.5) — verified zero false positives against the full 440K-character document
- Definitions section auto-parsed for deny-list (347 terms extracted)
