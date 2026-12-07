# NVIDIA NIM Switch

A local model gateway that lets Claude Code run against NVIDIA NIM models and xAI Grok, with a web UI and API to switch between 180+ models in under a second, without restarting the proxy.

```
Claude Code  -->  Proxy (localhost:8089)  -->  NVIDIA NIM API   (182 models)
                  Anthropic Messages API  \-> xAI API, Grok   (xai/* models)
                  model switch via UI/API
```

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)]()
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Models](https://img.shields.io/badge/working%20models-113%2F182%20(62%25)-success)](docs/MODEL_COMPATIBILITY.md)

## Model compatibility

All 182 models in the NVIDIA NIM catalogue were tested on February 4, 2026: **113 of 182 (62%) work** through the proxy; the other 69 require a paid tier or special access. Full list: [docs/MODEL_COMPATIBILITY.md](docs/MODEL_COMPATIBILITY.md).

Working families include GLM-4.7, MiniMax M2.1, DeepSeek v3.1, Llama 3.1/3.2, Gemma 2/3, Phi 3/3.5, Mistral 7B and Qwen 2/2.5.

## Features

- **Anthropic-compatible endpoint**: `POST /v1/messages` and `/v1/messages/count_tokens`, translated to NVIDIA NIM's OpenAI-compatible API, with streaming (SSE), tool calls and reasoning ("think") output
- **xAI Grok support**: set `XAI_API_KEY` and use any `xai/<model>` id (e.g. `xai/grok-4.7`); see [Grok (xAI)](#grok-xai)
- **Sub-second model switching** from the web UI or API; the active model is stored in `config/current_model.json`
- **Web UI** at `http://localhost:8089/` with search, filters and speed indicators per model
- **Rate limiting** and configurable sampling parameters through environment variables
- **CLI helpers** (`nim-start`, `nim-claude`, `nim-switch`, ...) installed by `scripts/install_global.sh`
- **Deployment**: Dockerfile, docker-compose, and guides for a VPS with systemd, Nginx and Cloudflare SSL
- Optional Telegram bot interface (`messaging/`)

## Tech stack

Python 3.10+, FastAPI, Uvicorn, httpx, the OpenAI Python SDK (for NIM), Pydantic settings, aiolimiter, uv for dependency management, pytest.

## Quick start (Linux / macOS / Windows via WSL2)

```bash
git clone https://github.com/bluehawana/nvidia-nim-switch-python.git
cd nvidia-nim-switch-python
cp .env.example .env          # set NVIDIA_NIM_API_KEY (get one at https://build.nvidia.com)

curl -LsSf https://astral.sh/uv/install.sh | sh   # if uv is not installed
uv sync
./scripts/install_global.sh   # installs the nim-* commands
source ~/.bashrc
nim-start
```

Then open http://localhost:8089/ to pick a model.

Run the server directly instead of via the helpers:

```bash
uv run python server.py --port 8089
# or
docker compose up -d          # reads NVIDIA_NIM_API_KEY from the environment
```

On Windows, install WSL2 and Ubuntu first, then follow the same steps inside Ubuntu. See [docs/WINDOWS_INSTALLATION.md](docs/WINDOWS_INSTALLATION.md).

### Configuration

Only `NVIDIA_NIM_API_KEY` is required. Optional variables in `.env.example` include `MODEL` (default model), `NVIDIA_NIM_RATE_LIMIT` / `NVIDIA_NIM_RATE_WINDOW`, sampling parameters (`NVIDIA_NIM_TEMPERATURE`, `NVIDIA_NIM_MAX_TOKENS`, ...), `HOST` and `PORT`.

### Grok (xAI)

Add your xAI key (from https://console.x.ai) to `.env`:

```bash
XAI_API_KEY="xai-..."
MODEL="xai/grok-4.7"      # optional: make Grok the default for Claude Code
```

Any model id starting with `xai/` is sent to `https://api.x.ai/v1` with the prefix removed; every other id still goes to NVIDIA NIM, so both work side by side. On startup the proxy reads the Grok models your key can use from xAI's `GET /v1/models` and adds them to the model list and web UI. You can also pick one per session:

```bash
ANTHROPIC_BASE_URL=http://localhost:8089 ANTHROPIC_AUTH_TOKEN=local claude --model xai/grok-4.7
```

Streaming, tool calls and Grok's reasoning output are converted to the Anthropic format like NIM responses. NIM-only parameters (`NVIDIA_NIM_*` sampling defaults, NIM thinking flags) and stop sequences, which Grok reasoning models reject, are not sent to xAI.

## Usage

```bash
nim-start      # start the server
nim-stop       # stop the server
nim-status     # check status
nim-web        # open the web UI
nim-claude     # start Claude Code pointed at the local proxy
nim-switch     # switch model from the command line
```

`nim-claude` starts Claude Code for that session only with `ANTHROPIC_BASE_URL=http://localhost:8089` and a placeholder token, so requests go to the local proxy and on to NVIDIA NIM using your NVIDIA API key. Your normal `claude` command and its configuration are not changed. See [docs/USE_WITH_CLAUDE_CODE.md](docs/USE_WITH_CLAUDE_CODE.md) and [docs/SWITCHING_BETWEEN_FREE_AND_PAID.md](docs/SWITCHING_BETWEEN_FREE_AND_PAID.md).

### API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/v1/messages` | Anthropic Messages API, proxied to the current NIM or Grok model |
| `POST` | `/v1/messages/count_tokens` | Token count |
| `GET` | `/v1/models` | List models |
| `GET` | `/v1/models/current` | Current model |
| `POST` | `/v1/models/switch` | Switch model |
| `GET` | `/health` | Health check |

## Tests

```bash
uv run pytest
```

The suite in `tests/` covers the API routes, message conversion, parsers, rate limiting, model switching and the messaging layer. Some tests (model switching, Telegram) expect a running server or extra setup.

## Documentation

- [Quick start](docs/QUICK_START.md), [Windows (WSL2)](docs/WINDOWS_INSTALLATION.md)
- [User guide](docs/USER_GUIDE.md), [Model speed guide](docs/MODEL_SPEED_GUIDE.md)
- [Use with Claude Code](docs/USE_WITH_CLAUDE_CODE.md)
- [VPS deployment](docs/VPS_DEPLOYMENT.md), [Cloudflare setup](docs/CLOUDFLARE_SETUP.md)

## Troubleshooting

- **`sudo: command not found` on Windows**: you are in PowerShell or CMD, not WSL2. Open Ubuntu from the Start menu.
- **`command not found: uv`**: install uv with the command above, then `source ~/.bashrc`.
- **Connection refused**: run `nim-status`, then `nim-start` if the server is not running.

## Attribution

- Discovered via [@Gorden_Sun's post on X](https://x.com/Gorden_Sun/status/1871808558591299801) about NVIDIA's free NIM APIs.
- Based on the idea of [cc-nim](https://github.com/Alishahryar1/cc-nim) by [@Alishahryar1](https://github.com/Alishahryar1) (Claude Code with NVIDIA NIM). This project adds the web UI, runtime model switching without restarts, the compatibility report, CLI helpers and deployment tooling.

See [ATTRIBUTION.md](ATTRIBUTION.md) for details.

## Disclaimer

An independent, non-commercial open-source project for education and research. Not affiliated with NVIDIA or Anthropic. Use of NVIDIA NIM is subject to NVIDIA's terms and your API key's limits.

## License

MIT. See [LICENSE](LICENSE).
