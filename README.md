<p align="center">
  <img src="docs/assets/hero.svg" alt="bloodgate — Local multi-backend OpenAI Responses API gateway in pure Blood" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/adonm/bloodgate/releases/latest"><img src="https://img.shields.io/github/v/release/adonm/bloodgate?style=flat-square&color=e11d48&label=release" alt="Latest Release" /></a>
  <a href="https://github.com/adonm/bloodgate/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/adonm/bloodgate/ci.yml?branch=main&style=flat-square&label=CI" alt="CI" /></a>
  <a href="https://github.com/anomalyco/blood"><img src="https://img.shields.io/badge/Blood-0.0.22-be123c?style=flat-square" alt="Blood 0.0.22" /></a>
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
  <a href="#configuration">Configuration</a>
</p>

---

**bloodgate** is a standalone local multi-backend **OpenAI Responses API** gateway written in pure [Blood](https://github.com/anomalyco/blood) (`0.0.22`). It bridges [OpenCode V2](https://opencode.ai) — and any standard OpenAI Responses client — to proprietary agent backends using **standard protocols only**, with zero custom plugins and zero C FFI shims.

- **Active backend:** `cursor` — Cursor's bidirectional HTTP/2 Connect-RPC agent protocol (`api2.cursor.sh` / `agentn.*.cursor.sh`)
- **Multi-backend design:** Structured so additional non-standard agent backends (e.g. Grok Build, Antigravity) can share the same `/v1/models`, `/v1/responses`, and WebSocket surface.

> [!WARNING]
> Blood `0.0.22`'s `pkg/tls` and `std.crypto` are pre-alpha and unaudited. Bind `bloodgate` on `127.0.0.1` for local development only — never expose it as a multi-tenant or public service.

## Highlights

| Area | What `bloodgate` does |
|---|---|
| **Zero-plugin autodiscovery** | Serves standard OpenRouter (`GET /v1/models`) and LiteLLM (`GET /v1/model/info`) metadata — context/output windows, modalities, tool support, pricing, and exact `reasoning.supported_efforts` (`low` / `medium` / `high` / `xhigh` / `max`). |
| **Pure Blood HTTP/2 + TLS 1.3** | Built directly on official Blood packages (`pkg/http`, `pkg/tls`, `pkg/proto`, `pkg/bsqlite`, `pkg/pdf`) with startup-cached `tls.TrustStore.system()`, idle `H2ConnPool` socket reuse, and full flow-control draining for 1M-token uploads. |
| **Held-Run tool continuation** | Suspends live Cursor HTTP/2 Runs across multi-step tool calls with 3 s exec heartbeats, live KV blob serving, `ExecAbort` handling, and seamless full-history re-seed fallback if a worker dies. |
| **Accurate token accounting** | Decodes Cursor `Checkpoint` field `#5` (`ConversationTokenDetails`) to normalize multi-step `TurnEnded` / `StepPaused` occupancy without double-counting `cached_tokens`, preventing false auto-compactions. |
| **Restart-resilient cache** | Atomically persists gzip-compressed protobuf session snapshots and KV blobs under `~/.cache/bloodgate/sessions/` (24 h TTL, lazy hydration) alongside bounded LRU+TTL in-memory eviction. |
| **Standalone multi-account CLI** | Browser OAuth PKCE or API key login, hot-reloading `bloodgate auth use <name>`, live `bloodgate usage`, and bundled agent skill (`SKILL.md`). |

## Architecture

<p align="center">
  <img src="docs/assets/architecture.svg" alt="bloodgate System Architecture" width="100%" />
</p>

## Held-Run Lifecycle & Token Normalization

Multi-step agent loops require keeping upstream state alive across local tool executions while reporting accurate context-window occupancy back to OpenCode V2:

<p align="center">
  <img src="docs/assets/held-run-flow.svg" alt="bloodgate Held-Run Tool Continuation and Token Accounting Flow" width="100%" />
</p>

- **Pre-output resilience:** Automatically retries `401` with a serialized token refresh (`AuthState` mutex) and transparently reopens stale pooled `h2` sockets before any output bytes are flushed.
- **Minimal wire overhead:** Advertises tools names-only in `RequestContext` field `#34` (`McpMetaToolOptions`), reuses one pre-encoded context buffer per Run, and uses an O(N) incremental HTTP/1.1 `ChunkedDecoder` with keep-alive connections.
- **Multimodal & freeform tools:** Handles `function_call` / `custom_tool_call` matched by `call_id` (including empty-pattern Cursor `Grep` → `glob`, `ls` → `read`, `delete` → `shell`), `input_image` data URIs, and `input_file` PDFs via `pkg/pdf`.

## Install

Prebuilt release tarballs (binary + `LICENSE` + `SKILL.md`) are published for **Linux (`x86_64`, `arm64`)** and **macOS (`arm64`)** with SHA-256 verification.

### Via `curl`

```sh
curl -fsSL https://raw.githubusercontent.com/adonm/bloodgate/main/install.sh | sh
```

Pin a release tag or custom install directory:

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

`package.blood` pins `toolchain: "0.0.22"`, so `blood` selects or downloads the matching compiler automatically:

```sh
git clone https://github.com/adonm/bloodgate.git
cd bloodgate
blood pkg fetch
blood check && blood test
blood build bloodgate.main -o bloodgate
install -m 0755 bloodgate ~/.local/bin/bloodgate
```

## Quick Start

### 1. Sign in (standalone — no OpenCode required)

```sh
bloodgate login
```

Opens Cursor's OAuth PKCE browser sign-in (pass `--no-open` on headless machines) and writes credentials with `0600` permissions to `~/.config/bloodgate/auth.json`. Multiple named accounts and API keys are supported:

```sh
bloodgate login --account work
printf '%s' "$CURSOR_API_KEY" | bloodgate login --account ci --api-key -
```

### 2. Verify allowance & start the gateway

```sh
bloodgate usage
bloodgate --host 127.0.0.1 --port 8787
```

Check health and run the live end-to-end HTTP/2 Connect-RPC smoke test:

```sh
curl -sf http://127.0.0.1:8787/health
bloodgate --spike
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

### 3. Configure OpenCode V2 (or any OpenAI Responses client)

Add `bloodgate` to `~/.config/opencode/opencode.jsonc` (see [`examples/opencode.jsonc`](examples/opencode.jsonc)):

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

*(Prefer LiteLLM discovery? Set `"discovery": { "format": "litellm" }` — `bloodgate` also serves `GET /v1/model/info`.)*

Select any discovered `bloodgate/*` model in `/models` or run directly from the CLI:

```sh
opencode run --model bloodgate/gemini-4-neon#high "Summarize this repo"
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
| `<model>-1m` / `<model>-500k` | Backwards-compatible request aliases (accepted on `/v1/responses`) | `gemini-4-neon-1m` → `1M` tier |
| `<model>#<effort>` | OpenCode reasoning effort variant mapped to `reasoning.effort` | `bloodgate/gemini-4-neon#high` |

## CLI & Account Management

`bloodgate` maintains its standalone multi-account store at `~/.config/bloodgate/auth.json` (respecting `$XDG_CONFIG_HOME` and `$BLOODGATE_AUTH_FILE`).

| Command | Description |
|---|---|
| `bloodgate [serve] [OPTIONS]` | Start the local HTTP/1.1 + SSE + WebSocket gateway |
| `bloodgate login [--account NAME] [--no-open]` | Browser OAuth PKCE sign-in to Cursor |
| `bloodgate login [--account NAME] --api-key <KEY\|->` | Save a Cursor API key (`-` reads from stdin) |
| `bloodgate auth status [--json]` | Show active credential source and saved accounts |
| `bloodgate auth use <NAME>` | Switch active account (running daemon hot-reloads automatically) |
| `bloodgate auth logout [<NAME>]` | Remove a saved account (defaults to active) |
| `bloodgate usage [--json] [--account NAME]` | Fetch live Cursor plan allowance and 7-day spend |
| `bloodgate skill install [--dir PATH]` | Install the `bloodgate` agent skill (`SKILL.md`) |
| `bloodgate --spike` | Run the live Connect-RPC / HTTP/2 smoke test and exit |

**Credential resolution order:**
1. `--auth-file <path>` (`BLOODGATE_AUTH_FILE`)
2. `--account <name>` (`BLOODGATE_ACCOUNT`) in `~/.config/bloodgate/auth.json`
3. `CURSOR_ACCESS_TOKEN`, `CURSOR_API_KEY`, or `OPENCODE_AUTH_CONTENT` (`crsr_` / `grok_` keys exchanged automatically)
4. Active account in `~/.config/bloodgate/auth.json`
5. Fallback stores if no bloodgate account is saved: `~/.local/share/opencode/opencode.db`, `~/.local/share/opencode/auth.json`, `~/.config/cursor/auth.json`

OAuth tokens renew automatically via `POST /oauth/token` under a serialized mutex and persist back to `~/.config/bloodgate/auth.json`.

## API Surface

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Daemon status, version, and active `backends` list |
| `GET` | `/v1/models` | OpenAI / OpenRouter discovery catalog (`context_length`, `top_provider`, `architecture`, `reasoning.supported_efforts`, `pricing`) |
| `GET` | `/v1/model/info` | LiteLLM model metadata catalog (`max_input_tokens`, `max_output_tokens`, `reasoning_effort_levels`) |
| `POST` | `/v1/responses` | OpenAI Responses API (`stream: true` SSE and `stream: false` JSON, `store: false` isolation, `x-should-retry`) |
| `GET` | `/v1/responses` | RFC 6455 WebSocket channel (`OpenAI-Beta: responses_websockets=2026-02-06`; `response.create`, `response.interrupt`) |
| `GET` | `/usage` | Live Cursor allowance, lanes, and 7-day spend snapshot |

## Configuration

| CLI Flag | Environment Variable | Default | Description |
|---|---|---|---|
| `--host <ADDR>` | `BLOODGATE_HOST` | `127.0.0.1` | Bind address (keep on loopback) |
| `--port <PORT>` | `BLOODGATE_PORT` | `8787` | Bind port |
| `--account <NAME>` | `BLOODGATE_ACCOUNT` | *(active)* | Named account in `auth.json` |
| `--auth-file <PATH>` | `BLOODGATE_AUTH_FILE` | `~/.config/bloodgate/auth.json` | Credential store file override |
| `--cache-dir <PATH>` | `BLOODGATE_CACHE_DIR` | `~/.cache/bloodgate/sessions` | Atomic `.pb.gz` session cache directory |
| — | `BLOODGATE_RUN_WORKERS` | `48` | Live Cursor Run worker pool size (`4..256`) |
| — | `BLOODGATE_CONN_WORKERS` | `64` | Inbound HTTP/SSE/WS worker pool size (`4..512`) |
| `--api-base <URL>` | `CURSOR_API_BASE` | `https://api2.cursor.sh` | Cursor API base URL |
| `--agent-url <URL>` | — | *(via `GetServerConfig`)* | Override Cursor agent Run origin |
| `--no-gzip` | — | *(gzip on)* | Disable gzip compression on Run frames |

## License

Licensed under the [Apache License, Version 2.0](LICENSE).
