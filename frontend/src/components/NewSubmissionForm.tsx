import { useRef, useState, type FormEvent } from 'react';
import { ApiError, workflowApi } from '../api/client';
import type { MarketingChannel, NewSubmission, ProductType, UserRole } from '../api/contracts';
import styles from '../App.module.css';
import { label } from './format';

const channels: readonly MarketingChannel[] = [
  'email',
  'social',
  'web',
  'print',
  'radio',
  'mailer',
];
const products: readonly ProductType[] = [
  'deposit',
  'loan',
  'mortgage',
  'credit_card',
  'investment',
  'general',
];

export function NewSubmissionForm({
  role,
  onOpen,
  onCancel,
}: {
  readonly role: UserRole;
  readonly onOpen: (id: string) => void;
  readonly onCancel: () => void;
}) {
  const [title, setTitle] = useState('');
  const [channel, setChannel] = useState<MarketingChannel>('web');
  const [product, setProduct] = useState<ProductType>('deposit');
  const [content, setContent] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [failedSubmissionId, setFailedSubmissionId] = useState<string | null>(null);
  const attempt = useRef<{ payload: string; key: string } | null>(null);

  async function upload(file: File | undefined): Promise<void> {
    if (!file) return;
    if (!/\.(txt|md|markdown)$/i.test(file.name)) {
      setError('Choose a plain-text or Markdown file (.txt, .md, or .markdown).');
      return;
    }
    if (file.size > 100_000) {
      setError('The file must be no larger than 100,000 bytes.');
      return;
    }
    try {
      setContent(await file.text());
      setError('');
    } catch {
      setError('The selected file could not be read.');
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    if (!title.trim() || !content.trim()) {
      setError('Enter a title and advertisement content.');
      return;
    }
    const payload: NewSubmission = { title, channel, product_type: product, content };
    const serialized = JSON.stringify(payload);
    if (attempt.current?.payload !== serialized) {
      attempt.current = { payload: serialized, key: crypto.randomUUID() };
    }
    setBusy(true);
    setError('');
    setFailedSubmissionId(null);
    try {
      const result = await workflowApi.create(role, payload, attempt.current.key);
      onOpen(result.submission.id);
    } catch (reason) {
      const message =
        reason instanceof Error ? reason.message : 'Unable to submit the advertisement.';
      setError(
        reason instanceof ApiError
          ? message
          : `${message} The outcome may be unknown; retry unchanged or check submissions before starting another request.`,
      );
      if (reason instanceof ApiError) setFailedSubmissionId(reason.submissionId);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className={styles.narrow}>
      <p className={styles.eyebrow}>MARKETING / NEW SUBMISSION</p>
      <h1>Submit an advertisement</h1>
      <p>Use synthetic material only. The AI review will start after submission.</p>
      <form
        className={styles.card}
        onSubmit={(event) => {
          void submit(event);
        }}
      >
        <label htmlFor="title">Title</label>
        <input
          id="title"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          maxLength={200}
          required
        />
        <div className={styles.formGrid}>
          <div>
            <label htmlFor="channel">Channel</label>
            <select
              id="channel"
              value={channel}
              onChange={(event) => {
                const value = channels.find((entry) => entry === event.target.value);
                if (value) setChannel(value);
              }}
            >
              {channels.map((value) => (
                <option key={value} value={value}>
                  {label(value)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="product">Product type</label>
            <select
              id="product"
              value={product}
              onChange={(event) => {
                const value = products.find((entry) => entry === event.target.value);
                if (value) setProduct(value);
              }}
            >
              {products.map((value) => (
                <option key={value} value={value}>
                  {label(value)}
                </option>
              ))}
            </select>
          </div>
        </div>
        <label htmlFor="upload">Upload plain text or Markdown (optional)</label>
        <input
          id="upload"
          type="file"
          accept=".txt,.md,.markdown,text/plain,text/markdown"
          onChange={(event) => {
            void upload(event.target.files?.[0]);
          }}
        />
        <label htmlFor="content">Advertisement content</label>
        <textarea
          id="content"
          rows={14}
          maxLength={100_000}
          value={content}
          onChange={(event) => setContent(event.target.value)}
          required
        />
        {error && (
          <div role="alert" className={styles.error}>
            {error}
            {failedSubmissionId && (
              <>
                {' '}
                The submission was saved.{' '}
                <button
                  type="button"
                  className={styles.link}
                  onClick={() => onOpen(failedSubmissionId)}
                >
                  Open failed review
                </button>
              </>
            )}
          </div>
        )}
        {busy && <p role="status">Submitting and running AI review. This may take a moment...</p>}
        <div className={styles.actions}>
          <button disabled={busy}>Submit for AI review</button>
          <button type="button" className={styles.secondary} disabled={busy} onClick={onCancel}>
            Cancel
          </button>
        </div>
      </form>
    </section>
  );
}
