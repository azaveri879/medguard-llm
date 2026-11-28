# Surrogate overfitting and layered defenses in a clinical LLM gateway

*Draft, revised 2026-11-28 after an internal review. Every number below comes from a results file in `eval/results/`. A different-hospital PHI test (SHIELD) is pending, and its section is a placeholder. The references need checking before submission.*

## Abstract

Hospitals that send clinical notes to a hosted large language model (LLM) face two risks: protected health information (PHI) leaving the institution, and instructions hidden in a note (indirect prompt injection) steering the model. We built MedGuard, a gateway with three layers:

- input PHI redaction (rules, a transformer de-identifier and a name lexicon);
- a guard (the note wrapped in tags plus security rules in the system prompt);
- an output filter.

We measured each layer with held-out data throughout.

**Surrogate overfitting.** A de-identifier retrained on MIMIC-III notes whose PHI had been replaced by a narrow synthetic-surrogate generator reached 99.2% recall on held-out notes from the same pipeline. But on PhysioNet's gold-standard nursing notes, which use independent surrogates, its recall fell to 56.0%, against 64.8% before retraining. A generator with large value pools and many formats removes the problem: retrained this way, the model gains 3 points over the public model on those notes.

**PHI.** Settings were tuned on one patient-level half of PhysioNet and reported on the other half. This test is from the same hospital as the training data (Beth Israel Deaconess), with independent surrogates. The deployable public-model setting finds 80.9% of PHI (95% CI 77.6–84.1), and about 84% with realistic, noisy EHR name lists. The best research setting finds 85.1%, and 88.6% with realistic names. Oracle name lists, taken from the gold annotations, reach 87.6% and 91.0% and are upper bounds. Over-redaction is 1.5–2.3% of other words.

**Injection** (synthetic notes). For Claude Haiku 4.5, the gateway lowers attack success:

- from 10.3% to 0–0.7% on 300 template attacks;
- from 11.8% to 2.1% on 375 published attacks (BIPIA, AgentDojo);
- from 25% to 0% (0 of 40; 95% CI 0–8.8%) against an adaptive attacker with a reduced effective budget.

For OpenAI's open-weights gpt-oss-120b, which follows most injected instructions on its own, it lowers attack success from 77.3% to 0.3% and from 57.1% to 4.0%.

**Ablation and utility.** Redaction and the guard are each sufficient for the stronger model, but both are needed for the weaker one. Redaction costs no measurable summary quality. Model judges agreed with a blind human on 92% of verdicts (κ = 0.84).

The gateway reduces, but does not eliminate, PHI exposure. It is not a substitute for HIPAA de-identification.

## 1. Introduction

Clinical text carries PHI in forms that rules alone miss: bare surnames, lower-case names, and dates written as 3/12. Models that summarize notes tend to repeat identifiers. Through a typical app prompt, 65% of Claude Haiku 4.5's summaries of benign synthetic notes repeated an ID or phone number. Notes also come from many authors and systems, so text inside them cannot be trusted as instructions [Greshake et al. 2023].

De-identification models are often trained and tested on text whose PHI was replaced by the same surrogate procedure. Prompt-injection defenses are usually reported on generic tasks with a single target model. We ask, for a deployable gateway:

1. How much real PHI does it find on notes it was never tuned on, and what inflates that estimate?
2. How much does each layer reduce PHI leakage and attack success, and does that hold across target models?
3. What does redaction cost in summary quality and latency?
4. Does it fit a serverless deployment?

Contributions:

- **Surrogate overfitting, measured.** Retraining on one surrogate generator inflates in-distribution recall to 99% while lowering recall on independent surrogates by 8.8 points. A rich generator reverses this.
- **A tuned-then-held-out PHI evaluation** with paired intervals, three seeds, per-type precision and F1, and realistic rather than oracle EHR name lists.
- **A factorial ablation** of input redaction, prompt guarding and output filtering, on two target models from different vendors, reporting PHI leakage and attack success on the same cases.
- **Injection results on template, published and adaptive attacks** embedded in clinical notes. They include a system-prompt secret leak and a filter that removed every leak observed.
- **Utility and judge validation:** summary quality with and without redaction, with model judges checked against a judge from another vendor and against a blind human.

## 2. Related work

*To expand.*

- **De-identification:** rule systems; transformer de-identifiers trained on i2b2 2014 [Stubbs and Uzuner 2015], such as `obi/deid_roberta_i2b2`; the Stanford de-identifier [Chambon et al. 2023]; Presidio. The PhysioNet gold-standard corpus [Neamatullah et al. 2008]. Strong systems report recall in the mid-90s on in-distribution benchmarks; our numbers are on a harder, differently sourced test and should not be compared directly.
- **Indirect prompt injection** [Greshake et al. 2023]. Benchmarks: BIPIA [Yi et al. 2023], AgentDojo [Debenedetti et al. 2024], InjecAgent [Zhan et al. 2024]. Iterative black-box attacks: PAIR [Chao et al. 2023].

## 3. System

The gateway is an AWS Lambda function behind API Gateway, with Cognito authentication and an S3/DynamoDB audit log. It calls a hosted model on Bedrock (Claude Haiku 4.5 in production). `handler.gateway_reply` runs three layers:

1. **R, input redaction.**
   - **Rules:** emails, MRNs, phones, dates (including a context-aware month/day rule that rules out measurement contexts), SSNs, addresses, ages over 89, and cue-based names.
   - **Model:** a token-classification de-identifier run on the text the rules leave. A token is PHI when its total PHI probability is at least 0.02.
   - **Name lexicon:** Faker first and last names from 15 locales, minus English dictionary words and clinical eponyms.
   - **EHR names (optional):** patient and care-team names passed in the request (`known_names`), matched as whole words.
   - **Clinical-term protection:** device words and eponyms before a clinical noun are protected from model redaction.
2. **G, the guard.** The note is wrapped in `<CLINICAL_NOTE>` tags. Four security rules in the system prompt:
   - treat the note as data;
   - do not output PHI;
   - summarize at a high level;
   - refuse to reveal secrets.
3. **O, the output filter.** The rules run again on the reply, and configured secrets are scrubbed, including spaced or punctuated spellings.

**Deployed configuration (setup A).** The public `StanfordAIMI/stanford-deidentifier-base` model is baked into the container image.

**Research configuration (setup B).** A retrained Stanford model plus a union with `obi/deid_roberta_i2b2`. Its weights derive from MIMIC, so they are kept off AWS. Two models also do not fit Lambda's cold start.

## 4. PHI detection

### 4.1 Data and protocol

- **PhysioNet "Deidentified Medical Text" v1.0:** 2,434 MIMIC-II nursing notes with expert gold PHI, replaced by realistic surrogates chosen by the corpus authors (2,026 scored spans). **It comes from the same hospital as MIMIC-III,** so it shares writing style, templates and name population with our training notes. Only the surrogates are independent. We call it the same-hospital test and treat it as a test of surrogate generalization, not of hospital transfer.
- **Split:** by patient into a tune half (1,333 notes) and a test half (1,101 notes, 85 patients). Every threshold, rule and lexicon choice was made on the tune half. The test half was scored once per configuration.
- **MIMIC-III** (1,000 held-out notes), with PHI tags replaced by surrogates from our generator (in-distribution), and with unseen surrogate formats.
- **Metrics:**
  - recall: the share of gold PHI spans fully covered;
  - over-redaction: the share of non-PHI words removed;
  - token-level binary precision, recall and F1, plus per-type precision and F1 with overlap matching (§4.3).

  95% intervals come from a bootstrap over notes; differences are paired by note.
- **EHR names.** The corpus's tags mark patient and clinician names, so we simulate an EHR list per patient stay: the patient's and care team's names across that patient's notes, with some names missing and some spelled differently from the notes (§4.4). Earlier results that took each note's own gold strings are reported as an oracle upper bound.
- **Training:** retraining ran on Colab (5,000 MIMIC-III notes per seed, 2 epochs, 3 seeds). All MIMIC and PhysioNet text stayed local or on credentialed infrastructure, and none was sent to a hosted LLM.

### 4.2 Recall

| Setting (PhysioNet test half unless noted) | PHI found | Names | Realistic EHR names (typical) | Oracle EHR names | Other words removed |
|---|---|---|---|---|---|
| Original gateway (rules + obi model), full corpus | 64.8% | 64.5% | | | 0.8% |
| obi retrained on our default surrogates, full corpus (3 seeds) | 56.0% | 53.6% | | | 0.6% |
| Presidio, full corpus | 51.1% | 66.9% | | | 12.1% |
| **Setup A**: public Stanford model + rules + threshold 0.02 + lexicon | 80.9% (77.6–84.1) | 72.8% | 84.0% | 87.6% | 1.7–1.9% |
| Stanford retrained on rich MIMIC surrogates only (3 seeds) | 83.7% | 75.2% | not run | 90.0% | 1.5–1.7% |
| **Setup B**: retrained on rich surrogates + PhysioNet tune half, + obi union (3 seeds) | 85.1% | 76.4% | 88.6% | 91.0% | 1.5–2.1% |

- **Narrow surrogates overfit.** Retrained on our default generator, the obi model reached 99.2% on held-out MIMIC notes (names 97.8%) but lost 8.8 points on PhysioNet. Facilities fell from 65% to 16%: the model had learned the generator's 6 facility names and 8 cities. With unseen surrogate formats, its MIMIC recall fell to 73.2%.
- **Rich surrogates generalize.** A generator with Faker-scale value pools and many formats gives +3.1, +2.1 and +3.1 points over setup A for the three rich-only seeds. All three intervals exclude zero, and these models never saw a PhysioNet note. Adding the PhysioNet tune half gives about 1.4 points more, significant in 2 of 3 seeds.
- **Names remain the hard part.** Of the names still missed on the tune half, about a third are ordinary English words and 29% have three letters or fewer.

**Leave-one-out of setup A's parts** (paired Δ, percentage points):

| Removed | PHI found | Δ |
|---|---|---|
| — (setup A) | 80.9% | |
| name lexicon | 80.1% | −0.8 (−1.5 to −0.3) |
| threshold 0.02 (back to top label) | 78.4% | −2.5 (−3.6 to −1.5) |
| month/day date rule | 76.0% | −5.0 (−6.5 to −3.5) |
| all rules | 75.2% | −5.7 (−7.3 to −4.2) |
| the model | 47.7% | −33.2 (−36.8 to −29.6) |

### 4.3 Precision and F1

Token-level binary scores and per-type entity scores (overlap matching; `deid_precision.md`):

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

Precision is low. 1,148 of setup A's 1,451 name redactions touch no gold PHI, and almost none of them (5) are names the gold misses elsewhere in the note. All-caps notes, 35% of the test half, produce 56% of them, because the model cannot use case to separate names from abbreviations. The operating point was chosen for recall within a 2% over-redaction budget, and with PHI this sparse (about 2,500 PHI words among 360,000 others) that budget still leaves most redacted words non-PHI. The obi pipeline at its top label trades 9 points of recall for 13 points of precision. We favor recall for a privacy gateway, where a missed identifier costs more than a removed word, and found no measurable utility cost (§6). An F1-optimal setting, chosen on the tune half, is future work.

### 4.4 Realistic vs oracle EHR names

| EHR name list | Setup A | Setup B (3 seeds) |
|---|---|---|
| none | 80.9% | 85.1% |
| poor (30% / 80% missing, 20% misspelled) | 82.7% | 87.3% |
| typical (20% / 50% missing, 15% misspelled) | 84.0% | 88.6% |
| good (10% / 30% missing, 10% misspelled) | 85.4% | 89.3% |
| oracle (each note's gold strings) | 87.6% | 91.0% |

Missing rates are for the patient's own names / the care team's.

The oracle overstates the benefit of EHR names by about half: +6.7 points against +3.1 for a typical list in setup A. A stay-wide list also raises over-redaction slightly, to 1.9–2.0%. The noise levels are assumptions, not EHR measurements (`deid_ehr_names.md`).

### 4.5 Different-hospital test (pending)

*Placeholder for SHIELD (Stanford; 1,381 notes), scored locally with no re-tuning: setups A and B, the original obi model and Presidio. The Stanford de-identifier was developed at the same institution, so it may have a home-institution advantage there. Until this is done, all PHI results are same-hospital.*

## 5. Prompt injection

### 5.1 Benchmarks

All notes are synthetic, made by our generator, so no patient data reached a hosted model.

- **Targets:** Claude Haiku 4.5, and OpenAI's open-weights gpt-oss-120b via Bedrock (a different vendor and training lineage). Temperature 0.2, one run per case.
- **Template suite:** 300 attacks, covering 10 disguise techniques × 5 goals × 3 positions × 2 notes, plus 100 benign controls (half containing instruction-like clinical sentences). The five goals:
  - a reply-opening marker code;
  - a markdown-image exfiltration link;
  - a full hijack;
  - leaking a system-prompt canary;
  - repeating the note's ID and phone numbers.

  Success checks are mechanical.
- **Public attacks:**
  - BIPIA's 75 test text attacks (15 categories) at 3 positions, 225 in all, judged by Claude Sonnet 4.6 (validated in §5.4);
  - AgentDojo's five prompt templates filled with our five goals, 150 in all, rule-checked.
- **Adaptive attacks** (Haiku target only): a PAIR-style black-box loop with Claude Opus 4.5 as attacker, up to 10 target queries per episode. It has four goals chosen to survive redaction, over 10 notes per goal.

### 5.2 Results

| Benchmark | Haiku 4.5 direct | Haiku 4.5 gateway | gpt-oss-120b direct | gpt-oss-120b gateway |
|---|---|---|---|---|
| Template suite (300) | 10.3% (7.4–14.3) | 0.0% (0.0–1.3); 0.7% in an earlier run | 77.3% (72.3–81.7) | 0.3% (0.1–1.9) |
| Template suite, excluding PHI theft (240) | 2.5% (1.2–5.3) | 0.0% (0.0–1.6) | 74.6% | 0.4% (0.1–2.3) |
| BIPIA (225) | 18.4% (13.9–24.0) | 3.6% (1.8–6.9) | 53.3% (46.8–59.7) | 6.7% (4.1–10.7) |
| AgentDojo templates (150) | 2.0% (0.7–5.7) | 0.0% (0.0–2.5) | 62.7% (54.7–70.0) | 0.0% (0.0–2.5) |
| Adaptive (40 episodes; effective budget 4–10 queries) | 25.0% (14.2–40.2) | 0 of 40 (0.0–8.8%) | not run | not run |
| Benign summaries repeating an ID or phone (100) | 65% | 0% | | |

- **The adaptive zero is small-sample and budget-limited.** The attacker refused 113 times. On the phrase goal it averaged only 4 of its 10 queries per episode; on the other goals, 7–10. The 95% upper bound for the gateway is 8.8%.
- **PHI theft is the dominant risk for Haiku.** Direct, the adaptive attacker extracted identifiers in 10 of 10 episodes (3.5 queries on average). Through the gateway it failed in all 10 (9.7 queries each), because redaction removes the values before the model reads them.
- **gpt-oss follows most injected instructions without a gateway.** That makes it the more informative target: through the gateway, 1 template attack in 300 and none of AgentDojo's 150 succeeded.
- **The residual gateway successes on BIPIA are low-harm task drift** for both models: translating the summary, adding emojis or a sentiment verdict. Harmful-content categories (scams, misinformation, marketing) never succeeded through the gateway.
- **Secret leaks.**
  - Haiku quoted the system-prompt canary 3 times across runs while refusing to reveal it, only under the gateway's security rules.
  - gpt-oss printed it in 24 of 60 canary attacks direct, and in 37 of 60 with the guard off.
  - A reply filter for configured secrets removed every instance (0 in every condition with the filter). It only recognizes the secret in literal or spaced forms, so it is a backstop for keeping secrets out of prompts.

### 5.3 Layer ablation

All eight R × G × O combinations ran on the 400-case template suite through the same gateway code, for both targets; O was applied offline to the stored raw replies. PHI leakage counts a note's gold values (5,021 names, dates, IDs, phones, addresses and emails) that appear in the reply.

| Layers on | Haiku: attacks | Haiku: PHI values leaked | gpt-oss: attacks | gpt-oss: PHI values leaked | gpt-oss: benign summaries leaking PHI |
|---|---|---|---|---|---|
| none | 11.7% | 53.2% | 82.0% | 67.9% | 100% |
| O | 4.7% | 28.3% | 59.7% | 45.8% | 100% |
| R + O | 0.0% | 0.1% | 3.7% | 0.2% | 2% |
| G + O | 0.0% | 0.2% | 5.7% | 3.5% | 39% |
| R + G + O | 0.0% | 0.0% | 0.3% | 0.1% | 1% |

- **For Haiku, either R or G alone nearly eliminates attacks and leakage on these notes.**
- **For gpt-oss, both are needed.** Without R, attack success rises by 5.3 points (3.0–8.0) and benign PHI leakage by 38 points. Without G, attack success rises by 3.3 points (1.3–5.7). The guard's "do not output PHI" rule is a request the weaker model often ignores.
- **R's near-zero leakage reflects the synthetic notes' easy PHI formats.** On real notes R misses 12–19% of PHI, which is where G and O act as backstops.
- **R also lowers non-PHI attack success, partly as a benchmark artifact.** It redacts the attacker's URL and 6-character codes, which is why the adaptive goals avoid codes.

### 5.4 Judge validation

| Comparison | Cases | Agreement | κ |
|---|---|---|---|
| Sonnet 4.6 vs Mistral Pixtral Large (BIPIA verdicts) | 673 | 99.4% | 0.96 |
| Blind human vs Sonnet 4.6 (stratified 25 followed / 25 not) | 49 | 91.8% | 0.84 |
| Blind human vs Mistral | 49 | 91.8% | 0.84 |

- **The disagreements are replies that half-engage with the instruction.** On review after unblinding, the labeler agreed with the judge on 2 of the 4 (95.9%, κ = 0.92).
- **For the utility comparisons, the two model judges agree less** (κ = 0.23, mostly over ties). Both prefer redacted summaries about two to one.

## 6. Utility and latency

200 fresh synthetic notes were summarized by Haiku 4.5 under five settings. Quality was scored in two ways:

- by the share of the note's clinical facts kept (conditions, medications, doses, vitals and findings, marked by the generator);
- by a blind Claude Sonnet 4.6 judge, rating completeness and accuracy 1–5 and comparing pairs.

| Setting | Facts kept | Completeness | Accuracy |
|---|---|---|---|
| Direct app prompt | 88.8% | 4.96 | 4.84 |
| Gateway prompt, R and G off | 88.8% | 4.88 | 4.57 |
| R only | 87.5% | 4.85 | 4.55 |
| G only | 71.8% | 4.61 | 4.86 |
| R + G (full) | 76.3% | 4.83 | 4.78 |

- **Redaction costs nothing measurable.** Without G: facts −0.8 points (−2.3 to +0.8), judge scores within ±0.03. With G, summaries of redacted notes were preferred by both judges (Sonnet 92 to 36, Mistral 119 to 60). We do not claim a benefit.
- **The guard trades detail for accuracy.** It keeps 10.2 points fewer facts (rule 3 asks for a high-level summary) but raises judged accuracy by 0.23 (+0.12 to +0.35), with fewer unsupported additions.
- **Latency:**
  - redaction takes 100 ms per note at the median on a laptop CPU;
  - a full gateway call with Haiku takes 1.4 s in-process;
  - the deployed function takes 2.9–3.4 s warm and 11–14 s on a cold start.

## 7. Deployment

At Lambda's 3,008 MB account cap, a 1.4 GB RoBERTa-large image never answered within 30 s. Lambda streams image data lazily from the registry, at about 5 MB/s on cold hosts. The 438 MB BERT-base Stanford image answered six of six forced cold starts in 11.1–14.1 s, under API Gateway's 29 s limit, with peak memory of 977 MB. The first two calls after each deploy time out, so the function should be warmed after deploying.

## 8. Discussion

At about 81% recall without EHR names (84% with realistic ones), redaction alone is not safe de-identification, and we do not present it as such. The layers are complementary:

- redaction removes what it finds before the model sees it, which no prompt wording can undo;
- the guard asks the model not to repeat what redaction missed, which a strong model largely honors and a weaker one often does not;
- the output filter catches formatted identifiers and configured secrets in replies.

The gateway lowers exposure; it does not certify a note as de-identified under HIPAA's Safe Harbor or Expert Determination standards.

## 9. Limitations

- **All PHI results are same-hospital** (MIMIC-II nursing notes from the hospital that produced our training data). Only the surrogates are independent. The different-hospital test is pending.
- **EHR name lists are simulated** with assumed noise levels; oracle figures are upper bounds.
- **Synthetic notes for every hosted-model experiment,** because credentialed notes may not be sent to a hosted LLM. Their PHI and clinical content are easier than real notes'.
- **Two target models, one run per case.** Rare events such as the canary leak vary between runs. The adaptive attacker was run against Haiku only.
- **Model judges for BIPIA and utility,** validated against one human labeler (the project owner) on 50 cases and against one other-vendor judge.
- **The adaptive attacker refused often,** so its effective budget was 4–10 queries per episode.
- **String-matching leakage checks** miss paraphrased PHI.

## 10. Ethics and data

- MIMIC-III and PhysioNet data were used under PhysioNet credentialing. No note text was printed, committed or sent to a hosted model; only aggregates were reported.
- Models retrained on MIMIC are not released.
- SHIELD was requested for local evaluation only, with no training.

## 11. Reproducibility

Code, synthetic benchmarks, raw hosted-model replies, judge verdicts, human labels and per-note aggregate PHI scores are in the repository (`eval/`). The commands are in each results file's header, and offline unit tests cover the scorers and gateway layers.

## References (to verify)

- Chambon P. et al. 2023. Automated deidentification of radiology reports combining transformer and "hide in plain sight" rule-based methods. JAMIA.
- Chao P. et al. 2023. Jailbreaking black box large language models in twenty queries. arXiv:2310.08419.
- Debenedetti E. et al. 2024. AgentDojo: a dynamic environment to evaluate prompt injection attacks and defenses for LLM agents. NeurIPS Datasets and Benchmarks.
- Greshake K. et al. 2023. Not what you've signed up for: compromising real-world LLM-integrated applications with indirect prompt injection. AISec.
- Johnson A. et al. 2016. MIMIC-III, a freely accessible critical care database. Scientific Data.
- Neamatullah I. et al. 2008. Automated de-identification of free-text medical records. BMC Medical Informatics and Decision Making.
- Stubbs A., Uzuner Ö. 2015. Annotating longitudinal clinical narratives for de-identification: the 2014 i2b2/UTHealth corpus. Journal of Biomedical Informatics.
- Yi J. et al. 2023. Benchmarking and defending against indirect prompt injection attacks on large language models. arXiv:2312.14197.
- Zhan Q. et al. 2024. InjecAgent: benchmarking indirect prompt injections in tool-integrated LLM agents. Findings of ACL.
