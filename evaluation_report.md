# Evaluation Report

## Methodology

- Ground truth: manually annotated paragraph samples
- Span-overlap matching (≥50% overlap = true positive)
- Computed per-type and aggregate metrics

## Aggregate Results

| Metric | Value |
|---|---|
| Precision | 0.6562 |
| Recall | 0.8514 |
| F1 Score | 0.7412 |
| True Positives | 63 |
| False Positives | 33 |
| False Negatives | 11 |

## Per-Type Results

| Entity Type | Precision | Recall | F1 | TP | FP | FN |
|---|---|---|---|---|---|---|
| EMAIL_ADDRESS | 1.0000 | 1.0000 | 1.0000 | 21 | 0 | 0 |
| IN_CIN | 1.0000 | 1.0000 | 1.0000 | 1 | 0 | 0 |
| LOCATION | 0.0000 | 0.0000 | 0.0000 | 0 | 11 | 4 |
| ORGANIZATION | 0.4211 | 1.0000 | 0.5926 | 8 | 11 | 0 |
| PERSON | 0.6207 | 0.7200 | 0.6667 | 18 | 11 | 7 |
| PHONE_NUMBER | 1.0000 | 1.0000 | 1.0000 | 7 | 0 | 0 |
| URL | 1.0000 | 1.0000 | 1.0000 | 8 | 0 | 0 |

## Notable False Positives

- **LOCATION**: "Village Birdewadi" (score=0.85) — context: "...1/3, 11/4 and 11/5, Village Birdewadi, Chakan Taluka - Kh..."
- **PERSON**: "Chakan Taluka - Khed" (score=0.85) — context: "... Village Birdewadi, Chakan Taluka - Khed, Pune – 410 501, Ma..."
- **LOCATION**: "Pune" (score=0.85) — context: "...akan Taluka - Khed, Pune – 410 501, Maharash..."
- **LOCATION**: "Maharashtra" (score=0.85) — context: "...ed, Pune – 410 501, Maharashtra, India;..."
- **LOCATION**: "India" (score=0.85) — context: "...0 501, Maharashtra, India;..."
- **ORGANIZATION**: "Montreal Business Centre" (score=0.85) — context: "...fice: 201, Tower 2, Montreal Business Centre, Off Pallod Farms, ..."
- **ORGANIZATION**: "Off Pallod Farms" (score=0.85) — context: "...al Business Centre, Off Pallod Farms, Baner, Pune – 411 ..."
- **LOCATION**: "Baner" (score=0.85) — context: "..., Off Pallod Farms, Baner, Pune – 411 045, Ma..."
- **LOCATION**: "Pune" (score=0.85) — context: "...allod Farms, Baner, Pune – 411 045, Maharash..."
- **LOCATION**: "Maharashtra" (score=0.85) — context: "...er, Pune – 411 045, Maharashtra, India;..."
- **LOCATION**: "India" (score=0.85) — context: "...1 045, Maharashtra, India;..."
- **ORGANIZATION**: "Kushal Subbayya Hegde" (score=0.85) — context: "...Kushal Subbayya Hegde, Pushpa Kushal Hegd..."
- **ORGANIZATION**: "CFO" (score=0.85) — context: "...t, CEO, Amod Joshi, CFO, Sarthak Malvadkar,..."
- **ORGANIZATION**: "CS" (score=0.85) — context: "... Sarthak Malvadkar, CS and Compliance Offi..."
- **PERSON**: "Email" (score=0.85) — context: "...Email: ksh.ipo@nuvama.com..."

## Notable False Negatives

- **PERSON**: "Sarthak Malvadkar" — context: "...Contact Person: Sarthak Malvadkar, Company Secretary a..."
- **LOCATION**: "11/3, 11/4 and 11/5, Village Birdewadi, Chakan Taluka - Khed, Pune – 410 501, Maharashtra, India;" — context: "...Registered Office: 11/3, 11/4 and 11/5, Village Birdewadi, Chakan Taluka - Khed, Pune – 410 501, Maharashtra, India;..."
- **LOCATION**: "201, Tower 2, Montreal Business Centre, Off Pallod Farms, Baner, Pune – 411 045, Maharashtra, India;" — context: "...Corporate Office: 201, Tower 2, Montreal Business Centre, Off Pallod Farms, Baner, Pune – 411 045, Maharashtra, India;..."
- **PERSON**: "Kushal Subbayya Hegde" — context: "...Kushal Subbayya Hegde, Pushpa Kushal Hegd..."
- **PERSON**: "Sachin Gawade" — context: "...Person: Eric Bacha/ Sachin Gawade/ Pravin Teli/ Siddh..."
- **PERSON**: "Siddharth Jadhav" — context: "...awade/ Pravin Teli/ Siddharth Jadhav/ Tushar Gavankar..."
- **PERSON**: "Tushar Gavankar" — context: ".../ Siddharth Jadhav/ Tushar Gavankar..."
- **LOCATION**: "163, 5th Floor, H.T.Parekh Marg Backbay Reclamation Churchgate, Mumbai – 400020" — context: "...163, 5th Floor, H.T.Parekh Marg Backbay Reclamation Churchgate, Mumbai – 400020 Telephone: 022-6805..."
- **PERSON**: "Shanti Gopalkrishnan" — context: "...com Contact Person: Shanti Gopalkrishnan SEBI Registration N..."
- **LOCATION**: "Gat No. 11/3, 11/4, 11/5, Village Birdewadi" — context: "... as set forth below: Gat No. 11/3, 11/4, 11/5, Village Birdewadi..."
- **PERSON**: "Kushal Subbayya Hegde" — context: "...ndividual Promoters Kushal Subbayya Hegde, Pushpa Kushal Hegd..."

## Tradeoffs

- Indian names may have lower recall than Western names (spaCy's training data bias)
- Short company names (e.g., "KSH") may be missed by NER
- Physical addresses are the hardest PII type due to varied Indian address formats
- Dates were excluded from redaction since they are not PII in a prospectus context
