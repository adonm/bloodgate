<p align="center">
  <img src="docs/assets/hero.svg" alt="bloodgate — Local multi-backend OpenAI Responses API gateway in pure Blood" width="100%" />
</p>

<p align="center">
  <a href="https://bloodpkg.org/pkg/adonm/bloodgate/"><img src="https://bloodpkg.org/badge/adonm/bloodgate.svg" alt="BloodPkg" /></a>
  <a href="https://github.com/adonm/bloodgate/releases/latest"><img src="https://img.shields.io/github/v/release/adonm/bloodgate?style=flat-square&color=e11d48&label=release" alt="Latest Release" /></a>
  <a href="https://github.com/adonm/bloodgate/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/adonm/bloodgate/ci.yml?branch=main&style=flat-square&label=CI" alt="CI" /></a>
  <a href="https://github.com/anomalyco/blood"><img src="https://img.shields.io/badge/Blood-0.0.28-be123c?style=flat-square" alt="Blood 0.0.28" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-38bdf8?style=flat-square" alt="Apache-2.0 License" /></a>
  <img src="https://img.shields.io/badge/platforms-Linux%20x86__64%20%7C%20arm64%20%C2%B7%20macOS%20arm64-334155?style=flat-square" alt="Supported Platforms" />
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#model-tiers--autodiscovery">Model Tiers</a> ·
  <a href="#cli--account-management">CLI &amp; Accounts</a> ·
  <a href="#api-surface">API Surface</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="docs/">Docs (Bloody)</a> ·
  <a href="ARCHITECTURE.md">ARCHITECTURE.md</a> ·
  <a href="ROADMAP.md">ROADMAP.md</a> ·
  <a href="CHANGELOG.md">CHANGELOG.md</a>
</p>

---

**bloodgate** is a standalone local multi-backend **OpenAI Responses API** gateway written in pure [Blood](https://github.com/anomalyco/blood) (`0.0.28`). It bridges [OpenCode V2](https://opencode.ai) — and any standard OpenAI Responses client — to proprietary agent backends using **standard protocols only**, with zero custom plugins and zero C FFI shims.

- **Active backends (each exposed on its own lazy-loaded base URL):**
  - `cursor` (`http://127.0.0.1:8787/cursor/v1`) — Native pure-Blood bidirectional HTTP/2 Connect-RPC (`api2.cursor.sh` / `agentn.*.cursor.sh`)
  - `antigravity` (`http://127.0.0.1:8787/antigravity/v1`) — Official Google Antigravity CLI (`agy acp --stdio`) + in-process loopback HTTP MCP bridge
  - `cursor-acp` (`http://127.0.0.1:8787/cursor-acp/v1`) — Official Cursor Agent CLI (`cursor-agent acp`) + MCP bridge
  - `grok` (`http://127.0.0.1:8787/grok/v1`) — Official Grok Build CLI (`grok agent stdio`) + MCP bridge
- **Lazy loading & idle reaping:** Startup spawns **zero** child processes and makes **zero** upstream requests; hitting `/<backend>/v1/*` initializes only that backend, and idle ACP children are automatically terminated after `--acp-idle-secs` (default `3600s`).

> [!WARNING]
> Blood `0.0.28`'s `pkg/tls` and `std.crypto` are pre-alpha and unaudited. Bind `bloodgate` on `127.0.0.1` for local development only — never expose it as a multi-tenant or public service.

## Highlights

| Area | What `bloodgate` does |
|---|---|
| **Zero-plugin autodiscovery** | Each `/<backend>/v1` serves standard OpenRouter (`/models`) and LiteLLM (`/model/info`) metadata with clean unprefixed model IDs — context/output windows, modalities, tool support, pricing, and exact `reasoning.supported_efforts`. |
| **Pure Blood HTTP/2 + Official ACP** | Native Cursor H2 built on official Blood packages (`pkg/http`, `pkg/tls`, `pkg/proto`, `pkg/bsqlite`, `pkg/pdf`), plus a warm ACP pool (`agy`, `cursor-agent`, `grok`) with isolated `agy --gemini-dir` sandboxing, dedicated loopback MCP listener/workers, zero spoofed OAuth, and idle reaping. |
| **Held-Run tool continuation** | Suspends live Cursor HTTP/2 Runs (3 s exec heartbeats, KV blobs) and ACP CLI sessions (dedicated loopback HTTP MCP pool, denying native mutating tools) across multi-step tool calls, emitting 15 s SSE `: keepalive` heartbeats and forwarding synthetic user context alongside tool outputs. |
| **Accurate token accounting** | Decodes Cursor `Checkpoint` field `#5` (`ConversationTokenDetails`) and tracks per-step ACP deltas (`AcpUsageTracker` diffing cumulative `_meta.antigravity.turnUsage` / `result.usage` against per-step `usage_update.used`, deduping un-coalesced parallel pauses) so `cached_tokens` never clamps `input_tokens` to `0` or double-counts output/reasoning tokens. |
| **Restart-resilient cache** | Asynchronously persists `0600` atomic gzip-compressed protobuf session snapshots, KV blobs, and ACP session IDs under `~/.cache/bloodgate/sessions/` (24 h TTL, periodic disk GC, lazy hydration, Antigravity `session/resume` after idle eviction) alongside O(N log N) LRU+TTL memory eviction and `SIGINT`/`SIGTERM` graceful shutdown. |
| **One-command OpenCode setup** | `bloodgate setup opencode` safely merges per-backend providers (`bloodgate-cursor`, `bloodgate-antigravity`, `bloodgate-cursor-acp`, `bloodgate-grok`) into `opencode.jsonc` while preserving comments and other providers. |

## Architecture

<p align="center">
  <img src="docs/assets/architecture.svg" alt="bloodgate System Architecture" width="100%" />
</p>

See the in-repo [Bloody documentation site](docs/), [ARCHITECTURE.md](ARCHITECTURE.md) for the full worker-pool topology, module map, and workspace split assessment, and [ROADMAP.md](ROADMAP.md) for upcoming Blood `0.0.28` alignment waves.

## Held-Run Lifecycle & Token Normalization

Multi-step agent loops require keeping upstream state alive across local tool executions while reporting accurate context-window occupancy back to OpenCode V2:

<p align="center">
  <img src="docs/assets/held-run-flow.svg" alt="bloodgate Held-Run Tool Continuation and Token Accounting Flow" width="100%" />
</p>

- **Pre-output resilience & SSE keepalives:** Automatically retries `401` with a serialized token refresh (`AuthState` mutex), transparently reopens stale pooled `h2` sockets before any output bytes are flushed, and emits `: keepalive` SSE comments every 15 s during long model or tool waits.
- **Isolated loopback MCP, `agy --gemini-dir`, & per-subagent session isolation:** Runs internal `/_internal/mcp/<id>` callbacks on a dedicated loopback listener and worker pool (`max(16, acp_workers * 4)`) so blocking `tools/call` callbacks can never starve public `conn_workers`; launches `agy` with an isolated `--gemini-dir` (`toolPermission: "ask"` + symlinked OAuth token) so native CLI tools never bypass OpenCode; prioritizes `x-opencode-session-id` over shared `prompt_cache_key` across HTTP and WebSocket so parallel subagents never collide with their parent or siblings; keeps per-session warm ACP children isolated with an exclusive active-session lease and `store: false` read-only isolation; preserves held ACP runs when OpenCode appends synthetic user messages alongside `function_call_output`; resumes Antigravity sessions via `session/resume` after idle reaping; and diffs cumulative ACP `turnUsage` per step (`AcpUsageTracker`) for exact per-step token accounting.
- **Minimal wire overhead:** Advertises Cursor tools names-only in `RequestContext` field `#34` (`McpMetaToolOptions`), reuses one pre-encoded context buffer per Run, and uses an O(N) incremental HTTP/1.1 `ChunkedDecoder` with keep-alive connections.
- **Multimodal & freeform tools:** Handles `function_call` / `custom_tool_call` matched by `call_id` (including empty-pattern Cursor `Grep` → `glob`, `ls` → `read`, `delete` → `shell`), `input_image` data URIs, and `input_file` PDFs via `pkg/pdf`.
- **Code Mode continuations:** A paused response can resume as soon as the client receives `response.completed`, including with `store: false`. Cursor forwards declared tools and returns an upstream tool error when a native operation has no declared match. ACP checks the transcript prefix before reusing a warm session and replays rewritten history into a new session.

## Install

Prebuilt release tarballs (binary + `LICENSE` + `SKILL.md`) are published for **Linux (`x86_64`, `arm64`)** and **macOS (`arm64`)** with SHA-256 verification.

### Via `curl`

```sh
curl -fsSL https://raw.githubusercontent.com/adonm/bloodgate/main/install.sh | sh
```

Pin a release tag or custom install directory:

```sh
curl -fsSL https://raw.githubusercontent.com/adonm/bloodgate/main/install.sh | sh -s -- --version v0.4.0 --dir ~/.local/bin
```

### Via `mise`

```sh
mise use -g github:adonm/bloodgate
```

Or run once without installing globally:

```sh
mise x github:adonm/bloodgate -- bloodgate --port 8787
```

### From source (Blood `0.0.28`)

`workspace.blood` pins `toolchain: "0.0.28"` across 4 workspace packages (`pkg/connect-rpc`, `pkg/openai-responses`, `pkg/bloodgate-core` — all `caps: []` — plus `pkg/bloodgate`), so `blood` selects or downloads the matching compiler automatically:

```sh
git clone https://github.com/adonm/bloodgate.git
cd bloodgate
blood pkg fetch
blood check --all-errors
BLOOD_TEST_VM=1 blood test pkg/connect-rpc pkg/openai-responses pkg/bloodgate-core
blood test pkg/bloodgate
blood build pkg/bloodgate -o bloodgate
install -m 0755 bloodgate ~/.local/bin/bloodgate
```

## Quick Start

### 1. Sign in (standalone — no OpenCode required)

```sh
bloodgate login                                  # Cursor browser OAuth PKCE
bloodgate login --backend antigravity            # Official Antigravity CLI (`agy acp --login`)
bloodgate login --backend cursor-acp             # Official Cursor Agent CLI (`cursor-agent login`)
bloodgate login --backend grok                   # Official Grok Build CLI (`grok login`)
```

Cursor OAuth PKCE saves credentials with `0600` permissions to `~/.config/bloodgate/auth.json` (pass `--no-open` on headless machines). Multiple named Cursor accounts and API keys are supported:

```sh
bloodgate login --account work
printf '%s' "$CURSOR_API_KEY" | bloodgate login --account ci --api-key -
```

### 2. Verify allowance & start the gateway

```sh
bloodgate usage
bloodgate usage --backend antigravity
bloodgate --host 127.0.0.1 --port 8787
```

Check health and run a live end-to-end backend smoke test:

```sh
curl -sf http://127.0.0.1:8787/health
bloodgate --spike --backend cursor
bloodgate --spike --backend antigravity
```

<details>
<summary>Optional: run as a Linux <code>systemd --user</code> daemon</summary>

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

Enable and start it:

```sh
systemctl --user daemon-reload
systemctl --user enable --now bloodgate.service
```

</details>

### 3. Configure OpenCode V2 (automatic or manual)

Generate or merge per-backend provider blocks into `~/.config/opencode/opencode.jsonc` automatically (preserving comments, plugins, MCP configs, and non-bloodgate providers):

```sh
bloodgate setup opencode                           # auto-detect available backends
bloodgate setup opencode --backends cursor,antigravity
bloodgate setup opencode --print                   # preview without writing
```

Or add entries manually (see [`examples/opencode.jsonc`](examples/opencode.jsonc)):

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "providers": {
    "bloodgate-cursor": {
      "name": "Bloodgate (Cursor)",
      "package": "@opencode/ai/providers/openai-compatible/responses",
      "settings": {
        "baseURL": "http://127.0.0.1:8787/cursor/v1",
        "apiKey": "bloodgate-local"
      },
      "discovery": {
        "format": "openrouter"
      }
    },
    "bloodgate-antigravity": {
      "name": "Bloodgate (Antigravity)",
      "package": "@opencode/ai/providers/openai-compatible/responses",
      "settings": {
        "baseURL": "http://127.0.0.1:8787/antigravity/v1",
        "apiKey": "bloodgate-local"
      },
      "discovery": {
        "format": "openrouter"
      }
    }
  }
}
```

*(Prefer LiteLLM discovery? Pass `--format litellm` or set `"discovery": { "format": "litellm" }` — every backend serves `/<backend>/v1/model/info`.)*

Select any discovered model in `/models` or run directly from the CLI:

```sh
opencode run --model bloodgate-cursor/gemini-4-neon#high "Summarize this repo"
opencode run --model bloodgate-antigravity/gemini-4-neon#high "Summarize this repo"
```

### 4. Agent Skill (optional)

`install.sh` installs `SKILL.md` automatically to `~/.config/opencode/skills/bloodgate/SKILL.md` (pass `--no-skill` to skip or `--skill-dir DIR` to customize). For `mise` or source builds:

```sh
bloodgate skill install
bloodgate skill install --dir ~/.agents/skills
```

## Model Tiers & Autodiscovery

`bloodgate` publishes clean canonical IDs so OpenCode V2 matches pretty `models.dev` names while still exposing smaller non-Max base windows and speed tiers:

| Model ID Pattern | Meaning | Example |
|---|---|---|
| `<model>` *(unsuffixed)* | Defaults to the largest context tier (`1M` or `500K`) | `gemini-4-neon` (`1,000,000`), `gpt-5.4` (`1,000,000`), `grok-4.7` (`500,000`) |
| `<model>-300k` / `-272k` / `-256k` / `-200k` | Smaller non-Max base context tier when a model has a larger Max tier | `gemini-4-neon-300k`, `gpt-5.4-272k` |
| `<model>-fast` / `<model>-272k-fast` | Fast-lane speed tier when available upstream | `gpt-5.4-272k-fast` |
| `<model>-1m` / `<model>-500k` | Backwards-compatible request aliases (accepted on `/<backend>/v1/responses`) | `gemini-4-neon-1m` → `1M` tier |
| `<model>#<effort>` | OpenCode reasoning effort variant mapped to `reasoning.effort` | `bloodgate-cursor/gemini-4-neon#high` |
| `bloodgate-<backend>/<model>` | Per-backend OpenCode provider isolation with clean unprefixed model IDs | `bloodgate-antigravity/claude-opus-5-5`, `bloodgate-grok/grok-4.7` |

## CLI & Account Management

`bloodgate` maintains its standalone multi-account Cursor store at `~/.config/bloodgate/auth.json` (respecting `$XDG_CONFIG_HOME` and `$BLOODGATE_AUTH_FILE`), and delegates ACP backend sign-in to each official CLI (`agy`, `cursor-agent`, `grok`).

| Command | Description |
|---|---|
| `bloodgate [serve] [OPTIONS]` | Start the local HTTP/1.1 + SSE + WebSocket gateway |
| `bloodgate setup opencode [OPTIONS]` | Add/update per-backend providers in `opencode.jsonc` (`--backends`, `--config`, `--format`, `--print`) |
| `bloodgate login [--account NAME] [--no-open]` | Browser OAuth PKCE sign-in to Cursor |
| `bloodgate login [--account NAME] --api-key <KEY\|->` | Save a Cursor API key (`-` reads from stdin) |
| `bloodgate login --import-cursor [--account NAME] [--vscdb PATH]` | Import Cursor Desktop OAuth tokens natively from `state.vscdb` |
| `bloodgate login --backend <antigravity\|cursor-acp\|grok>` | Official CLI sign-in (`agy acp --login`, `cursor-agent login`, `grok login`) |
| `bloodgate auth status [--json]` | Show active Cursor credential source and saved accounts |
| `bloodgate auth use <NAME>` | Switch active Cursor account (running daemon hot-reloads automatically) |
| `bloodgate auth logout [<NAME>]` | Remove a saved Cursor account (defaults to active) |
| `bloodgate usage [--backend NAME] [--json]` | Fetch live quota / allowance for `cursor`, `antigravity`, `cursor-acp`, or `grok` |
| `bloodgate doctor [--json]` | Check daemon `/health`, CLI versions, auth expiry, isolated `--gemini-dir`, and cache dir |
| `bloodgate bench [--requests N] [--json]` | Run reproducible in-process mock benchmark (`p50`/`p99`, `req/s`, cold start, RSS) |
| `bloodgate skill install [--dir PATH]` | Install the `bloodgate` agent skill (`SKILL.md`) |
| `bloodgate --spike [--backend NAME]` | Run live backend smoke test (`cursor`, `antigravity`, `cursor-acp`, `grok`) and exit |

**Cursor credential resolution order:**
1. `--auth-file <path>` (`BLOODGATE_AUTH_FILE`)
2. `--account <name>` (`BLOODGATE_ACCOUNT`) in `~/.config/bloodgate/auth.json`
3. `CURSOR_ACCESS_TOKEN`, `CURSOR_API_KEY`, or `OPENCODE_AUTH_CONTENT` (`crsr_` / `grok_` keys exchanged automatically)
4. Active account in `~/.config/bloodgate/auth.json`
5. Fallback stores if no bloodgate account is saved: `~/.local/share/opencode/opencode.db`, `~/.local/share/opencode/auth.json`, `~/.config/cursor/auth.json`

OAuth tokens renew automatically via `POST /oauth/token` under a serialized mutex and persist atomically (`0600`) back to `~/.config/bloodgate/auth.json`. Cursor ACP also inherits the resolved Cursor token automatically via `CURSOR_AUTH_TOKEN` when present (never forwarded to Grok).

## API Surface

Every backend (`cursor`, `antigravity`, `cursor-acp`, `grok`) is mounted on its own isolated `/<backend>/v1` prefix and lazy-loaded only when requested:

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Daemon status, version, active `backends`, per-backend `endpoints` map, configured `custom_backends` diagnostics, and live `runtime` pool/cache stats (zero spawns) |
| `GET` | `/metrics` | Prometheus text exposition (`bloodgate_requests_total`, `bloodgate_ttft_milliseconds` histogram, pool/cache gauges, quota failovers) |
| `GET` | `/<backend>/v1/models` | OpenAI / OpenRouter discovery catalog (`context_length`, `top_provider`, `architecture`, `reasoning.supported_efforts`, `default_effort`, `pricing`) |
| `GET` | `/<backend>/v1/models/<id>` | Retrieve a single published model object by ID |
| `GET` | `/<backend>/v1/model/info` | LiteLLM model metadata catalog (`max_input_tokens`, `max_output_tokens`, `reasoning_effort_levels`) |
| `POST` | `/<backend>/v1/responses` | OpenAI Responses API (`stream: true` SSE and `stream: false` JSON, `tool_choice` enforcement, `response.incomplete`, `store: false` non-retention, `x-should-retry`) |
| `GET` | `/<backend>/v1/responses` | RFC 6455 WebSocket channel (`OpenAI-Beta: responses_websockets=2026-02-06`; `response.create`, live mid-stream `response.interrupt` / `response.cancel`) |
| `GET` | `/<backend>/v1/responses/<id>` | Retrieve a backend-scoped stored completed response object by ID |
| `GET` | `/<backend>/v1/responses/<id>/input_items` | List input items for a stored response object |
| `POST` | `/<backend>/v1/responses/<id>/cancel` | Abort an active held run for `<id>` on `<backend>` |
| `DELETE` | `/<backend>/v1/responses/<id>` | Delete a backend-scoped stored response and abort any active held run |
| `GET` | `/<backend>/v1/usage` | Live backend quota / allowance snapshot (15 s TTL cache), or custom ACP backend health/usage diagnostics |

Recent duplicate tool-result submissions return `409 continuation_already_submitted`. If a held run is gone and the submission lacks the history needed to replay it, the gateway returns `previous_response_not_found` so clients can retry with the full conversation and tool results.

All HTTP, SSE, WebSocket upgrade, and internal loopback MCP responses propagate W3C `traceparent` and `x-request-id` headers end-to-end (preserving inbound `trace-id` with a fresh local child `span-id`, or minting a valid W3C root span when absent), attaching `request_id`, `trace_id`, and `SpanContext` to structured `std.Log` events and forwarding trace headers to loopback MCP callbacks, ACP `session/prompt` `_meta`, and outbound Cursor HTTP/2 & unary Connect-RPC calls.

`bloodgate_turn_events_total` counts continuation resumes, misses, duplicate submissions, held-run evictions, and stream outcomes by backend. `bloodgate_continuation_wait_milliseconds` measures time from parking the run to accepting tool results, including the time spent executing the tool in the client.

## Configuration

| CLI Flag | Environment Variable | Default | Description |
|---|---|---|---|
| `--host <ADDR>` | `BLOODGATE_HOST` / `CURSOR_PROXY_HOST` | `127.0.0.1` | Bind address (IPv4/IPv6; keep on loopback) |
| `--port <PORT>` | `BLOODGATE_PORT` / `CURSOR_PROXY_PORT` | `8787` | Bind port |
| — | `BLOODGATE_LOG` | `warn` | Structured stderr log level (`off`, `error`, `warn`, `info`, `debug`) |
| — | `BLOODGATE_LOG_FORMAT` | `text` | Structured stderr log format (`text`, `pretty`, `json`, `auto`) via `pkg/log` |
| `-a, --account <NAME>` | `BLOODGATE_ACCOUNT` | *(active)* | Named Cursor account in `auth.json` (pins single account) |
| `--account-routing <STRATEGY>` | `BLOODGATE_ACCOUNT_ROUTING` | `sticky` | Multi-account Cursor pool strategy (`sticky`, `round-robin`, `fill-first`) with windowed quota cooldown failover & WS `1012` |
| `--config-file <PATH>` | `BLOODGATE_CONFIG_FILE` | `~/.config/bloodgate/config.json` | Optional declarative JSON config (supports `custom_acp_backends` registry for any ACP CLI) |
| `--auth-file <PATH>` | `BLOODGATE_AUTH_FILE` | `~/.config/bloodgate/auth.json` | Cursor credential store override |
| `--cache-dir <PATH>` | `BLOODGATE_CACHE_DIR` | `~/.cache/bloodgate/sessions` | Private (`0600`) atomic `.pb.gz` & cross-restart ACP `acp-resp-*.json` session cache directory |
| — | `BLOODGATE_RUN_WORKERS` | `24` | Live Cursor Run worker pool size (`4..256`) |
| — | `BLOODGATE_CONN_WORKERS` | `64` | Inbound HTTP/SSE/WS worker pool size (`4..512`; internal MCP callbacks use a separate dedicated pool) |
| `--acp-workers <N>` | `BLOODGATE_ACP_WORKERS` | `16` | Shared ACP worker pool size (`1..64`) |
| `--acp-max-idle <N>` | `BLOODGATE_ACP_MAX_IDLE` | `6` | Max warm idle ACP children per backend (`0..32`, with `session/close` recycling when advertised) |
| `--acp-idle-secs <SECS>` | `BLOODGATE_ACP_IDLE_SECS` | `3600` | Idle timeout before reaping warm ACP child processes / shared Antigravity mux host |
| `--acp-ttft-timeout-secs <SECS>` | `BLOODGATE_ACP_TTFT_TIMEOUT_SECS` | `60` | First-event (TTFT) timeout per ACP turn before failing fast / retrying fresh (`5..3600`) |
| `--acp-timeout-secs <SECS>` | `BLOODGATE_ACP_TIMEOUT_SECS` | `600` | Mid-stream idle timeout per ACP prompt stream (`15..3600`) |
| `--no-acp-multiplex` | `BLOODGATE_ACP_MULTIPLEX` | *(enabled)* | Disable shared multiplexed Antigravity host (default hosts all `agy` sessions in one persistent process) |
| `--api-base <URL>` | `CURSOR_API_BASE` | `https://api2.cursor.sh` | Cursor API base URL |
| `--agent-url <URL>` | — | *(via `GetServerConfig`)* | Override Cursor agent Run origin |
| `--no-gzip` | — | *(gzip on)* | Disable gzip compression on Cursor Run frames |
| `--allow-insecure-local` | — | `false` | Allow plain HTTP and private-IP upstream targets (mock/local testing only) |
| `--vscdb <PATH>` | `BLOODGATE_CURSOR_VSCDB` | *(auto-detected)* | Explicit Cursor `state.vscdb` path for `bloodgate login --import-cursor` |
| — | `CURSOR_ACCESS_TOKEN` / `CURSOR_API_KEY` | *(unset)* | Inline Cursor OAuth access token or API key override (skips `auth.json`) |
| — | `OPENCODE_AUTH_CONTENT` | *(unset)* | Inline JSON override for OpenCode `auth.json` credential fallback |
| `--agy-bin <PATH>` | `BLOODGATE_AGY_BIN` | *(auto-detected `agy`)* | Override Antigravity CLI path |
| `--agy-profile <PATH>` | `BLOODGATE_AGY_PROFILE` / `BLOODGATE_AGY_GEMINI_DIR` | *(isolated `--gemini-dir`)* | Override Antigravity profile dir (default isolates under `~/.cache/bloodgate/agy-gemini`; pass `user` to inherit `~/.gemini`) |
| `--cursor-acp-bin <PATH>` | `BLOODGATE_CURSOR_ACP_BIN` | *(auto-detected `cursor-agent`)* | Override Cursor Agent CLI path |
| `--grok-bin <PATH>` | `BLOODGATE_GROK_BIN` | *(auto-detected `grok`)* | Override Grok Build CLI path |
| `--dir <PATH>` | — | `~/.config/opencode/skills/bloodgate` | Destination directory for `bloodgate skill install` (writes bundled `BLOODGATE_SKILL_MD`) |
| `--requests <N>` | — | `100` | Request count for `bloodgate bench` (`1..5000`) |
| `--no-cursor` / `--no-antigravity` / `--no-cursor-acp` / `--no-grok` | `BLOODGATE_NO_<BACKEND>` | `false` | Disable individual backends |

## Benchmarks

Reproducible in-process zero-latency mock benchmark (`bloodgate bench --requests 100`, Linux x86\_64, Blood `0.0.26`):

- **Cold start:** `~0.9 ms` to first `/health` 200 OK
- **RSS:** `~10 MB` in-process (gateway + mock HTTP/2 upstream)

| Workload | p50 (ms) | p99 (ms) | req/s |
|---|---:|---:|---:|
| `GET /health` (keep-alive) | `0.01` | `0.02` | `~55,000` |
| `POST /cursor/v1/responses` (JSON, pooled H2) | `0.08` | `0.18` | `~10,700` |
| `POST /cursor/v1/responses` (chunked SSE, pooled H2) | `0.13` | `0.20` | `~7,400` |

To verify Code Mode against a local build, run the loopback fixture with OpenCode `2.6.7` and Linux `bubblewrap`:

```sh
blood build pkg/bloodgate -o ./bloodgate
python3 scripts/test_opencode_code_mode.py --bloodgate ./bloodgate
```

## License

Licensed under the [Apache License, Version 2.0](LICENSE).
