# Phase 9 evaluation

## Scope and limitations

These are actual OpenAI API runs on the supplied synthetic advertisements, not
fixture results. Only AD-01 through AD-04 were examined for tuning. The prompt
and model were frozen before the all-advertisement run; the eight unlabeled ads
were not used to tune them. A four-advertisement sample is too small to establish
production accuracy, legal correctness, or calibrated confidence.

## Frozen configuration

- Provider: OpenAI; model snapshot: `gpt-4.1-mini-2025-04-14`. OpenAI currently
  marks this model deprecated; availability should be checked before future runs.
- Prompt: [`review_v5`](../backend/app/prompts/review_v5.md), SHA-256
  `b99c4ca1c11a4bc5d16155baabcf5e0817b960e33f824265913ed5daff81ce51`.
  Earlier prompt versions remain in `backend/app/prompts/`.
- Regulatory reference SHA-256:
  `89c152e207d18cd4bcfb97c9421ee326a35b23510d79a0e565f343a30e6125f9`.
- Taxonomy version `1.0`, SHA-256:
  `ee023a8b5e1e0e511403d1632a6c6ad694fef505064edd14d60994b05964330d`.
- Timeout: 60 seconds per attempt; maximum SDK retries: 2; temperature omitted
  (provider default); low-confidence threshold: 0.7. The snapshot pins the
  model identifier, not deterministic outputs.

The evaluation explicitly set `FCB_REVIEW_MODEL`; it did not alter the user's
environment file or the application's `gpt-4o-mini` default. See the saved
[`execution.json`](results/execution.json) for exact configuration, timestamps,
hashes, latency, and token usage.

## Frozen all-advertisement run

The first run started at 2026-12-03 16:10:22 UTC. It returned 11 successful
reviews and one failed review. Raw, unmodified model outputs for the first
attempt are in [`results/raw/`](results/raw/), with individual records in
[`results/results/`](results/results/). Successful responses without findings
contain an empty `findings` array; unlabeled ads are not classified as clean.

AD-05 failed local validation because its evidence was not an exact quotation.
The [failed record](results/results/AD-05.json) and
[original response](results/raw/AD-05.txt) remain unchanged. A single retry
with the identical frozen configuration succeeded; its unmodified
[raw JSON](results/retries/AD-05-attempt-2/raw/AD-05.json),
[record](results/retries/AD-05-attempt-2/results/AD-05.json), and
[execution metadata](results/retries/AD-05-attempt-2/execution.json) are
preserved separately. Thus there is a successful raw JSON response for every
ad across the two attempts. The original [`metrics.json`](results/metrics.json)
still correctly reports the first attempt as 11 successful and one failed;
it has not been rewritten to hide the failure. AD-05 through AD-12 are
unlabeled and were not scored. A successful response is not a Compliance decision.

### Labeled results from the all-advertisement run

| Ad | Result against answer key | Missing / unexpected codes |
| --- | --- | --- |
| AD-01 | 3 TP, 0 FP, 0 FN | None by code matching; see regulatory caveat below. |
| AD-02 | 1 TP, 0 FP, 1 FN | Missing `UDAAP_MISLEADING`. |
| AD-03 | 1 TP, 0 FP, 0 FN | None. |
| AD-04 | Clean; 0 findings | None. |

The deterministic code-level aggregate is **TP 5, FP 0, FN 1**, precision
**1.000**, recall **0.833**, and F1 **0.909**. These are measured against the
supplied answer key, not independently validated legal findings. Undefined
zero-denominator ratios are `null`; duplicate codes count once and
`also_acceptable` codes are neither rewarded nor penalized.

**Important qualification:** AD-01's `REGDD_MISSING_APY_TERMS` counts as a
match under the answer key, but the ad does not state an APY. The supplied
reference and taxonomy describe those additional disclosures when an APY is
stated. Following the user's chosen literal interpretation, the finding is not
supported on that basis, despite its matching code. The model also suggests
relabeling an unverified percentage as an APY, contrary to the prompt. The
numeric metrics therefore overstate the quality of this output; no raw output
or score was manually changed. Human review remains essential.

The AD-02 missing `UDAAP_MISLEADING` finding reflects model reasoning: the model
recognized the headline/fine-print contradiction inside its specific fee
finding but did not separately report the general misleading-claims issue.
A generalizable improvement is to explicitly evaluate net impression
independently of product-specific fee rules; v5 already requests this, so
further improvement would require independently evaluated changes rather than
assuming prompt wording guarantees compliance.

## Labeled tuning history

Each directory contains the original raw outputs, execution metadata, and
metrics before analysis. Failed reviews are excluded from scores, so partial
aggregates are not comparable to complete four-ad aggregates.

| Run | Model | Coverage | TP / FP / FN | Observed issues and rationale for next step |
| --- | --- | --- | --- | --- |
| [`v1 baseline`](tuning/review_v1-baseline/) | gpt-4o-mini | 3/4 | 3 / 1 / 2 | AD-01 missed the FDIC statement issue (applicability/reasoning); AD-02 falsely requested APY disclosures without an APY (applicability) and missed the separate misleading-claims issue (reasoning). AD-03 failed output validation because the model used a combined, unsupported citation. AD-04 was clean. |
| [`v2`](tuning/review_v2-labeled/) | gpt-4o-mini | 4/4 | 4 / 3 / 2 | Exact citation guidance resolved this run's AD-03 validation failure. AD-01 missed the answer-key APY-terms code because the prompt follows the supplied reference literally; AD-02 still missed the independent misleading-claims code. AD-03 treated a payment as a rate, and AD-04 incorrectly said its existing APY label and FDIC statement were absent. This is applicability and whole-document reading failure. |
| [`v3`](tuning/review_v3-labeled/) | gpt-4o-mini | 3/4 | 3 / 1 / 2 | The payment/rate and whole-document guidance left AD-04 clean, but AD-02 falsely reported an FDIC statement missing despite acknowledging it in fine print, and missed the misleading-claims code. AD-01 retained the answer-key/reference discrepancy. AD-03 again failed citation validation. |
| [`v4`](tuning/review_v4-labeled/) | gpt-4o-mini | 3/4 | 3 / 2 / 2 | A shorter checklist and exact citation selection did not prevent AD-02's FDIC false positive, its missing misleading-claims finding, AD-04's false missing-fees disclosure, or AD-03's citation-validation failure. AD-01 retained the reference/answer-key discrepancy. |
| [`v4 model comparison`](tuning/review_v4-gpt-4.1-mini/) | gpt-4.1-mini snapshot | 4/4 | 5 / 0 / 1 | User approved a model comparison. AD-04 remained clean and AD-03 validated; AD-02 still missed the misleading-claims code. AD-01's APY-terms match inferred an APY despite the reference-based instruction, and the suggestion relabeled an unverified rate. |
| [`v5`](tuning/review_v5-gpt-4.1-mini/) | gpt-4.1-mini snapshot | 4/4 | 5 / 0 / 1 | Stronger general instructions retained complete coverage and a clean AD-04 but did not resolve AD-01's unsupported APY inference or AD-02's separate misleading-claims omission. V5 was frozen with those limitations, not because they were solved. |

Generalizable mitigations attempted were separate product/channel applicability
checks, reading the entire advertisement including fine print, separating payment
amounts from rates, evaluating headline contradictions separately, selecting
exact citations from the supplied allowlist, and avoiding unverified financial
terms. These do not guarantee model compliance. Output validation correctly
rejected unsupported citations and non-verbatim evidence rather than treating
failed reviews as clean.

## Measured latency and usage; estimated cost

The original twelve-ad run measured **45.754 s** wall time, with per-review
median **3.3225 s** and nearest-rank p95 **10.683 s**, including the failed
attempt. The retry measured **3.002 s** review time. Individual timings and
token counts are recorded in the corresponding execution files.

The twelve-ad run reported **51,496 input** and **1,975 output** tokens; the
retry reported **4,282 input** and **112 output** tokens. Using OpenAI's
[published standard pricing](https://developers.openai.com/api/docs/pricing)
accessed 2026-12-03, the estimate is **$0.023758** for the first run and
**$0.001892** for the retry, or **$0.025650** combined. The calculation uses
`gpt-4.1-mini` input $0.40 and output $1.60 per million tokens, with all input
charged at the uncached rate. This is an estimate, not a measured invoice;
cached-token discounts, taxes, and any unreported retry billing are excluded.

Across all tuning, final, and retry attempts, reported-token cost is estimated
at **$0.053236**, including the earlier `gpt-4o-mini` runs at $0.15 input and
$0.60 output per million tokens. Actual charges may differ.
