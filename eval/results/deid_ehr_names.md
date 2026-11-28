# EHR-supplied names: oracle vs realistic lists

Run on 2026-11-28 with `eval/deid_ehr_names.py`, on PhysioNet's test half (1,101 notes, 85 patients), through the gateway code. Only aggregates are printed.

**Why.** The "with EHR names" results in `deid_physionet_best.md` gave each note the exact name strings its gold annotations mark for the patient and care team. Those come from that same note, with the note's own spellings, typos and nicknames. That is an oracle, so 87.6% (setup A) and 91.0% (setup B) are upper bounds. A real EHR gives the names registered for a patient's stay: in their registered spelling, for the whole stay rather than one note, and with gaps (covering staff, consultants, family not on file).

**Simulation.** For each patient, the EHR list is the union of the patient-role and care-team-role names across all of that patient's test-half notes. Then:

| Scenario | Patient name missing | Care-team name missing | Listed name spelled differently from the notes (one letter) |
|---|---|---|---|
| good | 10% | 30% | 10% |
| typical | 20% | 50% | 15% |
| poor | 30% | 80% | 20% |

- A name missing or misspelled for a patient stays so in all of that patient's notes, as it would in a real record.
- Each note receives the patient's whole list.
- The noise levels are assumptions, not measured from an EHR.
- Setup A was simulated 3 times per scenario (the range is shown); setup B once per seed.
- Almost all name mentions in these notes are single words (229 of 237 distinct forms), mostly care-team surnames or first names. Patients' own names rarely appear.

## Results

| EHR names | Setup A: PHI found (range over 3 simulations) | Names | Other words removed | Setup B, mean of 3 seeds: PHI found (seed range) | Names | Other words removed |
|---|---|---|---|---|---|---|
| none | 80.9% | 72.8% | 1.75% | 85.1% (84.2–86.0) | 76.4% | 1.5–2.0% |
| poor | 82.7% (82.2–83.4) | 76.1% | 1.8–1.9% | 87.3% (86.5–88.3) | 80.6% | 1.6–2.0% |
| **typical** | **84.0% (83.6–84.4)** | 78.5% | 1.9% | **88.6% (87.9–89.5)** | 83.2% | 1.7–2.1% |
| good | 85.4% (85.1–85.7) | 81.3% | 2.0% | 89.3% (88.3–90.3) | 84.4% | 1.8–2.3% |
| oracle (per-note gold strings) | 87.6% | 85.5% | 1.76% | 91.0% (90.1–92.0) | 87.9% | 1.5–2.0% |

## What this shows

- **The oracle overstated the benefit of EHR names by about half.** In setup A, oracle names add 6.7 points; a typical realistic list adds 3.1, and even the "good" list only 4.5. Setup B is similar: +5.9 with the oracle, +3.5 typical.
- **Realistic lists cost some precision.** A stay's whole list applied to every note removes about 0.2 more points of other words in setup A (1.75% → 1.9–2.0%). Every listed name is redacted wherever it appears as a word, and some listed names coincide with ordinary words in other notes. Seed 13 of setup B passes the 2% over-redaction limit in the good and typical scenarios.
- **Headline numbers to use:**
  - **setup A, about 84% with realistic EHR names (81% without);**
  - **setup B, about 89% (85% without).**

  The 90% target is reached only with oracle names. It is not reached in a realistic deployment on this corpus.

## Limits

- The noise model is simple: names are dropped at random and spelling differences are one-letter changes. Real gaps are not random (covering staff and consultants are the likeliest to be missing), and real variants include nicknames ("Kate" for "Katherine").
- The union over a patient's test-half notes stands in for the stay's registered names. A real record could list people who never appear in any note (harmless here) or miss people who do.
- The rich-only models (`stanford_richonly_seed*`) were not re-run with these lists.
