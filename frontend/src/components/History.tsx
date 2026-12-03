import { useEffect, useState } from 'react';
import { workflowApi } from '../api/client';
import type {
  AuditEvent,
  FindingDetail,
  SubmissionDetail,
  UserRole,
  VersionComparison,
} from '../api/contracts';
import styles from '../App.module.css';
import { Advertisement } from './Advertisement';
import { FindingCard } from './FindingCard';
import { formatDate, label } from './format';
import { latestReview, unresolvedHighFindings } from './workflow';

export function History({
  detail,
  role,
  busy,
  onRespond,
  onFeedback,
}: {
  readonly detail: SubmissionDetail;
  readonly role: UserRole;
  readonly busy: boolean;
  readonly onRespond: (
    id: string,
    disposition: 'accepted' | 'disputed',
    reason: string | null,
  ) => void;
  readonly onFeedback: (id: string, assessment: 'correct' | 'incorrect') => void;
}) {
  const [selected, setSelected] = useState(detail.submission.current_version_number);
  const [audit, setAudit] = useState<AuditEvent[] | null>(null);
  const [auditError, setAuditError] = useState('');
  const [diff, setDiff] = useState<VersionComparison | null>(null);
  const [diffError, setDiffError] = useState('');
  const version = detail.versions.find((entry) => entry.version.version_number === selected);
  const review = version && latestReview(version);
  const current = detail.versions.find(
    (entry) => entry.version.version_number === detail.submission.current_version_number,
  );
  const currentReview = current && latestReview(current);
  const unresolvedHighIds = new Set(
    unresolvedHighFindings(detail).map(({ finding }) => finding.id),
  );

  useEffect(() => {
    let active = true;
    workflowApi.audit(role, detail.submission.id).then(
      (result) => {
        if (active) setAudit(result);
      },
      (reason: unknown) => {
        if (active)
          setAuditError(reason instanceof Error ? reason.message : 'Unable to load audit history.');
      },
    );
    return () => {
      active = false;
    };
  }, [detail.submission.id, detail.submission.revision, role]);

  useEffect(() => {
    let active = true;
    if (selected <= 1)
      return () => {
        active = false;
      };
    workflowApi.compare(role, detail.submission.id, selected - 1, selected).then(
      (result) => {
        if (active) {
          setDiff(result);
          setDiffError('');
        }
      },
      (reason: unknown) => {
        if (active) {
          setDiff(null);
          setDiffError(
            reason instanceof Error ? reason.message : 'Unable to load version comparison.',
          );
        }
      },
    );
    return () => {
      active = false;
    };
  }, [selected, role, detail.submission.id]);

  function canRespond(finding: FindingDetail): boolean {
    return (
      role === 'marketing' &&
      detail.submission.status === 'AI_REVIEWED' &&
      currentReview?.status === 'SUCCEEDED' &&
      review?.status === 'SUCCEEDED' &&
      (selected === detail.submission.current_version_number ||
        unresolvedHighIds.has(finding.finding.id))
    );
  }
  const canFeedback =
    role === 'compliance' &&
    ['PENDING_COMPLIANCE', 'RETURNED', 'APPROVED', 'REJECTED'].includes(detail.submission.status);

  return (
    <div className={styles.stack}>
      <section className={styles.card}>
        <h2>Version history</h2>
        <label htmlFor="history-version">View version</label>
        <select
          id="history-version"
          value={selected}
          onChange={(event) => {
            setDiff(null);
            setDiffError('');
            setSelected(Number(event.target.value));
          }}
        >
          {detail.versions.map((entry) => (
            <option key={entry.version.id} value={entry.version.version_number}>
              Version {entry.version.version_number} — {formatDate(entry.version.created_at)}
            </option>
          ))}
        </select>
        {version && (
          <>
            <p>
              Created by {version.version.created_by} · {formatDate(version.version.created_at)}
            </p>
            <Advertisement content={version.version.content} findings={review?.findings ?? []} />
            {version.reviews.map((run) => (
              <p key={run.id}>
                Review: {label(run.status)} · {run.model_identifier} · prompt {run.prompt_version}
                {run.error_category ? ` · ${run.error_category}` : ''}
              </p>
            ))}
            {version.decisions.map((decision) => (
              <p key={decision.id}>
                Decision: {label(decision.outcome)} by {decision.actor_id}
                {decision.comments ? ` — ${decision.comments}` : ''}
              </p>
            ))}
          </>
        )}
        {selected > 1 && (
          <div>
            <h3>Changes from version {selected - 1}</h3>
            {diffError && (
              <p role="alert" className={styles.error}>
                {diffError}
              </p>
            )}
            {!diff && !diffError && <p role="status">Loading comparison...</p>}
            {diff && (
              <pre className={styles.diff}>
                {diff.unified_diff
                  ? diff.unified_diff.split('\n').map((line, index) => (
                      <span
                        className={
                          line.startsWith('+') && !line.startsWith('+++')
                            ? styles.addition
                            : line.startsWith('-') && !line.startsWith('---')
                              ? styles.deletion
                              : undefined
                        }
                        key={index}
                      >
                        {line}
                        {'\n'}
                      </span>
                    ))
                  : 'No text changes.'}
              </pre>
            )}
          </div>
        )}
      </section>
      <section className={styles.card}>
        <h2>Findings for version {selected}</h2>
        {review?.status === 'SUCCEEDED' && review.findings.length === 0 && (
          <p>No findings in this review. This is not Compliance approval.</p>
        )}
        {review?.status !== 'SUCCEEDED' && (
          <p>No successful review is available for this version.</p>
        )}
        {review?.findings.map((finding) => (
          <FindingCard
            key={finding.finding.id}
            detail={finding}
            canRespond={canRespond(finding)}
            canFeedback={canFeedback}
            busy={busy}
            onRespond={onRespond}
            onFeedback={onFeedback}
          />
        ))}
      </section>
      <section className={styles.card}>
        <h2>Audit history</h2>
        {auditError && (
          <p role="alert" className={styles.error}>
            {auditError}
          </p>
        )}
        {!audit && !auditError && <p role="status">Loading audit history...</p>}
        {audit?.length === 0 && <p>No audit events.</p>}
        {audit?.map((event) => {
          const eventVersion = detail.versions.find(
            (entry) => entry.version.id === event.version_id,
          );
          const run = detail.versions
            .flatMap((entry) => entry.reviews)
            .find((entry) => entry.id === event.metadata.review_run_id);
          return (
            <div key={event.id} className={styles.auditEntry}>
              <strong>{label(event.action.replaceAll('.', ' '))}</strong>
              <p>
                {event.actor_id} ({label(event.actor_role)}) · {formatDate(event.created_at)} ·{' '}
                {eventVersion
                  ? `Version ${eventVersion.version.version_number}`
                  : `Version ${event.version_id}`}
              </p>
              {run && (
                <p>
                  Model: {run.model_identifier} · Prompt: {run.prompt_version} · Provider:{' '}
                  {run.provider}
                </p>
              )}
              {typeof event.metadata.status === 'string' && (
                <p>Status: {label(event.metadata.status)}</p>
              )}
              {typeof event.metadata.outcome === 'string' && (
                <p>Outcome: {label(event.metadata.outcome)}</p>
              )}
              {Object.keys(event.metadata).length > 0 && (
                <details>
                  <summary>Event metadata</summary>
                  <pre className={styles.diff}>{JSON.stringify(event.metadata, null, 2)}</pre>
                </details>
              )}
            </div>
          );
        })}
      </section>
    </div>
  );
}
