# bloodgate

Local multi-backend **OpenAI Responses API** gateway written in pure [Blood](https://github.com/anomalyco/blood) (`0.0.22`) that bridges OpenCode V2 (and any Responses-compatible client) to proprietary/non-standard agent backends using **standard protocols only** — zero custom plugins required.

**Active backends:**
- `cursor` — Cursor's bidirectional HTTP/2 Connect-RPC agent protocol (`api2.cursor.sh` / `agentn.*.cursor.sh`)

*(Designed so additional non-standard agent backends — e.g. Grok Build, Antigravity — can sit behind the same unified `/v1/models` + `/v1/responses` + WebSocket surface.)*

> **Security caveat:** Blood `0.0.22`'s `pkg/tls` and `std.crypto` are pre-alpha and unaudited. Bind `bloodgate` on `127.0.0.1` for local development only — not as a multi-tenant production service.

## Install

Prebuilt release binaries are published for **Linux (`x86_64`, `arm64`)** and **macOS (`arm64`)** with SHA-256 verification.

### Via `curl`

```sh
curl -fsSL https://raw.githubusercontent.com/adonm/bloodgate/main/install.sh | sh
```

Pin a version or custom directory:

```sh
curl -fsSL https://raw.githubusercontent.com/adonm/bloodgate/main/install.sh | sh -s -- --version v0.1.2 --dir ~/.local/bin
```

### Via `mise`

```sh
mise use -g github:adonm/bloodgate
```

Or run once without installing globally:

```sh
mise x github:adonm/bloodgate -- bloodgate --port 8787
```

### From source (Blood `0.0.22`)

```sh
git clone https://github.com/adonm/bloodgate.git
cd bloodgate
blood check && blood test
blood build bloodgate.main -o bloodgate
install -m 0755 bloodgate ~/.local/bin/bloodgate
```

## Quick Start

### 1. Sign in (standalone — no OpenCode required)

```sh
bloodgate login
```

This opens Cursor's browser login (or prints a URL to open manually — pass `--no-open` on headless machines) and saves your session with `0600` permissions in `~/.config/bloodgate/auth.json`.

You can also save multiple named accounts or sign in with an API key:

```sh
bloodgate login --account work
printf '%s' "$CURSOR_API_KEY" | bloodgate login --account ci --api-key -
```

### 2. Check your usage & active account

```sh
bloodgate auth status        # show active account & saved accounts
bloodgate auth use work      # switch active account (hot-reloads running daemon)
bloodgate usage              # check live plan allowance & 7-day spend
bloodgate usage --json       # machine-readable JSON output
```

### 3. Run `bloodgate`

```sh
bloodgate --host 127.0.0.1 --port 8787
```

Verify it is up:

```sh
curl -sf http://127.0.0.1:8787/health
```

#### Optional: run as a Linux `systemd --user` daemon

Create `~/.config/systemd/user/bloodgate.service`:

```ini
[Unit]
Description=bloodgate local multi-backend OpenAI Responses API gateway
After=network.target
StartLimitIntervalSec=0

[Service]
Type=simple
ExecStart=%h/.local/bin/bloodgate --host 127.0.0.1 --port 8787
Restart=on-failure
RestartSec=5s
TimeoutStopSec=10s

[Install]
WantedBy=default.target
```

Then enable and start it:

```sh
systemctl --user daemon-reload
systemctl --user enable --now bloodgate.service
```

### 4. Agent Skill (optional)

`install.sh` installs the `bloodgate` agent skill automatically to `~/.config/opencode/skills/bloodgate/SKILL.md` (pass `--no-skill` to skip or `--skill-dir DIR` to customize). If you installed via `mise` or built from source, install it anytime with:

```sh
bloodgate skill install
# or install into another skills directory (e.g. ~/.agents/skills):
bloodgate skill install --dir ~/.agents/skills
```

### 5. Configure OpenCode V2 (or any OpenAI Responses client)

No custom plugin is needed — OpenCode V2 natively discovers models, context/output windows (`200k`/`256k`/`272k`/`300k`/`500k`/`1m`), fast tiers, modalities, tool support, and exact reasoning effort variants (`low`/`medium`/`high`/`xhigh`/`max`) via standard OpenRouter (or LiteLLM) gateway discovery.

Add to `~/.config/opencode/opencode.jsonc` (see [`examples/opencode.jsonc`](examples/opencode.jsonc)):

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "providers": {
    "bloodgate": {
      "name": "Bloodgate",
      "package": "@opencode/ai/providers/openai-compatible/responses",
      "settings": {
        "baseURL": "http://127.0.0.1:8787/v1",
        "apiKey": "bloodgate-local"
      },
      "discovery": {
        "format": "openrouter"
      }
    }
  }
}
```

*(Prefer LiteLLM discovery? Set `"discovery": { "format": "litellm" }` — `bloodgate` also serves standard `GET /v1/model/info`.)*

Select any discovered `bloodgate/*` model in `/models` (unsuffixed models default to the largest/1M context tier so OpenCode displays pretty `models.dev` names; smaller non-Max base tiers remain selectable as `-300k`/`-272k`/`-256k`/`-200k`) or run directly from the CLI:

```sh
opencode run --model bloodgate/gemini-4-neon#high "Summarize this repo"
```

## Credentials & Account Management

`bloodgate` manages its own standalone multi-account store at `~/.config/bloodgate/auth.json` (respecting `$XDG_CONFIG_HOME` and `$BLOODGATE_AUTH_FILE`).

| Command | What it does |
|---|---|
| `bloodgate login [--account NAME] [--no-open]` | Browser OAuth PKCE sign-in to Cursor |
| `bloodgate login [--account NAME] --api-key <KEY\|->` | Save a Cursor API key (`-` reads from stdin) |
| `bloodgate auth status [--json]` | Show active credential source and saved accounts |
| `bloodgate auth use <NAME>` | Switch active account (running daemon hot-reloads automatically) |
| `bloodgate auth logout [<NAME>]` | Remove a saved account (defaults to active) |
| `bloodgate usage [--json] [--account NAME]` | Fetch live Cursor plan allowance & 7-day spend |
| `bloodgate skill install [--dir PATH]` | Install the `bloodgate` `SKILL.md` for coding agents |

Credential resolution order:
1. `--auth-file <path>` (explicit file override)
2. `--account <name>` / `BLOODGATE_ACCOUNT` from `~/.config/bloodgate/auth.json`
3. `CURSOR_ACCESS_TOKEN`, `CURSOR_API_KEY`, or `OPENCODE_AUTH_CONTENT` (exchanges `crsr_`/`grok_` keys automatically)
4. Active account in `~/.config/bloodgate/auth.json` (standalone store)
5. Optional fallbacks when bloodgate has no saved account: `~/.local/share/opencode/opencode.db`, `~/.local/share/opencode/auth.json`, `~/.config/cursor/auth.json`

Browser-session OAuth tokens are renewed on demand via `POST /oauth/token` and persisted back to `~/.config/bloodgate/auth.json`.

## Highlights

- **Pure Blood HTTP/2 + TLS 1.3 ALPN `h2`:** Uses Blood's `pkg/http` (`H2Socket` streaming mode) + `pkg/tls` directly against `api2.cursor.sh` and `agentn.*.cursor.sh`, with full flow-control draining for 1M-token uploads and zero C FFI shims.
- **Official Blood packages:** Built on `pkg/http` (HTTP/1.1, HTTP/2, SSE, RFC 6455 WebSockets), `pkg/tls`, `pkg/proto`, `pkg/bsqlite`, and `pkg/pdf`.
- **Standard OpenAI Responses API (`POST /v1/responses`):**
  - SSE streaming (`stream: true`) and buffered JSON (`stream: false`)
  - Reasoning deltas (`response.reasoning_summary_text.delta`) + text deltas (`response.output_text.delta`)
  - Auto-detected context & speed tiers (unsuffixed = largest `1m`/`500k` window, smaller `-300k`/`-272k`/`-256k`/`-200k` base tiers, `-fast`, plus backwards-compatible `-1m`/`-500k` aliases) + `reasoning.effort` resolution
  - `function_call` / `function_call_output` and freeform `custom_tool_call` / `custom_tool_call_output` matched by `call_id` (including empty-pattern Cursor Grep → `glob`, `ls` → `read`, `delete` → `shell`, and schema-aware parameter mapping)
  - Image (`input_image` data URIs) and PDF (`input_file` via `pkg/pdf`) inputs
  - Token usage (`input_tokens_details.cached_tokens`, `output_tokens_details.reasoning_tokens`) and `x-should-retry` error mapping
- **Held-Run Manager:** Suspends live Cursor HTTP/2 Runs across tool steps with 3 s exec heartbeats, live KV blob serving, `previous_response_id` / `call_id` continuation, and `store: false` read-only isolation.
- **Responses WebSocket (`GET /v1/responses`):** RFC 6455 channel (`OpenAI-Beta: responses_websockets=2026-02-06`) supporting `response.create` and `response.interrupt`.
- **Standard Discovery & Diagnostics:**
  - `GET /v1/models` — Standard OpenAI / OpenRouter catalog (`context_length`, `max_input_tokens`, `max_output_tokens`, `top_provider`, `architecture`, `supported_parameters`, `reasoning.supported_efforts`, `pricing`)
  - `GET /v1/model/info` — Standard LiteLLM catalog (`max_input_tokens`, `max_output_tokens`, `reasoning_effort_levels`, `default_reasoning_effort`)
  - `GET /usage` — Cursor plan allowance, lanes, and 7-day spend snapshot
  - `GET /health` — Health check + active backends

## Environment Variables & CLI Options

Environment variables: `BLOODGATE_HOST`, `BLOODGATE_PORT`, `BLOODGATE_ACCOUNT`, `BLOODGATE_AUTH_FILE`, `BLOODGATE_CACHE_DIR`, `BLOODGATE_RUN_WORKERS`, `BLOODGATE_CONN_WORKERS`, `CURSOR_API_BASE`.

Run the live Connect-RPC + bidirectional HTTP/2 smoke test:

```sh
bloodgate --spike
```

## License

Licensed under the [Apache License, Version 2.0](LICENSE).
