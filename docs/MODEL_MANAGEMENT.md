# Model management

MyAssisstantBot discovers models through a provider-neutral application contract. The first adapter uses the Ollama Python client's asynchronous model-list endpoint.

## What is available

The current CLI provides three commands:

| Command | Purpose |
|---|---|
| `uv run myassistant models` | List models installed in the configured Ollama instance |
| `uv run myassistant doctor` | Check Ollama connectivity and whether the configured default model is installed |
| `uv run myassistant chat` | Start a conversation after validating that the selected model is installed |

The model list includes the installed model name and, when Ollama provides them, its size, parameter size, and quantization level. The configured default model is marked in the list.

Ollama may report the implicit `:latest` tag explicitly. MyAssisstantBot treats `llama3.2` and `llama3.2:latest` as the same model for default-model checks, while keeping other tags distinct.

## Selecting a model

The default is configured through `MYASSISTANT_DEFAULT_MODEL` in the local `.env` file:

```dotenv
MYASSISTANT_DEFAULT_MODEL=llama3.2
```

To select another model for one chat session without changing the default:

```bash
uv run myassistant chat --model qwen2.5
```

The chat command checks the local model catalogue before opening the conversation. When a model is missing, it prints the exact `ollama pull` command needed to install it.

## Installing models

Model downloads are deliberately user-initiated. MyAssisstantBot does not silently download large model files, because model pulls can consume substantial network bandwidth and disk space.

Use the Ollama CLI to install a model:

```bash
ollama pull llama3.2
```

Then confirm that it is visible:

```bash
uv run myassistant models
uv run myassistant doctor
```

The current model-management slice is read-only: it lists and checks installed models. Pull, delete, copy, and update operations are not yet exposed by MyAssisstantBot.

## Troubleshooting

### Ollama is unavailable

1. Confirm that Ollama is installed and running.
2. Check `MYASSISTANT_OLLAMA_HOST` in `.env`. The default local endpoint is `http://127.0.0.1:11434`.
3. Run `uv run myassistant doctor` again.

### The default model is missing

Install the model named in `MYASSISTANT_DEFAULT_MODEL`, or change that setting to a model already shown by `uv run myassistant models`.

### A model is installed but chat cannot start

Use the exact model name from the installed-model list. Tags are significant: for example, `model-a:7b` and `model-a:14b` are different installed variants.

## Design boundary

The application depends on a small `ModelCatalogProvider` protocol that returns application-owned `AvailableModel` values. It does not import Ollama SDK response types.

Model discovery is a separate capability from text generation. This keeps the streaming `LLMProvider` focused on chat, while another provider can implement model discovery using its own catalogue API.

The adapter follows the official [Ollama Python client](https://github.com/ollama/ollama-python) and [Ollama local model-list API](https://github.com/ollama/ollama/blob/main/docs/api.md#list-local-models).
