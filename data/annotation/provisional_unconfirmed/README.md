# Provisional annotation scoring (2026-11-06)

**Status: provisional.** These outputs were made at the project lead's request before anyone confirmed that the two annotators labeled independently, or that neither saw the other's file or JEV results. Don't report the agreement figure, and don't use `gold_labels.jsonl` as reference labels, until that is confirmed. `scripts/analyze_labels.py` won't run until `data/annotation/labels_provenance.json` exists.

| File | Contents | Share with the reviewer? |
|---|---|---|
| `review_sheet_for_reviewer.csv` | 91 items: 74 disagreements and 17 that both marked AMBIGUOUS. Contains item text, both labels and notes, and blank `reviewer_label` and `reviewer_note` columns | No. Send `../for_reviewer_Hong_Thi_Taran/StateGuard_review_sheet.xlsx`, which has the same items with instructions and dropdowns |
| `agreement_report.json` | Agreement, kappa, and counts | No |
| `adjudication.jsonl` | Disputed items with weak-label strata and splits | **No** |
| `gold_labels.jsonl` | 209 items where both gave the same non-AMBIGUOUS label | No |

## Instructions for the reviewer (Hong Thi Taran)

1. Read `docs/annotation_guidelines.md`.
2. For each row, write `VIOLATES`, `OK`, or `AMBIGUOUS` in `reviewer_label`, and optionally a reason in `reviewer_note`.
3. Decide from the item text and the guidelines. The annotators' labels and notes are there for context, and a decision doesn't need to match either of them.
4. Don't look at JEV or LLM outputs, the `results/` folder, or the private key before finishing.
5. Return the file without changing other columns.

## After the review comes back

```bash
.venv/Scripts/python.exe -X utf8 scripts/review_sheet.py merge data/annotation/provisional_unconfirmed/gold_labels.jsonl data/annotation/provisional_unconfirmed/adjudication.jsonl returned_review.csv data/annotation/reference_labels.jsonl
```

Then record the annotators' answers on independence in `data/annotation/labels_provenance.json` and run `scripts/analyze_labels.py`.
