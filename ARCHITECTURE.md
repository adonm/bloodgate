# bloodgate Architecture

`bloodgate` is a **100% pure-Blood local multi-backend OpenAI Responses API gateway** (`34.0k` LOC across `35` `.blood` files, **zero `unsafe`**, **zero `extern`/FFI**, **zero `blood lint` suppressions**) built on **Blood `0.0.28`**. (See also the in-repo [Bloody documentation site](docs/).) It bridges OpenCode V2 and any standard OpenAI Responses client to four built-in agent backends (`cursor`, `antigravity`, `cursor-acp`, `grok`) plus user-defined `custom_acp_backends` using standard protocols only (HTTP/1.1 + SSE, RFC 6455 WebSockets, HTTP/2 Connect-RPC, ACP stdio JSON-RPC, and Streamable HTTP MCP).

---

## 1. Core Blood-Native Design Principles

1. **Zero `unsafe` and zero C/FFI:** All `34` `.blood` source/test files compile without `unsafe` or C shims. Networking, TLS 1.3, HTTP/2, WebSockets, protobuf, SQLite (`state.vscdb` / `opencode.db`), PDF extraction, LRU/TTL caching, Prometheus metrics, and JSON-RPC 2.0 are built on **8 direct + 3 transitive official Blood `.Blood` packages** (`http`, `tls`, `proto`, `pdf`, `bsqlite`, `cache`, `metrics`, `jsonrpc`; transitive: `html`, `schedule`, `tls.io`; `test_deps: [verify]`).
2. **Linear resource ownership (`17` linear types):** Live sockets, child processes, leases, and MCP bridges are modeled as `linear struct` / `linear enum` types (`IdleH2Conn`, `H2ConnPool`, `AcpChild`, `AcpIdlePool`, `AcpSessionLease`, `AcpCacheLease`, `HeldRunEntry`, `HeldRunPool`, `SpawnRunRequest`, `SpawnAcpRunRequest`, `ProxyHandles`, `McpToolInvocation`, `McpBridgeSlot`, `McpBridgeRegistry`, `AcpMuxCmd`, `MuxRpcWaiter`, `MuxPromptSub`) so dropped leases or leaked handles fail at compile time.
3. **Structured concurrency with starvation-free MCP isolation:** `server.blood` orchestrates dedicated `std.tasks` worker pools (`fork` + `Channel`/`Sink` + `std.sync.Shared<Mutex<...>>`) with a **separate loopback HTTP listener and worker pool** for internal `/_internal/mcp/<id>` callbacks so blocking ACP `tools/call` callbacks can never starve public `/v1/responses` traffic.
4. **Lazy backend activation & isolated sandboxes:** Startup spawns zero child processes and makes zero upstream calls. Backends initialize on first `/<backend>/v1/*` hit, Antigravity runs under an isolated `--gemini-dir` (`~/.cache/bloodgate/agy-gemini`, `toolPermission: "ask"`), Cursor tokens are never forwarded to Grok, and idle ACP processes are reaped automatically (`--acp-idle-secs`, default `3600s`).
5. **Formal state-machine & property verification (`pkg/verify`):** Core protocol codecs and concurrent pools are tested with `14` `verify.property` suites, `3` stateful `Model`/`Sut` specs (`HeldRunPool`, `AccountPoolState`, `ResponseStreamBuilder`: `8` `.explore()`, `4` `.conform()`, `1` `.linearizable()`, `2` `.liveness()`), `14` `verify.breaks` mutation gates, and `@budget` allocation guards.

---

## 2. System Topology & Worker Pools

<p align="center">
  <img src="docs/assets/architecture.svg" alt="bloodgate System Architecture" width="100%" />
</p>

*(Note: `docs/assets/architecture.svg` shows the core pipeline; the diagram below reflects the full `v0.3.4` runtime including `AcpMuxHost`, `AccountPoolState`, `custom_acp_backends`, and `/metrics`.)*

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

## 5. Module Map & Workspace Split Assessment

All `35` `.blood` files currently reside in one flat root package (`package.blood`, `34,040` LOC):

| Layer | Files | LOC | Purity Today |
| --- | --- | ---: | --- |
| **Pure Protocols & Codecs** | `responses.blood` (1,670), `cursor_proto.blood` (1,751), `framing.blood` (421), `blobs.blood` (365), `errors.blood` (357) | 4,564 | Strictly pure (`0` `needs`) |
| **Mostly-Pure Transforms & Config** | `acp_proto.blood` (1,891), `models.blood` (1,388), `usage.blood` (824), `setup.blood` (515), `config.blood` (274), `json_helpers.blood` (143) | 5,035 | Pure core + thin `Fs`/`Env`/`Process`/`http.Client` tail |
| **Cursor H2 & Auth** | `run_manager.blood` (2,155), `auth.blood` (1,107), `transport.blood` (925), `held_runs.blood` (846), `cursor_exec.blood` (737), `auth_pool.blood` (599), `cache_store.blood` (549) | 6,918 | Capability-bearing (`Net`, `Fs`, `Clock`, `Random`, `Scheduler`) |
| **ACP Runtime, Mux & MCP** | `acp.blood` (1,642), `acp_mux.blood` (1,522), `acp_pool.blood` (1,233), `acp_mcp.blood` (615) | 5,012 | Capability-bearing (`Process`, `Net`, `Clock`, `Scheduler`) |
| **HTTP/SSE/WS Server & CLI** | `main.blood` (1,356), `server.blood` (1,169), `observability.blood` (864), `ws_channel.blood` (612), `http_codec.blood` (491), `bench.blood` (439), `skill.blood` (219) | 5,150 | Capability-bearing (`Net`, `Fs`, `Env`, `Stdio`, `Clock`, `Scheduler`) |
| **Dedicated Test Suites** | `mock_acp_tests.blood` (2,781), `mock_cursor_tests.blood` (2,313), `state_machine_verify_tests.blood` (1,945), `protocol_pbt_tests.blood` (705) | 7,744 | `protocol_pbt` & `state_machine_verify` are pure (`0` `needs`) |

### Single-Package vs 2-Package Workspace Assessment
Roughly `~10k` lines of protocol codecs, model catalog normalization, JSONC merging, and state machines are pure or nearly pure, making a future 2-package workspace (`bloodgate-core` with `caps: []` + `bloodgate` binary shell with explicit `caps`) attractive for compiler-enforced I/O isolation and fast `BLOOD_TEST_VM=1` test cohorts. Five specific coupling edges must be untangled first:

1. `held_runs.blood` mixes pure DTOs (`ProxyConfig`, `PendingToolCall`, `ExecReplyKind`, `RunCommand`, `RunStepEvent`, `ConversationRecord`, `ResponseRecord`) with linear runtime state (`HeldRunPool`, `ProxyHandles`).
2. `cursor_proto.blood` imports `held_runs.blood` solely for `ExecReplyKind`.
3. `errors.blood` depends on `auth.blood` (`AuthError`) and `transport.blood` (`TransportError`).
4. `acp_proto.blood` imports `acp_pool.blood` and `acp_mcp.blood` because `run_acp_spike` lives in `acp_proto.blood`.
5. `config.blood` and `held_runs.blood` cross-reference `AcpBackendSpec` and `ProxyConfig` (plus `json_helpers.blood` carries two `Fs` helpers at lines 104–110).

---

## 6. Verification, Testing & Static Analysis

- **Test Suite (`101` tests across `26` files):** `78` fast tests + `23` `@tag("slow")` tests (`14` in `mock_cursor_tests.blood`, `9` in `mock_acp_tests.blood`).
  - `protocol_pbt_tests.blood`: `14` `verify.property` suites + `2` `@budget` guards (`ResponseStreamBuilder` delta: `max_heap_allocs: 16, max_buffer_copies: 4`; `FrameBuffer` decode: `max_heap_allocs: 8, max_buffer_copies: 4`).
  - `state_machine_verify_tests.blood`: `3` stateful `pkg/verify` specs (`HeldRunPool`, `AccountPoolState`, `ResponseStreamBuilder`) with `8` `.explore()`, `4` `.conform()`, `1` `.linearizable()`, `2` `.liveness()`, and `14` `verify.breaks()` mutation gates.
  - Fake test layers (`MemFs`, `Clock.Test`, `Env.Test`, `Random.Fixed`, `http.Client.Stub`, linear `TempDir`) cover auth, cache store, skill installer, and account pool tests.
- **Static Analysis & Lint:**
  - [`blood-lint.json`](blood-lint.json): `{}` — zero lint suppressions, gated in CI (`blood lint --dead`).
  - [`bandage.toml`](bandage.toml): `new-access = "error"`, `[complexity] max = 35`, `duplication.threshold = 5.0`, with `55` baselined `high-complexity` functions in [`bandage-baseline.json`](bandage-baseline.json).
- **Loopback E2E & Benchmarks:** `bloodgate bench` (`bench.blood`) measures in-process zero-latency mock throughput/p50/p99/RSS; `scripts/test_opencode_code_mode.py` verifies OpenCode `2.6.7` + Linux `bubblewrap` Code Mode continuations end-to-end.

---

## 7. Known Architectural Constraints & Engineering Debt

Tracked directly in [ROADMAP.md](ROADMAP.md):

1. **Unrestricted root manifest capabilities:** `package.blood` omits `caps` and `test_caps`, implicitly granting unused capabilities (`.Db`, `.Tty`).
2. **Unseeded `Map`/`Set` on client/upstream keys:** `0` `std.SecureMap` usages (`55` `Map` + `9` `Set`) across session/conversation/blob/MCP/model lookup tables.
3. **High-complexity monoliths & Bandage not in CI:** `55` baselined functions exceed `complexity = 35` (peaking at `442` in `acp.blood:run_live_acp_attempt`, `386` in `acp_mux.blood:run_live_acp_mux_attempt`, `348` in `run_manager.blood:run_live_cursor_worker`, `329` in `ws_channel.blood:handle_ws_responses`, `313` in `run_manager.blood:drive_responses_stream`, `302` in `main.blood:parse_cli`, `299` in `server.blood:dispatch_http_request`, `286` in `responses.blood:parse_responses_request`), and `.github/workflows/ci.yml` does not yet run `bandage audit`.
4. **Missing `errdefer`, sparse prod `defer`, and string errors in ACP/config/setup:** `0` `errdefer` uses; `acp.blood` manually repeats `Channel.close_drain(...)` across 8+ early returns; `acp*.blood`, `config.blood`, and `setup.blood` return `Result<T, str>` instead of typed `fails` error enums.
5. **Remaining Blood `0.0.28` performance & verification gaps:** `0` `provide { std.mem.Arena }` scratch regions, `0` `requires`/`ensures` contracts, `0` `@cold` slow-path annotations, `0` `RwLock` (read-heavy `ProxyState`/`AcpMetaState` use `Mutex`), `0` native `blood bench` microbenchmarks / `blood profile` regression gates, `0` `Stdio.Capture` CLI formatting tests, and `AcpIdlePool`/`AcpMuxHost`/`AcpUsageTracker`/`McpBridgeRegistry`/`H2ConnPool` lack `pkg/verify` state-machine specs.