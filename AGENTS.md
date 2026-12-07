# Repository instructions

- Follow the step-by-step commit workflow in [CONTRIBUTING.md](CONTRIBUTING.md).
- Implement and commit one logical, independently reviewable step at a time.
  Keep code, required wiring/migrations, and its focused tests together so each
  step remains runnable. Do not bundle unrelated backend, frontend, deployment,
  and documentation work into one final bulk commit.
- Preserve existing work and inspect the remote branch before publishing.
  Publish completed steps in order to the authorized GitHub branch.
- Preserve published history unless the user explicitly authorizes replacing
  it. Planning or creating a review branch does not authorize a force push.
- Keep real credentials, environment files, logs, and generated artifacts out
  of commits. Use fake providers and dummy keys for automated tests.
- Finish with commit links and the checks actually run. Documentation-only
  changes need a reference/diff review, not an application test rerun.
