# EvalForge

EvalForge is a planned web application for blind model comparison and evidence-based agent evaluation. It connects human rubric judgments with executable task verification and reproducible run records.

**Status:** discovery and design. The repository does not contain a working application yet.

The selected approach is a custom Python/FastAPI backend and React/TypeScript frontend, developed locally before publication. The proposed first release includes 50 original conversation cases, 10 terminal/browser tasks, and support for comparing two model configurations. These are delivery targets, not completed capabilities or measured results.

## Project documents

- [First version design and project analysis](docs/superpowers/specs/2026-11-11-evalforge-design.md)
- [Progress and decisions](docs/PROGRESS.md)

## Development principles

- Separate human preference, objective correctness, automated judgments, and infrastructure errors.
- Keep reviewer-facing model identities hidden until an evaluation is finalized.
- Require evidence for judgments and preserve the versions behind every result.
- Label demonstration fixtures clearly; never present them as live model output or human reviews.
- Use original, publishable tasks and datasets.
- Keep model credentials and private evaluation data out of Git.

The repository is private during development. Publication follows implementation and verification. No application setup commands are available until the implementation milestone.
