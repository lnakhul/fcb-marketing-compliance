import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { workflowApi } from '../api/client';
import type { SubmissionDetail } from '../api/contracts';
import { SubmissionReview } from './SubmissionReview';
import { unresolvedHighFindings } from './workflow';

function fixture(
  status: SubmissionDetail['submission']['status'] = 'AI_REVIEWED',
): SubmissionDetail {
  return {
    submission: {
      id: 'submission-1',
      title: 'Checking campaign',
      channel: 'web',
      product_type: 'deposit',
      status,
      current_version_number: 1,
      revision: 3,
      created_by: 'marketing',
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    },
    versions: [
      {
        version: {
          id: 'version-1',
          submission_id: 'submission-1',
          version_number: 1,
          parent_version_id: null,
          content: 'Free checking. <script>alert(1)</script>',
          content_hash: 'hash',
          created_by: 'marketing',
          created_at: '2026-01-01T00:00:00Z',
        },
        reviews: [
          {
            id: 'review-1',
            version_id: 'version-1',
            status: 'SUCCEEDED',
            provider: 'fake',
            model_identifier: 'fixture',
            prompt_version: 'v1',
            regulatory_reference_version: 'hash',
            taxonomy_version: 'v1',
            started_at: '2026-01-01T00:00:00Z',
            completed_at: '2026-01-01T00:00:01Z',
            duration_ms: 100,
            input_tokens: null,
            output_tokens: null,
            error_category: null,
            findings: [
              {
                finding: {
                  id: 'finding-1',
                  review_run_id: 'review-1',
                  issue_code: 'TEST_CODE',
                  regulation: '12 CFR 1030.8',
                  offending_text: 'Free checking.',
                  explanation: 'A possible issue.',
                  suggested_fix: 'Confirm the wording.',
                  severity: 'high',
                  confidence: 0.6,
                },
                requires_human_judgment: true,
                responses: [],
                feedback: [],
              },
            ],
          },
        ],
        decisions: [],
      },
    ],
  };
}

afterEach(() => vi.restoreAllMocks());

test('shows low confidence, safe exact evidence, and blocks unresolved high findings', async () => {
  vi.spyOn(workflowApi, 'detail').mockResolvedValue(fixture());
  const { container } = render(
    <SubmissionReview id="submission-1" role="marketing" onBack={() => {}} />,
  );
  expect(await screen.findByText(/low confidence.*human judgment/i)).toBeVisible();
  expect(screen.getByText(/cannot send to compliance yet/i)).toBeVisible();
  expect(screen.getByRole('button', { name: 'Send to Compliance' })).toBeDisabled();
  expect(container.querySelector('mark')).toHaveTextContent('Free checking.');
  expect(container.querySelector('script')).toBeNull();
  expect(screen.getByText(/<script>alert\(1\)<\/script>/)).toBeVisible();
});

test('records a dispute with the current version and revision', async () => {
  const detail = fixture();
  vi.spyOn(workflowApi, 'detail').mockResolvedValue(detail);
  const respond = vi.spyOn(workflowApi, 'respond').mockResolvedValue(detail);
  render(<SubmissionReview id="submission-1" role="marketing" onBack={() => {}} />);
  fireEvent.click(await screen.findByRole('button', { name: 'Dispute' }));
  const submit = screen.getByRole('button', { name: 'Submit dispute' });
  expect(submit).toBeDisabled();
  fireEvent.change(screen.getByLabelText('Reason for dispute'), {
    target: { value: 'Not applicable.' },
  });
  fireEvent.click(submit);
  await waitFor(() =>
    expect(respond).toHaveBeenCalledWith(
      'marketing',
      'finding-1',
      { expected_version: 1, expected_revision: 3 },
      'disputed',
      'Not applicable.',
    ),
  );
  expect(await screen.findByText('Marketing response recorded.')).toBeVisible();
});

test('acceptance remains distinct from a fix and can be linked during revision', async () => {
  const detail = fixture();
  const finding = detail.versions[0].reviews[0].findings[0];
  const accepted: SubmissionDetail = {
    ...detail,
    versions: [
      {
        ...detail.versions[0],
        reviews: [
          {
            ...detail.versions[0].reviews[0],
            findings: [
              {
                ...finding,
                responses: [
                  {
                    id: 'response-1',
                    disposition: 'accepted',
                    reason: null,
                    fixed_version_id: null,
                    actor_id: 'marketing',
                    created_at: '2026-01-01T00:00:00Z',
                  },
                ],
              },
            ],
          },
        ],
      },
    ],
  };
  vi.spyOn(workflowApi, 'detail').mockResolvedValue(detail);
  const respond = vi.spyOn(workflowApi, 'respond').mockResolvedValue(accepted);
  const revise = vi.spyOn(workflowApi, 'revise').mockResolvedValue(accepted);
  render(<SubmissionReview id="submission-1" role="marketing" onBack={() => {}} />);
  fireEvent.click(await screen.findByRole('button', { name: 'Accept' }));
  await waitFor(() =>
    expect(respond).toHaveBeenCalledWith(
      'marketing',
      'finding-1',
      expect.anything(),
      'accepted',
      null,
    ),
  );
  expect(await screen.findByText(/accepted, not verified fixed/i)).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Revise content' }));
  fireEvent.change(screen.getByLabelText('Revised advertisement'), {
    target: { value: 'Revised ad.' },
  });
  fireEvent.click(screen.getByRole('checkbox', { name: 'TEST_CODE' }));
  fireEvent.click(screen.getByRole('button', { name: 'Save revision and run AI review' }));
  await waitFor(() =>
    expect(revise).toHaveBeenCalledWith(
      'marketing',
      'submission-1',
      expect.anything(),
      'Revised ad.',
      ['finding-1'],
    ),
  );
});

test('requires a confirmation and return comment for compliance decisions and permits feedback', async () => {
  const detail = fixture('PENDING_COMPLIANCE');
  vi.spyOn(workflowApi, 'detail').mockResolvedValue(detail);
  const decide = vi.spyOn(workflowApi, 'decide').mockResolvedValue(detail);
  const feedback = vi.spyOn(workflowApi, 'feedback').mockResolvedValue(detail);
  render(<SubmissionReview id="submission-1" role="compliance" onBack={() => {}} />);
  expect(await screen.findByRole('button', { name: 'Return' })).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Accept' })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Correct' }));
  await waitFor(() =>
    expect(feedback).toHaveBeenCalledWith('compliance', 'finding-1', expect.anything(), 'correct'),
  );
  fireEvent.click(screen.getByRole('button', { name: 'Return' }));
  expect(decide).not.toHaveBeenCalled();
  expect(screen.getByRole('button', { name: 'Confirm return' })).toBeDisabled();
  fireEvent.change(screen.getByLabelText('Comments (required)'), {
    target: { value: 'Please revise.' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Confirm return' }));
  await waitFor(() =>
    expect(decide).toHaveBeenCalledWith(
      'compliance',
      'submission-1',
      expect.anything(),
      'return',
      'Please revise.',
    ),
  );
});

test('distinguishes a clean review from approval and exposes failures with retry', async () => {
  const detail = fixture();
  const version = detail.versions[0];
  const clean: SubmissionDetail = {
    ...detail,
    versions: [{ ...version, reviews: [{ ...version.reviews[0], findings: [] }] }],
  };
  const failed: SubmissionDetail = {
    ...detail,
    submission: { ...detail.submission, status: 'SUBMITTED' },
    versions: [
      {
        ...version,
        reviews: [
          {
            ...version.reviews[0],
            status: 'FAILED',
            error_category: 'provider_timeout',
            findings: [],
          },
        ],
      },
    ],
  };
  vi.spyOn(workflowApi, 'detail').mockResolvedValue(failed);
  const retry = vi.spyOn(workflowApi, 'retry').mockResolvedValue(clean);
  render(<SubmissionReview id="submission-1" role="marketing" onBack={() => {}} />);
  expect(await screen.findByText(/AI review failed/i)).toBeVisible();
  expect(screen.queryByText(/No findings were identified/i)).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Retry review' }));
  await waitFor(() => expect(retry).toHaveBeenCalled());
  expect(
    await screen.findByText(/No findings were identified.*not Compliance approval/i),
  ).toBeVisible();
});

test('shows historical findings, diff, and audit provenance', async () => {
  const detail = fixture('PENDING_COMPLIANCE');
  const second = {
    ...detail.versions[0],
    version: {
      ...detail.versions[0].version,
      id: 'version-2',
      version_number: 2,
      content: 'Updated content.',
    },
    reviews: [],
  };
  vi.spyOn(workflowApi, 'detail').mockResolvedValue({
    ...detail,
    submission: { ...detail.submission, current_version_number: 2 },
    versions: [detail.versions[0], second],
  });
  vi.spyOn(workflowApi, 'audit').mockResolvedValue([
    {
      id: 'audit-1',
      actor_id: 'review-engine',
      actor_role: 'SYSTEM',
      action: 'review.started',
      version_id: 'version-1',
      created_at: '2026-01-01T00:00:00Z',
      metadata: { review_run_id: 'review-1' },
    },
  ]);
  vi.spyOn(workflowApi, 'compare').mockResolvedValue({
    from_version: 1,
    to_version: 2,
    unified_diff: '-old\n+new\n',
  });
  render(<SubmissionReview id="submission-1" role="compliance" onBack={() => {}} />);
  fireEvent.click(await screen.findByRole('button', { name: 'Version & audit history' }));
  expect(await screen.findByText(/Model: fixture.*Prompt: v1/)).toBeVisible();
  expect(await screen.findByText('-old')).toBeVisible();
  expect(screen.getByText('+new')).toBeVisible();
  fireEvent.change(screen.getByLabelText('View version'), { target: { value: '1' } });
  const history = screen.getByRole('heading', { name: 'Findings for version 1' }).parentElement;
  expect(history).not.toBeNull();
  if (history) expect(within(history).getByText('TEST_CODE')).toBeVisible();
});

test('offers a dispute for an already accepted but unresolved historical high finding', async () => {
  const detail = fixture();
  const first = detail.versions[0];
  const review = first.reviews[0];
  const finding = review.findings[0];
  const revised = {
    ...detail,
    submission: { ...detail.submission, current_version_number: 2 },
    versions: [
      {
        ...first,
        reviews: [
          {
            ...review,
            findings: [
              {
                ...finding,
                responses: [
                  {
                    id: 'response-1',
                    disposition: 'accepted' as const,
                    reason: null,
                    fixed_version_id: null,
                    actor_id: 'marketing',
                    created_at: '2026-01-01T00:00:00Z',
                  },
                ],
              },
            ],
          },
        ],
      },
      {
        ...first,
        version: { ...first.version, id: 'version-2', version_number: 2 },
        reviews: [{ ...review, id: 'review-2', version_id: 'version-2', findings: [] }],
      },
    ],
  };
  vi.spyOn(workflowApi, 'detail').mockResolvedValue(revised);
  vi.spyOn(workflowApi, 'audit').mockResolvedValue([]);
  vi.spyOn(workflowApi, 'compare').mockResolvedValue({
    from_version: 1,
    to_version: 2,
    unified_diff: '',
  });
  const respond = vi.spyOn(workflowApi, 'respond').mockResolvedValue(revised);
  render(<SubmissionReview id="submission-1" role="marketing" onBack={() => {}} />);
  fireEvent.click(await screen.findByRole('button', { name: 'Version & audit history' }));
  fireEvent.change(screen.getByLabelText('View version'), { target: { value: '1' } });
  fireEvent.click(screen.getByRole('button', { name: 'Dispute' }));
  const reason = 'The offer was for a non-deposit product.';
  fireEvent.change(screen.getByLabelText('Reason for dispute'), { target: { value: reason } });
  fireEvent.click(screen.getByRole('button', { name: 'Submit dispute' }));
  await waitFor(() =>
    expect(respond).toHaveBeenCalledWith(
      'marketing',
      finding.finding.id,
      expect.anything(),
      'disputed',
      reason,
    ),
  );
});

test('requires a successful linked review without the issue to resolve an accepted high finding', () => {
  const detail = fixture();
  const firstVersion = detail.versions[0];
  const firstReview = firstVersion.reviews[0];
  const finding = firstReview.findings[0];
  const acceptedFinding = {
    ...finding,
    responses: [
      {
        id: 'response-1',
        disposition: 'accepted' as const,
        reason: null,
        fixed_version_id: 'version-2',
        actor_id: 'marketing',
        created_at: '2026-01-01T00:00:00Z',
      },
    ],
  };
  const first = { ...firstVersion, reviews: [{ ...firstReview, findings: [acceptedFinding] }] };
  const second = {
    ...firstVersion,
    version: { ...firstVersion.version, id: 'version-2', version_number: 2 },
    reviews: [
      {
        ...firstReview,
        id: 'review-2',
        version_id: 'version-2',
        status: 'FAILED' as const,
        findings: [],
      },
    ],
  };
  const revised = { ...detail, versions: [first, second] };
  expect(unresolvedHighFindings(revised)).toHaveLength(1);
  const repeated = {
    ...second,
    reviews: [{ ...second.reviews[0], status: 'SUCCEEDED' as const, findings: [finding] }],
  };
  expect(unresolvedHighFindings({ ...detail, versions: [first, repeated] })).toHaveLength(2);
  const clean = { ...second, reviews: [{ ...second.reviews[0], status: 'SUCCEEDED' as const }] };
  expect(unresolvedHighFindings({ ...detail, versions: [first, clean] })).toHaveLength(0);
});
