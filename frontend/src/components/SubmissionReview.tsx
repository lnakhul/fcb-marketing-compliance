import { useEffect, useState, type FormEvent } from 'react';
import { workflowApi } from '../api/client';
import {
  expectedState,
  type DecisionOutcome,
  type FeedbackAssessment,
  type MarketingDisposition,
  type SubmissionDetail,
  type UserRole,
} from '../api/contracts';
import styles from '../App.module.css';
import { Advertisement } from './Advertisement';
import { FindingCard } from './FindingCard';
import { History } from './History';
import { label } from './format';
import { acceptedFindings, latestReview, unresolvedHighFindings } from './workflow';

export function SubmissionReview({
  id,
  role,
  onBack,
}: {
  readonly id: string;
  readonly role: UserRole;
  readonly onBack: () => void;
}) {
  const [detail, setDetail] = useState<SubmissionDetail | null>(null);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<'review' | 'history'>('review');
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    workflowApi.detail(role, id).then(
      (result) => {
        if (active) {
          setDetail(result);
          setLoading(false);
        }
      },
      (reason: unknown) => {
        if (active) {
          setError(reason instanceof Error ? reason.message : 'Unable to load submission.');
          setLoading(false);
        }
      },
    );
    return () => {
      active = false;
    };
  }, [id, role, reload]);

  async function perform(
    action: () => Promise<SubmissionDetail>,
    success: string,
  ): Promise<boolean> {
    setBusy(true);
    setError('');
    setMessage('');
    try {
      setDetail(await action());
      setMessage(success);
      return true;
    } catch (reason) {
      const errorMessage = reason instanceof Error ? reason.message : 'The action failed.';
      try {
        setDetail(await workflowApi.detail(role, id));
        setError(`${errorMessage} The submission has been refreshed.`);
      } catch {
        setError(`${errorMessage} Could not refresh the submission; reload before trying again.`);
      }
      return false;
    } finally {
      setBusy(false);
    }
  }

  function refresh(): void {
    setError('');
    setLoading(true);
    setReload((value) => value + 1);
  }

  if (!detail)
    return (
      <section>
        <button className={styles.link} onClick={onBack}>
          ← Submissions
        </button>
        {loading ? (
          <p role="status">Loading submission...</p>
        ) : (
          <div role="alert" className={styles.error}>
            {error}{' '}
            <button className={styles.secondary} onClick={refresh}>
              Try again
            </button>
          </div>
        )}
      </section>
    );
  const current = detail.versions.find(
    (entry) => entry.version.version_number === detail.submission.current_version_number,
  );
  const review = current && latestReview(current);
  const canFeedback =
    role === 'compliance' &&
    ['PENDING_COMPLIANCE', 'RETURNED', 'APPROVED', 'REJECTED'].includes(detail.submission.status);
  const respond = (findingId: string, disposition: MarketingDisposition, reason: string | null) => {
    void perform(
      () => workflowApi.respond(role, findingId, expectedState(detail), disposition, reason),
      'Marketing response recorded.',
    );
  };
  const feedback = (findingId: string, assessment: FeedbackAssessment) => {
    void perform(
      () => workflowApi.feedback(role, findingId, expectedState(detail), assessment),
      'Compliance feedback recorded.',
    );
  };

  return (
    <section>
      <button className={styles.link} onClick={onBack}>
        ← Submissions
      </button>
      <div className={styles.pageHeading}>
        <div>
          <p className={styles.eyebrow}>SUBMISSIONS / {detail.submission.title}</p>
          <h1>{detail.submission.title}</h1>
          <p>
            {label(detail.submission.product_type)} · {label(detail.submission.channel)} · Version{' '}
            {detail.submission.current_version_number}
          </p>
        </div>
        <span className={styles.status}>{label(detail.submission.status)}</span>
      </div>
      <div className={styles.steps} aria-label="Workflow steps">
        <span>1 Submit</span>
        <span>2 AI review &amp; revise</span>
        <span>3 Compliance decision</span>
      </div>
      <p className={styles.muted}>
        AI findings are decision support. Only Compliance makes the final decision.
      </p>
      <div className={styles.tabs}>
        <button
          className={tab === 'review' ? styles.activeTab : styles.secondary}
          onClick={() => setTab('review')}
        >
          Current review
        </button>
        <button
          className={tab === 'history' ? styles.activeTab : styles.secondary}
          onClick={() => setTab('history')}
        >
          Version &amp; audit history
        </button>
        <button className={styles.secondary} disabled={busy || loading} onClick={refresh}>
          Refresh
        </button>
      </div>
      {error && (
        <p role="alert" className={styles.error}>
          {error}
        </p>
      )}
      {message && (
        <p role="status" className={styles.success}>
          {message}
        </p>
      )}
      {busy && <p role="status">Processing request; AI reviews may take a moment...</p>}
      {loading && <p role="status">Refreshing submission...</p>}
      {tab === 'history' ? (
        <History
          detail={detail}
          role={role}
          busy={busy}
          onRespond={respond}
          onFeedback={feedback}
        />
      ) : current ? (
        <>
          {(!review || review.status === 'PENDING' || review.status === 'RUNNING') && (
            <p className={styles.warning}>
              AI review is pending or running. Refresh to check its status.
            </p>
          )}
          {review?.status === 'FAILED' && (
            <div className={styles.error}>
              <strong>AI review failed.</strong>{' '}
              {review.error_category && <>Category: {review.error_category}. </>}The submission was
              saved and has not advanced.
              {role === 'marketing' && (
                <button
                  className={styles.secondary}
                  disabled={busy}
                  onClick={() => {
                    void perform(
                      () => workflowApi.retry(role, id, expectedState(detail)),
                      'AI review completed.',
                    );
                  }}
                >
                  Retry review
                </button>
              )}
            </div>
          )}
          {current.decisions.map((decision) => (
            <div className={styles.card} key={decision.id}>
              <strong>Compliance decision: {label(decision.outcome)}</strong>
              {decision.comments && <p>Comments: {decision.comments}</p>}
            </div>
          ))}
          <div className={styles.reviewGrid}>
            <section className={styles.card}>
              <h2>Advertisement · V{current.version.version_number}</h2>
              <Advertisement content={current.version.content} findings={review?.findings ?? []} />
            </section>
            <section className={styles.card}>
              <h2>
                AI findings {review?.status === 'SUCCEEDED' ? `(${review.findings.length})` : ''}
              </h2>
              {review?.status === 'SUCCEEDED' && review.findings.length === 0 && (
                <p>No findings were identified. This is not Compliance approval.</p>
              )}
              {review?.status === 'SUCCEEDED' &&
                review.findings.map((finding) => (
                  <FindingCard
                    key={finding.finding.id}
                    detail={finding}
                    canRespond={role === 'marketing' && detail.submission.status === 'AI_REVIEWED'}
                    canFeedback={canFeedback}
                    busy={busy}
                    onRespond={respond}
                    onFeedback={feedback}
                  />
                ))}
              {review?.status !== 'SUCCEEDED' && (
                <p>Findings are unavailable until a review succeeds.</p>
              )}
            </section>
          </div>
          {role === 'marketing' && (
            <MarketingActions
              key={current.version.id}
              detail={detail}
              content={current.version.content}
              busy={busy}
              perform={perform}
            />
          )}
          {role === 'compliance' && detail.submission.status === 'PENDING_COMPLIANCE' && (
            <DecisionActions detail={detail} busy={busy} perform={perform} />
          )}
        </>
      ) : (
        <p role="alert" className={styles.error}>
          The current version is unavailable.
        </p>
      )}
    </section>
  );
}

function MarketingActions({
  detail,
  content,
  busy,
  perform,
}: {
  readonly detail: SubmissionDetail;
  readonly content: string;
  readonly busy: boolean;
  readonly perform: (action: () => Promise<SubmissionDetail>, success: string) => Promise<boolean>;
}) {
  const [editing, setEditing] = useState(false);
  const [revised, setRevised] = useState(content);
  const [fixed, setFixed] = useState<readonly string[]>([]);
  const unresolved = unresolvedHighFindings(detail);
  const accepted = acceptedFindings(detail);
  const canRevise = ['AI_REVIEWED', 'RETURNED'].includes(detail.submission.status);
  const canSend = detail.submission.status === 'AI_REVIEWED';
  const current = detail.versions.find(
    (entry) => entry.version.version_number === detail.submission.current_version_number,
  );
  const reviewReady = current !== undefined && latestReview(current)?.status === 'SUCCEEDED';

  function revise(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    void perform(
      () =>
        workflowApi.revise(
          'marketing',
          detail.submission.id,
          expectedState(detail),
          revised,
          fixed,
        ),
      'Revision reviewed.',
    );
  }

  if (!canRevise && !canSend) return null;
  return (
    <section className={styles.card}>
      <h2>Marketing actions</h2>
      {canSend && !reviewReady && (
        <p className={styles.warning}>
          A successful review of the current version is required before sending to Compliance.
        </p>
      )}
      {canSend && unresolved.length > 0 && (
        <div className={styles.warning}>
          <strong>Cannot send to Compliance yet.</strong> Resolve high-severity findings by
          disputing with a reason or accepting and linking a revised, successfully reviewed version:
          <ul>
            {unresolved.map((entry) => (
              <li key={entry.finding.id}>
                {entry.finding.issue_code} (
                {entry.responses.at(-1)?.disposition === 'accepted'
                  ? 'accepted, not verified fixed'
                  : 'unresolved'}
                )
              </li>
            ))}
          </ul>
          <p>
            You can respond to unresolved high findings from earlier versions in version history.
          </p>
        </div>
      )}
      <div className={styles.actions}>
        {canRevise && (
          <button className={styles.secondary} disabled={busy} onClick={() => setEditing(!editing)}>
            Revise content
          </button>
        )}
        {canSend && (
          <button
            disabled={busy || !reviewReady || unresolved.length > 0}
            onClick={() => {
              void perform(
                () => workflowApi.send('marketing', detail.submission.id, expectedState(detail)),
                'Sent to Compliance.',
              );
            }}
          >
            Send to Compliance
          </button>
        )}
      </div>
      {editing && (
        <form onSubmit={revise}>
          <label htmlFor="revised-content">Revised advertisement</label>
          <textarea
            id="revised-content"
            value={revised}
            onChange={(event) => setRevised(event.target.value)}
            rows={12}
            maxLength={100000}
            required
          />
          {accepted.length > 0 && (
            <fieldset>
              <legend>Attest findings addressed in this revision</legend>
              <p className={styles.muted}>
                Select only accepted findings you believe are fixed. A successful re-review must not
                repeat the issue; Compliance retains final judgment.
              </p>
              {accepted.map(({ finding }) => (
                <label className={styles.checkbox} key={finding.id}>
                  <input
                    type="checkbox"
                    checked={fixed.includes(finding.id)}
                    onChange={(event) =>
                      setFixed(
                        event.target.checked
                          ? [...fixed, finding.id]
                          : fixed.filter((id) => id !== finding.id),
                      )
                    }
                  />{' '}
                  {finding.issue_code}
                </label>
              ))}
            </fieldset>
          )}
          <button disabled={busy || !revised.trim() || revised === content}>
            Save revision and run AI review
          </button>
        </form>
      )}
    </section>
  );
}

function DecisionActions({
  detail,
  busy,
  perform,
}: {
  readonly detail: SubmissionDetail;
  readonly busy: boolean;
  readonly perform: (action: () => Promise<SubmissionDetail>, success: string) => Promise<boolean>;
}) {
  const [decision, setDecision] = useState<DecisionOutcome | null>(null);
  const [comments, setComments] = useState('');
  return (
    <section className={styles.card}>
      <h2>Compliance decision</h2>
      <p>These are human decisions. Approve and reject are terminal in this prototype.</p>
      <div className={styles.actions}>
        {(['approve', 'return', 'reject'] as const).map((value) => (
          <button
            key={value}
            className={styles.secondary}
            disabled={busy}
            onClick={() => setDecision(value)}
          >
            {label(value)}
          </button>
        ))}
      </div>
      {decision && (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void perform(
              () =>
                workflowApi.decide(
                  'compliance',
                  detail.submission.id,
                  expectedState(detail),
                  decision,
                  comments.trim() || null,
                ),
              `Decision recorded: ${label(decision)}.`,
            ).then((succeeded) => {
              if (succeeded) setDecision(null);
            });
          }}
        >
          <h3>Confirm {decision}</h3>
          <p>Confirm this decision for version {detail.submission.current_version_number}.</p>
          <label htmlFor="decision-comments">
            Comments {decision === 'return' ? '(required)' : '(optional)'}
          </label>
          <textarea
            id="decision-comments"
            value={comments}
            onChange={(event) => setComments(event.target.value)}
            required={decision === 'return'}
            maxLength={10000}
          />
          <div className={styles.actions}>
            <button disabled={busy || (decision === 'return' && !comments.trim())}>
              Confirm {decision}
            </button>
            <button
              type="button"
              className={styles.secondary}
              disabled={busy}
              onClick={() => setDecision(null)}
            >
              Cancel
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
