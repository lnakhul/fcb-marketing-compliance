# Final requirements traceability

Status describes the prototype as verified on 2026-12-03, not production
readiness. The authoritative [assignment](ASSIGNMENT.md) is unchanged.

| Requirement | Evidence and status |
| --- | --- |
| Text/Markdown input and title, channel, product metadata | Implemented in submission form and API; backend and frontend tests pass. PDF/image input was a stretch goal and is not implemented. |
| Structured issue code, citation, evidence/null, explanation, fix, severity and confidence | Implemented in the review contracts and local validation; low confidence is flagged. Applicability and suggested fixes are not guaranteed correct. |
| Grounding in supplied sources; clean ads and precision | Complete supplied reference and taxonomy are loaded and hashed. The labeled clean ad returned zero findings in the frozen run. Other false positives and misses occurred during tuning; four ads do not establish accuracy. |
| Marketing submit, automatic review, revision and historical diffs | Implemented; persistence/API tests cover submission, re-review and history. Failed reviews remain failed and can be retried. |
| Finding acceptance/dispute and high-severity forwarding gate | Backend-enforced. Acceptance is not a fix; an accepted high finding requires a linked changed version with successful re-review and no repeated code, or a reasoned dispute. |
| Compliance approve, return with comments, reject and finding feedback | Backend-enforced and integration-tested; feedback is separate from original findings. Approved and rejected states are terminal. |
| Role separation | Backend enforces roles; UI switches demo roles. Mock identity is not authentication and is not suitable for real use. |
| SQLite persistence and append-only audit | Versions, runs and decisions are preserved; mutations and audit events use transactions. Tests cover rollback and audit update/delete rejection. SQLite is not tamper-proof. |
| Evaluator scores AD-01 to AD-04 by ad and issue code | Implemented with deduplication, acceptable alternatives, false positives/negatives, clean-ad handling and explicit failures. Frozen run: TP 5, FP 0, FN 1; precision 1.00, recall 0.83, F1 0.91. One answer-key match conflicts with the agreed reference interpretation, so these metrics overstate quality. |
| Raw outputs for all 12 ads | Initial run has 11 successful JSON outputs and a preserved AD-05 validation failure. AD-05 succeeded on a separately preserved unchanged-configuration retry. All 12 successful raw JSON responses exist across the two attempts; unlabeled ads were not scored. See [evaluation summary](../evaluation/SUMMARY.md). |
| Runtime isolation from answer key and ad-specific rules | Evaluator alone loads the answer key; prompts and runtime are not tuned on ad IDs or expected answers. |
| Runnable repository and setup documentation | [README](../README.md) documents Docker and local startup, configuration, URLs and workflow. Local backend, frontend and API proxy were started and checked on alternate ports using installed dependencies. A timed cold-start under ten minutes was not verified. |
| Design note, production-readiness list, AI usage | [DESIGN](../DESIGN.md), [BEFORE_PRODUCTION](../BEFORE_PRODUCTION.md), and [AI-USAGE](../AI-USAGE.md) document design, measured versus estimated performance, limitations and proposed production controls. |
| Original inputs preserved | `docs/ASSIGNMENT.md`, 12 ads, the reference, taxonomy and answer key matched their first committed bytes. The preserved assignment also matched the earliest committed root README. |

## Final verification

- Backend: `ruff check .`, `ruff format --check .`, `mypy`, and `pytest` via
  `uv run --locked`; all passed, including **110 tests**.
- Frontend: ESLint, Prettier, TypeScript, Vitest and Vite production build
  passed; **17 tests** passed.
- Docker: `docker compose config --quiet` passed. Container startup and image
  builds were not verified because the Docker daemon was unavailable.
- Local startup: backend health and frontend HTTP/proxied health returned
  success on alternate ports with existing dependencies. Dependency installation
  and a fresh-machine setup were not rerun or timed. `uv sync --locked
  --dry-run` and `npm ci --dry-run --offline --ignore-scripts --no-audit
  --no-fund` succeeded from their respective project directories. The first npm
  dry-run was mistakenly invoked at the repository root and failed because no
  root lockfile exists; it passed when rerun from `frontend/`.
- Evaluation: all raw JSON outputs and recorded hashes/configuration were
  checked; the initial AD-05 failure remains explicit alongside the successful
  retry. The full evaluation is not re-run as part of automated tests.
- Credential/artifact inspection: `.env` is ignored and untracked; a limited
  scan of tracked/unignored paths for selected OpenAI, AWS, GitHub token and
  private-key patterns found no matches. No tracked `.env`, dependency/cache,
  database, log, or build output paths were found. This is not a comprehensive
  secret or security audit. Evaluation artifacts are intentional deliverables.
- A browser workflow was exercised with a fake provider during development;
  no independent human manual review or acceptance testing is claimed.
