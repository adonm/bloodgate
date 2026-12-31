---
title: Architecture Overview
description: Core Blood-native principles, worker-pool topology, and the 35-file module map.
icon: layers
---

`bloodgate` is a **100% pure-Blood local multi-backend OpenAI Responses API gateway** (`34.0k` LOC across `35` `.blood` files, **zero `unsafe`**, **zero `extern`/FFI**, **zero `blood lint` suppressions**) built on **Blood `0.0.28`**. It bridges OpenCode V2 and any standard OpenAI Responses client to four built-in agent backends (`cursor`, `antigravity`, `cursor-acp`, `grok`) plus user-defined `custom_acp_backends` using standard protocols only.

## Core Blood-Native Design Principles

1. **Zero `unsafe` and zero C/FFI:** All source and test files compile without `unsafe` or C shims. Networking, TLS 1.3, HTTP/2, WebSockets, protobuf, SQLite (`state.vscdb` / `opencode.db`), PDF extraction, LRU/TTL caching, Prometheus metrics, and JSON-RPC 2.0 are built on **8 direct + 3 transitive official Blood `.Blood` packages** (`http`, `tls`, `proto`, `pdf`, `bsqlite`, `cache`, `metrics`, `jsonrpc`; transitive: `html`, `schedule`, `tls.io`; `test_deps: [verify]`).
2. **Linear resource ownership (`17` linear types):** Live sockets, child processes, leases, and MCP bridges are modeled as `linear struct` / `linear enum` types (`IdleH2Conn`, `H2ConnPool`, `AcpChild`, `AcpIdlePool`, `AcpSessionLease`, `AcpCacheLease`, `HeldRunEntry`, `HeldRunPool`, `SpawnRunRequest`, `SpawnAcpRunRequest`, `ProxyHandles`, `McpToolInvocation`, `McpBridgeSlot`, `McpBridgeRegistry`, `AcpMuxCmd`, `MuxRpcWaiter`, `MuxPromptSub`) so dropped leases or leaked handles fail at compile time.
3. **Structured concurrency with starvation-free MCP isolation:** `server.blood` orchestrates dedicated `std.tasks` worker pools (`fork` + `Channel`/`Sink` + `std.sync.Shared<Mutex<...>>`) with a **separate loopback HTTP listener and worker pool** for internal `/_internal/mcp/<id>` callbacks so blocking ACP `tools/call` callbacks can never starve public `/v1/responses` traffic.
4. **Lazy backend activation & isolated sandboxes:** Startup spawns zero child processes and makes zero upstream calls. Backends initialize on first `/<backend>/v1/*` hit, Antigravity runs under an isolated `--gemini-dir` (`~/.cache/bloodgate/agy-gemini`, `toolPermission: "ask"`), Cursor tokens are never forwarded to Grok, and idle ACP processes are reaped automatically (`--acp-idle-secs`, default `3600s`).
5. **Formal state-machine & property verification (`pkg/verify`):** Core protocol codecs and concurrent pools are tested with `14` `verify.property` suites, `3` stateful `Model`/`Sut` specs (`HeldRunPool`, `AccountPoolState`, `ResponseStreamBuilder`: `8` `.explore()`, `4` `.conform()`, `1` `.linearizable()`, `2` `.liveness()`), `14` `verify.breaks` mutation gates, and `@budget` allocation guards.

## System Topology & Worker Pools

![bloodgate System Architecture](/bloodgate/assets/architecture.svg)

The full runtime topology including `AcpMuxHost`, `AccountPoolState`, `custom_acp_backends`, and `/metrics`:

```mermaid
flowchart TB
    Client["OpenCode V2 / OpenAI Responses Client"]
    Client -->|"HTTP/1.1 + SSE + WS :8787"| PubPool["Public Conn Worker Pool (64)<br/>server.blood · http_codec.blood · ws_channel.blood"]

    PubPool -->|"/health · /metrics"| Obs["observability.blood<br/>(pkg/metrics Prometheus + JSON runtime stats)"]
    PubPool -->|"/cursor/v1/*"| RunPool["Cursor Run Worker Pool (24)<br/>run_manager.blood · held_runs.blood"]
    PubPool -->|"/antigravity/v1/*"| Mux["AcpMuxHost Actor (default)<br/>acp_mux.blood (<=64 resident sessions)"]
    PubPool -->|"/cursor-acp · /grok · /custom/*"| AcpPool["ACP Worker Pool (16)<br/>acp.blood · acp_pool.blood"]

    RunPool --> AuthPool["AccountPoolState<br/>auth.blood · auth_pool.blood<br/>(sticky / round-robin / fill-first + cooldown)"]
    RunPool --> H2Pool["H2ConnPool (TLS 1.3 + Connect-RPC)<br/>transport.blood · framing.blood · cursor_proto.blood"]
    RunPool --> Blobs["In-Memory KV Blobs (blobs.blood)<br/>+ Async Persist Worker (cache_store.blood)"]

    Mux -->|"Loopback HTTP /_internal/mcp/:id"| McpPool["Dedicated MCP Listener & Workers<br/>max(16, acp_workers * 4) · acp_mcp.blood"]
    AcpPool -->|"Loopback HTTP /_internal/mcp/:id"| McpPool
    McpPool -->|"Suspends tool call -> Returns to client"| PubPool

    AcpPool --> Persist["Async Persist Worker<br/>0600 atomic .pb.gz & acp-resp-*.json"]
    Mux --> Persist
```

### Background Loops (`server.blood`)

1. **Public HTTP/SSE/WS listener & `conn_workers`** (default `64`, `4..512`): parses HTTP/1.1, serves `/health`, `/metrics`, `/<backend>/v1/models`, `/model/info`, `/usage`, `/responses` (JSON/SSE/WS), and drains cleanly on `SIGINT`/`SIGTERM`.
2. **Dedicated internal MCP loopback listener & `mcp_workers`** (`max(16, acp_workers * 4)`): bound to an ephemeral `127.0.0.1:0` port; serves `POST /_internal/mcp/<id>` (`tools/list`, `tools/call`) with zero head-of-line blocking against public connections.
3. **Cursor Run worker pool (`run_workers`, default `24`)**: drives bidirectional HTTP/2 Connect-RPC runs and `HeldRunPool` continuations.
4. **ACP worker pool (`acp_workers`, default `16`)**: drives per-session `cursor-agent` / `grok` / custom ACP turns and `--no-acp-multiplex` Antigravity turns.
5. **Multiplexed Antigravity host (`AcpMuxHost` in `acp_mux.blood`)**: enabled by default; hosts up to `64` resident Antigravity sessions inside a single persistent `agy acp --stdio` process with concurrent MCP routing and idle reaping.
6. **Async persistence & GC worker (`cache_store.blood`)**: writes `0600` atomic `.pb.gz` snapshots, KV blobs, and `acp-resp-*.json` transcripts to `~/.cache/bloodgate/sessions/` with a 24 h disk TTL.
7. **Periodic maintenance reaper**: evicts expired held runs, reaps idle ACP children and idle mux sessions, and prunes stale in-memory LRU+TTL entries.

## Module Map

All `35` `.blood` files currently live in one root package (`package.blood`, `34,040` LOC):

| Layer | Files | LOC | Purity Today |
| --- | --- | ---: | --- |
| **Pure Protocols & Codecs** | `responses.blood` (1,670), `cursor_proto.blood` (1,751), `framing.blood` (421), `blobs.blood` (365), `errors.blood` (357) | 4,564 | Strictly pure (`0` `needs`) |
| **Mostly-Pure Transforms & Config** | `acp_proto.blood` (1,891), `models.blood` (1,388), `usage.blood` (824), `setup.blood` (515), `config.blood` (274), `json_helpers.blood` (143) | 5,035 | Pure core + thin `Fs`/`Env`/`Process`/`http.Client` tail |
| **Cursor H2 & Auth** | `run_manager.blood` (2,155), `auth.blood` (1,107), `transport.blood` (925), `held_runs.blood` (846), `cursor_exec.blood` (737), `auth_pool.blood` (599), `cache_store.blood` (549) | 6,918 | Capability-bearing (`Net`, `Fs`, `Clock`, `Random`, `Scheduler`, `tls.Tls`) |
| **ACP Runtime, Mux & MCP** | `acp.blood` (1,642), `acp_mux.blood` (1,522), `acp_pool.blood` (1,233), `acp_mcp.blood` (615) | 5,012 | Capability-bearing (`Process`, `Net`, `Clock`, `Scheduler`) |
| **HTTP/SSE/WS Server & CLI** | `main.blood` (1,356), `server.blood` (1,169), `observability.blood` (864), `ws_channel.blood` (612), `http_codec.blood` (491), `bench.blood` (439), `skill.blood` (219) | 5,150 | Capability-bearing (`Net`, `Fs`, `Env`, `Stdio`, `Clock`, `Scheduler`, `tls.Tls`) |
| **Dedicated Test Suites** | `mock_acp_tests.blood` (2,781), `mock_cursor_tests.blood` (2,313), `state_machine_verify_tests.blood` (1,945), `protocol_pbt_tests.blood` (705) | 7,744 | `protocol_pbt` & `state_machine_verify` are pure (`0` `needs`) |