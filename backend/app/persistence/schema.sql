CREATE TABLE IF NOT EXISTS submissions (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    channel TEXT NOT NULL CHECK (channel IN ('email', 'social', 'web', 'print', 'radio', 'mailer')),
    product_type TEXT NOT NULL CHECK (product_type IN (
        'deposit', 'loan', 'mortgage', 'credit_card', 'investment', 'general'
    )),
    status TEXT NOT NULL CHECK (status IN (
        'SUBMITTED', 'AI_REVIEWED', 'PENDING_COMPLIANCE', 'APPROVED', 'RETURNED', 'REJECTED'
    )),
    current_version_number INTEGER NOT NULL CHECK (current_version_number >= 1),
    revision INTEGER NOT NULL CHECK (revision >= 0),
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS submission_versions (
    id TEXT PRIMARY KEY,
    submission_id TEXT NOT NULL REFERENCES submissions(id),
    version_number INTEGER NOT NULL CHECK (version_number >= 1),
    parent_version_id TEXT,
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (submission_id, version_number),
    UNIQUE (id, submission_id),
    FOREIGN KEY (parent_version_id, submission_id) REFERENCES submission_versions(id, submission_id)
);

CREATE TABLE IF NOT EXISTS submission_requests (
    actor_id TEXT NOT NULL,
    request_key TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    submission_id TEXT NOT NULL REFERENCES submissions(id),
    PRIMARY KEY (actor_id, request_key)
);

CREATE TABLE IF NOT EXISTS review_runs (
    id TEXT PRIMARY KEY,
    version_id TEXT NOT NULL REFERENCES submission_versions(id),
    status TEXT NOT NULL CHECK (status IN ('PENDING', 'RUNNING', 'SUCCEEDED', 'FAILED')),
    provider TEXT NOT NULL,
    model_identifier TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    regulatory_reference_version TEXT NOT NULL,
    taxonomy_version TEXT NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    duration_ms INTEGER CHECK (duration_ms >= 0),
    input_tokens INTEGER CHECK (input_tokens >= 0),
    output_tokens INTEGER CHECK (output_tokens >= 0),
    raw_output TEXT,
    error_category TEXT,
    UNIQUE (id, version_id),
    CHECK (
        (status IN ('PENDING', 'RUNNING') AND completed_at IS NULL AND duration_ms IS NULL
         AND raw_output IS NULL AND error_category IS NULL)
        OR (status = 'SUCCEEDED' AND completed_at IS NOT NULL AND duration_ms IS NOT NULL
            AND raw_output IS NOT NULL AND error_category IS NULL)
        OR (status = 'FAILED' AND completed_at IS NOT NULL AND duration_ms IS NOT NULL
            AND error_category IS NOT NULL AND length(trim(error_category)) > 0)
    )
);

CREATE TABLE IF NOT EXISTS findings (
    id TEXT PRIMARY KEY,
    review_run_id TEXT NOT NULL REFERENCES review_runs(id),
    issue_code TEXT NOT NULL,
    regulation TEXT NOT NULL,
    offending_text TEXT,
    explanation TEXT NOT NULL,
    suggested_fix TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('high', 'medium', 'low')),
    confidence REAL NOT NULL CHECK (confidence >= 0 AND confidence <= 1)
);

CREATE TABLE IF NOT EXISTS marketing_responses (
    id TEXT PRIMARY KEY,
    finding_id TEXT NOT NULL REFERENCES findings(id),
    disposition TEXT NOT NULL CHECK (disposition IN ('accepted', 'disputed')),
    reason TEXT,
    fixed_version_id TEXT REFERENCES submission_versions(id),
    actor_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    CHECK (disposition != 'disputed' OR (reason IS NOT NULL AND length(trim(reason)) > 0))
);

CREATE TABLE IF NOT EXISTS compliance_decisions (
    id TEXT PRIMARY KEY,
    version_id TEXT NOT NULL REFERENCES submission_versions(id),
    review_run_id TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('approve', 'return', 'reject')),
    comments TEXT,
    actor_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (review_run_id, version_id) REFERENCES review_runs(id, version_id),
    CHECK (outcome != 'return' OR (comments IS NOT NULL AND length(trim(comments)) > 0))
);

CREATE TABLE IF NOT EXISTS compliance_feedback (
    id TEXT PRIMARY KEY,
    finding_id TEXT NOT NULL REFERENCES findings(id),
    assessment TEXT NOT NULL CHECK (assessment IN ('correct', 'incorrect')),
    comment TEXT,
    actor_id TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
    id TEXT PRIMARY KEY,
    actor_id TEXT NOT NULL,
    actor_role TEXT NOT NULL CHECK (actor_role IN ('MARKETING', 'COMPLIANCE', 'SYSTEM')),
    action TEXT NOT NULL,
    submission_id TEXT NOT NULL,
    version_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    metadata TEXT NOT NULL,
    FOREIGN KEY (version_id, submission_id) REFERENCES submission_versions(id, submission_id)
);

CREATE INDEX IF NOT EXISTS idx_versions_submission ON submission_versions(submission_id);
CREATE INDEX IF NOT EXISTS idx_reviews_version ON review_runs(version_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_review_per_version
    ON review_runs(version_id) WHERE status IN ('PENDING', 'RUNNING');
CREATE INDEX IF NOT EXISTS idx_findings_review ON findings(review_run_id);
CREATE INDEX IF NOT EXISTS idx_responses_finding ON marketing_responses(finding_id);
CREATE INDEX IF NOT EXISTS idx_decisions_version ON compliance_decisions(version_id);
CREATE INDEX IF NOT EXISTS idx_feedback_finding ON compliance_feedback(finding_id);
CREATE INDEX IF NOT EXISTS idx_audit_submission ON audit_events(submission_id);

CREATE TRIGGER IF NOT EXISTS submission_versions_no_update BEFORE UPDATE ON submission_versions
BEGIN SELECT RAISE(ABORT, 'submission versions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS submission_versions_no_delete BEFORE DELETE ON submission_versions
BEGIN SELECT RAISE(ABORT, 'submission versions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS submission_versions_no_replace BEFORE INSERT ON submission_versions
WHEN EXISTS (
    SELECT 1 FROM submission_versions
    WHERE id = NEW.id OR (submission_id = NEW.submission_id AND version_number = NEW.version_number)
)
BEGIN SELECT RAISE(ABORT, 'submission version already exists'); END;
CREATE TRIGGER IF NOT EXISTS findings_no_update BEFORE UPDATE ON findings
BEGIN SELECT RAISE(ABORT, 'findings are immutable'); END;
CREATE TRIGGER IF NOT EXISTS findings_no_delete BEFORE DELETE ON findings
BEGIN SELECT RAISE(ABORT, 'findings are immutable'); END;
CREATE TRIGGER IF NOT EXISTS findings_no_final_insert BEFORE INSERT ON findings
WHEN (SELECT status FROM review_runs WHERE id = NEW.review_run_id) IN ('SUCCEEDED', 'FAILED')
BEGIN SELECT RAISE(ABORT, 'completed review findings are immutable'); END;
CREATE TRIGGER IF NOT EXISTS review_runs_no_final_update BEFORE UPDATE ON review_runs
WHEN OLD.status IN ('SUCCEEDED', 'FAILED')
BEGIN SELECT RAISE(ABORT, 'completed review runs are immutable'); END;
CREATE TRIGGER IF NOT EXISTS review_runs_no_delete BEFORE DELETE ON review_runs
BEGIN SELECT RAISE(ABORT, 'review runs are immutable'); END;
CREATE TRIGGER IF NOT EXISTS review_runs_no_replace BEFORE INSERT ON review_runs
WHEN EXISTS (SELECT 1 FROM review_runs WHERE id = NEW.id)
BEGIN SELECT RAISE(ABORT, 'review runs are immutable'); END;
CREATE TRIGGER IF NOT EXISTS marketing_responses_no_update BEFORE UPDATE ON marketing_responses
BEGIN SELECT RAISE(ABORT, 'marketing responses are immutable'); END;
CREATE TRIGGER IF NOT EXISTS marketing_responses_no_delete BEFORE DELETE ON marketing_responses
BEGIN SELECT RAISE(ABORT, 'marketing responses are immutable'); END;
CREATE TRIGGER IF NOT EXISTS compliance_decisions_no_update BEFORE UPDATE ON compliance_decisions
BEGIN SELECT RAISE(ABORT, 'compliance decisions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS compliance_decisions_no_delete BEFORE DELETE ON compliance_decisions
BEGIN SELECT RAISE(ABORT, 'compliance decisions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS compliance_feedback_no_update BEFORE UPDATE ON compliance_feedback
BEGIN SELECT RAISE(ABORT, 'compliance feedback is immutable'); END;
CREATE TRIGGER IF NOT EXISTS compliance_feedback_no_delete BEFORE DELETE ON compliance_feedback
BEGIN SELECT RAISE(ABORT, 'compliance feedback is immutable'); END;
CREATE TRIGGER IF NOT EXISTS audit_events_no_update BEFORE UPDATE ON audit_events
BEGIN SELECT RAISE(ABORT, 'audit events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_events_no_delete BEFORE DELETE ON audit_events
BEGIN SELECT RAISE(ABORT, 'audit events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_events_no_replace BEFORE INSERT ON audit_events
WHEN EXISTS (SELECT 1 FROM audit_events WHERE id = NEW.id)
BEGIN SELECT RAISE(ABORT, 'audit events are append-only'); END;
