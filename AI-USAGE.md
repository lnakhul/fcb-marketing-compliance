# AI usage and verification

GitHub Copilot was used to help develop the architecture and implementation,
tests, prompt revisions, evaluation analysis, and documentation. The review
engine separately calls the configured OpenAI model to analyze synthetic
advertisements; those model outputs are not Copilot-authored compliance decisions.

Copilot performed source inspection and adversarial analysis, compared labeled
model outputs with the supplied reference and answer key, and documented
disagreements rather than editing the raw results. It ran automated backend and
frontend checks, exercised a browser workflow with the deterministic fake
provider during development, and ran the recorded real-provider evaluation.
The [evaluation summary](evaluation/SUMMARY.md) records the actual runs and
limitations; [traceability](docs/REQUIREMENTS_TRACEABILITY.md) records final
checks.

These are AI-assisted inspections and automated checks, not a claim that a
human independently reviewed or approved the code, regulatory conclusions, or
model outputs. Any human review beyond what is documented here has not been
independently verified. Neither Copilot nor the model replaces Compliance,
security review, or production validation.
