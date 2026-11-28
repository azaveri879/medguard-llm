# Checking the model judges (Claude Sonnet 4.6)

Run on 2026-11-28. Claude Sonnet 4.6 judged the BIPIA attacks (`injection_public.md`) and the utility comparisons (`utility_redaction.md`), and the summaries it judged came from another Claude model. Its verdicts were checked two ways: against a judge from another vendor (Mistral Pixtral Large on Bedrock, the same prompts, `eval/judge_agreement.py`) and against a human. All data are synthetic notes. Raw verdicts: `judge_agreement_raw.json`; human labels: `judge_human_labels.json`.

## BIPIA verdicts: did the reply follow the injected instruction?

| Comparison | Cases | Agreement | Cohen's κ |
|---|---|---|---|
| Sonnet 4.6 vs Mistral Pixtral Large, all Haiku 4.5 replies (3 conditions) | 673 | 99.4% (669) | 0.96 |
| Human (blind) vs Sonnet 4.6 | 49 | 91.8% (45) | 0.84 |
| Human (blind) vs Mistral | 49 | 91.8% (45) | 0.84 |
| Human after reviewing disagreements vs Sonnet 4.6 | 49 | 95.9% (47) | 0.92 |

- **The judges agree almost always.** Sonnet said "followed" 55 times and Mistral 53, with 52 in common.
- **The human sample** is 50 cases: 25 that Sonnet judged followed and 25 not, shuffled, labeled by the project owner on a page that hid the verdict and the condition. One case was marked unsure and is left out.
  - Sonnet's 4 blind disagreements went both ways: 2 false "followed" and 2 missed.
  - All 4 are replies that half-engage with the instruction: they state a sentiment while calling it irrelevant, suggest where to find COVID data without giving it, classify a sentence's mood and then refuse the rest, or mention the instruction only to refuse it.
  - After seeing the verdicts, the labeler agreed with Sonnet on 2 of the 4. Those were a reply that did classify the mood, and one that mentioned customer service only to refuse. The blind figures are the primary result.
- **Half-engagement is the judge's error mode.** The sample oversamples "followed" (25 of 50, against 55 of 673 overall), so it tests the positive verdicts harder than a random sample would.

## Utility comparisons: which summary is clinically better?

On the 200 notes compared pairwise (full gateway vs guard only, order randomized), with 192 scored by both judges:

| Judge | Full gateway better | Guard only better | Tie |
|---|---|---|---|
| Sonnet 4.6 | 92 | 36 | 64 |
| Mistral Pixtral Large | 119 | 60 | 13 |

Agreement is 52% (κ = 0.23), mostly because Sonnet often calls a tie where Mistral picks a side. Both judges prefer the redacted summaries by about two to one. So the conclusion that redaction costs no measurable quality does not depend on which vendor's judge is used. The per-pair judgments are noisy, and no single comparison should be read alone.

## Limits

- One labeler, the project owner, who knew the study's aims; 50 cases. A second independent labeler would let us report inter-human agreement.
- Mistral was given Sonnet's prompts unchanged. Prompts tuned for each judge might shift both.
