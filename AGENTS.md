# Repository instructions

- Read docs/architecture.md before changing package boundaries.
- Keep Python 3.11 compatibility and use typed functions in src and tests.
- Keep terminal output and argument handling in recallfence.cli.
- Read the version from installed metadata. Edit it only in pyproject.toml.
- Use uv and the verification commands in CONTRIBUTING.md. Report failed or skipped checks.
- Keep Phase 1 limited to packaging, CLI help and version, documentation and CI.
  Wait for explicit scope changes before adding retrieval logic or services.
- Leave publishing and remote Git operations to the maintainer.
