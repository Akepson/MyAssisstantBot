# Security policy

MyAssisstantBot is still in early development, and its security model is evolving alongside the product.

## Reporting a vulnerability

Please do not publish an exploitable vulnerability in a public issue or pull request. Use GitHub's **Report a vulnerability** option in the repository's Security tab so the maintainers can review it privately.

Include the affected component, the conditions needed to reproduce the issue, its likely impact, and (when possible) a minimal proof of concept. Please avoid including real credentials, private conversations, or personal documents in the report.

## Current security boundaries

- The intended default is a local service bound to `127.0.0.1`.
- Remote access is not a supported production feature yet.
- Conversation persistence is intended to be opt-in; the current foundation does not store conversations.
- Tool execution and arbitrary command execution are not implemented.
- Do not use this early-development project to handle sensitive information that requires a production security guarantee.

These notes describe the current intended boundaries, not a claim that the application has completed a formal security audit.
