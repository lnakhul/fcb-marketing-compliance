# Design note

## Architecture and rationale

This is a modular monolith for synthetic bank-marketing pre-review, not an
autonomous compliance approval system. A React/TypeScript interface talks to
FastAPI resource endpoints. HTTP validation and mocked identity feed a workflow
service that enforces role permissions and state transitions. SQLite
repositories persist domain records and audit events. A separate review engine
normalizes text and metadata, constructs a grounded prompt, calls a typed
provider interface, and validates the result. The offline evaluator invokes the
same engine and alone accesses the answer key.

The official OpenAI SDK supplies structured-output inference behind that
provider boundary; a deterministic fake is used in automated tests. The
application defaults to `gpt-4o-mini`, while the recorded evaluation explicitly
uses `gpt-4.1-mini-2025-04-14` after a labeled comparison. The latter completed
the four labeled reviews and kept the clean example clean, but still produced
an unsupported APY inference and missed a separate misleading-claims issue.
OpenAI marks the selected snapshot deprecated; this is a prototype evaluation
choice, not a production model recommendation. A model snapshot and prompt hash
support attribution, not deterministic results.

## Regulatory grounding and validation

The small supplied reference and issue taxonomy are loaded and validated, then
included in full with each request; their SHA-256 hashes are recorded. The
prompt separates instructions from untrusted advertisement content, asks the
model to assess applicability and permits zero findings. Local validation
enforces the output shape, supported issue code and citation, severity and
confidence ranges, and exact evidence quotation. Duplicate issue codes are
consolidated while raw output is retained. A missing-disclosure quotation can
be null.

These controls do **not** prove regulatory applicability, the existence or
absence of a disclosure, the truth of a claim, the correctness of a suggested
fix, or resistance to prompt injection. Confidence is not calibrated. Low
confidence is visible, and every finding remains subject to human judgment.

## Workflow, history, and audit

Marketing creates a submission and immutable first version in `SUBMITTED`;
the AI request runs outside the database write transaction. Only a successful
validated review moves the submission to `AI_REVIEWED`. Marketing can respond,
revise into a new version and trigger re-review, or forward to Compliance once
the latest review and high-severity gates are satisfied. Acceptance is not
proof of correction: an accepted high finding must be linked to a changed
version successfully reviewed without the same issue code, or be disputed with
a reason. Responses do not automatically carry over to new findings.

`PENDING_COMPLIANCE` permits Compliance to approve, return with comments, or
reject. Returned submissions can be revised and resubmitted; approved and
rejected states are terminal. Feedback is retained separately from AI findings.
Optimistic revisions reject stale writes; idempotency keys protect submission
replays, and a review reservation prevents duplicate concurrent processing.

Versions, findings, responses, decisions, and feedback retain their historical
links. Relevant mutations and audit events commit atomically; SQLite triggers
prevent audit updates and deletes through the application database. The audit
captures actors, actions, versions, timestamps, and review provenance. Local
SQLite is not tamper-proof; deterministic text diffs do not require an LLM.

## Failure modes and operational detection

Provider errors, timeouts, rate limits, invalid model output, and invalid
knowledge are surfaced rather than presented as clean reviews. The workflow
preserves failed attempts and supports explicit retry. A process crash or
persistence failure after inference may leave a review permanently `RUNNING`;
there is no safe automatic recovery protocol. Production monitoring should
alert on aged runs, failed reviews, validation categories, latency, usage,
concurrency conflicts, and audit-write failures, with an investigated recovery
procedure. These proposed alerts and recovery controls are not implemented.

The recorded 12-ad run had one non-verbatim-evidence failure; an unchanged
retry succeeded. Its measured per-review median was 3.3225 seconds and
nearest-rank p95 was 10.683 seconds, including the failure. Reported token
usage implies an estimated $0.023758 for that run, or $0.025650 including the
retry, using published uncached token rates; the first run averaged about
$0.001980 per attempted review. This is not an invoice.
[evaluation/SUMMARY.md](evaluation/SUMMARY.md) provides the data and caveats.

## Change governance and alternatives

Regulatory updates should be reviewed and approved by Compliance, versioned,
validated at startup, and evaluated against controlled examples before rollout.
Hashes tie historical reviews to the sources actually used. This is a proposed
human governance process; automatic regulatory monitoring is not implemented.
Compliance feedback is stored for human analysis of false positives and misses;
an approved, separately evaluated prompt/model or reference update could use
that analysis. Feedback does not automatically train or change the model.

Complete-reference grounding avoids retrieval infrastructure for this small
corpus; vector search would add complexity without a demonstrated need. A
modular monolith and SQLite reduce setup and deployment overhead, at the cost of
limited concurrency and no tamper-evident audit. Mocked roles make the demo
accessible but are not security. The prototype deliberately excludes
autonomous approval, multi-agent orchestration, real authentication, and
external regulatory scraping.
