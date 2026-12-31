---
title: Backends & Routing
description: Per-backend isolation, native Cursor HTTP/2, Antigravity multiplexing, warm ACP pools, and model tiers.
icon: cpu
---

Every backend in `bloodgate` is routed under its own `/<backend>/v1` prefix, shares zero mutable session state across backends, and lazy-loads only on first request.

## Backend Matrix

| Backend | Prefix | Upstream Transport | Runtime & Isolation |
| --- | --- | --- | --- |
| `BackendKind.Cursor` | `/cursor/v1` | Native pure-Blood bidirectional HTTP/2 Connect-RPC + 5-byte gzip envelope (`api2.cursor.sh` / `agentn.*.cursor.sh`) | Pooled TLS 1.3 `H2ConnPool` (`transport.blood`), protobuf wire codecs (`cursor_proto.blood`, `cursor_exec.blood`), multi-account `AccountPoolState` failover (`auth_pool.blood`), `HeldRunPool` |
| `BackendKind.Antigravity` | `/antigravity/v1` | Official `agy acp --stdio` (JSON-RPC 2.0 ACP) + loopback HTTP MCP | Isolated `--gemini-dir` (`~/.cache/bloodgate/agy-gemini`); multiplexed in one persistent `AcpMuxHost` by default (`--no-acp-multiplex` falls back to per-session child pool) |
| `BackendKind.CursorAcp` | `/cursor-acp/v1` | Official `cursor-agent acp` + loopback HTTP MCP | Warm `AcpIdlePool` (`acp_pool.blood`); inherits resolved Cursor token via `CURSOR_AUTH_TOKEN` |
| `BackendKind.Grok` | `/grok/v1` | Official `grok agent stdio` + loopback HTTP MCP | Warm `AcpIdlePool`; explicitly isolated from `CURSOR_AUTH_TOKEN`; live usage via CLI subprocess |
| `BackendKind.Custom(u16)` | `/<slug>/v1` | Declarative `custom_acp_backends` (`AcpBackendSpec` in `config.blood`) | Any ACP-compliant CLI registered in `~/.config/bloodgate/config.json` |

## Native Cursor HTTP/2 (`cursor`)

- **Pooled TLS 1.3 + HTTP/2:** `H2ConnPool` reuses persistent Connect-RPC connections to `agentn.*.cursor.sh` (resolved via `GetServerConfig` or overridden by `--agent-url`), reducing per-turn latency and TLS handshakes.
- **Minimal wire overhead:** Advertises declared tools names-only in `RequestContext` field `#34` (`McpMetaToolOptions`) and reuses one pre-encoded context buffer per Run.
- **Multi-account pool (`AccountPoolState`):** Supports `sticky` (default), `round-robin`, and `fill-first` routing across saved Cursor accounts with windowed quota cooldown failover and WebSocket `1012` signaling when rotating accounts.
- **Multimodal & freeform tools:** Handles `function_call` / `custom_tool_call` matched by `call_id` (including empty-pattern Cursor `Grep` → `glob`, `ls` → `read`, `delete` → `shell`), `input_image` data URIs, and `input_file` PDFs via `pkg/pdf`.

## Multiplexed Antigravity Host (`antigravity`)

By default, `antigravity` runs a single persistent `agy acp --stdio` process inside `AcpMuxHost` (`acp_mux.blood`):

- Hosts up to **`64` resident sessions** in one process with zero `session/resume` overhead across warm turns and isolated per-session cancellation.
- Runs under an isolated `--gemini-dir` (`~/.cache/bloodgate/agy-gemini`, `toolPermission: "ask"`) so personal `~/.gemini` settings or MCP servers never bleed into gateway runs (override with `--agy-profile user` to inherit `~/.gemini`).
- Routes all tool calls through the **dedicated loopback HTTP MCP listener** (`/_internal/mcp/<id>`), suspending native mutating tools and delegating execution back to OpenCode V2.
- Pass `--no-acp-multiplex` (or `BLOODGATE_ACP_MULTIPLEX=0`) to fall back to one `agy` process per session via `AcpIdlePool`.

## Warm ACP Child Pool (`cursor-acp`, `grok`, custom)

- Maintains up to `--acp-max-idle` warm idle children per backend (default `6`, `0..32`), recycling children cleanly via `session/close` when advertised by the CLI.
- Reaps idle processes automatically after `--acp-idle-secs` (default `3600s`).
- Enforces separate first-event (`--acp-ttft-timeout-secs`, default `60s`) and mid-stream idle (`--acp-timeout-secs`, default `600s`) timeouts so stalled turns fail fast and retry fresh.
- `cursor-acp` inherits the active Cursor credential via `CURSOR_AUTH_TOKEN` when present; `grok` is strictly isolated and never receives Cursor credentials.

## Model Tiers & Autodiscovery

`bloodgate` publishes clean canonical IDs on `/<backend>/v1/models` (OpenRouter format) and `/<backend>/v1/model/info` (LiteLLM format) so OpenCode V2 matches `models.dev` metadata while exposing smaller base windows and speed tiers:

| Model ID Pattern | Meaning | Example |
| --- | --- | --- |
| `<model>` *(unsuffixed)* | Defaults to the largest context tier (`1M` or `500K`) | `gemini-4-neon` (`1,000,000`), `gpt-5.4` (`1,000,000`), `grok-4.7` (`500,000`) |
| `<model>-300k` / `-272k` / `-256k` / `-200k` | Smaller non-Max base context tier when a larger Max tier exists | `gemini-4-neon-300k`, `gpt-5.4-272k` |
| `<model>-fast` / `<model>-272k-fast` | Fast-lane speed tier when available upstream | `gpt-5.4-272k-fast` |
| `<model>-1m` / `<model>-500k` | Backwards-compatible request aliases accepted on `/<backend>/v1/responses` | `gemini-4-neon-1m` → `1M` tier |
| `<model>#<effort>` | OpenCode reasoning effort variant mapped to `reasoning.effort` | `bloodgate-cursor/gemini-4-neon#high` |
| `bloodgate-<backend>/<model>` | Per-backend OpenCode provider isolation with unprefixed model IDs | `bloodgate-antigravity/claude-opus-5-5`, `bloodgate-grok/grok-4.7` |