# Before production

These are proposed controls, **not implemented guarantees**. The prototype is
not approved for real customer or bank data.

## Identity and authorization

- Replace demo role headers with enterprise identity, authenticated sessions,
  least-privilege RBAC, role provisioning and removal, separation of duties,
  and auditable access reviews. Enforce authorization in every backend path.
- Threat-model impersonation, cross-user access, abuse, prompt injection, file
  handling, denial of service, and supply-chain risks; conduct independent
  security testing and remediation.

## Data protection and infrastructure

- Classify marketing content, metadata, findings, and audit records; establish
  approved retention, deletion, legal hold, privacy, and data-processing rules.
  Minimize provider payloads and logs, and review provider retention and region.
- Encrypt data in transit and at rest; manage keys, rotation, backups, and
  access. Use approved private networking, restricted ingress/egress, private
  endpoints, and appropriate network isolation.
- Design an Azure deployment using approved hosted application services,
  managed data services, private connectivity and an approved model deployment.
  Use managed identities and Azure Key Vault for secrets and key access rather
  than local environment files. Validate the design with security and platform
  owners; no Azure infrastructure is deployed here.

## Model, prompt, and regulatory governance

- Complete model risk assessment, independent validation, representative
  out-of-sample testing, adversarial testing, calibration assessment, and
  monitoring for drift, accuracy, false positives, false negatives, and bias.
  Resolve the documented answer-key/reference discrepancy with Compliance.
- Establish approved model and prompt versions, evaluation baselines, change
  approvals, rollback, incident thresholds, cost controls, and provider
  deprecation monitoring. Do not treat confidence as calibrated without evidence.
- Assign owners for regulatory source updates, legal review, taxonomy mapping,
  effective dates, approved releases, validation, provenance, and periodic
  re-evaluation. Protect answer keys and held-out examples from runtime prompts.
- Keep Compliance accountable for final decisions and give reviewers evidence,
  uncertainty, override paths, and training. Analyze feedback through an
  approved human review process; do not automatically learn from it.

## Audit, operations, and resilience

- Move audit records to independently controlled tamper-evident or immutable
  storage, verify integrity, restrict access, and test reconstruction of events.
- Instrument failures, stale `RUNNING` reviews, provider usage, latency, model
  output validation, workflow conflicts, and audit persistence. Define alert
  ownership, runbooks, service objectives, and safe recovery without duplicate
  inference.
- Establish tested backup and restore, disaster recovery objectives, incident
  response, business continuity, patching, dependency scanning, and deployment
  rollback.
- Conduct accessibility testing with assistive technology and users; document
  operational support, on-call ownership, training, performance/capacity tests,
  and readiness approvals before any real-world use.
