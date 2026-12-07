# Contributing

Keep changes focused, tested, and easy to review. Commit each completed logical
step with the code and tests needed to keep it runnable.

## Before editing

1. Inspect repository instructions, the current files, and the branch head.
2. Identify existing work and preserve changes outside the task.
3. Divide the requested work into dependency-ordered steps. State the intended
   commit boundaries before a change that spans several areas.

Typical boundaries are database/migrations, backend behavior, frontend behavior,
deployment configuration, and documentation. Adapt them to the change: code and
its focused tests belong together, and tightly coupled edits needed to keep a
step runnable belong in the same commit. Do not make a commit for every line.

## For each step

1. Implement one concrete result and include its relevant tests.
2. Run the checks appropriate to that result. Record what actually ran; do not
   claim that a stubbed provider test is a live provider test.
3. Review the staged diff and file list. Exclude unrelated work, real environment
   files, secrets, logs, dependency directories, and generated build output.
4. Commit that step with a specific message. Explain the behavior and validation
   in the body when they help a reviewer.
5. Publish completed steps to the authorized GitHub branch in their original
   order. Inspect the remote head first and preserve concurrent changes.

Every commit should build or run for the functionality introduced so far. Add
the API before a UI that depends on it. Keep required migration and model edits
together. Do not intentionally publish broken imports or failing tests just to
increase the number of commits.

## Commit messages

Use `type(scope): concrete change` where a scope is helpful. For example:

```text
feat(api): validate vegetarian menus before saving
feat(frontend): show dietary conflicts in the meal editor
test(api): cover duplicate receipt confirmation
build(render): configure the shared frontend and API service
docs: explain local provider-key setup
```

Prefer `feat`, `fix`, `refactor`, `test`, `build`, or `docs`. A test-only commit
is appropriate for independently added regression coverage; tests required for
a new behavior should accompany that behavior. Avoid messages such as
"changes", "final code", or "update everything".

## Checks

From `backend/`, use the virtual environment and relevant pytest selection;
run the complete suite for changes crossing authentication, planning, pantry,
or purchasing boundaries. Database integration tests use an isolated schema.
Provider tests must use dummy keys and fake models/HTTP clients.

```powershell
..\.venv\Scripts\python.exe -m pytest -q --tb=short
```

From `frontend/`:

```powershell
npm.cmd test
npm.cmd run build
```

Check Docker or deployment configuration when it changes. For documentation
only, inspect the diff, file references, and links; an application test rerun is
not necessary when code and configuration are unchanged.

