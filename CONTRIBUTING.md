# Contributing to MyAssisstantBot

Thanks for taking the time to improve this project. Whether you are fixing a small bug or proposing a larger feature, the most helpful contributions are focused, explained, and easy to review.

## Before you start

- Read the [architecture](docs/ARCHITECTURE.md) and [roadmap](docs/ROADMAP.md) so your change fits the direction of the project.
- For a significant design change, open an issue or propose a short architecture decision record before writing a large implementation.
- Keep changes focused. A pull request should solve one problem or deliver one coherent capability.

## Language and tone

English is the project's working language. Use English for source code, identifiers, comments, docstrings, tests, commit messages, issue and pull request titles, and repository documentation.

Write for another person who may be seeing this code for the first time:

- Prefer plain, direct language over formal or promotional wording.
- Explain why a decision exists when the reason is not obvious; do not narrate every line of code.
- Use examples that can be copied and run.
- Be honest about limitations and unfinished work. Do not describe a planned feature as available.
- Keep user-facing messages warm and respectful, without pretending the assistant is human.

## Development workflow

1. Create a branch from the current development branch using a descriptive name, such as `feature/local-memory` or `fix/stream-cancellation`.
2. Make the smallest complete change that solves the problem.
3. Add or update tests alongside the implementation.
4. Update the relevant documentation when behavior, configuration, or setup changes.
5. Run the checks listed in [the development guide](docs/DEVELOPMENT.md).
6. Open a pull request with the motivation, the behavior change, how it was tested, and any known limitations.

## Code expectations

- Keep business rules out of CLI and HTTP route handlers.
- Prefer typed interfaces and small modules with one clear responsibility.
- Keep external services behind adapters so unit tests can run without Ollama or network access.
- Do not log prompts, completions, documents, credentials, or other personal content.
- Do not add a dependency for a problem the standard library or an existing dependency already solves well.
- Ask for explicit confirmation before introducing tools that can modify files, run commands, or access the network.

## Commit messages

Use a short, imperative subject with a conventional prefix where practical:

- `feat: add conversation session model`
- `fix: handle interrupted model streams`
- `docs: explain local setup`
- `test: cover memory deletion`
- `refactor: isolate the Ollama adapter`

## Pull request checklist

- [ ] The change has a clear purpose and stays within its scope.
- [ ] Tests cover the important behavior and edge cases.
- [ ] Linting, formatting, type checks, and tests pass.
- [ ] Documentation and configuration examples are up to date.
- [ ] No secrets, private data, generated files, or unrelated editor settings were added.
- [ ] The description explains trade-offs and known limitations.
