import type { FindingDetail } from '../api/contracts';
import styles from '../App.module.css';

export function Advertisement({
  content,
  findings,
}: {
  readonly content: string;
  readonly findings: readonly FindingDetail[];
}) {
  const spans = findings
    .flatMap(({ finding }) => {
      if (!finding.offending_text) return [];
      const start = content.indexOf(finding.offending_text);
      return start < 0 ? [] : [{ start, end: start + finding.offending_text.length }];
    })
    .sort((left, right) => left.start - right.start || right.end - left.end);
  const parts: React.ReactNode[] = [];
  let offset = 0;
  for (const span of spans) {
    if (span.start < offset) continue;
    parts.push(content.slice(offset, span.start));
    parts.push(
      <mark key={`${span.start}-${span.end}`}>{content.slice(span.start, span.end)}</mark>,
    );
    offset = span.end;
  }
  parts.push(content.slice(offset));
  return <div className={styles.advertisement}>{parts}</div>;
}
