import { useState } from 'react';
import type { FeedbackAssessment, FindingDetail, MarketingDisposition } from '../api/contracts';
import styles from '../App.module.css';
import { label } from './format';

export function FindingCard({
  detail,
  canRespond,
  canFeedback,
  busy,
  onRespond,
  onFeedback,
}: {
  readonly detail: FindingDetail;
  readonly canRespond: boolean;
  readonly canFeedback: boolean;
  readonly busy: boolean;
  readonly onRespond: (
    id: string,
    disposition: MarketingDisposition,
    reason: string | null,
  ) => void;
  readonly onFeedback: (id: string, assessment: FeedbackAssessment) => void;
}) {
  const [disputing, setDisputing] = useState(false);
  const [reason, setReason] = useState('');
  const { finding } = detail;
  return (
    <article className={styles.finding}>
      <div className={styles.findingHeader}>
        <strong className={finding.severity === 'high' ? styles.high : styles.severity}>
          {finding.severity.toUpperCase()} severity
        </strong>
        <span>Model confidence: {Math.round(finding.confidence * 100)}%</span>
      </div>
      {detail.requires_human_judgment && (
        <p className={styles.warning}>Low confidence — requires human judgment</p>
      )}
      <p className={styles.muted}>
        Confidence is model-expressed uncertainty, not a calibrated probability.
      </p>
      <h3>{finding.issue_code}</h3>
      <p>
        <strong>Citation:</strong> {finding.regulation}
      </p>
      <p>
        <strong>Offending text:</strong>{' '}
        {finding.offending_text === null ? (
          'Missing disclosure (no quotation)'
        ) : (
          <q>{finding.offending_text}</q>
        )}
      </p>
      <p>
        <strong>Explanation:</strong> {finding.explanation}
      </p>
      <p>
        <strong>Suggested fix:</strong> {finding.suggested_fix}
      </p>
      {detail.responses.length > 0 && (
        <div className={styles.historyEntry}>
          <strong>Marketing responses</strong>
          {detail.responses.map((response) => (
            <p key={response.id}>
              {label(response.disposition)}
              {response.reason ? `: ${response.reason}` : ''}
              {response.fixed_version_id ? ' — linked to revised version' : ''}
            </p>
          ))}
        </div>
      )}
      {detail.feedback.length > 0 && (
        <div className={styles.historyEntry}>
          <strong>Compliance feedback</strong>
          {detail.feedback.map((feedback) => (
            <p key={feedback.id}>
              {label(feedback.assessment)} by {feedback.actor_id}
              {feedback.comment ? `: ${feedback.comment}` : ''}
            </p>
          ))}
        </div>
      )}
      {canRespond && (
        <>
          <div className={styles.actions}>
            <button
              type="button"
              className={styles.secondary}
              disabled={busy}
              onClick={() => onRespond(finding.id, 'accepted', null)}
            >
              Accept
            </button>
            <button
              type="button"
              className={styles.secondary}
              disabled={busy}
              onClick={() => setDisputing(!disputing)}
            >
              Dispute
            </button>
          </div>
          {disputing && (
            <form
              onSubmit={(event) => {
                event.preventDefault();
                if (reason.trim()) onRespond(finding.id, 'disputed', reason.trim());
              }}
            >
              <label htmlFor={`reason-${finding.id}`}>Reason for dispute</label>
              <textarea
                id={`reason-${finding.id}`}
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                required
                maxLength={10000}
              />
              <button disabled={busy || !reason.trim()}>Submit dispute</button>
            </form>
          )}
          <p className={styles.muted}>Acceptance alone does not mean the issue is fixed.</p>
        </>
      )}
      {canFeedback && (
        <div className={styles.actions}>
          <span>Assess finding:</span>
          <button
            type="button"
            className={styles.secondary}
            disabled={busy}
            onClick={() => onFeedback(finding.id, 'correct')}
          >
            Correct
          </button>
          <button
            type="button"
            className={styles.secondary}
            disabled={busy}
            onClick={() => onFeedback(finding.id, 'incorrect')}
          >
            Incorrect
          </button>
        </div>
      )}
    </article>
  );
}
