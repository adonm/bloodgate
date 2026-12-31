---
title: bloodgate
description: Standalone local multi-backend OpenAI Responses API gateway written in pure Blood.
icon: book
---

![bloodgate — Local multi-backend OpenAI Responses API gateway in pure Blood](/bloodgate/assets/hero.svg)

**bloodgate** is a standalone local multi-backend **OpenAI Responses API** gateway written in pure [Blood](https://github.com/anomalyco/blood) (`0.0.28`). It bridges [OpenCode V2](https://opencode.ai) — and any standard OpenAI Responses client — to proprietary agent backends using **standard protocols only**, with zero custom plugins, zero `unsafe`, and zero C FFI shims.

:::warning[Local loopback only]
Blood `0.0.28`'s `pkg/tls` and `std.crypto` are pre-alpha and unaudited. Bind `bloodgate` on `127.0.0.1` for local development only — never expose it as a multi-tenant or public service.
:::

## Active Backends

Each backend mounts on its own isolated `/<backend>/v1` prefix and **lazy-loads on first request**. Startup spawns zero child processes and makes zero upstream calls; idle ACP children are automatically reaped after `--acp-idle-secs` (default `3600s`).

| Backend | Base URL | Upstream Transport |
| --- | --- | --- |
| `cursor` | `http://127.0.0.1:8787/cursor/v1` | Native pure-Blood bidirectional HTTP/2 Connect-RPC (`api2.cursor.sh` / `agentn.*.cursor.sh`) |
| `antigravity` | `http://127.0.0.1:8787/antigravity/v1` | Official Google Antigravity CLI (`agy acp --stdio`) + in-process loopback HTTP MCP bridge |
| `cursor-acp` | `http://127.0.0.1:8787/cursor-acp/v1` | Official Cursor Agent CLI (`cursor-agent acp`) + loopback HTTP MCP bridge |
| `grok` | `http://127.0.0.1:8787/grok/v1` | Official Grok Build CLI (`grok agent stdio`) + loopback HTTP MCP bridge |
| `<custom>` | `http://127.0.0.1:8787/<slug>/v1` | Declarative `custom_acp_backends` in `~/.config/bloodgate/config.json` |

## Highlights

- **Zero-plugin autodiscovery:** Serves standard OpenRouter (`/models`) and LiteLLM (`/model/info`) metadata with clean unprefixed model IDs, context/output windows, modalities, tool support, pricing, and exact `reasoning.supported_efforts`.
- **Held-Run tool continuation:** Parks live Cursor HTTP/2 Runs (3 s exec heartbeats, KV blobs) and suspends ACP MCP tool calls (dedicated loopback MCP listener/worker pool, 15 s SSE `: keepalive`) across multi-step tool loops, including OpenCode Code Mode continuations with `store: false`.
- **Accurate token accounting:** Decodes Cursor `Checkpoint` field `#5` (`ConversationTokenDetails`) and diffs cumulative ACP `_meta.antigravity.turnUsage` / `result.usage` per step (`AcpUsageTracker`) so `cached_tokens` never clamps `input_tokens` to `0`.
- **Restart-resilient cache & multi-account failover:** Persists `0600` atomic `.pb.gz` snapshots, KV blobs, and `acp-resp-*.json` transcripts under `~/.cache/bloodgate/sessions/`, with sticky / round-robin / fill-first Cursor account pools and automatic cooldown failover.
- **Pure Blood `0.0.28` architecture:** `40.3k` LOC across `51` `.blood` files in a 2-package workspace (`pkg/bloodgate-core` `caps: []` + `pkg/bloodgate` shell), `17` `linear` resource types, zero `blood lint` suppressions, zero Bandage baseline findings, `130` tests including `pkg/verify` property/state-machine suites, W3C `traceparent` tracing, and Prometheus `/metrics`.

## Explore the Docs

:::cards
::card[Getting Started](./getting-started.md){icon=rocket}
Install `bloodgate`, sign in to your backends, start the daemon, and wire OpenCode V2 in minutes.
::card[Architecture Overview](./architecture/index.md){icon=layers}
Worker-pool topology, zero-unsafe Blood principles, and the 35-file module map.
::card[Backends & Routing](./architecture/backends.md){icon=cpu}
Native Cursor HTTP/2, multiplexed Antigravity `AcpMuxHost`, warm ACP pools, and model tier normalization.
::card[OpenCode V2 Setup](./guides/opencode.md){icon=globe}
One-command `bloodgate setup opencode`, OpenRouter vs LiteLLM discovery, and Code Mode continuations.
::card[API Surface](./reference/api-surface.md){icon=terminal}
Complete reference for `/health`, `/metrics`, `/<backend>/v1/responses` (HTTP, SSE, WebSockets), and `/usage`.
::card[Roadmap](./reference/roadmap.md){icon=list}
Completed `v0.1.0`–`v0.3.4` milestones and Waves 1–4 toward a pure-core workspace and `v1.0.0`.
:::