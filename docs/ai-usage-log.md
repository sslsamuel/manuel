# AI usage log

Two kinds of AI are distinguished:

- **Product AI** — the LLM that is part of Manuel AI (Gemini extraction adapter).
- **Development AI** — AI assistants used to help build and document the project.

The student reviews, tests and takes responsibility for every change.

| Date | Tool / model | Kind | Purpose | Material used | Validation | Changes made |
|---|---|---|---|---|---|---|
| 2026-12-24 | Claude Code (Anthropic, Claude Opus 5.5) | Development | Read the 002 brief, 001 slides/notes and feedback; propose plan | Brief PDF, 001 pptx text and slide images, 001 feedback | Plan reviewed and adjusted by student (DVSA question, provider choice, task tracking) | None (planning only) |
| 2026-12-24 | Claude Code (Anthropic, Claude Opus 5.5) | Development | Project setup: `pyproject.toml`, `.gitignore`, V0 reconstruction, requirements, scope, user stories, design-decision log | 001 slides 15–16 for V0 | V0 demo re-run: 3/3 checks passed; `pytest` 4 passed | Files listed in commit history |
| 2026-12-24 | Claude Code (Anthropic, Claude Opus 5.5) | Development | Checked DVSA MOT History API access | DVSA documentation website | Registration page read directly: registration closed | D-003 recorded |
| 2026-12-24 | Claude Code (Anthropic, Claude Opus 5.5) | Development | Created GitHub milestones (5 sprints), labels and 22 issues from `docs/tasks.md` using `gh` | `docs/tasks.md`, `docs/requirements.md` | Issue list checked on GitHub; #1–#3 closed with commit refs | `docs/tasks.md` now points to issues |
