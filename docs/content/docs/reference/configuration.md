---
title: Configuration Reference
description: Complete matrix of CLI flags, environment variables, and config.json keys.
icon: list
---

Configuration merges in order: **defaults** → **`~/.config/bloodgate/config.json`** → **environment variables** → **CLI flags**.

## Flags & Environment Variables

| CLI Flag | Environment Variable | Default | Description |
| --- | --- | --- | --- |
| `--host <ADDR>` | `BLOODGATE_HOST` / `CURSOR_PROXY_HOST` | `127.0.0.1` | Bind address (IPv4/IPv6; keep on loopback) |
| `--port <PORT>` | `BLOODGATE_PORT` / `CURSOR_PROXY_PORT` | `8787` | Bind port |
| — | `BLOODGATE_LOG` | `warn` | Structured stderr log level (`off`, `error`, `warn`, `info`, `debug`) |
| — | `BLOODGATE_LOG_FORMAT` | `text` | Structured stderr log format (`text`, `pretty`, `json`, `auto`) via `pkg/log` |
| `-a, --account <NAME>` | `BLOODGATE_ACCOUNT` | *(active)* | Named Cursor account in `auth.json` (pins single account) |
| `--account-routing <STRATEGY>` | `BLOODGATE_ACCOUNT_ROUTING` | `sticky` | Multi-account Cursor pool strategy (`sticky`, `round-robin`, `fill-first`) with windowed quota cooldown failover & WS `1012` |
| `--config-file <PATH>` | `BLOODGATE_CONFIG_FILE` | `~/.config/bloodgate/config.json` | Optional declarative JSON config (supports `custom_acp_backends`) |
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
| `--otel-endpoint <URL>` | `OTEL_EXPORTER_OTLP_ENDPOINT` | *(disabled)* | Opt-in OTLP/HTTP trace collector endpoint (`pkg/otel.http`) |
| `--rate-limit-rps <N>` | `BLOODGATE_RATE_LIMIT_RPS` | `0` *(disabled)* | Opt-in inbound token-bucket rate limit requests/sec (`pkg/ratelimit`) |
| `--rate-limit-burst <N>` | `BLOODGATE_RATE_LIMIT_BURST` | *(= rps)* | Opt-in inbound rate-limit burst capacity |
| `--allow-insecure-local` | — | `false` | Allow plain HTTP and private-IP upstream targets (mock/local testing only) |
| `--agy-bin <PATH>` | `BLOODGATE_AGY_BIN` | *(auto-detected `agy`)* | Override Antigravity CLI path |
| `--agy-profile <PATH>` | `BLOODGATE_AGY_PROFILE` / `BLOODGATE_AGY_GEMINI_DIR` | *(isolated `--gemini-dir`)* | Override Antigravity profile dir (default isolates under `~/.cache/bloodgate/agy-gemini`; pass `user` to inherit `~/.gemini`) |
| `--cursor-acp-bin <PATH>` | `BLOODGATE_CURSOR_ACP_BIN` | *(auto-detected `cursor-agent`)* | Override Cursor Agent CLI path |
| `--grok-bin <PATH>` | `BLOODGATE_GROK_BIN` | *(auto-detected `grok`)* | Override Grok Build CLI path |
| `--vscdb <PATH>` | `BLOODGATE_CURSOR_VSCDB` | *(auto-detected)* | Explicit Cursor `state.vscdb` path for `bloodgate login --import-cursor` |
| — | `CURSOR_ACCESS_TOKEN` / `CURSOR_API_KEY` | *(unset)* | Inline Cursor OAuth access token or API key override (skips `auth.json`) |
| — | `OPENCODE_AUTH_CONTENT` | *(unset)* | Inline JSON override for OpenCode `auth.json` credential fallback |
| `--requests <N>` | — | `100` | Request count for `bloodgate bench` (`1..5000`) |
| `--dir <PATH>` | — | `~/.config/opencode/skills/bloodgate` | Destination directory for `bloodgate skill install` (writes bundled `BLOODGATE_SKILL_MD`) |
| `--no-cursor` / `--no-antigravity` / `--no-cursor-acp` / `--no-grok` | `BLOODGATE_NO_<BACKEND>` | `false` | Disable individual built-in backends |

## Declarative `config.json` Keys

Top-level keys accepted in `~/.config/bloodgate/config.json`:

- `host`, `port`, `api_base`, `agent_url`, `auth_file`, `account`, `account_routing`, `cache_dir`
- `compress_runs`, `run_workers`, `conn_workers`, `acp_workers`, `acp_max_idle`, `acp_idle_secs`, `acp_ttft_timeout_secs`, `acp_timeout_secs`, `acp_multiplex`
- `agy_bin`, `agy_profile`, `cursor_acp_bin`, `grok_bin`
- `backends`: `{ "cursor": bool, "antigravity": bool, "cursor-acp": bool, "grok": bool }`
- `custom_acp_backends`: array of `{ slug, display_name?, binary, args?, auth_method?, enabled? }` (see [Custom ACP Backends](../guides/custom-backends.md))