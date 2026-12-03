export type UserRole = 'marketing' | 'compliance';
export type SubmissionStatus =
  'SUBMITTED' | 'AI_REVIEWED' | 'PENDING_COMPLIANCE' | 'APPROVED' | 'RETURNED' | 'REJECTED';
export type MarketingChannel = 'email' | 'social' | 'web' | 'print' | 'radio' | 'mailer';
export type ProductType =
  'deposit' | 'loan' | 'mortgage' | 'credit_card' | 'investment' | 'general';
export type MarketingDisposition = 'accepted' | 'disputed';
export type DecisionOutcome = 'approve' | 'return' | 'reject';
export type FeedbackAssessment = 'correct' | 'incorrect';

export interface Submission {
  readonly id: string;
  readonly title: string;
  readonly channel: MarketingChannel;
  readonly product_type: ProductType;
  readonly status: SubmissionStatus;
  readonly current_version_number: number;
  readonly revision: number;
  readonly created_by: string;
  readonly created_at: string;
  readonly updated_at: string;
}

export interface SubmissionVersion {
  readonly id: string;
  readonly submission_id: string;
  readonly version_number: number;
  readonly parent_version_id: string | null;
  readonly content: string;
  readonly content_hash: string;
  readonly created_by: string;
  readonly created_at: string;
}

export interface ComplianceFinding {
  readonly id: string;
  readonly review_run_id: string;
  readonly issue_code: string;
  readonly regulation: string;
  readonly offending_text: string | null;
  readonly explanation: string;
  readonly suggested_fix: string;
  readonly severity: 'high' | 'medium' | 'low';
  readonly confidence: number;
}

export interface MarketingResponse {
  readonly id: string;
  readonly disposition: MarketingDisposition;
  readonly reason: string | null;
  readonly fixed_version_id: string | null;
  readonly actor_id: string;
  readonly created_at: string;
}

export interface ComplianceFeedback {
  readonly id: string;
  readonly assessment: FeedbackAssessment;
  readonly comment: string | null;
  readonly actor_id: string;
  readonly created_at: string;
}

export interface FindingDetail {
  readonly finding: ComplianceFinding;
  readonly requires_human_judgment: boolean;
  readonly responses: readonly MarketingResponse[];
  readonly feedback: readonly ComplianceFeedback[];
}

export interface ReviewDetail {
  readonly id: string;
  readonly version_id: string;
  readonly status: 'PENDING' | 'RUNNING' | 'SUCCEEDED' | 'FAILED';
  readonly provider: string;
  readonly model_identifier: string;
  readonly prompt_version: string;
  readonly regulatory_reference_version: string;
  readonly taxonomy_version: string;
  readonly started_at: string;
  readonly completed_at: string | null;
  readonly duration_ms: number | null;
  readonly input_tokens: number | null;
  readonly output_tokens: number | null;
  readonly error_category: string | null;
  readonly findings: readonly FindingDetail[];
}

export interface ComplianceDecision {
  readonly id: string;
  readonly outcome: DecisionOutcome;
  readonly comments: string | null;
  readonly actor_id: string;
  readonly created_at: string;
}

export interface VersionDetail {
  readonly version: SubmissionVersion;
  readonly reviews: readonly ReviewDetail[];
  readonly decisions: readonly ComplianceDecision[];
}

export interface SubmissionDetail {
  readonly submission: Submission;
  readonly versions: readonly VersionDetail[];
}

export interface AuditEvent {
  readonly id: string;
  readonly actor_id: string;
  readonly actor_role: string;
  readonly action: string;
  readonly version_id: string;
  readonly created_at: string;
  readonly metadata: Readonly<Record<string, unknown>>;
}

export interface VersionComparison {
  readonly from_version: number;
  readonly to_version: number;
  readonly unified_diff: string;
}

export interface NewSubmission {
  readonly title: string;
  readonly channel: MarketingChannel;
  readonly product_type: ProductType;
  readonly content: string;
}

export interface ExpectedState {
  readonly expected_version: number;
  readonly expected_revision: number;
}

export function expectedState(detail: SubmissionDetail): ExpectedState {
  return {
    expected_version: detail.submission.current_version_number,
    expected_revision: detail.submission.revision,
  };
}
