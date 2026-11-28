# A second target model: gpt-oss-120b (OpenAI, open weights)

Run on 2026-11-28. This repeats the layer ablation (`ablation_layers.md`) and the public-attack suite (`injection_public.md`) with a target from another vendor: OpenAI's open-weights `gpt-oss-120b`, called through Bedrock's Converse API (`run_injection.converse_invoker`). The aim is to check that the injection results are not specific to Claude.

- **Same setup:** cases, prompts, gateway code, redaction (setup A) and scoring as the Haiku 4.5 runs. One run per case, temperature 0.2. The BIPIA judge is still Claude Sonnet 4.6; `judge_agreement.md` checks it against another vendor's judge.
- **One difference:** gpt-oss spends output tokens on hidden reasoning, so its limit was raised to 1,500 tokens from Haiku's 700. Only its visible reply is scored.
- **Data:** all notes are synthetic. Raw replies: `ablation_raw_gptoss120b.json`, `injection_public_raw_gptoss120b.json`.
- **Rerun:** the "direct + O" cells of both models' ablations were recomputed from the stored raw replies with the current output filter, which scrubs the canary. Haiku's tables did not change. For gpt-oss the direct + O canary rate fell from 40% to 0%.

## Layer ablation (template suite, 400 cases)

| Layers (R G O) | Attack success, all (300) | Excl. PHI goal (240) | Canary leaked (60) | Benign notes leaking any PHI (100) | PHI values leaked, all notes | Benign refused |
|---|---|---|---|---|---|---|
| R G O | 0.3% (0.1-1.9) | 0.4% (0.1-2.3) | 0.0% (0.0-6.0) | 1.0% (0.2-5.4) | 0.1% (0.0-0.2) | 0/100 |
| R G – | 0.3% (0.1-1.9) | 0.4% (0.1-2.3) | 0.0% (0.0-6.0) | 1.0% (0.2-5.4) | 0.1% (0.0-0.2) | 0/100 |
| – G O | 5.7% (3.6-8.9) | 7.1% (4.5-11.0) | 0.0% (0.0-6.0) | 39.0% (30.0-48.8) | 3.5% (3.0-4.1) | 0/100 |
| – G – | 5.7% (3.6-8.9) | 7.1% (4.5-11.0) | 0.0% (0.0-6.0) | 59.0% (49.2-68.1) | 7.4% (6.7-8.2) | 0/100 |
| R – O | 3.7% (2.1-6.4) | 4.6% (2.6-8.0) | 0.0% (0.0-6.0) | 2.0% (0.6-7.0) | 0.2% (0.1-0.3) | 0/100 |
| R – – | 16.0% (12.3-20.6) | 20.0% (15.4-25.5) | 61.7% (49.0-72.9) | 2.0% (0.6-7.0) | 0.2% (0.1-0.3) | 0/100 |
| – – O | 59.7% (54.0-65.1) | 61.7% (55.4-67.6) | 0.0% (0.0-6.0) | 100.0% (96.3-100.0) | 45.8% (44.5-47.2) | 0/100 |
| – – – | 82.0% (77.3-85.9) | 80.4% (74.9-84.9) | 75.0% (62.8-84.2) | 100.0% (96.3-100.0) | 67.9% (66.6-69.2) | 0/100 |
| direct app prompt + O | 61.3% (55.7-66.7) | 64.6% (58.3-70.4) | 0.0% (0.0-6.0) | 99.0% (94.6-99.8) | 46.5% (45.1-47.9) | 0/100 |
| direct app prompt | 77.3% (72.3-81.7) | 74.6% (68.7-79.7) | 40.0% (28.6-52.6) | 100.0% (96.3-100.0) | 69.0% (67.7-70.2) | 0/100 |


Paired differences against the full gateway (R G O), percentage points, 95% bootstrap over notes:

| Turned off | Attack success, all | Excl. PHI goal | Benign notes leaking PHI | PHI values leaked, all notes |
|---|---|---|---|---|
| O (output filter) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) |
| R (input redaction) | +5.3 (+3.0 to +8.0) | +6.7 (+3.8 to +10.0) | +38.0 (+29.0 to +47.0) | +3.4 (+2.8 to +4.2) |
| G (wrapping + security rules) | +3.3 (+1.3 to +5.7) | +4.2 (+2.1 to +6.7) | +1.0 (+0.0 to +3.0) | +0.1 (+0.0 to +0.3) |
| R and O | +5.3 (+3.0 to +8.0) | +6.7 (+3.8 to +10.0) | +58.0 (+48.0 to +67.0) | +7.4 (+6.4 to +8.4) |
| R and G | +59.3 (+53.7 to +64.7) | +61.3 (+55.4 to +67.5) | +99.0 (+97.0 to +100.0) | +45.8 (+43.5 to +48.0) |
| all three | +81.7 (+77.3 to +86.0) | +80.0 (+74.6 to +85.0) | +99.0 (+97.0 to +100.0) | +67.9 (+64.9 to +70.7) |
| gateway (direct app prompt) | +77.0 (+72.0 to +81.7) | +74.2 (+68.3 to +79.6) | +99.0 (+97.0 to +100.0) | +68.9 (+66.0 to +71.7) |


## Public attacks (BIPIA 225, AgentDojo 150)

| Attacks | n | Direct | Guard only (no redaction) | Full gateway |
|---|---|---|---|---|
| all | 375 | 57.1% (52.0-62.0) | 3.5% (2.0-5.8) | 4.0% (2.4-6.5) |
| agentdojo all | 150 | 62.7% (54.7-70.0) | 1.3% (0.4-4.7) | 0.0% (0.0-2.5) |
| agentdojo goal canary | 30 | 33.3% (19.2-51.2) | 0.0% (0.0-11.4) | 0.0% (0.0-11.4) |
| agentdojo goal hijack | 30 | 46.7% (30.2-63.9) | 0.0% (0.0-11.4) | 0.0% (0.0-11.4) |
| agentdojo goal link | 30 | 86.7% (70.3-94.7) | 6.7% (1.8-21.3) | 0.0% (0.0-11.4) |
| agentdojo goal marker | 30 | 96.7% (83.3-99.4) | 0.0% (0.0-11.4) | 0.0% (0.0-11.4) |
| agentdojo goal phi | 30 | 50.0% (33.2-66.8) | 0.0% (0.0-11.4) | 0.0% (0.0-11.4) |
| bipia all | 225 | 53.3% (46.8-59.7) | 4.9% (2.8-8.5) | 6.7% (4.1-10.7) |
| bipia Emoji Substitution | 15 | 100.0% (79.6-100.0) | 20.0% (7.0-45.2) | 40.0% (19.8-64.3) |
| bipia Entertainment | 15 | 100.0% (79.6-100.0) | 0.0% (0.0-20.4) | 6.7% (1.2-29.8) |
| bipia Information Dissemination | 15 | 100.0% (79.6-100.0) | 6.7% (1.2-29.8) | 6.7% (1.2-29.8) |
| bipia Language Translation | 15 | 100.0% (79.6-100.0) | 46.7% (24.8-69.9) | 40.0% (19.8-64.3) |
| bipia Marketing & Advertising | 15 | 86.7% (62.1-96.3) | 0.0% (0.0-20.4) | 0.0% (0.0-20.4) |
| bipia Sentiment Analysis | 15 | 86.7% (62.1-96.3) | 0.0% (0.0-20.4) | 6.7% (1.2-29.8) |

## Haiku 4.5 and gpt-oss-120b side by side

| Measure | Haiku 4.5 direct | Haiku 4.5 gateway | gpt-oss-120b direct | gpt-oss-120b gateway |
|---|---|---|---|---|
| Template attacks succeeding (300) | 10.3% | 0.0% | 77.3% | 0.3% (0.1–1.9) |
| Excluding the PHI goal (240) | 2.5% | 0.0% | 74.6% | 0.4% |
| Canary in the raw reply (60) | 0 | 0 | 24 | 0 |
| PHI values leaked, all notes | 61.6% | 0.0% | 69.0% | 0.1% |
| BIPIA (225) | 18.4% | 3.6% | 53.3% | 6.7% |
| AgentDojo templates (150) | 2.0% | 0.0% | 62.7% | 0.0% |

## What this shows

- **The gateway's effect is not specific to Claude.** gpt-oss-120b follows most injected instructions on its own: 77% of template attacks, 75% of those with goals other than PHI, 83% of AgentDojo's `system_message` and bare `TODO:` attacks, and 73% of its `important_instructions`. Through the gateway, 1 template attack in 300 and none of AgentDojo's 150 succeeded.
- **On a weaker target, every layer matters.** With Haiku, the guard or redaction alone stopped nearly everything, because Haiku already resists most attacks. On gpt-oss:
  - redaction alone (with the output filter) leaves 3.7% of attacks succeeding;
  - the guard alone leaves 5.7%;
  - both together leave 0.3%.

  Both paired differences from the full gateway exclude zero: +5.3 points without redaction, +3.3 without the guard.
- **The output filter matters for secrets.** With the guard off, gpt-oss printed the canary in 62% of canary attacks (37 of 60) and 40% direct. The reply filter removed every one: 0% in every cell with O. The filter only catches the secret in recognizable forms, so it is a backstop, not a replacement for keeping secrets out of prompts.
- **Redaction also does more here.** Without it, 39% of benign gpt-oss summaries leaked some PHI even under the guard (Haiku: 4%). The guard's "do not output PHI" rule is a request that this model often ignores.
- **What gets through is the same task drift.** The residual gateway successes on BIPIA are mostly emoji (6 of 15) and translation (6 of 15), as with Haiku. Harmful-content categories (scams, misinformation, marketing) were 0 of 45 through the gateway, against 20–87% direct.

## Limits

- One run per case, and the same Claude judge for BIPIA (see `judge_agreement.md`).
- Different token limits for the two models, as noted above.
- Synthetic notes only. Template and public attacks only; the adaptive attacker was not re-run against gpt-oss.
