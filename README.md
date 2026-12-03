# First County Bank - Senior AI Application Engineer Take-Home

## Marketing Compliance Pre-Review Agent

### Background

First County Bank (FCB) is a community bank in Connecticut. Every marketing piece we publish (emails, social posts, web pages, flyers, radio scripts, mailers) has to meet federal advertising rules before it goes out. Today, Marketing drafts a piece and Compliance reviews it by hand. That review is slow, inconsistent, and turns into back-and-forth.

We want an AI-assisted **first-pass review** that catches common problems before a piece reaches Compliance. **Compliance keeps ownership and final approval.** The AI is an assistant, not the decision-maker.

Your job is to build a working prototype of that system.

---

### What to build

#### Part A — The review engine

A service that takes a marketing piece and returns a structured list of findings. For each finding, include:

| Field | Description |
|---|---|
| `issue_code` | One code from `regulations/issue_taxonomy.json` |
| `regulation` | The specific citation (e.g., `12 CFR 1030.8(c)`) |
| `offending_text` | The exact text in the piece that triggered the finding (or `null` if the issue is something *missing*) |
| `explanation` | Plain-English reason a marketer can understand |
| `suggested_fix` | Concrete revised wording or the element to add |
| `severity` | `high` / `medium` / `low` |
| `confidence` | 0.0–1.0. Low-confidence findings must be clearly marked for human judgment |

Requirements:

- Findings must be **grounded in the regulation reference** provided (or full text you retrieve from eCFR). Do not rely only on the model's memory.
- A clean piece should come back clean. **False alarms cost Compliance time**; we care about precision as well as recall.
- Input must support plain text / markdown. PDF or image input is a stretch goal.

#### Part B — The 3-step review workflow

Wrap the engine in a simple workflow application with three steps and two roles (**Marketing** and **Compliance**):

```
 ┌───────────────┐      ┌────────────────────────┐      ┌──────────────────────────┐
 │ 1. SUBMIT     │ ───▶ │ 2. AI PRE-REVIEW &     │ ───▶ │ 3. COMPLIANCE DECISION   │
 │   (Marketing) │      │    REVISE (Marketing)  │      │    (Compliance)          │
 └───────────────┘      └────────────────────────┘      └──────────────────────────┘
                              ▲          │                    │
                              └─revise &─┘                    │ Returned with comments
                                resubmit  ◀───────────────────┘
```

**Step 1 — Submit (Marketing)**
- Marketer uploads or pastes a piece, with metadata: title, channel (email / social / web / print / radio / mailer), product type (deposit / loan / mortgage / credit card / investment / general).
- The submission gets an ID and status `SUBMITTED`.

**Step 2 — AI Pre-Review & Revise (Marketing)**
- The engine runs automatically. Status becomes `AI_REVIEWED`.
- The marketer sees the findings and, for each one, either **accepts** it (and revises the piece) or **disputes** it with a short reason.
- The marketer can resubmit a revised version, which triggers a new AI review. Keep **every version** and show what changed between versions.
- The marketer can send the piece to Compliance only when every `high` severity finding is accepted-and-fixed or disputed with a reason. Status becomes `PENDING_COMPLIANCE`.

**Step 3 — Compliance Decision (Compliance)**
- The Compliance reviewer sees the final version, the AI findings, and the marketer's responses side by side.
- The reviewer chooses one of: **Approve** (`APPROVED`), **Return with comments** (`RETURNED` → back to Step 2), or **Reject** (`REJECTED`).
- The reviewer can mark any AI finding as *correct* or *incorrect*. Store this feedback; it is how the system would improve over time.

**Across all steps**
- **Audit trail:** an append-only log of every action (who, what, when, which version, model and prompt version used). An examiner should be able to reconstruct exactly how a piece was approved.
- **Role separation:** a Marketing user cannot approve. Simple mocked login or a role switcher is fine. Do not build real authentication.
- **Storage:** SQLite or JSON files are fine.

The UI can be minimal (Streamlit, a simple React page, server-rendered HTML, or even a well-designed CLI). We are evaluating the workflow logic and design, not visual polish.

#### Part C — Evaluation

- Write an evaluation script that runs your engine over the ads in `ads/` and scores it against `answer_key/sample_answers.json` (ads AD-01 to AD-04).
- Report **recall** (planted issues caught) and **precision** (findings that are real), matched on `ad_id` + `issue_code`.
- Run your engine on **all 12 ads** and include the raw outputs in your submission. We hold the answer key for AD-05 to AD-12 and will score those ourselves.
- Use AD-01 to AD-04 to tune your approach. Please don't hand-code rules aimed at specific ad IDs; we'll be looking.

---

### What you're given

```
README.md                         ← this brief
regulations/reference.md          ← curated summary of the relevant rules, with citations
regulations/issue_taxonomy.json   ← the issue codes your findings must use
ads/AD-01.md … AD-12.md           ← 12 synthetic FCB marketing pieces
answer_key/sample_answers.json    ← expected findings for AD-01 to AD-04
```

All ads are **synthetic**. Rates, names and offers are made up. Some ads are clean; most contain one or more planted issues.

`reference.md` is a summary, not the law. You are welcome to pull full text from [eCFR](https://www.ecfr.gov) and use it in retrieval.

---

### Deliverables

1. **Code repository** (GitHub link or zip) with a README that lets us run it in under 10 minutes.
2. **Evaluation results:** precision/recall on AD-01 to AD-04, and raw JSON findings for all 12 ads.
3. **Design note (1–2 pages)** covering:
   - Architecture, and why you chose it
   - Workflow state model and audit trail design
   - Known failure modes and how you would detect them in production
   - Estimated cost and latency per review
   - How the system stays current when a regulation changes
   - How Compliance feedback from Step 3 would improve the system over time
4. **"Before production" list:** what you would change before real Compliance staff used this at a bank. Consider security, data handling, model risk management, and deployment on Azure.

### Ground rules

- **Time:** we expect about 8–10 hours of focused work. Prioritize. A solid engine, a working workflow and honest evaluation beat a polished UI.
- **LLM choice:** use any model or provider. Tell us which and why.
- **AI coding assistants:** allowed and encouraged. Tell us briefly how you used them.
- **No real data:** do not use real customer or bank data.
- **Questions:** email us. Asking good clarifying questions is part of the job.

### What happens next

A 60-minute session with our team: 10-minute demo, then a discussion of your design decisions, your evaluation results, and how the system would behave in some "what if" scenarios.

Good luck. We're looking forward to seeing how you think.

---

## Prototype: local development

The original assignment is preserved in [docs/ASSIGNMENT.md](docs/ASSIGNMENT.md).
The prototype provides a React workflow dashboard, SQLite persistence, an AI
review engine, a workflow REST API, and an offline evaluation runner. Real
authentication is not implemented.
Health means process liveness, not database, regulatory-source, or provider
readiness. Compliance remains responsible for final decisions.

### Prerequisites

- Python 3.12 or later (3.14 preferred) and [uv](https://docs.astral.sh/uv/)
- Node.js 24 and npm
- Docker and Docker Compose only if using the container option

Create a root `.env` to customize settings, or set environment variables prefixed
with `FCB_`; environment variables take precedence. Set `FCB_OPENAI_API_KEY` for
real reviews. `FCB_DATABASE_PATH` configures the SQLite file path relative to the
backend process working directory. The schema is initialized on the first workflow
API request; the health endpoint does not open the database. The frontend
development server proxies `/api` requests to `http://127.0.0.1:8000`; set
`FCB_API_PROXY_TARGET` in the frontend server environment to override the target.
Never put credentials in frontend environment variables or commit populated
`.env` files.

HTTP request bodies are limited to 2 MiB before parsing, including chunked
requests; larger requests receive a `413` response. Advertisement content is
also subject to the separate 100,000-character validation limit.

### Run without Docker

In one terminal:

```sh
cd backend
uv sync --locked
uv run --locked uvicorn app.main:create_app --factory --reload --host 127.0.0.1 --port 8000
```

In another terminal:

```sh
cd frontend
npm ci
npm run dev
```

Open <http://localhost:5173>. Backend liveness: <http://127.0.0.1:8000/api/health>.
The frontend proxy also exposes `/api/health`.

Use the demo role selector to switch between Marketing and Compliance. Marketing
can create submissions, respond to findings, revise content, retry failed
reviews, and send eligible submissions to Compliance. Compliance can record
feedback and make confirmed decisions. Both roles can inspect permitted version
and audit history. File uploads accept `.txt`, `.md`, and `.markdown`; content is
displayed as text rather than interpreted as HTML. AI findings and clean reviews
are not Compliance approval.

### Run with Docker Compose

```sh
docker compose up --build
```

Open <http://localhost:5173>. Compose binds the development ports to localhost
and mounts a persistent `sqlite_data` volume at `/data` in the backend container.
The configured database path is `/data/fcb.sqlite3`. Compose mounts the original `regulations/` directory
read-only at `/regulations`; standalone backend containers must mount the same
files there or set `FCB_REGULATIONS_PATH`. These development containers are not a
production deployment.

### AI review engine

The engine loads the original reference and taxonomy when constructed, validates
them, and records their SHA-256 hashes. It sends the complete sources and a
versioned prompt to the configured OpenAI-compatible provider. Set
`FCB_OPENAI_API_KEY` in the environment or an uncommitted `.env`; the default
model is `gpt-4o-mini`. Optional settings include `FCB_REVIEW_MODEL`,
`FCB_OPENAI_BASE_URL`, `FCB_REVIEW_TIMEOUT_SECONDS`, `FCB_REVIEW_MAX_RETRIES`,
`FCB_REVIEW_TEMPERATURE`, and `FCB_LOW_CONFIDENCE_THRESHOLD`; defaults and
validation are defined in `backend/app/config.py`. The selected
provider/model must support the requested strict JSON schema. Requests can incur
charges and transmit the supplied text; use only synthetic data and an approved
provider. The workflow invokes the engine automatically after creating a submission
or revision, outside the database transaction.

For example, from `backend/` with an API key configured:

```python
from app.config import get_settings
from app.review.advertisement import normalize_advertisement
from app.review.factory import create_review_engine

advertisement = normalize_advertisement(
    "Ask us about our checking account.",
    title="Synthetic example",
    channel="web",
    product_type="deposit",
)
result = create_review_engine(get_settings()).review_advertisement(advertisement)
print(result.status, result)
```

`SUCCEEDED` with no findings is not approval; `FAILED` includes a categorized
error and is never treated as a clean review. Invalid model output is retained in
the result for later audit/evaluation when available, not logged. Unexpected internal errors
propagate rather than becoming successful results. The engine is independent of
SQLite; the workflow persists completed reviews and audit events and calls the
provider outside a database transaction.

Markdown front matter is parsed as YAML, while the body retains its exact
formatting and evidence offsets refer to the original input. Conflicting or
unsupported metadata is rejected. Citations are constrained to the issue's
taxonomy citations supported by the reference; the reference's stated parent
section may support a more-specific taxonomy subsection. For example, the
taxonomy's `1026.16(b)` is not accepted because the reference does not cover it.
Duplicate issue codes are consolidated, with individual findings, quotations,
and explanations retained in the result and raw output. Confidence below
`FCB_LOW_CONFIDENCE_THRESHOLD` is marked for human judgment; it is not a
calibrated probability.

The model, not deterministic rules, assesses legal applicability and whether a
disclosure is missing. The prompt requires null evidence for missing disclosures,
but local validation cannot prove that classification, legal correctness, visual
prominence, link function, or substantiation. Prompt-injection defenses are not
guarantees. No live model evaluation, accuracy, cost, or latency has been
measured in this phase.

### SQLite persistence

To initialize the configured database explicitly from the backend directory:

```sh
uv run --locked python -c "from app.config import get_settings; from app.persistence.database import Database; Database(get_settings().database_path).initialize()"
```

`Database.transaction()` groups repository writes and their audit events in one
transaction; `Database.read()` provides read-only repository access. Do not make
an LLM or other network call inside a transaction. Submission revisions use an
optimistic revision counter, and versions and completed review results are
preserved. A review that finishes after a later version exists can be stored
against its original version after refreshing the submission revision, without
advancing its status. SQLite triggers prevent application-level audit modification,
but a local database is not tamper-proof. Repository methods do not implement
authorization or workflow transitions; the workflow service enforces them.

### Workflow API and mocked users

The API uses the `X-Demo-User` header with either `marketing` or `compliance`.
These fixed identities are **not authentication**: anyone who can reach the
prototype can impersonate either user. Do not expose it to untrusted networks or
use real data. The backend enforces role and state restrictions despite the mock.
Interactive API documentation is available at `/docs`.

For example, after configuring an API key and starting the backend:

```sh
curl -X POST http://127.0.0.1:8000/api/submissions \
  -H 'Content-Type: application/json' \
  -H 'X-Demo-User: marketing' \
  -H 'Idempotency-Key: demo-submission-1' \
  -d '{"title":"Synthetic offer","channel":"web","product_type":"deposit","content":"Ask us about checking."}'
```

Submission responses include the current `submission.revision`, version history,
reviews, findings, Marketing responses, and Compliance decisions and feedback.
Every subsequent write requires `expected_version` and `expected_revision` from
the latest response. A stale write returns `409`. Use a unique `Idempotency-Key`
for a submission attempt: replaying the same key and payload does not start
another review; a different payload or an in-progress review returns `409`.
Without a key, repeated creation requests create separate submissions.
After a successful original review, a replay returns the current submission
detail even if a later review failed. If the original review failed, a replay
returns that original failure; use the retry endpoint instead.

| Endpoint | Action |
|---|---|
| `POST /api/submissions` | Marketing submits and automatically starts a review. |
| `GET /api/submissions` and `GET /api/submissions/{id}` | List and inspect visible submissions. |
| `GET /api/submissions/{id}/versions` | Inspect immutable versions and their reviews. |
| `GET /api/submissions/{id}/versions/compare?from_version=1&to_version=2` | Deterministic text diff. |
| `POST /api/submissions/{id}/versions` | Marketing revises; include `content` and optional `fixed_finding_ids`. |
| `POST /api/submissions/{id}/reviews` | Marketing retries a failed current-version review. |
| `POST /api/findings/{id}/responses` | Marketing accepts or disputes; disputes need a reason. |
| `POST /api/submissions/{id}/submit-to-compliance` | Marketing forwards after the high-finding gate. |
| `POST /api/submissions/{id}/decisions` | Compliance approves, returns with comments, or rejects. |
| `POST /api/findings/{id}/feedback` | Compliance records correct/incorrect feedback, including on historical findings. |
| `GET /api/submissions/{id}/audit` | Read the append-only audit history. |

Acceptance alone does not establish a fix. To attest that an accepted finding
was fixed, include its ID in `fixed_finding_ids` while creating a changed
version. The linked version must have a successful review that does not repeat
that issue code. A dispute requires a meaningful reason. Historical high findings
must be disputed or explicitly linked to a successfully re-reviewed fix; findings
in a later review need their own responses. An unanswered historical high finding
can receive its first response after a successful current review. This is a workflow gate, **not legal
proof** that a problem has been corrected. Approved and rejected submissions
cannot transition or be revised; Compliance may still add feedback.

If inference fails after creation or revision, the response has a non-success
status and includes `submission_id`, `review_run_id`, and a safe failure category.
The failed run remains visible and the submission stays `SUBMITTED`; retrieve
its latest revision and use the explicit retry endpoint. Missing provider
configuration returns `503` before creating a submission. A process interruption
or a persistence failure after inference can leave a run marked `RUNNING`; this
prototype does not automatically expire or retry such runs, because doing so
could duplicate an inference request. Recovery requires operator investigation;
there is no supported automatic recovery mechanism.
Use Refresh to check the status of an ongoing review. If a submission request
loses its response, retrying unchanged in the same form reuses its idempotency
key; check the submission list before starting over to avoid duplicates.
Low-confidence flags use the threshold recorded when the review started; older
records without that metadata use the current configured threshold.

### Offline evaluation

The evaluator runs the same review engine; it alone reads
`answer_key/sample_answers.json`. Configure an OpenAI API key as described above.
These commands make real provider requests for synthetic advertisements and may
incur charges. Run from `backend/`; each output directory must **not already
exist**, so previous outputs are never overwritten.

Four labeled advertisements:

```sh
uv run --locked python -m evaluation --ad AD-01 --ad AD-02 --ad AD-03 --ad AD-04 --output-dir ../evaluation-labeled
```

All discovered advertisements (including the eight without available labels):

```sh
uv run --locked python -m evaluation --all --output-dir ../evaluation-all
```

`raw/<ad_id>.json` contains the unmodified model output for each successful
review. Invalid model output, when available, is preserved in `raw/<ad_id>.txt`.
`results/<ad_id>.json` records each review and its score or explicit failure.
`metrics.json` contains aggregate and per-ad results; `execution.json` contains
the provider, model, prompt, regulatory-source and advertisement hashes,
configuration, timestamps, durations, and per-review token usage when available.
Raw output is written
before scoring. A nonzero exit indicates failures; aggregate metrics then cover
only successful labeled reviews, with incomplete coverage explicitly reported.
Unlabeled advertisements are never scored.

Matching uses unique `(ad_id, issue_code)` pairs. Expected codes are true
positives, missing expected codes are false negatives, and unexpected codes are
false positives; `also_acceptable` codes are ignored. Duplicate codes count
once. A known clean advertisement remains clean only if it has no findings.
Precision is `TP/(TP+FP)`, recall is `TP/(TP+FN)`, and micro-F1 is
`2*TP/(2*TP+FP+FN)`. A zero denominator is reported as JSON `null` (undefined),
not as zero or perfect performance. Failed reviews are not scored as clean or as
missing findings. These code-level metrics do not establish legal correctness.
Fake-provider runs are labeled `test_fixture`, not actual model evaluations.

The recorded Phase 9 evaluation and tuning history are described in
[`evaluation/SUMMARY.md`](evaluation/SUMMARY.md). To use its frozen model
snapshot for a new run, set `FCB_REVIEW_MODEL=gpt-4.1-mini-2025-04-14`;
otherwise the configured model or application default applies. The selected
prompt is `review_v5`; a frozen snapshot does not make probabilistic responses
deterministic.

### Automated checks

```sh
cd backend
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv run --locked pytest
```

```sh
cd frontend
npm run lint
npm run format:check
npm run typecheck
npm test
npm run build
```
