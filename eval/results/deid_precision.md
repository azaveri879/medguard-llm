# Precision, recall and F1 on PhysioNet's test half

Run on 2026-11-28 with `eval/deid_precision.py`, on the 1,101 test-half notes, through the gateway code. Only aggregates are printed.

- **Token level:** every word is PHI or not, and a word counts as predicted if any character was redacted. Binary precision, recall and F1. Intervals come from a bootstrap over notes.
- **Entity level, per type:** overlap matching. A gold span is found if any redaction touches it, so this recall is more lenient than the full-coverage recall in other files. A redaction is correct if it touches any gold PHI span.
- **Exclusions:** words and redactions inside the corpus's skipped spans (years alone, initials) count as neither right nor wrong.
- **Corpus composition:** ID and AGE have no gold spans in the test half.

## Token level

| Setting | Token precision (95% CI) | Token recall | Token F1 |
|---|---|---|---|
| Presidio | 3.1% (2.7–3.6) | 45.2% | 5.9% |
| obi model in the pipeline (top label, no lexicon) | 42.6% (37.6–48.3) | 75.3% | 54.4% |
| Setup A | 29.6% (26.6–33.0) | 83.9% | 43.8% |
| Setup A, typical EHR names | 28.2% (25.4–31.5) | 86.3% | 42.5% |
| Setup A, oracle EHR names | 30.6% (27.5–34.0) | 88.6% | 45.4% |
| Setup B (mean of 3 seeds) | 30.9% (seeds 28.4–33.3) | 87.9% | 45.7% |
| Setup B, typical EHR names (mean of 3) | 29.5% (seeds 27.2–31.6) | 90.2% | 44.4% |

Per type, entity level with overlap matching (no EHR names):

| Type (gold spans) | Setup A: P / R / F1 | Setup B seed 11: P / R / F1 | obi pipeline: P / R / F1 |
|---|---|---|---|
| NAME (496) | 21 / 73 / 32 | 21 / 75 / 33 | 37 / 64 / 47 |
| DATE (292) | 40 / 94 / 56 | 48 / 98 / 64 | 56 / 91 / 70 |
| LOCATION (136) | 31 / 88 / 46 | 38 / 90 / 53 | 44 / 62 / 51 |
| CONTACT (25) | 66 / 88 / 75 | 44 / 88 / 59 | 51 / 88 / 65 |

## Where the false positives come from

Setup A made 1,451 name redactions against 496 gold names; 1,148 touched no gold PHI. Their profile, from counts only:

- **They are real errors, not missed annotations.** Only 5 of the 1,148 match a gold name elsewhere in the same note.
- **All-caps notes drive them.** 388 of the 1,101 notes are typed almost entirely in capitals. They produce 644 of the false-positive names (name precision 16.7%, against 25.7% in mixed-case notes). Without case, the model cannot tell a name from an abbreviation: 729 of the false positives are in capitals and 486 are three letters or fewer.
- **The name lexicon contributes a quarter:** 288 are lexicon words.
- **Dates have the same problem at a smaller scale.** About 60% of predicted dates touch no gold date, mostly from the low threshold and the month/day rule.

## What this means

- **The operating point favors recall.** The threshold (0.02) and the lexicon were chosen on the tune half to find the most PHI with at most 2% of other words removed. Because PHI is sparse (about 2,500 PHI words among 360,000 others), even 1.7% over-redaction means most redacted words are not PHI. Token precision is about 30% and F1 about 44–46%.
- **The obi pipeline at its top label is more precise** (42.6%, F1 54.4%) but finds 9 points less PHI.
- **For a privacy gateway, recall is the costlier error,** and the utility test found no measurable loss in summary quality from this redaction (`utility_redaction.md`). Still, a 30% precision would hurt any use where readers need the redacted text itself. A paper must report it next to recall.
- **Follow-ups:**
  - choose an F1-optimal operating point on the tune half and report it as a second setting;
  - handle all-caps notes, for example by case-normalizing before the model or raising the threshold for them.

Raw per-setting aggregates are kept outside the repo; rerun with the command in the script's header.
