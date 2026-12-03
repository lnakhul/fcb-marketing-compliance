import type {
  AuditEvent,
  ComplianceDecision,
  ComplianceFeedback,
  ComplianceFinding,
  FindingDetail,
  MarketingResponse,
  ReviewDetail,
  Submission,
  SubmissionDetail,
  SubmissionVersion,
  VersionComparison,
  VersionDetail,
} from './contracts';

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function strings(value: Record<string, unknown>, ...keys: string[]): boolean {
  return keys.every((key) => typeof value[key] === 'string');
}

function nullableString(value: unknown): boolean {
  return value === null || typeof value === 'string';
}

function finiteNumber(value: unknown): boolean {
  return typeof value === 'number' && Number.isFinite(value);
}

function nullableNumber(value: unknown): boolean {
  return value === null || finiteNumber(value);
}

function oneOf(value: unknown, options: readonly string[]): boolean {
  return typeof value === 'string' && options.some((option) => option === value);
}

function arrayOf<T>(value: unknown, guard: (entry: unknown) => entry is T): value is T[] {
  return Array.isArray(value) && value.every(guard);
}

function isSubmission(value: unknown): value is Submission {
  return (
    isRecord(value) &&
    strings(value, 'id', 'title', 'created_by', 'created_at', 'updated_at') &&
    oneOf(value.channel, ['email', 'social', 'web', 'print', 'radio', 'mailer']) &&
    oneOf(value.product_type, [
      'deposit',
      'loan',
      'mortgage',
      'credit_card',
      'investment',
      'general',
    ]) &&
    oneOf(value.status, [
      'SUBMITTED',
      'AI_REVIEWED',
      'PENDING_COMPLIANCE',
      'APPROVED',
      'RETURNED',
      'REJECTED',
    ]) &&
    finiteNumber(value.current_version_number) &&
    finiteNumber(value.revision)
  );
}

export function isSubmissionList(value: unknown): value is Submission[] {
  return arrayOf(value, isSubmission);
}

function isVersion(value: unknown): value is SubmissionVersion {
  return (
    isRecord(value) &&
    strings(value, 'id', 'submission_id', 'content', 'content_hash', 'created_by', 'created_at') &&
    finiteNumber(value.version_number) &&
    nullableString(value.parent_version_id)
  );
}

function isFinding(value: unknown): value is ComplianceFinding {
  return (
    isRecord(value) &&
    strings(
      value,
      'id',
      'review_run_id',
      'issue_code',
      'regulation',
      'explanation',
      'suggested_fix',
    ) &&
    nullableString(value.offending_text) &&
    oneOf(value.severity, ['high', 'medium', 'low']) &&
    finiteNumber(value.confidence) &&
    typeof value.confidence === 'number' &&
    value.confidence >= 0 &&
    value.confidence <= 1
  );
}

function isMarketingResponse(value: unknown): value is MarketingResponse {
  return (
    isRecord(value) &&
    strings(value, 'id', 'actor_id', 'created_at') &&
    oneOf(value.disposition, ['accepted', 'disputed']) &&
    nullableString(value.reason) &&
    nullableString(value.fixed_version_id)
  );
}

function isFeedback(value: unknown): value is ComplianceFeedback {
  return (
    isRecord(value) &&
    strings(value, 'id', 'actor_id', 'created_at') &&
    oneOf(value.assessment, ['correct', 'incorrect']) &&
    nullableString(value.comment)
  );
}

function isFindingDetail(value: unknown): value is FindingDetail {
  return (
    isRecord(value) &&
    isFinding(value.finding) &&
    typeof value.requires_human_judgment === 'boolean' &&
    arrayOf(value.responses, isMarketingResponse) &&
    arrayOf(value.feedback, isFeedback)
  );
}

function isReview(value: unknown): value is ReviewDetail {
  return (
    isRecord(value) &&
    strings(
      value,
      'id',
      'version_id',
      'provider',
      'model_identifier',
      'prompt_version',
      'regulatory_reference_version',
      'taxonomy_version',
      'started_at',
    ) &&
    oneOf(value.status, ['PENDING', 'RUNNING', 'SUCCEEDED', 'FAILED']) &&
    nullableString(value.completed_at) &&
    nullableString(value.error_category) &&
    nullableNumber(value.duration_ms) &&
    nullableNumber(value.input_tokens) &&
    nullableNumber(value.output_tokens) &&
    arrayOf(value.findings, isFindingDetail)
  );
}

function isDecision(value: unknown): value is ComplianceDecision {
  return (
    isRecord(value) &&
    strings(value, 'id', 'actor_id', 'created_at') &&
    oneOf(value.outcome, ['approve', 'return', 'reject']) &&
    nullableString(value.comments)
  );
}

function isVersionDetail(value: unknown): value is VersionDetail {
  return (
    isRecord(value) &&
    isVersion(value.version) &&
    arrayOf(value.reviews, isReview) &&
    arrayOf(value.decisions, isDecision)
  );
}

export function isSubmissionDetail(value: unknown): value is SubmissionDetail {
  return (
    isRecord(value) && isSubmission(value.submission) && arrayOf(value.versions, isVersionDetail)
  );
}

function isAuditEvent(value: unknown): value is AuditEvent {
  return (
    isRecord(value) &&
    strings(value, 'id', 'actor_id', 'actor_role', 'action', 'version_id', 'created_at') &&
    isRecord(value.metadata)
  );
}

export function isAuditList(value: unknown): value is AuditEvent[] {
  return arrayOf(value, isAuditEvent);
}

export function isVersionComparison(value: unknown): value is VersionComparison {
  return (
    isRecord(value) &&
    finiteNumber(value.from_version) &&
    finiteNumber(value.to_version) &&
    typeof value.unified_diff === 'string'
  );
}
