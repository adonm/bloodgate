# bloodgate Architecture

`bloodgate` is a **100% pure-Blood local multi-backend OpenAI Responses API gateway** structured as a **4-package Blood `0.0.28` workspace** (`workspace.blood`: `pkg/connect-rpc` [`caps: []`, `333` LOC] + `pkg/openai-responses` [`caps: []`, `1.0k` LOC] + `pkg/bloodgate-core` [`caps: []`, `4.7k` LOC] + `pkg/bloodgate` [`13.3k` LOC]; `19.3k` LOC total across `91` `.blood` files, **every file ≤ 537 LOC**, **zero `unsafe`**, **zero `extern`/FFI**, **zero `blood lint` suppressions**, **zero Bandage errors/warnings/advice/baseline**). (See also the in-repo [Bloody documentation site](docs/).) It bridges OpenCode V2 and any standard OpenAI Responses client to four built-in agent backends (`cursor`, `antigravity`, `cursor-acp`, `grok`) plus user-defined `custom_acp_backends` using standard protocols only (HTTP/1.1 + SSE, RFC 6455 WebSockets, HTTP/2 Connect-RPC, ACP stdio JSON-RPC, and Streamable HTTP MCP).

---

## 1. Core Blood-Native Design Principles

1. **Zero `unsafe` and zero C/FFI:** All `51` `.blood` source/test files compile without `unsafe` or C shims. Networking, TLS 1.3, HTTP/2, WebSockets, protobuf, SQLite (`state.vscdb` / `opencode.db`), PDF extraction, LRU/TTL caching, Prometheus metrics, structured logging, and JSON-RPC 2.0 are built on **9 direct + 3 transitive official Blood `.Blood` packages** (`http`, `tls`, `proto`, `pdf`, `bsqlite`, `cache`, `metrics`, `jsonrpc`, `log`; transitive: `html`, `schedule`, `tls.io`; `test_deps: [verify]`).
2. **Linear resource ownership (`17` linear types):** Live sockets, child processes, leases, and MCP bridges are modeled as `linear struct` / `linear enum` types (`IdleH2Conn`, `H2ConnPool`, `AcpChild`, `AcpIdlePool`, `AcpSessionLease`, `AcpCacheLease`, `HeldRunEntry`, `HeldRunPool`, `SpawnRunRequest`, `SpawnAcpRunRequest`, `ProxyHandles`, `McpToolInvocation`, `McpBridgeSlot`, `McpBridgeRegistry`, `AcpMuxCmd`, `MuxRpcWaiter`, `MuxPromptSub`) so dropped leases or leaked handles fail at compile time.
3. **Structured concurrency with starvation-free MCP isolation:** `server.blood` orchestrates dedicated `std.tasks` worker pools (`fork` + `Channel`/`Sink` + `std.sync.Shared<Mutex<...>>`) with a **separate loopback HTTP listener and worker pool** for internal `/_internal/mcp/<id>` callbacks so blocking ACP `tools/call` callbacks can never starve public `/v1/responses` traffic.
4. **Lazy backend activation & isolated sandboxes:** Startup spawns zero child processes and makes zero upstream calls. Backends initialize on first `/<backend>/v1/*` hit, Antigravity runs under an isolated `--gemini-dir` (`~/.cache/bloodgate/agy-gemini`, `toolPermission: "ask"`), Cursor tokens are never forwarded to Grok, and idle ACP processes are reaped automatically (`--acp-idle-secs`, default `3600s`).
5. **Formal state-machine, property & budget verification (`pkg/verify` + `@budget`):** Core protocol codecs and concurrent pools are tested with `14` `verify.property` suites, `8` stateful `Model`/`Sut` specs (`HeldRunPool`, `AccountPoolState`, `ResponseStreamBuilder`, `AcpUsageTracker`, `McpBridgeRegistry`, `AcpMuxHost`, `AcpIdlePool`, `H2ConnPool`), `30` `verify.breaks` mutation gates, `6` `@budget` allocation guards, `8` native `blood bench` microbenchmarks, and `blood profile` proof/leak gates.

---

## 2. System Topology & Worker Pools

<p align="center">
  <img src="docs/assets/architecture.svg" alt="bloodgate System Architecture" width="100%" />
</p>

*(Both `docs/assets/architecture.svg` and the Mermaid topology below reflect the current Blood `0.0.28` 4-package `v0.4.0` runtime including `pkg/connect-rpc`, `pkg/openai-responses`, `pkg/bloodgate-core`, `AcpMuxHost`, `AcpIdlePool`, `AccountPoolState`, `pkg/pool`, `pkg/ratelimit`, `pkg/otel.http`, `std.cli`, `custom_acp_backends`, W3C `traceparent`/`x-request-id` propagation, and `/health` + `/metrics`.)*

```mermaid
flowchart TB
    Client["OpenCode V2 / OpenAI Responses Client"]
    Client -->|"HTTP/1.1 + SSE + WS :8787"| PubPool["Public Conn Worker Pool (64)<br/>server.blood · http_codec.blood · ws_channel.blood"]

    PubPool -->|"/health · /metrics"| Obs["observability.blood<br/>(pkg/metrics Prometheus + JSON runtime stats)"]
    PubPool -->|"/cursor/v1/*"| RunPool["Cursor Run Worker Pool (24)<br/>run_manager.blood · held_runs.blood"]
    PubPool -->|"/antigravity/v1/*"| Mux["AcpMuxHost Actor (default)<br/>acp_mux.blood (≤64 resident sessions)"]
    PubPool -->|"/cursor-acp · /grok · /custom/*"| AcpPool["ACP Worker Pool (16)<br/>acp.blood · acp_pool.blood"]

    RunPool --> AuthPool["AccountPoolState<br/>auth.blood · auth_pool.blood<br/>(sticky / round-robin / fill-first + cooldown)"]
    RunPool --> H2Pool["H2ConnPool (TLS 1.3 + Connect-RPC)<br/>transport.blood · framing.blood · cursor_proto.blood"]
    RunPool --> Blobs["In-Memory KV Blobs (blobs.blood)<br/>+ Async Persist Worker (cache_store.blood)"]

    Mux -->|"Loopback HTTP /_internal/mcp/:id"| McpPool["Dedicated MCP Listener & Workers<br/>max(16, acp_workers * 4) · acp_mcp.blood"]
    AcpPool -->|"Loopback HTTP /_internal/mcp/:id"| McpPool
    McpPool -->|"Suspends tool call → Returns to client"| PubPool

    AcpPool --> Persist["Async Persist Worker<br/>0600 atomic .pb.gz & acp-resp-*.json"]
    Mux --> Persist
```

### Background Loops (`server.blood`)
1. **Public HTTP/SSE/WS listener & `conn_workers`** (default `64`, `4..512`): parses HTTP/1.1, serves `/health`, `/metrics`, `/<backend>/v1/models`, `/model/info`, `/usage`, `/responses` (JSON/SSE/WS), and `/responses/<id>[/input_items|/cancel]`.
2. **Dedicated loopback MCP listener & MCP workers** (`max(16, acp_workers * 4)`): terminates internal JSON-RPC 2.0 Streamable HTTP MCP calls from `agy`, `cursor-agent`, `grok`, and custom ACP CLIs.
3. **Cursor `run_workers`** (default `24`, `4..256`): drives live bidirectional HTTP/2 Connect-RPC runs, 3 s exec heartbeats, KV blob get/set requests, and held-run continuations.
4. **`acp_workers`** (default `16`, `1..64`) + **`AcpMuxHost` actor** (`acp_mux.blood`): manages warm ACP child pools (with `session/close` recycling) or a single multiplexed `agy` host process (up to 64 resident sessions with `session/resume`).
5. **`persist_worker`** + **idle reaper**: asynchronously writes `0600` atomic gzip protobuf snapshots and `acp-resp-*.json` transcripts to `~/.cache/bloodgate/sessions/`, runs periodic 24 h disk GC, and reaps idle ACP children / mux hosts.

---

## 3. Backends & Protocol Pipelines

`BackendKind` (`acp_proto.blood`) supports four built-in backends plus an extensible custom registry:

| Backend | Prefix | Upstream Protocol | Runtime Model |
| --- | --- | --- | --- |
| `BackendKind.Cursor` | `/cursor/v1` | Native pure-Blood bidirectional HTTP/2 Connect-RPC + 5-byte gzip envelope (`api2.cursor.sh` / `agentn.*.cursor.sh`) | Pooled TLS 1.3 `H2ConnPool` (`transport.blood`), protobuf wire codecs (`cursor_proto.blood`, `cursor_exec.blood`), multi-account `AccountPoolState` failover (`auth_pool.blood`), `HeldRunPool` |
| `BackendKind.Antigravity` | `/antigravity/v1` | Official `agy acp --stdio` (JSON-RPC 2.0 ACP) + loopback HTTP MCP | Isolated `--gemini-dir` (`~/.cache/bloodgate/agy-gemini`); multiplexed in one persistent `AcpMuxHost` by default (`--no-acp-multiplex` falls back to per-session child pool) |
| `BackendKind.CursorAcp` | `/cursor-acp/v1` | Official `cursor-agent acp` + loopback HTTP MCP | Warm `AcpIdlePool` (`acp_pool.blood`); inherits resolved Cursor token via `CURSOR_AUTH_TOKEN` |
| `BackendKind.Grok` | `/grok/v1` | Official `grok agent stdio` + loopback HTTP MCP | Warm `AcpIdlePool`; explicitly isolated from `CURSOR_AUTH_TOKEN`; live usage via CLI subprocess |
| `BackendKind.Custom(u16)` | `/<name>/v1` | Declarative `custom_acp_backends` (`AcpBackendSpec` in `config.blood`) | Any ACP-compliant CLI registered in `~/.config/bloodgate/config.json` |

---

## 4. Held-Run Tool Continuation & Token Accounting

<p align="center">
  <img src="docs/assets/held-run-flow.svg" alt="bloodgate Held-Run Tool Continuation and Token Accounting Flow" width="100%" />
</p>

- **Continuation state (`held_runs.blood`):** When a backend emits tool calls, `bloodgate` parks the active Cursor H2 stream (keeping it alive with 3 s exec heartbeats) or suspends the inbound ACP MCP `tools/call` handler while emitting 15 s SSE `: keepalive` comments. When OpenCode V2 submits `function_call_output` with `previous_response_id`, `bloodgate` resumes the held run; duplicate submissions return `409 continuation_already_submitted`, and evicted runs without replayable history return `previous_response_not_found`.
- **Cross-restart recovery (`cache_store.blood`):** Completed Cursor conversation state + KV blobs (`.pb.gz`) and ACP session IDs/transcripts (`acp-resp-*.json`) persist atomically (`0600`) under `~/.cache/bloodgate/sessions/`, enabling `session/resume` or transcript replay after idle eviction or daemon restart.
- **Token normalization:** Cursor decodes `Checkpoint` field `#5` (`ConversationTokenDetails`); ACP uses `AcpUsageTracker` to diff cumulative `_meta.antigravity.turnUsage` / `result.usage` against per-step `usage_update.used` and deduplicate parallel tool pauses.

---

## 5. 4-Package Workspace & Module Map

Root `workspace.blood` (`toolchain: "0.0.28"`) splits the codebase into four capability-isolated packages enforced by Blood's capability checker and `bandage.toml` `[[boundary]]` rules (`91` `.blood` files, `19,340` LOC):

| Package | Caps & Dependencies | Files | LOC | Test Cohort |
| --- | --- | --- | ---: | --- |
| **`pkg/connect-rpc`** (`connect_rpc`) | `caps: []` (strictly pure; dep: `proto`; test dep: `verify`) | `framing.blood`, `framing_tests.blood`, `package.blood` | 333 | Pure VM tests (`BLOOD_TEST_VM=1`, `@budget` guarded) |
| **`pkg/openai-responses`** (`openai_responses`) | `caps: []` (strictly pure; dep: `pdf`; test dep: `verify`) | `types.blood`, `parse.blood`, `stream.blood`, `sse.blood`, `parse_tests.blood`, `stream_verify_tests.blood`, `package.blood` | 1,016 | Pure VM tests (`BLOOD_TEST_VM=1`, `pkg/verify` + `@budget`) |
| **`pkg/bloodgate-core`** (`bloodgate_core`) | `caps: []` (strictly pure; deps: `connect_rpc`, `openai_responses`, `proto`, `cache`, `jsonrpc`, `blood-jsonc`, `Blood-Libs/acp`, `incantation.bpe`; test dep: `verify`) | 25 decomposed modules (≤ 385 LOC each): `types`, `tracing`, `json_helpers`, `errors`, `headers`, `blobs`, `cursor_proto*`, `models*`, `acp_proto`, `acp_models`, `acp_rpc`, `bpe_tokens`, `auth_pool`, `config`, `setup`, `usage_codec`, `bench`, tests | 4,691 | **32 total pure VM tests** across the 3 `caps: []` packages |
| **`pkg/bloodgate`** (`bloodgate`, `entry: "bloodgate.main"`) | `caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio]` (deps: 3 pure workspace pkgs, `acp`, `proto`, `tls`, `http`, `bsqlite`, `cache`, `pool`, `ratelimit`, `metrics`, `jsonrpc`, `schedule`, `log`, `otel`, `otel.http`; test dep: `verify`) | 55 decomposed modules (≤ 537 LOC each): `main`, `cli`, `cli_commands`, `server`, `server_routes`, `ws_channel`, `ws_session`, `http_codec`, `run_manager`, `cursor_*`, `stream_driver`, `held_runs`, `transport`, `h2_client`, `auth*`, `cache_store`, `usage`, `acp*`, `observability`, `telemetry_ext`, `doctor`, `services`, `skill`, `bench`, tests | 13,288 | **72 native tests** (49 fast unit/service/CLI/PBT/verify + 23 `@tag("slow")` E2E) |

### Architecture Boundary Enforcement
- **Zero OS capabilities in pure packages:** `pkg/connect-rpc`, `pkg/openai-responses`, and `pkg/bloodgate-core` all declare `caps: []`, and `pkg/bloodgate/package.blood` imports them via `caps: []`.
- **Bandage boundary rules (`bandage.toml`):** `[[boundary]]` rules isolate `connect_rpc`, `openai_responses`, and `bloodgate_core` from `bloodgate` and OS/IO packages (`http`, `tls`, `bsqlite`, `metrics`, `log`, `schedule`, `otel`, `otel.http`), and restrict `http`, `tls`, `bsqlite`, `otel`, and `otel.http` exclusively to `bloodgate` (`package-cycle = "error"`, `boundary-violation = "error"`, `unused-dependency = "error"`, `unlisted-dependency = "error"`).

---

## 6. Verification, Testing & Static Analysis

- **Test Suite (`104` tests across `91` workspace files):** `32` pure VM tests (`BLOOD_TEST_VM=1 blood test pkg/connect-rpc pkg/openai-responses pkg/bloodgate-core`) + `72` native tests (`blood test pkg/bloodgate`, including in-process service-layer tests, `Stdio.Capture` CLI/help-sync tests, OTel/rate-limiter tests, and `23` `@tag("slow")` loopback E2E tests).
  - `pkg/bloodgate-core/protocol_pbt_tests.blood` + `pkg/bloodgate/runtime_pbt_tests.blood`: `14` `verify.property` suites (`11` pure VM + `3` runtime) + `2` `@budget` guards (`ResponseStreamBuilder` delta: `max_heap_allocs: 16, max_buffer_copies: 4`; `FrameBuffer` decode: `max_heap_allocs: 8, max_buffer_copies: 4`).
  - `pkg/bloodgate-core/state_machine_verify_tests.blood` + `pkg/bloodgate/state_machine_verify_tests.blood`: `3` stateful `pkg/verify` specs (`AccountPoolState` & `ResponseStreamBuilder` in pure VM core; `HeldRunPool` in runtime shell) with `8` `.explore()`, `4` `.conform()`, `1` `.linearizable()`, `2` `.liveness()`, and `14` `verify.breaks()` mutation gates.
  - App-level `service`/`layer` seams (`AuthStore`, `Upstream`, `AcpRuntime` in `services.blood`) plus stdlib fake layers (`MemFs`, `Clock.Test`, `Env.Fixed`, `Env.Test`, `Random.Fixed`, `http.Client.Stub`, linear `TempDir`) cover auth, usage pagination, health/setup/doctor, cache store, skill installer, and account pool tests in-process.
- **Static Analysis & Lint:**
  - [`blood-lint.json`](blood-lint.json): `{}` — zero lint suppressions, gated in CI (`blood lint --dead`).
  - [`bandage.toml`](bandage.toml): `new-access = "error"`, `package-cycle = "error"`, `boundary-violation = "error"`, `unused-dependency = "error"`, `unlisted-dependency = "error"`, `[[boundary]]` core/shell rules, `[complexity] max = 35`, `duplication.threshold = 2.0` (`0.0%` duplication), **zero errors, zero warnings, and zero baseline file**, gated in CI (`bandage --fail-on warn`, `bandage complexity --fail-on warn`, `bandage arch`).
- **Loopback E2E & Benchmarks:** `bloodgate bench` (`bench.blood`) measures in-process zero-latency mock throughput/p50/p99/RSS; `scripts/test_opencode_code_mode.py` verifies OpenCode `2.6.7` + Linux `bubblewrap` Code Mode continuations end-to-end.

---

## 7. Known Architectural Constraints & Engineering Debt

Tracked directly in [ROADMAP.md](ROADMAP.md):

1. **Wave 1 (`v0.4.0`) complete:** Root `package.blood` pins explicit `caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio]` (dropping `.Db` and `.Tty`); untrusted-key tables use `std.SecureMap` seeded via `std.sys.Random` at runtime; `defer`/`errdefer` govern ACP/H2/WS teardown; `acp*.blood` (`AcpError`), `config.blood` (`ConfigError`), and `setup.blood` (`SetupError`) use typed `fails { ... }` error enums; hot parse/SSE/framing/protobuf paths use scoped `provide { std.mem.Arena }` regions; and checked `requires`/`ensures` contracts guard framing, blob budgets, HTTP limits, cooldown bounds, and ACP history budgets.
2. **Wave 2 (`v0.5.0`) complete:** 2-package Blood workspace (`bloodgate-core` `caps: []` + `bloodgate` shell), all `55` legacy complexity findings decomposed below `complexity.max = 35` (`bandage-baseline.json` deleted, `duplication.threshold = 2.0`, Bandage gated in CI), and app-level `AuthStore` / `Upstream` / `AcpRuntime` service seams wired with in-process test layers.
3. **Wave 3 (`v0.6.0`) complete:** Added `pkg/verify` stateful specs for `AcpUsageTracker`, `McpBridgeRegistry`, `AcpMuxHost`, `AcpIdlePool`, and `H2ConnPool` (`30` total `verify.breaks` gates), `Stdio.Capture` CLI tests, `pkg/log` (`std.Log`) structured logging, lock-free `Shared<ProxyConfig>` + `GatewayAtomics` (`CachePadded<Atomic<u64>>`), `29` `@cold` slow-path annotations, `8` native `blood bench` microbenchmarks, `6` `@budget` guards, and CI `blood profile` (`--prove`, `--alloc --heap-live --save/--compare`) + sanitizer + OpenCode Code Mode gates.
4. **Wave 4 (`v0.7.0`) complete:** Added pure W3C `traceparent` + `x-request-id` correlation (`pkg/bloodgate-core/tracing.blood`, `std.log.SpanContext`) propagated across HTTP/SSE/WebSocket responses, structured `std.Log` events, loopback MCP bridge callbacks, ACP `session/prompt` `_meta`, and outbound Cursor H2/unary RPCs; added `custom_acp_backends` health & usage diagnostics across `GET /health`, `bloodgate doctor`, `GET /<slug>/v1/usage`, and `bloodgate usage --backend <slug>`; refreshed `docs/assets/architecture.svg`; added `CHANGELOG.md`; and added an automated `Stdio.Capture` `--help` drift-sync test (`130` total tests: `47` VM + `83` native).
5. **Wave 5 (`v0.4.0`) complete:** Extracted `pkg/connect-rpc` and `pkg/openai-responses` (`caps: []`), adopted official `pkg/pool`, `std.cli` (`@derive(cli.Command)`), `pkg/ratelimit`, and `pkg/otel` + `pkg/otel.http`, adopted `AnonJon/blood-jsonc`, `Blood-Libs/acp`, and `thevilledev/blood-incantation#pkg/bpe`, decomposed and compressed all modules from `40.2k` to **`19.3k` LOC** (every file **≤ 537 LOC**), and achieved **0 Bandage errors/warnings/advice** and **0 `blood lint --dead` findings** across all 91 workspace files.
