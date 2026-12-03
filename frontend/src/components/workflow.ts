import type { FindingDetail, SubmissionDetail, VersionDetail } from '../api/contracts';

export function latestReview(version: VersionDetail) {
  return version.reviews.at(-1);
}

export function unresolvedHighFindings(detail: SubmissionDetail): FindingDetail[] {
  const unresolved: FindingDetail[] = [];
  for (const version of detail.versions) {
    const review = latestReview(version);
    if (review?.status !== 'SUCCEEDED') continue;
    for (const finding of review.findings) {
      if (finding.finding.severity !== 'high') continue;
      const response = finding.responses.at(-1);
      if (response?.disposition === 'disputed') continue;
      const fixedVersion = detail.versions.find(
        (entry) => entry.version.id === response?.fixed_version_id,
      );
      const fixedReview = fixedVersion && latestReview(fixedVersion);
      if (
        response?.disposition === 'accepted' &&
        fixedReview?.status === 'SUCCEEDED' &&
        !fixedReview.findings.some(
          (entry) => entry.finding.issue_code === finding.finding.issue_code,
        )
      )
        continue;
      unresolved.push(finding);
    }
  }
  return unresolved;
}

export function acceptedFindings(detail: SubmissionDetail): FindingDetail[] {
  return detail.versions.flatMap((version) => {
    const review = latestReview(version);
    if (review?.status !== 'SUCCEEDED') return [];
    return review.findings.filter(
      (finding) => finding.responses.at(-1)?.disposition === 'accepted',
    );
  });
}
