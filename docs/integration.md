# Check retrieval changes in GitHub Actions

Start with the [passing lexical comparison](quick-start.md). The
[workflow template](../examples/github-actions/recallfence.yml) is opt-in.
It assumes this repository layout, including RecallFence and uv.lock on
the target branch.

## Adopt the workflow

1. Establish the evaluator, exporter and reviewed golden, baseline and policy
   files on the base branch first. A first PR introducing all files cannot
   evaluate them from its earlier base.
2. Copy the template to `.github/workflows/recallfence.yml`. It runs on
   `pull_request` and supports `workflow_call` from a pull request workflow.
   Choose one invocation per check. Do not pass secrets. For a shared
   workflow, pin the caller to a reviewed full commit SHA. The base checkout
   still refers to the calling repository.
3. In a separate application repository, keep the reference files on that
   repository's base branch. Replace the evaluator setup with an installation
   of an audited, pinned RecallFence build in a dedicated environment.
   Adjust the executable path and replace the example exporter with your
   own. Do not install evaluator code or dependencies from the PR.
4. Test three synthetic PRs. An unchanged export should pass. Returning
   an empty results array for `restore` should produce a critical failure
   and evaluator exit 1. An exporter that exits nonzero should fail the
   final check even when evaluation is skipped.
5. Require the **RecallFence required** check for merges. Select its exact
   name from a completed PR run, including any reusable workflow prefix.
   Requiring `evaluate` alone can allow a skipped evaluation to satisfy
   the check when generation fails.

## What runs where

The generation job checks out the PR head SHA on a disposable GitHub-hosted
runner. It runs untrusted code with read-only repository permissions and
without persisted checkout credentials, application secrets or a shared
dependency cache. Only candidate.jsonl is requested for upload. Use
synthetic or explicitly approved data. PR code can read its checkout and
write arbitrary output.

The evaluation job uses a fresh runner and checks out the PR base SHA.
It installs the base evaluator from the locked project and reads the base
golden, baseline and policy files. The artifact downloads outside the
checkout. The example accepts a regular candidate file up to 10 MiB after
download. This check does not bound archive extraction or evaluator memory.
Keep summaries small enough for the destination. Rerun the whole workflow
because artifact names include the run attempt.

The evaluator writes Markdown directly to `GITHUB_STEP_SUMMARY`. The shell
captures the comparison status on failure and exits with that status.
There is no pipeline that can mask a failed gate. GitHub marks nonzero
exits as failed. See [exit codes](cli.md) for diagnostics.

The final `gate` job uses `always()` and depends directly on both jobs.
It passes only when both results are `success`. Failed, skipped, cancelled
or missing results fail the gate. It needs no checkout, artifacts or token
permissions.

## Trust boundaries

**RecallFence does not independently authenticate candidate-generated
retrieval records.** A PR can fabricate results, change its exporter or
propose changes to workflow logic. Protect the workflow and reference
paths through review and repository rules. A read-only token alone does
not establish that the intended workflow ran. Keep the generation job
unprivileged even for same-repository PRs. Never switch this example to
`pull_request_target`, run it on a persistent privileged runner, or expose
deployment credentials. Review action references and pin setup-uv to an
audited commit before requiring the check. See [security](../SECURITY.md).

Refresh the baseline through a reviewed change when retrieval behavior
is accepted. When source text changes, update revisions and re-annotate
offsets, then regenerate both runs against the same corpus.
