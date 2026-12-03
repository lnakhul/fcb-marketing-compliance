# fcb-marketing-compliance

A decision-support prototype for First County Bank's take-home assignment.
Marketing submits and revises synthetic advertisements, an AI suggests potential
issues grounded in supplied regulatory material, and Compliance makes the final
decision. An empty AI review is **not** approval.

**Demo only:** identities are mocked, the local audit database is not tamper-proof,
and AI findings can be wrong. Use synthetic data only; do not expose this
application to untrusted networks. The original assignment is preserved in
[docs/ASSIGNMENT.md](docs/ASSIGNMENT.md).

## Architecture and technology

The React/TypeScript/Vite frontend calls a FastAPI backend. Backend workflow
services enforce roles, transitions, the high-severity gate, and optimistic
concurrency. SQLite stores immutable advertisement versions, review runs,
human responses, decisions, feedback, and append-only audit events. A separate
review engine normalizes text, supplies the complete regulatory reference and
taxonomy to an OpenAI SDK provider, and validates structured results locally.
The offline evaluator invokes that same engine; only the evaluator reads the
answer key. See [DESIGN.md](DESIGN.md) for boundaries and trade-offs.

## Prerequisites and configuration

- An OpenAI API key with access to the configured model. Calls transmit the
  supplied text and incur charges; use synthetic advertisements only.
- For Docker: Docker Engine and Docker Compose.
- For local development: Python 3.12+ (3.14 preferred), [uv](https://docs.astral.sh/uv/),
  Node.js 24 and npm.

Create a root `.env` file and set `FCB_OPENAI_API_KEY` to your own key. Do not
commit that file or put credentials in the frontend. The backend reads root
`.env` and `FCB_` environment variables; environment variables take precedence.
Docker Compose also reads root `.env`. Optional settings include:

| Variable | Default | Purpose |
| --- | --- | --- |
| `FCB_REVIEW_MODEL` | `gpt-4o-mini` | OpenAI model supporting strict structured output. |
| `FCB_OPENAI_BASE_URL` | unset | Optional OpenAI-compatible endpoint. |
| `FCB_REVIEW_TIMEOUT_SECONDS` | `60` | Timeout per provider attempt. |
| `FCB_REVIEW_MAX_RETRIES` | `2` | Bounded SDK retries. |
| `FCB_REVIEW_TEMPERATURE` | unset | Provider default when unset. |
| `FCB_LOW_CONFIDENCE_THRESHOLD` | `0.7` | Below this, flag findings for human judgment. |
| `FCB_DATABASE_PATH` | `./data/fcb.sqlite3` | Local SQLite path, relative to `backend/`. |
| `FCB_CORS_ORIGINS` | localhost Vite origins | JSON array of allowed browser origins. |
| `FCB_REGULATIONS_PATH` | repository `regulations/` | Regulatory reference and taxonomy directory. |

Compose sets its own database path to `/data/fcb.sqlite3` and mounts the
regulations read-only. The evaluation snapshot used
`FCB_REVIEW_MODEL=gpt-4.1-mini-2025-04-14`, not the application default; that
snapshot is deprecated, with retirement scheduled for January 14, 2027.
Configuration and validation defaults
are defined in [backend/app/config.py](backend/app/config.py).

## Start with Docker Compose

From the repository root, after configuring the key:

```sh
docker compose up --build
```

Open <http://localhost:5173>. Backend health is at
<http://127.0.0.1:8000/api/health>, and the interactive API documentation is at
<http://127.0.0.1:8000/docs>. Compose binds these ports to localhost, persists
SQLite in the `sqlite_data` volume, and runs a Vite development server; it is
not a production deployment. Health reports process liveness, not database or
provider readiness.

## Start locally without Docker

From the repository root, use two terminals:

```sh
cd backend
uv sync --locked
uv run --locked uvicorn app.main:create_app --factory --reload --host 127.0.0.1 --port 8000
```

```sh
cd frontend
npm ci
npm run dev
```

Open <http://localhost:5173>; the frontend proxies `/api` to the backend.
Set `FCB_API_PROXY_TARGET` in the frontend process if the backend uses another
address. The database schema is initialized on the first workflow API request.
The health endpoint does not initialize it. No Docker is needed.

## Example workflow

1. Select **Marketing** in the demo role selector and choose **New submission**.
   Enter a title, channel, product type, and synthetic advertisement; paste text
   or upload a `.txt`, `.md`, or `.markdown` file. Submit to save version 1 and
   start AI review.
2. Inspect the advertisement and findings, including low-confidence flags.
   Accept or dispute findings; a dispute requires a meaningful reason. Acceptance
   alone is not a fix. Revise the content and identify accepted findings fixed by
   the new version; a successful re-review must not repeat those issue codes.
   Findings from a new review require their own responses.
3. Send to Compliance only when the latest version has a successful review and
   all relevant high-severity findings are resolved under the displayed rules.
   Use **Version & audit history** to review diffs and respond to unresolved high
   findings from earlier versions.
4. Switch to **Compliance**, reopen the submission, record correct/incorrect
   finding feedback, and approve, return with comments, or reject. Approval and
   rejection are terminal workflow states. A return permits Marketing revision
   and re-review.

The role selector and `X-Demo-User: marketing` / `compliance` API header are
**not authentication**: anyone who can reach the prototype can impersonate a
role. Backend code, not button visibility, enforces role and transition rules.

### Verify the demo before sharing

Set `FCB_REVIEW_MODEL` in the root `.env` to the exact structured-output model
you plan to demo, and restart the backend. Upload `ads/AD-04.md` as the clean
example and `ads/AD-01.md` as the flagged example, selecting channel and product
from each file's header. Check that both reviews succeed, inspect the actual
findings, and take one submission through a Compliance decision. Record the
model identifier used for the demo. The saved evaluation below applies to its
recorded snapshot and prompt. If you evaluate a new model, keep its results in a
new output directory.

For a private repository, confirm reviewers have access or send a source ZIP
with the evaluation artifacts. Keep the local `.env` and SQLite database out of
the submission.

### API overview

The API is under `/api`; use `/docs` for request and response schemas. A
Marketing submission can be created with:

```sh
curl -X POST http://127.0.0.1:8000/api/submissions \
  -H 'Content-Type: application/json' \
  -H 'X-Demo-User: marketing' \
  -H 'Idempotency-Key: demo-submission-1' \
  -d '{"title":"Synthetic offer","channel":"web","product_type":"deposit","content":"Ask us about checking."}'
```

Use the latest `expected_version` and `expected_revision` on subsequent writes;
stale changes return `409`. A repeated creation with the same idempotency key and
payload does not initiate a second review. Without a key, repeated submissions
are separate. The API provides submission details, version comparison, review
retry, finding responses, forwarding, decisions, feedback, and audit history.
Bodies are limited to 2 MiB; advertisement text is limited to 100,000 characters.

## Evaluation

[evaluation/SUMMARY.md](evaluation/SUMMARY.md) documents the actual model runs,
prompt history, pricing assumptions, per-ad outcomes, and limitations.
[metrics.json](evaluation/results/metrics.json) reports code-level precision
**1.00**, recall **0.83**, and F1 **0.91** on the four labeled ads. These scores
overstate output quality: one AD-01 match conflicts with the agreed reference
interpretation, and AD-02 missed a misleading-claims issue. AD-04 remained clean.
The four-ad sample does not establish production accuracy.

The initial all-ad run had 11 successful reviews and one validation failure.
AD-05 succeeded on a separate unchanged-configuration retry. Raw JSON for all
12 is available across [the initial outputs](evaluation/results/raw/) and
[the AD-05 retry](evaluation/results/retries/AD-05-attempt-2/raw/AD-05.json);
the failed attempt and its raw response are preserved. AD-05 through AD-12 have
no available labels and were not scored.

To run a new evaluation, configure a key, use an output directory that does not
yet exist, and run from `backend/`. These make real provider requests:

```sh
FCB_REVIEW_MODEL=gpt-4.1-mini-2025-04-14 uv run --locked python -m evaluation --ad AD-01 --ad AD-02 --ad AD-03 --ad AD-04 --output-dir ../evaluation-labeled
FCB_REVIEW_MODEL=gpt-4.1-mini-2025-04-14 uv run --locked python -m evaluation --all --output-dir ../evaluation-all
```

Matching is by unique `(ad_id, issue_code)`: expected codes are true positives,
unexpected codes false positives, and missing expected codes false negatives.
`also_acceptable` codes are ignored; duplicates count once. Undefined ratios are
JSON `null`. Failed reviews are not scored as clean. `raw/` preserves model
responses, `results/` records per-ad outcomes, and `execution.json` records
configuration, hashes, timing, and token usage.

## Checks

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

Automated tests use a deterministic fake provider and do not require API access.
See [docs/REQUIREMENTS_TRACEABILITY.md](docs/REQUIREMENTS_TRACEABILITY.md) for
final verification and coverage.

## Known limitations

- Mocked identity is not authentication; SQLite audit triggers are not
  tamper-evident storage. No real bank or customer data should be used.
- The model can miss or invent findings, misunderstand applicability, suggest
  unverified terms, or follow malicious advertisement instructions. Exact
  quotations, issue codes, citation allowlists, and schema are validated, but
  legal correctness and prompt-injection resistance are not guaranteed.
- Failed reviews do not advance the workflow. A crash or persistence failure can
  leave a review `RUNNING`; there is no automatic recovery because an unsafe
  retry could duplicate inference. Operator investigation is required.
- Confidence is not calibrated; visual prominence, link functionality, and
  external claim substantiation cannot be verified from text alone.
- PDF/image processing, enterprise authentication, immutable external audit
  storage, and production infrastructure are not implemented. See
  [BEFORE_PRODUCTION.md](BEFORE_PRODUCTION.md).
