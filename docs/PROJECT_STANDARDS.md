# Project standards

These standards are here to make MyAssisstantBot feel coherent and welcoming as the codebase grows. They are guidelines for making the project easier to understand, use, and maintain not rules for the sake of rules.

## English is the project language

English is the default language for everything committed to the repository:

- source code, names, comments, and docstrings;
- terminal output, logs, API descriptions, and user facing interface text;
- README files, guides, architecture notes, issues, pull requests, and commit messages;
- test names, fixtures, and sample data.

Translations may be added later, but English remains the source language. Keep product wording simple and natural. Avoid idioms that are difficult for non-native speakers to understand.

## Write like a helpful teammate

Documentation should answer real questions: what does this do, why is it designed this way, how do I run it, and what should I expect when it fails?

Prefer:

- short paragraphs and descriptive headings;
- practical examples that match the current code;
- clear statements of what works today and what is only planned;
- explanations of trade offs where they affect future contributors or users.

Avoid:

- marketing claims that the code cannot yet support;
- generic filler such as repeating that quality is important without explaining how it is checked;
- comments that simply restate the next line;
- unexplained acronyms or unnecessarily formal language.

## Code style

- Use type hints for public functions and interfaces.
- Keep functions focused and modules small enough to understand without jumping across the whole repository.
- Name things after what they represent, not after implementation details that may change.
- Add comments when they explain intent, constraints, or a non-obvious trade-off.
- Prefer dependency injection and adapters around external systems.
- Keep secrets, conversation content, and private user data out of logs and test fixtures.

Ruff is used for linting and formatting. Mypy checks the backend types. Pytest is used for automated tests.

## Documentation should evolve with the code

When a change affects setup, configuration, privacy, API behavior, data handling, or user workflows, update the relevant documentation in the same pull request. Do not document a feature as complete until it is implemented and tested.
