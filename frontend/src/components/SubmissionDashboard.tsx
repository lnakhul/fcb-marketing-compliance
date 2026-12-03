import { useEffect, useState } from 'react';
import { workflowApi } from '../api/client';
import type { Submission, SubmissionStatus, UserRole } from '../api/contracts';
import styles from '../App.module.css';
import { formatDate, label } from './format';

const statuses: readonly SubmissionStatus[] = [
  'SUBMITTED',
  'AI_REVIEWED',
  'PENDING_COMPLIANCE',
  'APPROVED',
  'RETURNED',
  'REJECTED',
];

export function SubmissionDashboard({
  role,
  onOpen,
  onNew,
}: {
  readonly role: UserRole;
  readonly onOpen: (id: string) => void;
  readonly onNew: () => void;
}) {
  const [submissions, setSubmissions] = useState<Submission[] | null>(null);
  const [error, setError] = useState('');
  const [filter, setFilter] = useState('all');
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    workflowApi.list(role).then(
      (result) => {
        if (active) setSubmissions(result);
      },
      (reason: unknown) => {
        if (active)
          setError(reason instanceof Error ? reason.message : 'Unable to load submissions.');
      },
    );
    return () => {
      active = false;
    };
  }, [role, reload]);

  const visible = submissions?.filter(
    (submission) => filter === 'all' || submission.status === filter,
  );
  return (
    <section>
      <div className={styles.pageHeading}>
        <div>
          <p className={styles.eyebrow}>WORKSPACE</p>
          <h1>Submissions</h1>
          <p>Track marketing materials through human compliance review.</p>
        </div>
        {role === 'marketing' && <button onClick={onNew}>New submission</button>}
      </div>
      <div className={styles.toolbar}>
        <label htmlFor="status-filter">Filter by status</label>
        <select
          id="status-filter"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
        >
          <option value="all">All statuses</option>
          {statuses.map((status) => (
            <option key={status} value={status}>
              {label(status)}
            </option>
          ))}
        </select>
      </div>
      {error && (
        <div role="alert" className={styles.error}>
          {error}{' '}
          <button
            className={styles.secondary}
            onClick={() => {
              setError('');
              setSubmissions(null);
              setReload(reload + 1);
            }}
          >
            Try again
          </button>
        </div>
      )}
      {!error && submissions === null && <p role="status">Loading submissions...</p>}
      {visible && visible.length === 0 && (
        <div className={styles.card}>No submissions match this view.</div>
      )}
      {visible && visible.length > 0 && (
        <div className={styles.tableWrap}>
          <table>
            <thead>
              <tr>
                <th>Title</th>
                <th>Product</th>
                <th>Channel</th>
                <th>Status</th>
                <th>Version</th>
                <th>Last updated</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((submission) => (
                <tr key={submission.id}>
                  <td>
                    <button className={styles.link} onClick={() => onOpen(submission.id)}>
                      {submission.title}
                    </button>
                  </td>
                  <td>{label(submission.product_type)}</td>
                  <td>{label(submission.channel)}</td>
                  <td>
                    <span className={styles.status}>{label(submission.status)}</span>
                  </td>
                  <td>V{submission.current_version_number}</td>
                  <td>{formatDate(submission.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
