# Security policy

RecallFence is preparing its first release. No published support window
or response time is promised.

## Reporting a concern

Use the repository's Security tab to submit a private vulnerability report
if the maintainer has enabled that feature. Otherwise request a private
contact channel from the maintainer without posting sensitive details.
Include the affected revision, platform, impact and a minimal synthetic
reproduction. Keep private documents, credentials and production exports
out of issues and attachments.

## Operating assumptions

- Treat PR code and artifacts as untrusted. Use isolated, disposable
  runners with read-only repository permissions, no application secrets
  and no privileged event context. Review changes to workflow definitions,
  action references and trusted input paths.
- Keep the evaluator, policy, baseline and golden records on a reviewed
  revision. Candidate-generated records are unauthenticated. A passing
  comparison establishes agreement with supplied data only.
- Source text is never fetched. Callers are responsible for document
  revisions, Unicode offsets and access to the underlying material.
- Use a private workspace and trusted output path. Limit input size,
  job duration and report retention. JSONL records and results are kept
  in memory. Inputs can be expensive to parse or evaluate.
- Reports omit query and document text, but IDs, revisions, paths and
  validation diagnostics may be sensitive. Review them before exposing
  logs, artifacts or job summaries.

See the [integration guide](docs/integration.md) for the example workflow.
