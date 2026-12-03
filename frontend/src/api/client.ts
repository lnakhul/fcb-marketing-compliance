import type {
  AuditEvent,
  DecisionOutcome,
  ExpectedState,
  FeedbackAssessment,
  MarketingDisposition,
  NewSubmission,
  Submission,
  SubmissionDetail,
  UserRole,
  VersionComparison,
} from './contracts';
import {
  isAuditList,
  isRecord,
  isSubmissionDetail,
  isSubmissionList,
  isVersionComparison,
} from './validation';

export interface HealthResponse {
  readonly status: 'ok';
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly submissionId: string | null;

  constructor(status: number, code: string, message: string, submissionId: string | null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.submissionId = submissionId;
  }
}

async function request<T>(
  role: UserRole,
  path: string,
  validate: (value: unknown) => value is T,
  payload?: object,
  idempotencyKey?: string,
): Promise<T> {
  const headers: Record<string, string> = { 'X-Demo-User': role };
  if (payload !== undefined) headers['Content-Type'] = 'application/json';
  if (idempotencyKey !== undefined) headers['Idempotency-Key'] = idempotencyKey;
  const response = await fetch(`/api${path}`, {
    method: payload === undefined ? 'GET' : 'POST',
    headers,
    ...(payload === undefined ? {} : { body: JSON.stringify(payload) }),
  });
  if (!response.ok) {
    let body: unknown;
    try {
      body = await response.json();
    } catch (error) {
      if (!(error instanceof SyntaxError)) throw error;
    }
    throw new ApiError(
      response.status,
      isRecord(body) && typeof body.code === 'string' ? body.code : 'http_error',
      isRecord(body) && typeof body.message === 'string'
        ? body.message
        : `Request failed with status ${response.status}.`,
      isRecord(body) && typeof body.submission_id === 'string' ? body.submission_id : null,
    );
  }
  const body: unknown = await response.json();
  if (!validate(body)) {
    throw new Error('The server returned an invalid response.');
  }
  return body;
}

export const workflowApi = {
  list: (role: UserRole): Promise<Submission[]> => request(role, '/submissions', isSubmissionList),
  detail: (role: UserRole, id: string): Promise<SubmissionDetail> =>
    request(role, `/submissions/${encodeURIComponent(id)}`, isSubmissionDetail),
  create: (role: UserRole, payload: NewSubmission, key: string): Promise<SubmissionDetail> =>
    request(role, '/submissions', isSubmissionDetail, payload, key),
  revise: (
    role: UserRole,
    id: string,
    state: ExpectedState,
    content: string,
    fixedFindingIds: readonly string[],
  ): Promise<SubmissionDetail> =>
    request(role, `/submissions/${encodeURIComponent(id)}/versions`, isSubmissionDetail, {
      ...state,
      content,
      fixed_finding_ids: fixedFindingIds,
    }),
  retry: (role: UserRole, id: string, state: ExpectedState): Promise<SubmissionDetail> =>
    request(role, `/submissions/${encodeURIComponent(id)}/reviews`, isSubmissionDetail, state),
  respond: (
    role: UserRole,
    id: string,
    state: ExpectedState,
    disposition: MarketingDisposition,
    reason: string | null,
  ): Promise<SubmissionDetail> =>
    request(role, `/findings/${encodeURIComponent(id)}/responses`, isSubmissionDetail, {
      ...state,
      disposition,
      reason,
    }),
  send: (role: UserRole, id: string, state: ExpectedState): Promise<SubmissionDetail> =>
    request(
      role,
      `/submissions/${encodeURIComponent(id)}/submit-to-compliance`,
      isSubmissionDetail,
      state,
    ),
  decide: (
    role: UserRole,
    id: string,
    state: ExpectedState,
    decision: DecisionOutcome,
    comments: string | null,
  ): Promise<SubmissionDetail> =>
    request(role, `/submissions/${encodeURIComponent(id)}/decisions`, isSubmissionDetail, {
      ...state,
      decision,
      comments,
    }),
  feedback: (
    role: UserRole,
    id: string,
    state: ExpectedState,
    assessment: FeedbackAssessment,
  ): Promise<SubmissionDetail> =>
    request(role, `/findings/${encodeURIComponent(id)}/feedback`, isSubmissionDetail, {
      ...state,
      assessment,
    }),
  audit: (role: UserRole, id: string): Promise<AuditEvent[]> =>
    request(role, `/submissions/${encodeURIComponent(id)}/audit`, isAuditList),
  compare: (role: UserRole, id: string, from: number, to: number): Promise<VersionComparison> =>
    request(
      role,
      `/submissions/${encodeURIComponent(id)}/versions/compare?from_version=${from}&to_version=${to}`,
      isVersionComparison,
    ),
};

export async function getHealth(): Promise<HealthResponse> {
  const response = await fetch('/api/health');
  if (!response.ok) {
    throw new Error(`Health request failed with status ${response.status}.`);
  }
  const body: unknown = await response.json();
  if (typeof body !== 'object' || body === null || !('status' in body) || body.status !== 'ok') {
    throw new Error('The server returned an invalid health response.');
  }
  return { status: body.status };
}
