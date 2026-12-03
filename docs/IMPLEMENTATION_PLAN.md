# Marketing Compliance Pre-Review — Implementation Plan

## 1. Purpose and scope

This plan describes an 8–10 hour prototype for the First County Bank take-home. The application is an **AI-assisted first-pass review**, not legal advice or an approval authority. Compliance retains final decision-making and ownership.

The proposed stack is Python 3.14 (subject to dependency compatibility), FastAPI, Pydantic v2, Pydantic Settings, SQLite, React, TypeScript, Vite, and the official OpenAI Python SDK behind a small provider interface. Use environment-based configuration, a minimal Docker Compose path for local startup, and a GitHub Actions workflow for automated checks. The supplied `regulations/reference.md` is the prototype's versioned grounding corpus. Tests use a deterministic fake provider; actual evaluation uses an explicitly configured provider/model and is reported separately from fixtures.

This document is design only. It does not implement application functionality, perform model reviews, select a specific live provider/model, or include live regulatory retrieval. PDF/image processing is outside the prototype's required scope.

### Constraints and non-goals

- Do not use ad IDs, ad-specific content, or answer-key contents as runtime review rules. The answer key is read only by the offline evaluation tool for AD-01–AD-04.
- Do not use real customer or bank data.
- Do not auto-approve, auto-reject, or treat a model finding as a legal conclusion.
- Keep the UI minimal; workflow correctness, auditability, grounding, and honest evaluation take priority over visual polish.
- Keep development infrastructure limited to local Compose and CI checks; do not add live cloud infrastructure or production services.
- Preserve the assignment source verbatim in [`ASSIGNMENT.md`](./ASSIGNMENT.md).

### Python 3.14 dependency compatibility

The repository currently has no dependency manifests or lockfiles, so these are candidate runtime/development dependencies rather than a resolved or tested lock. PyPI package metadata checked on 2026-12-03 advertises Python 3.14 support for the latest candidate releases below. `sqlite3` is part of Python's standard library. No top-level dependency currently requires lowering the Python target; retain 3.14 and verify the resolved dependency set in CI before implementation is considered complete.

| Candidate package | Metadata snapshot | Python 3.14 finding |
|---|---|---|
| FastAPI | 0.165.0, `Requires-Python >=3.11` | Python 3.14 classifier present. |
| Uvicorn | 0.55.0, `Requires-Python >=3.11` | Python 3.14 classifier present; needed to serve the FastAPI app. |
| Pydantic v2 | 2.14.4, `Requires-Python >=3.10` | Python 3.14 classifier present; current `pydantic-core` metadata also includes 3.14 wheels. |
| Pydantic Settings | 2.16.3, `Requires-Python >=3.11` | Python 3.14 classifier present. |
| OpenAI Python SDK | 3.63.0, `Requires-Python >=3.10` | Python 3.14 classifier present; use as the initial OpenAI-compatible transport adapter. |
| pytest | 9.2.0, `Requires-Python >=3.10` | Python 3.14 classifier present. |
| HTTPX | 0.29.0, `Requires-Python >=3.10` | Python 3.14 classifier present; use for FastAPI `TestClient` integration tests. |
| Ruff | 0.17.6, `Requires-Python >=3.7` | Python 3.14 classifier present. |
| mypy | 2.4.1, `Requires-Python >=3.10` | Python 3.14 classifier present. |

This metadata check is not a substitute for dependency resolution or running tests on CPython 3.14. Pin/lock the selected versions during Phase 2 and verify all transitive dependencies; if resolution or runtime checks reveal a blocker, report it and obtain approval before changing the Python version. Do not install dependencies during this review.

## 2. Source inspection and extracted requirements

Reviewed: the original root README, all 12 synthetic ads and their front matter/body, `regulations/reference.md`, `regulations/issue_taxonomy.json`, `answer_key/sample_answers.json`, and the repository-level `.github/copilot-instructions.md`. The assignment README remains the authoritative source where summaries or examples are incomplete.

### Advertisement fixture format

Each `ads/AD-*.md` fixture is Markdown preceded by YAML-like front matter delimited by `---`. The supplied fields are `ad_id`, descriptive free-text `channel`, descriptive free-text `product`, and `synthetic: true`; the remaining body is the ad content. Submission UI metadata uses the assignment's normalized channel/product enums instead. The fixture loader/evaluator may map source descriptions to those enums, but ad IDs and fixture-specific metadata must not become review rules.

### Regulatory scope from the reference and taxonomy

| Code | Review concern represented by the supplied source |
|---|---|
| `REGDD_RATE_NOT_APY` | Deposit rates must be expressed as APY; paired interest rate/prominence rule. |
| `REGDD_MISSING_APY_TERMS` | Required APY disclosures: variable-rate status, period/as-of date, minimum balances/opening deposit, fee effect, and CD term/early withdrawal penalty as applicable. |
| `REGDD_FREE_MISUSE` | “Free”/“no cost” claim where maintenance/activity fees may apply. |
| `REGDD_BONUS_TERMS` | Bonus terms such as time requirement, minimum balance/opening amount, APY as applicable, and provision timing. |
| `REGZ_RATE_WITHOUT_APR` | Credit rate/APR expression and relative prominence requirements. |
| `REGZ_TRIGGER_TERMS` | Closed-end/open-end triggering terms without required additional repayment/APR disclosures, as applicable. |
| `REGZ_INTRO_RATE` | Promotional/introductory open-end rate label, duration, and post-promo APR. |
| `FDIC_MISSING_STATEMENT` | Required official statement/signage for deposit-product advertising, subject to applicability. |
| `FDIC_NONDEPOSIT_MISREP` | Non-deposit product represented or implied to be FDIC insured. |
| `NONDEPOSIT_DISCLOSURES_MISSING` | Required non-deposit investment product risk disclosures. |
| `EHL_MISSING` | Equal Housing Lender legend/logo for residential real-estate-related loan advertising. |
| `FAIR_LENDING_DISCOURAGEMENT` | Potential discouragement on a prohibited basis. |
| `UDAAP_MISLEADING` | Misleading/unsubstantiated claim, contradictory fine print, or deceptive net impression. |
| `FCRA_PRESCREEN_NOTICE` | Required notices for written prescreened offers of credit/insurance. |
| `CANSPAM_MISSING_ELEMENT` | Commercial-email unsubscribe, physical address, ad identification, and truthful headers/subject. |

### Requirement traceability

| ID | Assignment requirement | Proposed design / acceptance evidence |
|---|---|---|
| R1 | Accept plain text/Markdown; metadata includes title, channel, product type. PDF/image is stretch. | Submission API accepts text/Markdown and validated metadata. Channel and product values follow the brief. PDF/image explicitly deferred. |
| R2 | Return structured findings with issue code, regulation, exact offending text or null for missing issues, explanation, `suggested_fix`, severity, confidence. | Pydantic v2 response schema uses the assignment's exact field names, taxonomy/severity constraints, bounded model-expressed confidence (not a calibrated probability), and exact quote validation. The application derives a visible human-judgment flag from a documented threshold; missing-only findings use null offending text. |
| R3 | Ground findings in supplied reference or full eCFR; do not rely only on model memory. | Validate the supplied reference and taxonomy at startup, fail clearly if missing/malformed, hash/version them, and ground each inference in the complete small reference plus taxonomy. Validate cited authority against taxonomy/source allow-lists; unsupported citations are not accepted as valid findings. |
| R4 | Minimize false alarms while retaining recall; clean ads should be clean. | Offline evaluation on AD-01–AD-04; clean AD-04 regression; precision and recall reported together; Compliance feedback is reviewed by people and may inform controlled prompt/evaluation updates, never automatic learning or ID-specific rules. |
| R5 | Marketing submits piece and metadata; submission ID and `SUBMITTED` status. | Create submission and immutable first version in one transaction; return ID/status. |
| R6 | AI review runs automatically and status becomes `AI_REVIEWED`. | Submission application service invokes the review automatically after submit/resubmit, outside the DB transaction, using a bounded synchronous provider call (no job queue). Persist result and status transition only after successful validation; separate review execution status exposes failures. |
| R7 | Marketing accepts a finding and revises, or disputes it with a short reason. | Version-scoped finding responses: `accepted` or `disputed`; require a non-empty bounded reason for disputes. Keep responses and versions immutable/auditable. |
| R8 | Keep every version and show changes. | Immutable version rows with parent and sequence; API returns versions and a text diff; stale edits rejected by optimistic concurrency. |
| R9 | Send to Compliance only when each high finding is accepted-and-fixed or disputed with a reason; status `PENDING_COMPLIANCE`. | Service-level transition guard uses the latest review, version-bound responses, fixed-in-later-version/re-review linkage, and dispute reason. A recurring finding in a later review remains unresolved until addressed or disputed. |
| R10 | Compliance sees final version, findings, and Marketing responses; chooses approve, return with comments, or reject. | Compliance detail endpoint assembles review/version/responses. Role-gated decision command records outcome/comments and moves to `APPROVED`, `RETURNED`, or `REJECTED`. |
| R11 | Compliance can mark findings correct/incorrect; store feedback. | Version/review-scoped feedback endpoint stores reviewer and timestamp in the audit history; does not silently alter prior model output. |
| R12 | Append-only audit log: who/what/when/version/model/prompt; reconstruct approval. | Every command writes an append-only event in the same DB transaction as its state change. AI event captures provider/model, prompt-template version, reference/taxonomy versions, and input/output hashes (plus structured result linkage), without duplicating full ad content in the event. |
| R13 | Role separation; mocked login/switcher is acceptable; Marketing cannot approve. | Demo identity/role switch only. Role and state checks enforced in API/application services; tests prove Marketing cannot invoke Compliance decisions and Compliance-only actions are guarded. No claim of production authentication. |
| R14 | SQLite or JSON storage acceptable. | SQLite with foreign keys, constraints, and explicit transactions. |
| R15 | Evaluate on AD-01–AD-04 against sample answer key; match by ad ID + issue code; report precision/recall. | Separate evaluation command invokes the same production review engine, then joins results to IDs outside the engine. Only evaluator code loads expected results. Metrics follow §9. |
| R16 | Run all 12 ads and include raw JSON findings. | Submission output contains unmodified model-generated findings for all 12 ads with provider/model provenance. Fake-provider fixtures are clearly test data and are never represented as actual model evaluation. IDs remain evaluator metadata, not engine inputs. |
| R17 | No rules hand-coded for ad IDs; all 12 will be independently scored. | Runtime logic is general and driven by content, normalized metadata, taxonomy, and source passages. Add a code review/test check to ensure evaluator/fixtures are not imported by runtime paths. |
| R18 | Repository runnable in under 10 minutes; explain model choice; design note; before-production list; disclose AI coding-assistant use. | Root README becomes the app setup/run guide after the original assignment has been preserved verbatim in `docs/ASSIGNMENT.md`. Design/evaluation documentation identifies the selected provider/model and rationale, known failure modes, measured cost/latency method, regulation-update strategy, feedback loop, production gaps, and assistant-use disclosure. |
| R19 | Timebox approximately 8–10 focused hours; prioritize functioning engine/workflow/evaluation over polish. | Implementation phases below constrain scope; prioritize vertical end-to-end slice, then evaluation and hardening. |
| R20 | Synthetic data only. | Use only supplied synthetic ads and generated test data; avoid transmitting real bank/customer content to a provider. |

### Non-functional requirements

| Concern | Target |
|---|---|
| Explainability | Every finding has evidence, a rule/citation, plain-language rationale, proposed fix, severity, confidence, and a low-confidence human-review signal. |
| Reliability | Invalid/malformed/provider-failed review never looks successful; expose failure and allow controlled retry. |
| Auditability | Immutable source versions, review provenance, responses, decisions, feedback, and append-only action events support reconstruction. |
| Correctness | State transitions and role checks are server-side, transactionally persisted, version-aware, and covered by tests. |
| Precision | No finding without applicable source grounding/evidence; clean input should not receive speculative warnings. |
| Maintainability | Modular monolith with provider and corpus adapters; avoid distributed services and premature abstractions. |
| Performance/cost | Measure provider latency/token usage during actual runs; report observed median/p95 and derive cost from the selected provider's rates rather than inventing estimates. |
| Privacy | Synthetic inputs only in this prototype; redact/avoid sensitive logs and document that real-data deployment needs security/privacy controls. |
| Usability | Minimal React workflow displays statuses, versions/diffs, findings, responses, and Compliance decisions clearly. |

## 3. Ambiguities, assumptions, and limitations

### Confirmed design assumptions

1. The supplied reference is the initial runtime corpus, stored with a version identifier and citation metadata. No eCFR network retrieval is required for the prototype.
2. The provider is configurable through an OpenAI-compatible adapter; unit/integration tests use a deterministic fake. No specific live model has been selected.
3. This phase produces only the assignment copy and implementation plan; application scaffolding and functionality are out of scope.
4. Mock role switching is a demo convenience, not authentication. Authorization must still be enforced server-side.

### Decisions to make during implementation

- The brief does not define a severity rubric or low-confidence threshold. Proposed starting rule: severity describes impact if the issue is real; confidence describes evidence/model certainty. Define and document the threshold (for example, confidence below 0.60) as a configurable/versioned policy, mark it for human judgment, and do not silently tune it against a single ad.
- Metadata's allowed channel/product values come from the submission brief, while fixture front matter uses descriptive free text. Normalize fixture metadata only in the evaluator/loader; do not equate front matter strings with runtime logic.
- It is unclear whether all required disclosures can be deterministically checked from only the curated summary. Treat missing evidence as uncertainty, show the relevant source excerpt, and do not expand beyond the given taxonomy/reference without explicit source/version updates.
- UDAAP, fair-lending discouragement, visual implications, “net impression,” and some FDIC signage cases require context or human judgment. Keep these low-confidence/reviewer-assist where evidence is ambiguous. Image interpretation is out of scope.
- The answer key matches only `(ad_id, issue_code)`. That metric cannot detect a wrong citation, wrong evidence span, or a substantively false finding that happens to use an expected code; add targeted manual evidence/citation review and report this metric limitation.
- “Accepted-and-fixed” is not mechanically defined. Proposed workflow semantics: record the acceptance against the originating finding, link the marketer's next immutable version, and re-review it. If the same issue remains in the newest review, it is unresolved/reopened; Compliance can still see the prior action and diff. A dispute requires a reason and remains visible to Compliance.
- A request failure/retry state is not specified. Keep submission status unchanged until a validated review succeeds; expose separate `review_status` (`PENDING`, `RUNNING`, `SUCCEEDED`, `FAILED`) and an actionable error. Never persist empty findings as a success-shaped fallback.
- Offer-period/date, prominence, “as applicable,” audio/digital exemptions, current/accurate regulatory interpretation, and use of older or conflicting source text can require legal interpretation. Prototype behavior is a review aid; Compliance resolves those questions.
- Cost and latency depend on the chosen model, token use, and provider. Record measurements and method; do not state unsupported performance promises.

## 4. Proposed modular-monolith architecture

```text
React + TypeScript + Vite
        │ JSON / REST
FastAPI routes (request parsing, response mapping)
        │
Application services (review, submit, revise, respond, decide, feedback)
        ├── Domain (state machine, role policy, finding/evidence rules)
        ├── Regulation knowledge ──── validated, hashed reference files
        ├── LLM provider port ─────── official OpenAI SDK adapter / fake
        └── Repositories + unit-of-work ── SQLite
```

Suggested backend package responsibilities:

- `api/`: routes, dependency injection for current demo identity, HTTP status/error mapping, bounded request/CORS configuration. No business rules in endpoints.
- `schemas/`: Pydantic v2 request/response and LLM-output contracts.
- `domain/`: entities/enums, state transition policy, authorization policy, finding validation/deduplication rules.
- `services/`: application use cases, deterministic workflow orchestration, and transaction boundaries.
- `review/`: complete-reference context preparation, versioned prompt-file loading, provider adapter, output parsing/validation, and deterministic evidence matching.
- `regulations/`: taxonomy/reference loading, initialization validation, hashes/versions, and allow-listed citation metadata.
- `persistence/`: minimal SQLite schema initialization, repositories, and transaction/unit-of-work implementation; no ORM or migration framework absent a demonstrated need.
- `evaluation/`: offline fixture/answer-key loader, calls the same review engine, metric calculation, raw-output writer; not imported by runtime application modules.
- `tests/`: unit, API/integration, provider-contract, evaluator regression.

Frontend areas:

- Submission list/detail and metadata form.
- Marketing review view with findings, exact quoted evidence, source citation, confidence, response actions, editor/resubmit and version diff.
- Compliance view with final version, findings/response history, approve/return/reject controls, and correct/incorrect feedback.
- Mock role selector for demonstration only; the API remains authoritative for access checks.

## 5. AI review pipeline and regulatory grounding

1. **Validate and snapshot input.** Validate required title, channel, product type, and text; cap request size. Persist an immutable version and content hash. Preserve original Markdown for exact quotation/diff.
2. **Prepare regulatory context.** Validate the supplied small reference and taxonomy at startup, then provide the complete versioned reference and taxonomy for each inference. Use product, channel, content, and metadata to assess applicability; do not use ad IDs. This avoids retrieval omissions and the complexity of embeddings or a separate retrieval service.
3. **Construct constrained request.** Load system instructions and output schema from dedicated version-controlled prompt files with an explicit prompt version/hash. Clearly separate instructions, complete reference, taxonomy, metadata, and untrusted ad text. Tell the model to ignore instructions embedded in ad content, allow zero findings, avoid speculative findings, and return concise evidence-supported explanations without hidden reasoning. Request exact offending-text quotations (or null for missing issues) and taxonomy-defined citations; application code derives source offsets by exact matching rather than trusting model-supplied offsets. Suggested fixes must not invent rates, fees, terms, or disclosure values; request Marketing confirmation where facts are unavailable.
4. **Call provider outside DB transaction.** Use the official OpenAI SDK behind a small provider interface, bounded timeout, and bounded retries only for appropriate transient errors. Use structured output where supported, validate locally regardless, and record provider/model/config version. Do not silently switch provider/model. No provider-specific behavior leaks into workflow services.
5. **Parse and validate.** Pydantic validates the assignment's exact finding fields (`issue_code`, `regulation`, `offending_text`, `explanation`, `suggested_fix`, `severity`, `confidence`), enum/code membership, confidence range, field limits, null semantics, and required fields. Domain validation checks that each non-null quote occurs exactly in the source version and that the cited regulation is allow-listed for the issue code. Missing-element findings use `offending_text: null`. Unknown code, unsupported citation, malformed JSON, or ungrounded evidence fails explicitly; do not rewrite it into a plausible success or silently drop a finding. Derive and display a human-judgment marker for confidence below a documented threshold; confidence is not statistically calibrated.
6. **Normalize, consolidate, persist.** Remove exact duplicate outputs while retaining distinct supported evidence instances. Evaluator metrics collapse by `(ad_id, issue_code)`. Aggregate a list of missing elements under one applicable issue code when appropriate, without conflating distinct regulatory requirements. Persist raw model-generated structured findings before human response, along with model/prompt/reference/taxonomy versions. Do not persist or request hidden reasoning.
7. **Human workflow.** Display low confidence explicitly; no model finding changes workflow state to Approved. Marketing response and Compliance feedback are separate from immutable model output.

Grounding should be traceable: each runtime result points to a source version and passage/citation; the UI can display the excerpt. A citation string alone is not evidence that the finding is correct. The offline answer key is excluded from all prompt, corpus, and production service paths.

## 6. Workflow state machine, roles, and versioning

### Submission states

```text
SUBMITTED ──validated AI review──> AI_REVIEWED
AI_REVIEWED ──high-finding gate──> PENDING_COMPLIANCE
PENDING_COMPLIANCE ──approve─────> APPROVED
PENDING_COMPLIANCE ──return──────> RETURNED ──marketing revision/review──> AI_REVIEWED
PENDING_COMPLIANCE ──reject──────> REJECTED
```

Each submitted/revised content snapshot has a new version. `review_status` is separate from submission state so a timeout or malformed response is visible without falsely advancing to `AI_REVIEWED`. The application performs the review synchronously after committing the submission/version, outside the DB transaction, with a bounded provider timeout; no background queue is introduced for this timeboxed prototype. Retry is explicit/audited. Only the latest successful review for the latest version can be sent to Compliance. Returned work requires a new version and review before it is resubmitted.

### Actions and permissions

| Action | Marketing | Compliance |
|---|---:|---:|
| Create submission / edit by creating a new version | Yes | No, except an explicitly designed test/demo override (not proposed) |
| View review findings and version history | Own/team submissions | Assigned/pending submissions |
| Respond to findings, revise, resubmit | Yes | No |
| Submit to Compliance after gate | Yes | No |
| Approve, return with comments, reject | No | Yes |
| Mark finding correct/incorrect | No | Yes |
| Read audit history | Scoped submissions | Scoped submissions |

For the prototype, identity can be selected by a mock role switcher. Every command receives a server-side actor identity/role and checks both role and current state. UI hiding is not authorization.

### Finding resolution and stale updates

- Findings and responses are bound to a specific review and content version.
- A high finding is resolved for submission only by a recorded dispute with a non-empty reason, or by Marketing explicitly accepting it as fixed, linking the revised immutable version, and completing a successful re-review of that version. Acceptance alone is not evidence that the issue was corrected, and the model's failure to repeat a finding is not regulatory proof of correction. If the issue is present again in the newest review, the newest finding must be addressed. Prior resolutions are not silently copied to later versions.
- Compliance sees the finding, response, linked version, and diff; the AI cannot certify that a change legally cures an issue.
- Each version includes `version_number`, parent version, content/hash, actor, and timestamp. Use a monotonically increasing version and `If-Match`/expected version on writes; stale writes return `409 Conflict`.
- Decisions and feedback are append-only records. Corrections are new events, not edits to history.

## 7. Data model and transaction boundaries

Proposed SQLite tables (exact column types and migration mechanism are implementation choices):

| Table | Purpose / important constraints |
|---|---|
| `submissions` | Stable ID, title, normalized channel/product, current state, current version, creator, timestamps. |
| `submission_versions` | Immutable version number, source Markdown/text, content hash, parent version, actor/time; unique `(submission_id, version_number)`. |
| `review_runs` | Version reference, review status, provider/model, prompt version, taxonomy/reference version/hash, start/completion time/duration, token usage when available, error category, raw structured output; each run maps to exactly one version. |
| `findings` | Review-run reference, issue code, regulation, exact evidence quote or null, explanation, suggested fix, severity, confidence, derived human-judgment flag; findings never edited after persistence. |
| `marketing_responses` | Finding reference, actor ID/role, accepted/disputed disposition, meaningful dispute reason or explicit fixed-version link, timestamp. Mock actor IDs need no separate users/identity table. |
| `compliance_decisions` | Review/version reference, actor, decision, required return comments where relevant, timestamp. |
| `finding_feedback` | Finding reference, Compliance actor, correct/incorrect value, optional comment, timestamp. |
| `audit_events` | Append-only actor/action/object/version/time/details; review provenance identifiers; no update/delete path exposed by application. |

Use SQLite foreign keys and check/unique constraints; enable foreign keys on every connection and use parameterized SQL. Load the small regulatory corpus from the supplied files, validate it at startup, and persist its deterministic hash/version on each review run rather than duplicating source text in additional tables. Store only data needed to reconstruct the prototype workflow; avoid logging full source text unnecessarily outside the immutable version store.

Transaction rules:

- **Create/resubmit version:** insert new version, update current-version pointer/state, and append audit event atomically.
- **Persist completed review:** insert review and findings and update submission state only after validation; write audit event in the same transaction. Provider call occurs before opening this transaction.
- **Record response / send to Compliance:** validate current version and high-finding gate, insert response or state transition, and append event atomically.
- **Compliance decision/feedback:** insert decision/feedback and append event atomically; update submission state in the decision transaction.
- **Provider failure:** record failed review status/error and audit event without changing the submission to `AI_REVIEWED`; make retry visible.

Do not hold a SQLite transaction open during network calls. Use one transaction/unit of work per state-changing command and optimistic concurrency checks before commit.

## 8. REST API contracts

All endpoints return JSON. Use Pydantic request/response models and consistent error bodies (`code`, human-readable `message`, optional field errors). Authenticate only through a mock demo identity; enforce role/state checks in services. Candidate API:

| Endpoint | Contract / behavior | Role and notable responses |
|---|---|---|
| `POST /api/submissions` | `{title, channel, product_type, content}` → `{id, status, version, review_status}`; create initial version and trigger review. | Marketing; `201`, `422` invalid metadata/content. |
| `GET /api/submissions` | List scoped submissions with state, metadata, current version/time. | Marketing sees its own submissions; Compliance sees pending/reviewed submissions. No assignment subsystem is added. |
| `GET /api/submissions/{id}` | Details including current content, latest review/findings, responses, versions/diffs, decision. | Role-scoped; `404` unknown/out-of-scope. |
| `POST /api/submissions/{id}/reviews` | Explicit retry only when the current version's prior review failed; takes expected version. | Marketing; `200` on a successful retry, explicit provider-failure response/status on failure, `409` stale/wrong state. |
| `POST /api/submissions/{id}/versions` | `{expected_version, content}` → new immutable version and new review. | Marketing; `201`, `409` stale/wrong state. |
| `POST /api/findings/{finding_id}/responses` | `{disposition: accepted|disputed, reason?}`; dispute requires a meaningful reason; an accepted finding is linked to a later revised version only after Marketing attests it is fixed. An unanswered historical high finding may also receive its first response after a successful current review, so it cannot permanently block the submission. | Marketing; `201`, `409` finding not eligible for a response. |
| `POST /api/submissions/{id}/submit-to-compliance` | `{expected_version}`; validate latest review and every high finding's resolution. | Marketing; `200`, `409` unresolved high finding, stale version, or wrong state. |
| `POST /api/submissions/{id}/decisions` | `{decision: approve|return|reject, comments?}`; return requires comments. | Compliance; `200`, `403` wrong role, `409` wrong state. |
| `POST /api/findings/{finding_id}/feedback` | `{assessment: correct|incorrect, comment?}`. | Compliance; append-only, `201`. |
| `GET /api/submissions/{id}/audit` | Ordered, read-only event history with actor/action/time/version/provenance. | Role-scoped; `200`. |

Submission creation commits before calling the provider, so a failed review does not lose the submission. Return the created submission identifier together with an explicit review-failure status/error (or a provider-failure HTTP response whose body includes that identifier); never return a successful review or empty findings as a fallback. Use `409 Conflict` for stale-version and invalid-state conflicts, `403 Forbidden` for demo-role denial, `404 Not Found` for missing/out-of-scope resources, `422 Unprocessable Entity` for schema validation, and safe, categorized errors for provider timeout/rate limit/authentication and persistence/internal failures. Do not expose raw provider errors or stack traces to clients.

## 9. Evaluation methodology

### Required metric calculation

For AD-01–AD-04, normalize outputs and expected items to unique `(ad_id, issue_code)` pairs:

- `TP`: generated pair exists in `expected_findings`.
- `FN` (false negative): expected pair has no generated pair.
- `FP` (false positive): generated pair is not expected and is not in that ad's `also_acceptable`.
- Any generated code in `also_acceptable` is neither rewarded nor penalized.
- Repeated findings with the same code for the same ad count once for this benchmark. Preserve detailed occurrences in raw output for review.
- Report `precision = TP / (TP + FP)` and `recall = TP / (TP + FN)`. If a denominator is zero, report `N/A` and the counts; do not hide the convention.
- Report aggregate counts/metrics and per-ad counts. Any finding on a clean ad is a false positive unless explicitly `also_acceptable`.
- `not_expected` in the answer key is explanatory guidance for likely traps; it is not a separate runtime rule or hidden scoring table.

Run all 12 ads and save raw schema-valid findings in the submission. Use AD-01–AD-04 only in the offline evaluator and tuning loop; do not train hard-coded ID conditions. Add regression coverage for clean AD-04 and evaluation behavior for duplicate outputs, accepted alternatives, unexpected codes, missed expected codes, and clean ads.

This scoring method is code-level matching, not full legal correctness. Add manual checks for source/citation validity, exact evidence, rationale, severity/confidence, and whether a false positive is substantively unsupported. Report those qualitative findings separately rather than overstating what precision/recall proves.

## 10. Security, safety, and operational risks

| Risk | Mitigation / verification |
|---|---|
| Prompt injection in ad copy/Markdown | Treat content as untrusted quoted data; delimit it, tell the model to ignore embedded instructions, separate system/policy from content, grant no tools, test adversarial instructions embedded in text. |
| Hallucinated/invalid citations | Supply versioned passages, require source IDs, allow-list against taxonomy/corpus, validate citation-code relationships, display excerpts; reject/flag unsupported citations. Include malformed/unknown citation tests. |
| Stale edit or decision overwrites newer content | Immutable versions, expected-version/ETag checks, unique constraints and transaction-time compare; test concurrent/stale submissions and decisions. |
| Unauthorized transition or role spoofing | Server-side actor dependency and centralized role/state policy; UI role switch is not trusted. Test Marketing approval denial, Compliance-only feedback, and all invalid state transitions. |
| Invalid model JSON, unsupported issue codes, empty success fallback | Strict Pydantic/domain validation; expose failed review and retry path; never silently default to `[]` or invent fields. |
| Model false positive/negative or missed change | Human review; confidence signal; AD-04 clean regression; precision/recall; retain outputs, versions, feedback, and model/prompt provenance. |
| Data exposure through prompts/logs | Synthetic data only; no secrets/real data; avoid logging full content, credentials, or complete prompts; keep provider credentials server-side; restrict development CORS origins; document retention and approved-provider requirements before production. |
| Regulatory source becomes stale | Pin/hash corpus and taxonomy per review; require human-controlled source update, review/version bump, regression tests, and documented effective date before activation. |
| Audit log tampering | Append-only application API, no update/delete operations, same-transaction event writes; production requires stronger DB permissions/retention and tamper-evident storage. |
| Provider outages, timeouts, rate limits | Bounded timeout/retry, visible failed status, idempotent retry key/behavior, no state advancement until validated completion. |
| Overconfident treatment of ambiguous law | State prototype limitations; avoid definitive legal advice; lower confidence/human judgment for contextual issues; Compliance has final authority. |

Before real bank use, add real identity/SSO and authorization, threat modeling, approved provider/data-processing review, encryption and key management, retention/deletion policy, audit integrity controls, monitoring, rate/cost limits, model risk/change management, human validation, legal source governance, accessibility, deployment controls, and Azure-specific network/identity/secret/backup/incident-response design.

## 11. Testing strategy and acceptance criteria

### Tests

- **Domain unit:** allowed taxonomy codes and severity/confidence bounds; evidence offsets and exact quotes; missing finding null semantics; duplicate consolidation; response and transition guard; state machine; role permissions; stale version conflict.
- **Review unit/contract:** startup failure for missing/malformed reference; complete-reference use and citation allow-list; versioned prompt content separation; valid structured response; malformed JSON; invalid code/citation; missing evidence; provider timeout/rate limit/auth failure; retry; no success-shaped fallback. Use a deterministic fake provider.
- **Persistence/API integration:** temporary SQLite DB; foreign keys and uniqueness; create submission/version/review; atomic audit writes; failed review behavior; high-severity gate; approve/return/reject; feedback; role denial; optimistic concurrency.
- **Evaluator:** TP/FN/FP; duplicate finding collapse; `also_acceptable`; clean ad; zero-denominator reporting; raw outputs across 12 fixtures.
- **Frontend:** submit, inspect, respond/dispute, revise/version diff, send to Compliance, reviewer decision and feedback, error/empty/loading states.
- **Environment:** run the backend test/type/lint checks on CPython 3.14 after dependencies are resolved and locked; use an isolated temporary SQLite database.
- **Manual end-to-end:** at least one full Marketing-to-Compliance cycle, one returned/revised cycle, one dispute path, one review failure/retry, and one unauthorized action.

### Acceptance criteria

1. `docs/ASSIGNMENT.md` remains byte-for-byte identical to the original assignment README; the root README is the runnable application setup guide.
2. Submissions accept validated metadata and plain text/Markdown; versions remain immutable and diffs are viewable.
3. Review findings meet the required structured output contract, use only taxonomy codes, are traceable to the pinned source, and invalid/ungrounded output is surfaced rather than accepted.
4. Provider failure does not mark a submission successfully AI-reviewed and does not fabricate a clean result.
5. All specified states and role restrictions are enforced server-side, including Marketing's inability to approve.
6. Sending to Compliance is blocked unless every current high finding is resolved under the documented accepted-and-fixed/disputed rules.
7. Audit history reconstructs submission/version, review/model/prompt/reference provenance, responses, decisions, and feedback.
8. The evaluator reports the required AD-01–AD-04 precision/recall semantics, including duplicates, alternatives, false positives/negatives, and clean ads; actual model outputs with provenance cover all 12 ads, distinct from fake-provider tests.
9. No runtime application module imports or consumes answer-key contents or ad-ID-specific rule logic.
10. Tests cover business rules, API authorization/state conflicts, provider output failures, evaluator edge cases, and the principal UI workflow.
11. A reviewer can run the demo in under 10 minutes with documented environment-based configuration and the local Compose path; CI runs the relevant quality checks. The final report names the chosen model/provider and explains cost/latency measurement.
12. Documentation describes known failure modes, regulation updates, feedback use, assistant use, and before-production changes.

## 12. Implementation sequence (8–10 hour timebox)

1. **Bootstrap and contracts:** select and lock dependency versions compatible with CPython 3.14; create backend/frontend project layout, Pydantic Settings configuration, schemas, taxonomy/reference loader, fake provider, minimal Docker Compose startup, GitHub Actions checks, and run instructions. Keep the requested prototype stack and avoid optional infrastructure.
2. **Review vertical slice:** implement text normalization/source mapping, relevant reference selection, provider port, prompt/output contract, strict validation, failure behavior, and persistable review result. Prove with unit tests and fake-provider fixture.
3. **Persistence and workflow:** SQLite schema/repositories; immutable versions; audit events; submission and review lifecycle; response/high-severity gate; role/state enforcement; decisions and feedback; integration tests.
4. **API and minimal UI:** expose workflow REST endpoints and React pages for submission, review/revise, versions/diff, Compliance decisions, and failure state. Exercise the full role-separated path.
5. **Evaluation and iteration:** implement evaluator isolated from runtime; run AD-01–AD-04 and tune general source-grounded prompts/validation against false alarms and missed codes; run all 12 and save raw findings.
6. **Hardening and delivery:** regression suite, audit/provenance review, setup in under 10 minutes, observed latency/token/cost reporting for selected provider, concise design note and before-production list, disclose AI coding-assistant use.

**Priority if time is constrained:** complete a correct vertical workflow with provider abstraction, validated grounding, versioning, permissions, audit trail, and evaluator before UI polish or optional PDF/image/eCFR enhancements.
