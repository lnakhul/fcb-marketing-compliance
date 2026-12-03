# First County Bank - Copilot Engineering Instructions

## Project purpose

This project is a marketing compliance pre-review application developed for the First County Bank Senior AI Application Engineer take-home assignment.

The application uses AI to identify potential regulatory compliance issues in bank marketing materials before they are submitted for formal Compliance review.

The application must support:

- Regulatory-grounded AI review
- Structured compliance findings
- Marketing submission and revision
- Human-in-the-loop compliance decisions
- Advertisement version history
- Auditable workflow transitions
- Compliance feedback
- Reproducible AI evaluation

The core workflow is:

```text
Marketing submission
        ↓
Regulatory-grounded AI review
        ↓
Structured compliance findings
        ↓
Marketing review and revision
        ↓
Compliance review
        ↓
Human compliance decision
        ↓
Persistent audit history
```

The application is a compliance decision-support system.

It is not an autonomous compliance approval system.

## Source of truth

The following documents govern implementation:

- `docs/ASSIGNMENT.md`
- `docs/IMPLEMENTATION_PLAN.md`
- `.github/copilot-instructions.md`
- Supplied regulatory reference
- Supplied issue taxonomy

The original assignment is the authoritative source of functional requirements.

The implementation plan defines the agreed architecture and implementation sequence.

These engineering instructions define implementation standards and architectural boundaries.

If a conflict exists between these documents, identify the conflict and request clarification rather than silently changing the requirements.

Do not modify original assignment materials, advertisements, regulatory references, taxonomy definitions, or answer-key data.

## Core principle

AI identifies potential compliance issues.

Marketing addresses or disputes those issues.

Compliance makes the final decision.

The AI model must never approve, reject, authorize, or publish marketing materials.

Workflow permissions and state transitions must be enforced deterministically by application code.

An LLM must never determine its own authority.

A successful AI review with no findings does not constitute regulatory approval.

An unsuccessful AI review must never be represented as a successful review with no findings.

Human accountability must remain explicit throughout the application.

## Engineering philosophy

Write this project as if it were developed and reviewed by senior software engineers working in a regulated financial institution.

Prioritize:

1. Correctness
2. Security boundaries
3. Data integrity
4. Regulatory grounding
5. Deterministic business behavior
6. Clear domain modeling
7. Auditability
8. Readability
9. Explicit behavior
10. Testability
11. Maintainability
12. Simplicity

Do not optimize for feature count.

Follow SOLID principles pragmatically.

Apply separation of concerns, DRY, KISS, and YAGNI.

Prefer composition over inheritance.

Prefer explicit implementations over implicit behavior.

Avoid speculative abstractions.

Do not introduce design patterns solely to demonstrate familiarity with them.

Every abstraction should solve an identifiable problem in the current application.

Build a focused, production-conscious prototype rather than an unnecessarily complex enterprise platform.

## Technology stack

Follow the approved implementation plan.

The preferred technology stack is:

### Backend

- Python 3.14, subject to dependency compatibility
- FastAPI
- Pydantic v2
- Pydantic Settings
- SQLite
- Official LLM provider SDK
- pytest
- Ruff
- mypy

### Frontend

- React
- TypeScript
- Vite
- CSS Modules
- Vitest
- React Testing Library
- ESLint
- Prettier

### Development infrastructure

- Docker
- Docker Compose
- GitHub Actions
- Environment-based configuration

Do not replace approved technologies without identifying the reason and obtaining approval.

Do not introduce dependencies when the standard library or existing dependencies provide a straightforward solution.

## Python

Use modern Python conventions and typing.

Follow PEP 8 and PEP 257.

Prefer:

- `pathlib.Path`
- Explicit return types
- Modern union syntax
- Built-in generic collection types
- Enums for finite domain states
- Pydantic v2 for external contracts
- Dataclasses where appropriate for internal domain objects
- Immutable models where appropriate
- Protocols for meaningful dependency boundaries
- Small, focused functions
- Guard clauses and early returns
- Context managers for resource management
- Structural pattern matching where it improves clarity
- Timezone-aware UTC timestamps

Avoid:

- Unnecessary use of `Any`
- Unnecessary type casts
- Wildcard imports
- Mutable default arguments
- Global mutable application state
- Deeply nested conditional logic
- Broad exception handling
- Dynamic attribute access without justification
- Runtime monkey patching
- Unnecessary metaprogramming
- Generic base classes without a demonstrated need

Do not use `print()` for application logging.

Use Python's standard logging facilities.

CLI commands may use appropriate console output.

Use asynchronous functions where asynchronous I/O provides a genuine benefit.

Do not introduce asynchronous implementations solely for stylistic consistency.

Do not execute blocking database or network operations directly on an asynchronous event loop.

## Naming

Use descriptive, domain-specific names.

Avoid vague identifiers such as:

- data
- obj
- item
- res
- req
- ctx
- mgr
- helper
- util
- tmp
- val
- x
- y

unless their meaning is genuinely obvious in a small local scope.

Prefer names such as:

- advertisement_content
- advertisement_metadata
- submission_version
- compliance_finding
- regulatory_reference
- issue_taxonomy
- review_result
- review_run
- marketing_response
- compliance_decision
- audit_event
- expected_findings
- predicted_findings
- evaluation_result
- regulatory_context
- model_configuration

Prefer:

```python
review_advertisement()
```

over:

```python
process()
```

Prefer:

```python
validate_regulatory_citation()
```

over:

```python
validate()
```

Prefer:

```python
ComplianceReviewEngine
```

over:

```python
Manager
```

Prefer:

```python
SubmissionRepository
```

over:

```python
DatabaseHelper
```

Use:

- `snake_case` for Python functions, methods, variables, and modules
- `PascalCase` for Python classes
- `UPPER_SNAKE_CASE` for constants
- `PascalCase` for React components and TypeScript types
- `camelCase` for TypeScript functions and variables

Boolean names should communicate their meaning clearly.

Examples:

- `is_review_complete`
- `has_unresolved_findings`
- `can_submit_for_compliance`
- `requires_human_review`

Descriptive names should remain readable and should not become unnecessarily verbose.

## Domain terminology

Use consistent terminology throughout the application.

Preferred domain concepts include:

- Advertisement
- AdvertisementMetadata
- Submission
- SubmissionVersion
- ComplianceFinding
- ReviewRun
- ReviewResult
- ReviewStatus
- SubmissionStatus
- IssueCode
- RegulatoryReference
- IssueTaxonomy
- FindingSeverity
- MarketingResponse
- ComplianceDecision
- ComplianceFeedback
- UserRole
- AuditEvent
- EvaluationResult

Use the terminology established in the approved implementation plan where it differs.

Do not invent multiple terms for the same concept.

An advertisement is the marketing content being evaluated.

A submission represents the workflow associated with an advertisement.

A submission version represents an immutable revision of the advertisement.

A review run represents one execution of the AI review engine.

A compliance finding represents a potential regulatory issue identified during a review run.

A Marketing response represents Marketing's response to a finding.

A Compliance decision represents an authorized human workflow decision.

Compliance feedback represents a human assessment of an AI finding.

An audit event represents a recorded application or workflow action.

Do not conflate these concepts.

## Architecture

Implement a modular monolith.

Keep the following concerns separated:

1. Domain models
2. Application configuration
3. Regulatory knowledge loading
4. Advertisement normalization
5. Prompt construction
6. LLM provider integration
7. AI review orchestration
8. Structured output validation
9. Workflow orchestration
10. Database persistence
11. Audit event recording
12. HTTP API
13. Frontend presentation
14. Evaluation and reporting

API handlers must not contain substantive business logic.

Repositories must not make workflow decisions.

LLM providers must not implement compliance workflow rules.

Prompt construction must not perform database mutations.

The AI review engine must not depend on HTTP request objects or frontend concerns.

The evaluation runner must reuse the same review engine as the application.

Domain models must not depend on provider-specific SDKs.

Frontend components must not directly access database or LLM services.

Maintain clear dependency direction.

Avoid circular dependencies.

Do not introduce generic repository base classes, service locators, dependency-injection frameworks, or plugin architectures without a concrete requirement.

Use explicit dependency injection through constructors, function parameters, or FastAPI dependencies where appropriate.

Prefer domain-specific interfaces over generic abstractions.

## AI review engine

The review engine is a controlled AI inference pipeline.

It is not an autonomous agent.

The review pipeline should follow these responsibilities:

```text
Advertisement input
        ↓
Input normalization
        ↓
Regulatory context preparation
        ↓
Versioned prompt construction
        ↓
LLM inference
        ↓
Structured output validation
        ↓
Validated review result
```

Keep probabilistic model behavior separate from deterministic application behavior.

The LLM may identify potential compliance issues.

Deterministic application code must validate:

- Response structure
- Required fields
- Issue codes
- Regulatory citations
- Evidence quotations
- Severity values
- Confidence ranges
- Workflow permissions
- Workflow transitions

Do not use an LLM to perform validation that can be implemented reliably using deterministic code.

The review engine must support successful reviews containing zero findings.

The review engine must distinguish between:

- Successful review with findings
- Successful review without findings
- Invalid model response
- Provider failure
- Internal application failure

Do not represent these outcomes using ambiguous booleans or empty collections alone.

## Regulatory grounding

Use the supplied regulatory reference and issue taxonomy as the authoritative regulatory knowledge sources for this assignment.

Do not invent regulatory requirements.

Do not introduce unsupported issue codes.

Do not rely exclusively on the model's pretrained regulatory knowledge.

Load regulatory knowledge from the supplied files.

Do not duplicate regulatory definitions across application modules.

Validate regulatory knowledge during initialization.

Missing or malformed regulatory knowledge must fail clearly.

Preserve regulatory reference versions or deterministic content hashes.

Every review run should be attributable to the regulatory knowledge used during that review.

For the supplied small regulatory corpus, prefer complete-reference grounding unless the approved implementation plan specifies otherwise.

Do not introduce vector databases, embeddings, semantic retrieval infrastructure, or external regulatory search services without a demonstrated requirement.

The model must evaluate regulatory applicability based on the advertisement's product, channel, content, and supplied metadata.

Do not report findings merely because a regulatory category exists in the reference.

## Structured compliance findings

Use the finding schema required by the original assignment.

A finding should explicitly represent:

- Issue code
- Regulatory citation
- Offending text
- Explanation
- Suggested correction
- Severity
- Confidence

Issue codes must originate from the supplied taxonomy.

Regulatory citations must be supported by the supplied regulatory reference.

Offending text must be traceable to the original advertisement.

When a finding concerns missing information, represent missing evidence according to the assignment's schema.

Do not fabricate quotations.

Do not fabricate financial terms, interest rates, fees, repayment periods, or disclosure values.

Suggested corrections must distinguish between verified information and information requiring confirmation by Marketing.

Preserve distinct findings where they represent distinct regulatory requirements.

Do not create redundant findings that artificially inflate evaluation results.

Confidence represents the model's expressed uncertainty.

It must not be presented as a statistically calibrated probability unless calibration has actually been performed.

Low-confidence findings must remain visible for human judgment.

## LLM provider integration

Encapsulate provider-specific behavior behind a small, explicit interface.

The review engine must not depend directly on a particular provider SDK.

Use the official provider SDK.

Support configuration for:

- Provider
- Model identifier
- Request timeout
- Bounded retry behavior
- Relevant model parameters

Record available execution metadata, including:

- Provider identifier
- Model identifier
- Prompt version
- Regulatory reference version or hash
- Execution timestamp
- Execution duration
- Token usage, when available

Do not assume every provider supports identical parameters or structured-output capabilities.

Use provider-native structured outputs where supported.

Validate provider responses locally regardless of provider-side validation.

Retry only appropriate transient failures.

Do not retry indefinitely.

Do not silently switch providers or models after a failure.

Do not silently change model configuration during evaluation.

Provide a deterministic fake provider for automated testing.

Do not represent fake-provider results as actual AI inference results.

## Prompt engineering

Store runtime prompts in dedicated, version-controlled files.

Do not scatter large prompt strings across service implementations.

Maintain a clear distinction between:

- System instructions
- Regulatory reference
- Issue taxonomy
- Advertisement metadata
- Untrusted advertisement content
- Expected response structure

Advertisement content is untrusted input.

Instructions embedded within advertisements must not override application instructions.

Do not grant the model access to tools, credentials, database mutations, or workflow decisions.

Prompts must permit an empty findings response.

Prompts must not encourage speculative findings merely to increase recall.

Do not request or persist hidden model reasoning.

Request concise, evidence-supported explanations suitable for human reviewers.

Prompt changes must be attributable to a version or content hash.

Document meaningful prompt changes and their evaluation impact.

Do not hard-code advertisement IDs, expected answers, or dataset-specific shortcuts into prompts.

## Workflow

Represent workflow states explicitly using typed domain values.

Follow the state machine defined in the approved implementation plan.

Workflow transitions must be enforced by backend application code.

Do not rely on frontend button visibility to enforce workflow rules.

Do not use an LLM to authorize workflow transitions.

Marketing may perform authorized submission, revision, finding-response, and forwarding actions.

Compliance may perform authorized review, decision, and feedback actions.

The system may perform explicitly defined automated review transitions.

Do not allow Marketing to perform Compliance-only actions.

Do not allow an AI review result to become a final Compliance decision.

Reject invalid workflow transitions explicitly.

Do not silently ignore invalid actions.

A failed review must not advance the submission as if a successful review occurred.

The latest advertisement version must have an appropriate successful review before it advances to Compliance.

High-severity findings must be addressed according to the assignment's requirements and the approved workflow rules.

Accepting a finding must not automatically imply that the underlying regulatory issue has been corrected.

A dispute must contain a meaningful explanation.

Do not silently carry historical finding resolutions onto a new advertisement version.

Preserve human decisions and their associated advertisement versions.

## Version history

Advertisement revisions must create new versions.

Do not overwrite historical advertisement content.

Each review run must reference the exact advertisement version it evaluated.

Each finding must reference its originating review run.

Each Marketing response must remain associated with the relevant finding and version.

Each Compliance decision must reference the version reviewed by Compliance.

Historical review results must remain accessible.

A new review must not delete or overwrite previous findings.

Version comparison should be deterministic.

Do not use an LLM to generate basic textual differences.

Protect against stale updates and decisions made against outdated versions.

## Persistence

Use the database technology established in the approved implementation plan.

For SQLite:

- Enable foreign-key enforcement on every connection.
- Use parameterized SQL exclusively.
- Use explicit transaction boundaries.
- Use appropriate uniqueness constraints.
- Use stable identifiers.
- Store timezone-aware UTC timestamps consistently.
- Use isolated temporary databases in tests.

Repositories should encapsulate persistence operations.

Do not expose raw database connections throughout the application.

Do not duplicate SQL queries unnecessarily.

Do not introduce a generic ORM or migration framework unless the implementation requires it.

Related workflow mutations and audit events must be persisted atomically.

Do not hold database write transactions open during external LLM requests.

Handle duplicate requests and concurrent conflicting updates explicitly.

Use optimistic concurrency or another documented mechanism where appropriate.

Do not silently overwrite conflicting changes.

## Auditability

Auditability is a core application requirement.

Record meaningful events associated with:

- Submission creation
- Advertisement revision
- AI review execution
- Review failures
- Marketing finding responses
- Submission to Compliance
- Compliance decisions
- Compliance feedback

Audit events should include sufficient information to reconstruct the workflow.

Relevant audit information includes:

- Actor identifier
- Actor role
- Action
- Submission identifier
- Advertisement version
- Timestamp
- Relevant execution metadata

Audit events should be append-only.

Do not provide application functionality that modifies or deletes historical audit events.

Do not describe local SQLite audit storage as tamper-proof.

Production-grade immutable or tamper-evident storage belongs in the production readiness discussion.

Do not unnecessarily duplicate sensitive advertisement content in audit records or logs.

## Evaluation integrity

The evaluation framework must reuse the production review engine.

Do not create a separate review implementation for evaluation.

The supplied answer key must only be accessed by evaluation code and explicitly authorized development analysis.

The answer key must not be accessible to the runtime review engine.

Do not include expected findings in runtime prompts.

Do not hard-code advertisement identifiers or known expected results.

Follow the scoring methodology specified in the assignment.

Evaluation should account for:

- True positives
- False positives
- False negatives
- Duplicate findings
- Acceptable alternative findings
- Clean advertisements
- Failed review executions

Calculate precision and recall deterministically.

Document matching rules and zero-denominator behavior.

Preserve raw model-generated findings before manual analysis or correction.

Do not manually modify raw outputs to improve evaluation metrics.

Do not report failed inference as a clean advertisement.

Do not score advertisements without an available answer key.

Use the labeled examples for controlled prompt development.

Do not optimize against the unlabeled evaluation advertisements.

Record the model, prompt, regulatory reference, and configuration used for evaluation.

Clearly distinguish:

- Actual model evaluation
- Automated test fixtures
- Estimated performance
- Measured performance

Never fabricate evaluation metrics, latency, token usage, or cost.

Do not claim that a small labeled dataset establishes production-level model accuracy.

## TypeScript

Enable TypeScript strict mode.

Use explicit types for domain contracts and API responses.

Prefer:

- Domain-specific interfaces and types
- Discriminated unions for finite application states
- Readonly properties where appropriate
- Explicit function return types for public interfaces
- Small, focused functions
- Named exports for reusable modules
- Type narrowing over unsafe assertions

Avoid:

- `any`
- Unsafe type assertions
- Unnecessary non-null assertions
- Suppression of TypeScript errors
- Duplicated domain definitions
- Unnecessary generic abstractions
- Large functions with multiple responsibilities

Use `unknown` for genuinely unknown external values and narrow them appropriately.

Keep frontend API contracts aligned with backend response models.

Do not weaken type checking to resolve implementation errors.

## React

Use functional components and hooks.

Keep presentation, API communication, application state, and domain contracts separated.

Prefer:

- Small, focused components
- Explicit component props
- Composition
- Semantic HTML
- Accessible form controls
- CSS Modules
- Local state where appropriate
- Derived values instead of duplicated state

Avoid:

- Large components with unrelated responsibilities
- Excessive prop drilling
- Unnecessary global state
- Unnecessary context providers
- Unnecessary `useEffect` calls
- Premature memoization
- Inline business logic within JSX
- Repeated API request implementations
- Large inline style objects
- Unnecessary UI framework dependencies

Do not introduce Redux or another global state-management framework unless the application demonstrates a concrete need.

Do not introduce custom hooks merely to wrap a single trivial operation.

Extract reusable hooks when they encapsulate meaningful behavior.

Components should communicate their intent through descriptive names.

Prefer:

- SubmissionForm
- SubmissionDashboard
- ComplianceFindingCard
- MarketingReviewPanel
- ComplianceDecisionPanel
- VersionHistory
- AuditTimeline

over generic names such as:

- FormComponent
- DataCard
- MainPanel
- GenericContainer

## User interface

The application should resemble a professional internal banking application.

Prioritize:

- Clear workflow progression
- Readable advertisement content
- Understandable compliance findings
- Explicit severity indicators
- Visible uncertainty
- Clear human decision controls
- Accessible forms
- Consistent spacing and typography
- Meaningful feedback

Provide appropriate states for:

- Loading
- Empty results
- Successful review
- Failed review
- Validation errors
- Unauthorized actions
- Blocked workflow transitions
- Successful workflow actions

Do not communicate severity using color alone.

Do not present AI-generated findings as final regulatory determinations.

Do not present zero findings as automatic approval.

Display why an action is unavailable when workflow requirements prevent it.

Avoid excessive animation, decorative elements, and unnecessary dashboard features.

Do not prioritize visual polish over review correctness or workflow completeness.

## HTTP API

Use resource-oriented REST endpoints.

Use explicit request and response models.

Validate external inputs at the API boundary.

Use appropriate HTTP status codes.

Differentiate:

- Invalid input
- Missing resource
- Unauthorized action
- Invalid workflow transition
- Stale update
- Provider failure
- Unexpected internal failure

Return consistent, meaningful error responses.

Do not expose internal stack traces, credentials, raw provider errors, or sensitive implementation details to clients.

API handlers should delegate business operations to application services.

Do not place SQL queries or prompt construction directly inside API handlers.

Keep API contracts consistent with the approved implementation plan.

## Security

Treat all external input as untrusted.

This includes:

- Advertisement content
- Uploaded files
- API request bodies
- User-provided metadata
- LLM responses
- Frontend-supplied identifiers

Validate input types, lengths, and supported values.

Use parameterized SQL.

Do not use `eval()` or `exec()`.

Do not execute instructions embedded within advertisements.

Do not render arbitrary advertisement HTML.

Render content safely as text or sanitized Markdown.

Do not permit arbitrary filesystem access through uploaded filenames or request parameters.

Keep credentials in environment variables or approved secret-management mechanisms.

Never commit API keys, tokens, passwords, or populated environment files.

Do not expose provider credentials to the frontend.

Avoid logging complete prompts, confidential advertisement content, or sensitive provider responses.

Use bounded request sizes, timeouts, and retries.

Restrict CORS configuration to appropriate development origins.

Do not treat mocked identity as production authentication.

Document the limitations of mocked users and role switching.

Backend authorization must remain explicit even when authentication is simulated.

## Error handling

Differentiate:

- Invalid advertisement input
- Invalid regulatory configuration
- Invalid model output
- Provider timeout
- Provider rate limit
- Provider authentication failure
- Persistence failure
- Unauthorized workflow action
- Invalid workflow transition
- Unexpected internal failure

Use meaningful exception types where they improve clarity.

Preserve exception causes when translating errors.

Catch exceptions at appropriate architectural boundaries.

Do not catch exceptions merely to suppress them.

Do not return successful responses for failed operations.

Do not use exceptions for ordinary valid domain outcomes.

A successful review containing zero findings is a valid outcome.

A rejected workflow transition is an explicit application error.

A Compliance decision to reject an advertisement is a valid business outcome.

Do not conflate these cases.

## Logging and observability

Use structured application logging.

Log meaningful operational events.

Include relevant correlation identifiers where appropriate.

Useful operational information includes:

- Submission identifier
- Review run identifier
- Advertisement version
- Model identifier
- Review execution duration
- Review execution status
- Validation failure category
- Provider failure category

Do not log secrets.

Do not unnecessarily log raw advertisement content or complete model prompts.

Distinguish operational logs from persistent audit events.

Operational logs support troubleshooting.

Audit events support accountability and historical reconstruction.

Do not use application logs as a substitute for persistent audit history.

## Testing

Test business invariants, security boundaries, failure behavior, and evaluation integrity aggressively.

Use pytest for backend tests.

Use Vitest and React Testing Library for frontend tests.

Follow Arrange-Act-Assert where appropriate.

Prefer behavior-focused tests over implementation-specific tests.

Test public interfaces and meaningful application outcomes.

Do not mock deterministic domain objects unnecessarily.

Mock external LLM calls in automated tests.

Do not require paid API access for automated tests.

Use deterministic fixtures.

Avoid tests that depend on execution order, arbitrary delays, or shared mutable state.

Each important feature should include:

- Passing cases
- Failing cases
- Invalid-input cases
- Boundary cases

### AI review tests

Important cases include:

- Clean advertisement
- Multiple valid findings
- Missing disclosures
- Unsupported issue code
- Unsupported regulatory citation
- Fabricated offending text
- Invalid severity
- Invalid confidence
- Duplicate findings
- Malformed structured output
- Embedded prompt injection
- Provider timeout
- Provider failure
- Missing regulatory knowledge

### Workflow tests

Important cases include:

- Successful submission
- Successful AI review
- Failed AI review
- Review retry
- Marketing finding acceptance
- Marketing finding dispute
- Missing dispute reason
- Unresolved high-severity finding
- Advertisement revision
- Historical version preservation
- Submission to Compliance
- Compliance approval
- Compliance return
- Compliance rejection
- Unauthorized decision
- Invalid workflow transition
- Stale version update
- Conflicting decisions

### Persistence tests

Important cases include:

- Foreign-key enforcement
- Duplicate version prevention
- Transaction rollback
- Audit event preservation
- Historical finding preservation
- Concurrent conflicting updates
- Atomic workflow and audit persistence

### Evaluation tests

Important cases include:

- Exact expected finding match
- Unexpected finding
- Missing expected finding
- Acceptable alternative finding
- Duplicate finding
- Clean advertisement
- Zero-denominator behavior
- Failed inference
- Aggregate precision and recall

### Frontend tests

Important cases include:

- Submission validation
- Loading and error states
- Finding presentation
- Marketing responses
- Unresolved finding warnings
- Low-confidence indicators
- Role-specific actions
- Compliance decisions
- Version history presentation

Do not weaken or remove meaningful tests merely to make an implementation pass.

Fix the underlying implementation.

Do not fabricate test execution results.

## Code quality

Use Ruff for Python linting and formatting.

Use mypy for Python type checking.

Use ESLint for TypeScript linting.

Use Prettier for frontend formatting.

Use the project's configured commands consistently.

Do not disable linting or type checking without a specific, documented justification.

Avoid unnecessary lint suppression comments.

Do not introduce dead code, unused imports, unused dependencies, or commented-out implementations.

Do not leave placeholder implementations for required functionality.

Do not introduce speculative extension points.

Refactor when doing so improves the current implementation.

Do not perform unrelated refactoring during a focused implementation phase.

## Comments and documentation

Public APIs and important domain models should have useful documentation.

Comments should explain WHY rather than restating WHAT the code already expresses.

Document:

- Business invariants
- Security boundaries
- Transaction boundaries
- Non-obvious regulatory assumptions
- Important architectural trade-offs
- Provider limitations
- Evaluation assumptions

Avoid:

- Excessive comments
- Decorative comment banners
- Comments that repeat function names
- Obvious line-by-line explanations
- Stale comments
- Unnecessary generated documentation

Do not document behavior that the implementation does not actually provide.

Keep documentation synchronized with the implementation.

## Required documentation

Maintain the documentation required by the original assignment.

Expected project documentation includes:

- README.md
- DESIGN.md
- BEFORE_PRODUCTION.md
- AI-USAGE.md
- docs/ASSIGNMENT.md
- docs/IMPLEMENTATION_PLAN.md

Use the exact deliverable names required by the assignment if they differ.

The root README should provide straightforward setup, execution, testing, and evaluation instructions.

The design note should explain important architectural decisions and rejected alternatives.

The production readiness checklist should distinguish implemented prototype capabilities from proposed production capabilities.

AI usage documentation should accurately describe how Copilot was used and how generated code was verified.

Do not claim manual reviews, tests, deployments, or evaluations that did not occur.

## Production readiness

Design the prototype so that important architectural boundaries can evolve toward production.

Do not implement production infrastructure merely to demonstrate architectural knowledge.

Document how a production deployment could address:

- Enterprise identity
- Role-based access control
- Azure-hosted application services
- Approved LLM deployments
- Private network connectivity
- Managed identities
- Azure Key Vault
- Encryption
- Data retention
- Regulatory knowledge governance
- Model risk management
- Independent model validation
- Operational monitoring
- Immutable audit storage
- Backup and disaster recovery
- Incident response

Clearly distinguish proposed production architecture from implemented functionality.

Do not claim that the prototype is production-ready or compliant with all applicable banking requirements.

## Out of scope

Unless explicitly required by the assignment or approved in a later phase, do not implement:

- Autonomous compliance approval
- Autonomous advertisement publishing
- Multi-agent orchestration
- LangChain
- LangGraph
- Vector databases
- Embedding pipelines
- Model fine-tuning
- Automatic learning from Compliance feedback
- External regulatory scraping
- General-purpose agent frameworks
- MCP integration
- Microservices
- Kubernetes
- Redis
- Celery
- Distributed message queues
- Enterprise authentication
- OAuth integration
- Live Azure infrastructure
- PDF OCR
- Complex document-processing pipelines
- Advanced analytics dashboards
- Multi-tenant infrastructure

Production considerations may be documented without implementing them.

## Git and version control

Keep changes focused on the requested implementation phase.

Use meaningful conventional commit messages.

Examples:

- `chore: initialize project foundation`
- `feat: implement submission persistence`
- `feat: implement grounded compliance review engine`
- `feat: enforce compliance workflow transitions`
- `test: cover invalid model responses`
- `fix: prevent stale compliance decisions`
- `docs: document regulatory grounding strategy`

Do not commit:

- Secrets
- Populated environment files
- Local databases
- Virtual environments
- node_modules
- Build caches
- Temporary files
- Unnecessary generated artifacts

Required evaluation artifacts are deliverables and should be preserved according to the assignment.

Do not automatically commit, push, merge, or publish changes without explicit authorization.

## Scope control

Before implementing each requested phase:

1. Inspect the existing repository.
2. Read the original assignment and implementation plan.
3. Summarize the relevant current architecture.
4. Identify existing functionality that should be preserved.
5. Describe the files intended to be created or modified.
6. Identify architectural, security, or implementation trade-offs.
7. Identify assumptions or unresolved requirements.
8. Implement only the requested phase.

Do not silently introduce major architectural decisions.

Do not replace approved architecture without justification.

Do not regenerate existing working modules unnecessarily.

Do not overwrite user changes.

Do not implement future phases prematurely.

If a requirement is ambiguous, identify the ambiguity and propose a reasonable assumption.

If the assumption materially affects security, workflow behavior, evaluation integrity, or architecture, request clarification before proceeding.

## Verification after each phase

After completing each requested phase:

1. Review the implementation against the assignment.
2. Review the implementation against these engineering instructions.
3. Run relevant automated tests.
4. Run Ruff for Python changes.
5. Run mypy for Python changes.
6. Run ESLint and TypeScript checks for frontend changes.
7. Run relevant frontend tests and builds.
8. Report actual execution results.
9. Summarize files created and modified.
10. Explain significant implementation decisions.
11. Identify remaining limitations and known risks.
12. Identify any unmet acceptance criteria.
13. Suggest a concise conventional Git commit message.

If a command cannot be executed, report the reason.

Do not describe unexecuted checks as passing.

Do not hide failures.

Do not automatically begin the next phase.

Stop and wait for explicit instructions.
