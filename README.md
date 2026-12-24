# bloodgate

Local multi-backend **OpenAI Responses API** gateway written in pure [Blood](https://github.com/anomalyco/blood) (`0.0.21`) that bridges OpenCode V2 (and any Responses-compatible client) to proprietary/non-standard agent backends using **standard protocols only** — zero custom plugins required.

**Active backends:**
- `cursor` — Cursor's bidirectional HTTP/2 Connect-RPC agent protocol (`api2.cursor.sh` / `agentn.*.cursor.sh`)

*(Designed so additional non-standard agent backends — e.g. Grok Build, Antigravity — can sit behind the same unified `/v1/models` + `/v1/responses` + WebSocket surface.)*

> **Security caveat:** Blood `0.0.21`'s `pkg/tls` and `std.crypto` are pre-alpha and unaudited. Bind `bloodgate` on `127.0.0.1` for local development only — not as a multi-tenant production service.

## Install

Prebuilt release binaries are published for **Linux (`x86_64`, `arm64`)** and **macOS (`arm64`)** with SHA-256 verification.

### Via `curl`

```sh
curl -fsSL https://raw.githubusercontent.com/adonm/bloodgate/main/install.sh | sh
```

Pin a version or custom directory:

```sh
curl -fsSL https://raw.githubusercontent.com/adonm/bloodgate/main/install.sh | sh -s -- --version v0.1.0 --dir ~/.local/bin
```

### Via `mise`

```sh
mise use -g github:adonm/bloodgate
```

Or run once without installing globally:

```sh
mise x github:adonm/bloodgate -- bloodgate --port 8787
```

### From source (Blood `0.0.21`)

```sh
git clone https://github.com/adonm/bloodgate.git
cd bloodgate
blood check && blood test
blood build bloodgate.main -o bloodgate
install -m 0755 bloodgate ~/.local/bin/bloodgate
```

## Quick Start

### 1. Run `bloodgate`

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

### 2. Configure OpenCode V2 (Standard Protocol)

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

Select any discovered `bloodgate/*` model in `/models` or run directly from the CLI:

```sh
opencode run --model bloodgate/gemini-4-neon-1m#high "Summarize this repo"
```

## Credentials (Cursor Backend)

Credentials are loaded automatically in priority order:
1. `CURSOR_ACCESS_TOKEN` or `CURSOR_API_KEY` (exchanges `crsr_`/`grok_` keys automatically)
2. `OPENCODE_AUTH_CONTENT` or `--auth-file <path>`
3. `~/.local/share/opencode/opencode.db` (`credential` table, `integration_id = 'cursor' AND active = 1`, via `bsqlite`)
4. `~/.local/share/opencode/auth.json` (respecting `XDG_DATA_HOME`)
5. `~/.config/cursor/auth.json`

Browser-session OAuth tokens are renewed on demand via `POST /oauth/token`.

## Highlights

- **Pure Blood HTTP/2 + TLS 1.3 ALPN `h2`:** Uses Blood's `pkg/http` (`H2Socket` streaming mode) + `pkg/tls` directly against `api2.cursor.sh` and `agentn.*.cursor.sh`, with full flow-control draining for 1M-token uploads and zero C FFI shims.
- **Official Blood packages:** Built on `pkg/http` (HTTP/1.1, HTTP/2, SSE, RFC 6455 WebSockets), `pkg/tls`, `pkg/proto`, `pkg/bsqlite`, and `pkg/pdf`.
- **Standard OpenAI Responses API (`POST /v1/responses`):**
  - SSE streaming (`stream: true`) and buffered JSON (`stream: false`)
  - Reasoning deltas (`response.reasoning_summary_text.delta`) + text deltas (`response.output_text.delta`)
  - Auto-detected context & speed tiers (`300k`/`272k`/`256k`, `-500k`, `-1m`, `-fast`, `-1m-fast`) + `reasoning.effort` resolution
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

Environment variables: `BLOODGATE_HOST`, `BLOODGATE_PORT`, `CURSOR_API_BASE`.

Run the live Connect-RPC + bidirectional HTTP/2 smoke test:

```sh
bloodgate --spike
```
