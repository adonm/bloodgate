# bloodgate

Local multi-backend **OpenAI Responses API** gateway written in pure [Blood](https://github.com/anomalyco/blood) (`0.0.21`) that bridges OpenCode V2 (and any Responses-compatible client) to proprietary/non-standard agent backends.

**Active backends:**
- `cursor` — Cursor's bidirectional HTTP/2 Connect-RPC agent protocol (`api2.cursor.sh` / `agentn.*.cursor.sh`)

*(Designed so additional non-standard agent backends — e.g. Grok Build, Antigravity — can sit behind the same unified `/v1/models` + `/v1/responses` + WebSocket surface with optional `<backend>/<model>` routing.)*

> **Security caveat:** Blood `0.0.21`'s `pkg/tls` and `std.crypto` are pre-alpha and unaudited. Use `bloodgate` for local development on `127.0.0.1` only — not as a multi-tenant production service.

## Highlights

- **Pure Blood HTTP/2 + TLS 1.3 ALPN `h2`:** Uses Blood's `pkg/http` (`H2Socket` streaming mode) + `pkg/tls` directly against `api2.cursor.sh` and `agentn.*.cursor.sh`, with zero C FFI shim required.
- **Official Blood packages:** Built on Blood's `pkg/http` (HTTP/1.1, HTTP/2, SSE, RFC 6455 WebSockets), `pkg/tls`, `pkg/proto`, `pkg/bsqlite` (OpenCode V2 `opencode.db` credential lookup), and `pkg/pdf` (PDF text extraction for `input_file`).
- **Full OpenAI Responses API (`POST /v1/responses`):**
  - SSE streaming (`stream: true`) and buffered JSON (`stream: false`)
  - Reasoning deltas (`response.reasoning_summary_text.delta`) + text deltas (`response.output_text.delta`)
  - `reasoning.effort` resolution against live `AvailableModels` variants (auto-detecting base `200k`/`256k`/`272k`/`300k`, `-500k`, `-1m`, and `-fast` tiers)
  - `function_call` / `function_call_output` and freeform `custom_tool_call` / `custom_tool_call_output` matched by `call_id` (remapping empty-pattern Cursor Grep to `glob`, `ls` to `read`, `delete` to `shell`, and matching declared tool parameter names)
  - Image inputs (`input_image` data URIs) and PDF inputs (`input_file` via `pkg/pdf`)
  - Token usage reporting including `input_tokens_details.cached_tokens` and `output_tokens_details.reasoning_tokens`
  - `x-should-retry` HTTP error mapping (including `content_filter` 400 detection and auth/rate-limit classification)
- **Held-Run Manager:**
  - Suspends live Cursor HTTP/2 Runs in background worker tasks (`fork` + `Channel`) while the client executes tools, keeping exec heartbeats ticking every 3 s and answering KV `GetBlob`/`SetBlob` frames on the live stream
  - Feeds `function_call_output` back into the same live Run via `previous_response_id` / `call_id`
  - Respects `store: false` read-only/warm isolation (reads sticky checkpoint and blobs without mutating them)
  - Cleanly aborts/re-seeds on expiry, branch, or compaction
- **WebSocket Responses Channel (`GET /v1/responses`):**
  - Upgrades RFC 6455 connections (`OpenAI-Beta: responses_websockets=2026-02-06`) and accepts incremental `response.create` / `response.interrupt` frames with `previous_response_id` continuation
- **Standard OpenCode V2 Discovery & Usage (zero custom plugin):**
  - `GET /v1/models` — Standard OpenAI / OpenRouter model list (`context_length`, `max_input_tokens`, `max_output_tokens`, `top_provider`, `architecture`, `supported_parameters`, `reasoning.supported_efforts`, `pricing`) with auto-detected context (`-500k`, `-1m`) and speed (`-fast`) tiers
  - `GET /v1/model/info` — Standard LiteLLM model info endpoint (`max_input_tokens`, `max_output_tokens`, `reasoning_effort_levels`, `default_reasoning_effort`)
  - `GET /usage` — Cursor plan allowance, lanes, and 7-day spend snapshot (DashboardService RPCs + `/api/usage-summary` Enterprise fallback)
  - `GET /health` — Health check + active backend list (`{"status":"ok","service":"bloodgate","version":"0.1.0","backends":["cursor"]}`)

## Credentials (Cursor Backend)

Credentials are loaded in order from:
1. `CURSOR_ACCESS_TOKEN` or `CURSOR_API_KEY` (exchanges `crsr_`/`grok_` keys automatically)
2. `OPENCODE_AUTH_CONTENT` or `--auth-file <path>`
3. `~/.local/share/opencode/opencode.db` (`credential` table, `integration_id = 'cursor' AND active = 1`, via `bsqlite`)
4. `~/.local/share/opencode/auth.json` (respecting `XDG_DATA_HOME`)
5. `~/.config/cursor/auth.json`

Browser-session OAuth tokens are renewed on demand via `POST /oauth/token`.

## Build & Run

```sh
blood check
blood lint
blood test
blood build bloodgate.main -o bloodgate
./bloodgate --host 127.0.0.1 --port 8787
```

Environment variables: `BLOODGATE_HOST`, `BLOODGATE_PORT`, `CURSOR_API_BASE`.

Run the live Connect-RPC + bidirectional HTTP/2 smoke test directly:

```sh
./bloodgate --spike
```

## OpenCode V2 Configuration (Standard Protocol)

No custom plugin is needed — OpenCode V2 natively discovers models, context/output windows (`300k`/`500k`/`1m`), fast tiers, modalities, tool support, and exact reasoning effort variants via standard OpenRouter (or LiteLLM) gateway discovery (see [`examples/opencode.jsonc`](examples/opencode.jsonc)):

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
      "discovery": { "format": "openrouter" }
    }
  }
}
```
