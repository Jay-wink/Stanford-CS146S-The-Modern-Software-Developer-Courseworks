# Research

## Problem

This assignment asks us to use the starter application as a practical environment for building and applying autonomous coding-agent workflows.

The required work has two main parts:

1. Build at least two meaningful Claude Code automations.
2. Use those automations to improve or extend the starter application, then document the design and results in `writeup.md`.

The automation options listed in `assignment.md` are:

- Custom slash commands stored in `.claude/commands/*.md`
- Repository or folder-level `CLAUDE.md` guidance files
- Claude SubAgents for role-specialized workflows
- MCP servers integrated into Claude Code

The automations should improve a real developer workflow, such as testing, documentation maintenance, refactoring, data changes, or feature development. They should not be purely decorative; each one needs a clear workflow, inputs, outputs, safety behavior, and evidence that it helped improve the app.

The starter app is a small full-stack "developer's command center":

- FastAPI backend
- SQLite database through SQLAlchemy
- Static frontend served by FastAPI
- Pytest test suite
- Black and Ruff formatting/linting
- Suggested improvement tasks in `docs/TASKS.md`

## Expected behavior

By the end of the assignment, the repository should contain at least two working automations and a completed write-up.

Expected repository changes may include:

- `.claude/commands/*.md` files for repeatable slash-command workflows
- A root-level `CLAUDE.md` with project guidance, commands, guardrails, and development workflow expectations
- SubAgent prompts or configuration files, if using specialized agents
- Documentation showing how each automation works and how to run it
- Application changes produced with the help of those automations
- Tests, linting, or documentation updates that verify the app still works

The `writeup.md` file should explain, for each automation:

- Design inspiration, including citations to the Claude Code best-practices and/or SubAgents docs
- Goals, inputs, outputs, and workflow steps
- Exact commands for running it
- Expected output
- Rollback or safety notes
- Manual workflow before automation versus improved workflow after automation
- How the automation was used to enhance the starter application

The app should continue to support the documented quickstart:

```bash
conda activate cs146s
make run
```

The frontend should remain available at:

```text
http://localhost:8000
```

The API docs should remain available at:

```text
http://localhost:8000/docs
```

The normal verification commands are:

```bash
make test
make format
make lint
```

## Suggested automation candidates

### Automation 1: Test and quality gate slash command

Create a slash command such as `.claude/commands/tests.md`.

Purpose:

- Run the backend test suite quickly.
- Stop on the first failure when debugging.
- Optionally run formatting and lint checks after tests pass.
- Summarize failures and suggest next steps.

Possible command behavior:

- Input: optional test path, marker, or keyword through `$ARGUMENTS`
- Steps:
  - Run `pytest -q backend/tests --maxfail=1 -x`
  - If tests pass, run `make lint`
  - Optionally run coverage if available
- Output:
  - Passing/failing status
  - Failed test name and relevant error
  - Suggested next action

Why it fits:

- The starter app already has pytest, Black, and Ruff.
- This workflow is frequently repeated during feature work.
- It creates a concrete safety gate for later changes.

### Automation 2: Project guidance through `CLAUDE.md`

Create a root-level `CLAUDE.md`.

Purpose:

- Give Claude Code stable repository context.
- Define entry points, app commands, test commands, and safety rules.
- Encourage test-first or test-backed changes for endpoints and UI behavior.

Useful contents:

- App architecture summary
- Backend router locations
- Test locations
- Database seed location
- Commands for running, testing, formatting, and linting
- Instructions to avoid destructive git commands
- Workflow expectations for API changes:
  - Add or update tests
  - Implement backend changes
  - Update frontend if needed
  - Run tests and lint
  - Update docs when API behavior changes

Why it fits:

- It improves every later coding-agent session.
- It is low risk and easy to review.
- It directly supports the assignment's focus on reusable agent behavior.

### Automation 3: Docs sync slash command

Create a slash command such as `.claude/commands/docs-sync.md`.

Purpose:

- Compare API behavior against documentation.
- Generate or update a simple `docs/API.md`.
- Highlight route drift after backend changes.

Possible command behavior:

- Read FastAPI routes or `/openapi.json`
- Update endpoint documentation
- List added, removed, or changed routes
- Recommend TODOs for undocumented behavior

Why it fits:

- `docs/TASKS.md` already calls out API drift checking.
- FastAPI exposes OpenAPI metadata.
- This is a realistic maintenance workflow.

## Application enhancement candidates

The assignment expects the automations to be used on real app work. Good candidates from `docs/TASKS.md` include:

- Add `GET /notes/search?q=...` with case-insensitive SQLAlchemy filtering
- Complete `PUT /action-items/{id}/complete`
- Extend extraction logic to parse `#tag`
- Add note editing with `PUT /notes/{id}`
- Add note deletion with `DELETE /notes/{id}`
- Improve request validation and error handling
- Create or maintain `docs/API.md`

The best first enhancement is likely one with clear test coverage and limited scope, such as note search or completing the action-item flow.

## Risks

- The automations may be too vague to be useful. Each one should have concrete commands, inputs, outputs, and success criteria.
- The assignment requires at least two automations. A single `CLAUDE.md` or one slash command is not enough.
- Building automations without using them on the starter app would leave Part II incomplete.
- The write-up can easily fall out of sync with the actual files. Update `writeup.md` after creating each automation and again after applying it.
- API changes can drift from frontend behavior, tests, or docs. Run tests and update documentation after endpoint changes.
- Commands that mutate files should describe rollback or safety behavior.
- SubAgent workflows can become hard to grade if they are only described informally. If using SubAgents, document prompts, roles, handoff steps, and expected outputs clearly.
- MCP server work may add setup complexity. Use it only if the workflow benefit is clear and the setup can be documented reliably.

## Deliverables checklist

- At least two automations are present in the repo.
- Each automation has a clear purpose and repeatable workflow.
- Each automation has documented inputs, outputs, commands, and safety notes.
- The starter app has been improved using the automations.
- Tests pass for the changed behavior.
- `writeup.md` is completed.
- Changes are pushed to the remote repository before Gradescope submission.
- Both required collaborators, `brentju` and `febielin`, are added to the assignment repository.
