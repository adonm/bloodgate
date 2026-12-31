# bloodgate Roadmap

`0.x` tracks backend reliability, OpenCode V2 parity, and deep Blood `0.0.28` architectural alignment. **`1.0.0`** is reserved for a pure-core workspace split, zero Bandage baseline findings, full ACP/H2 formal verification, and audited TLS/crypto.

See [ARCHITECTURE.md](ARCHITECTURE.md) and the in-repo [Bloody documentation site](docs/) for the current system topology, module map, and known architectural constraints.

---

## Completed Milestones (`v0.1.0` – `v0.3.4`)

- [x] **v0.1.0 – v0.2.2 (Pure-Blood Responses Gateway & 4 Active Backends):** Native pure-Blood HTTP/2 Connect-RPC Cursor backend (`api2.cursor.sh` / `agentn.*.cursor.sh`), official ACP backends (`antigravity`, `cursor-acp`, `grok`) with loopback HTTP MCP bridge and isolated `agy --gemini-dir`, held-run tool continuation, standalone Cursor OAuth PKCE & multi-account CLI (`login`, `auth`, `usage`), `bloodgate setup opencode`, and bundled `SKILL.md`.
- [x] **v0.2.3 – v0.2.4 (Hardening & Observability):** Security/conformance pass, structured `log_event`, `x-request-id` correlation, `SIGINT`/`SIGTERM` graceful shutdown draining, and Blood `0.0.23` upgrade.
- [x] **v0.3.0 (Multi-Account Pool, Declarative Config, ACP Persistence, `/metrics`, `doctor` & `bench`):** Sticky/round-robin/fill-first Cursor account pool with windowed cooldown failover & WS `1012`, `--import-cursor` native `state.vscdb` import, `config.json` `custom_acp_backends` registry, cross-restart `acp-resp-*.json` persistence, TTFT vs idle stream timeouts, Prometheus `/metrics`, `bloodgate doctor`, and `bloodgate bench`.
- [x] **v0.3.1 – v0.3.2 (Multiplexed Antigravity Host & MCP Starvation Fix):** Persistent shared `AcpMuxHost` (up to 64 resident sessions, `session/resume`, `--no-acp-multiplex`), dedicated loopback MCP listener/worker pool eliminating HTTP 503 starvation, raised default ACP timeouts (`--acp-idle-secs 3600`), and Blood `0.0.24`.
- [x] **v0.3.3 (OpenCode Code Mode & Official `.Blood` Adoption):** Fixed OpenCode Code Mode continuations & ACP history reuse (`scripts/test_opencode_code_mode.py`); upgraded to Blood `0.0.25` and adopted `pkg/http`, `pkg/cache`, `pkg/metrics`, and `pkg/jsonrpc`.
- [x] **v0.3.4 (Blood `0.0.26`, Linear Leases, `pkg/verify` & Zero Lint Suppressions):** Upgraded to Blood `0.0.26`, eliminated all `blood-lint.json` suppressions (`{}`), added `17` `linear` types (`AcpSessionLease`, `AcpCacheLease`, `H2ConnPool`, `HeldRunPool`, `McpBridgeRegistry`, `AcpMuxCmd`), and added `protocol_pbt_tests.blood` (`14` PBT + `2` `@budget`) & `state_machine_verify_tests.blood` (`3` stateful specs, `14` `verify.breaks` mutation gates).

---

## Wave 1 — Blood `0.0.28` Security, Capability Pinning & Resource Hygiene (`v0.4.0` — Complete)

### Track B1 — Capability Ceiling, HashDoS Hardening & Cleanup Discipline
- [x] **Pin explicit `caps` and `test_caps` in `package.blood`:** Replaced the omitted root capability ceiling with explicit `caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio]` (dropping unused `.Db` and `.Tty`; no extra `test_caps` required).
- [x] **HashDoS hardening with `std.SecureMap`:** Migrated client/upstream-keyed maps across `held_runs.blood` (`conversations`, `cache_key_to_conv`, `delivered_call_ids`), `blobs.blood` (`blobs`, `buckets`, `run_blobs`), `acp_mcp.blood` (`index_by_id`), `acp_mux.blood` (`sessions`), `acp_pool.blood` (`catalogs`, `active_session_ids`, `active_cache_keys`, `discovering_backends`, `resolved_bins`, `wire_model_map`), `cursor_proto.blood`, and `acp_proto.blood` to `std.SecureMap` seeded via OS `std.sys.Random` (`random_sip_key()`) at runtime and deterministic `SipKey` defaults in pure tests.
- [x] **`defer` / `errdefer` cleanup sweep & typed ACP errors:**
  - Replaced repeated manual `Channel.close_drain(...)` and socket/channel/handle teardown branches across `acp.blood`, `acp_mux.blood`, `acp_mcp.blood`, `acp_pool.blood`, `acp_proto.blood`, `transport.blood`, and `ws_channel.blood` with `defer` and `errdefer`.
  - Migrated `acp*.blood` (`AcpError`), `config.blood` / `observability.blood` (`ConfigError`), and `setup.blood` (`SetupError`) from `Result<T, str>` to typed `fails { ... }` error enums matching `auth.blood` / `transport.blood` / `responses.blood`.
- [x] **Scoped scratch arenas (`provide { std.mem.Arena }`) & contracts (`requires`/`ensures`):**
  - Wrapped per-request Responses JSON parsing (`responses.blood`), SSE event serialization (`responses.blood`), Connect-RPC 5-byte framing (`framing.blood`), and Cursor protobuf encode/decode (`cursor_proto.blood`) in scoped `std.mem.Arena` regions (`std.slice.new`, zero `dead_provide_arena` findings).
  - Added checked `requires`/`ensures` contracts on `framing.blood` (envelope length/flags), `blobs.blood` (128 MiB / 64-conversation budget invariants), `http_codec.blood` (header/body size limits), `auth_pool.blood` (cooldown bounds), and `acp_proto.blood` (history byte budget).

---

## Wave 2 — Pure-Core Workspace Split & Complexity Burn-Down (`v0.5.0`)

### Track B2 — 2-Package Blood Workspace (`bloodgate-core` + `bloodgate` — Complete)
- [x] **Untangle the 5 purity/layering edges:**
  1. Split pure DTOs (`ProxyConfig`, `PendingToolCall`, `ExecReplyKind`, `RunCommand`, `RunStepEvent`, `ConversationRecord`, `ResponseRecord`, `ModelCatalogCache`) into `pkg/bloodgate-core/types.blood`, separating them from linear runtime state (`HeldRunPool`, `ProxyHandles`, `ProxyState`) in `pkg/bloodgate/held_runs.blood`.
  2. Broke `cursor_proto.blood` → `held_runs.blood` and `config.blood` ↔ `held_runs.blood` cycles; moved file I/O config/setup loaders into `pkg/bloodgate/config_io.blood`.
  3. Decoupled `errors.blood` from `auth.blood` and `transport.blood` (moved `classify_auth_error` to `pkg/bloodgate/auth.blood` and `classify_transport_error` to `pkg/bloodgate/transport.blood`).
  4. Extracted `run_acp_spike`, CLI lookup, `build_health_json`, `fetch_antigravity_usage`, and `fetch_grok_usage_raw` into `pkg/bloodgate/acp_cli.blood`, and moved `random_sip_key` + the 2 `Fs` helpers + host header/UUID helpers into `pkg/bloodgate/host_helpers.blood`.
- [x] **Split into a 2-package workspace:** Created root `workspace.blood` (`toolchain: "0.0.28"`) with `pkg/bloodgate-core` (`name: "bloodgate_core"`, `caps: []`, `11,327` LOC across `17` files, `43` pure unit/PBT/`@budget`/`pkg/verify` tests passing on `BLOOD_TEST_VM=1`) and `pkg/bloodgate` (`name: "bloodgate"`, explicit OS `caps`, `23,092` LOC across `26` files, `64` native tests) enforced by `bandage.toml` `[[boundary]]` rules (`bandage arch` clean).

### Track B3 — Zero-Finding Bandage Ratchet & App-Level Service Seams
- [ ] **Burn down `bandage-baseline.json` (`55` → `0`) and gate CI:** Decompose the highest cyclomatic-complexity hotspots (`acp.blood:run_live_acp_attempt` [442], `acp_mux.blood:run_live_acp_mux_attempt` [386], `run_manager.blood:run_live_cursor_worker` [348], `ws_channel.blood:handle_ws_responses` [329], `run_manager.blood:drive_responses_stream` [313], `main.blood:parse_cli` [302], `server.blood:dispatch_http_request` [299], `responses.blood:parse_responses_request` [286], `server.blood:run_proxy_server_on_listener` [218]), remove `bandage-baseline.json`, tighten `duplication.threshold` (`5.0` → `2.0`), and add `bandage audit` to `.github/workflows/ci.yml`.
- [ ] **App-level `service`/`layer` abstractions:** Introduce `Upstream`, `AcpRuntime`, and `AuthStore` services so unit tests can inject deterministic in-process layers instead of spawning loopback TCP listeners and embedded Python mock scripts.

---

## Wave 3 — Verification Expansion, Performance & `.Blood` Convergence (`v0.6.0`)

### Track B4 — Formal Verification, CLI Testing & CI Gates
- [ ] **Expand `pkg/verify` to ACP & H2 pools:** Add stateful `Model`/`Sut` exploration, conformance, `verify.refine` refinement checks, and `verify.breaks` fail-first mutation gates for `AcpIdlePool`, `AcpMuxHost`, `AcpUsageTracker`, `McpBridgeRegistry`, and `H2ConnPool`.
- [ ] **CLI tests with `std.sys.Stdio.Capture`:** Add deterministic captured-stdio unit tests for `doctor`, `usage`, `auth status`, `setup opencode --print`, and `--help` (currently `0` `Stdio.Capture` uses).
- [ ] **Strengthen CI coverage:** Add separate fast `BLOOD_TEST_VM=1` (`bloodgate-core`) + `--skip-tag slow` lanes, `blood test --guard`/`--asan`/`--tsan`, `blood bench` smoke, and an automated CI job running `scripts/test_opencode_code_mode.py`.

### Track B5 — Concurrency, Microbenchmarks & Upstream `.Blood` Adoption
- [ ] **Concurrency & hot-path optimization:**
  - Switch read-heavy `ProxyState` and `AcpMetaState` locks from `Mutex` to `RwLock`; pad hot shared atomic counters with `std.sync.CachePadded` / `@align(128)`.
  - Annotate error, retry, `401` token-refresh, timeout, and disconnect branches with `@cold`.
  - Add native `blood bench` microbenchmarks (`pub fn bench_*`) for `ResponseStreamBuilder`, `FrameBuffer`, `cursor_proto`, `acp_proto`, and `http_codec`, expand `@budget` allocation contracts, and wire `blood profile --alloc --heap-live --static --prove --save/--compare` into local/CI checks.
- [ ] **Adopt additional official `.Blood` packages where they net-reduce code:**
  - Evaluate `pkg/pool` (replacing hand-rolled pool boilerplate in `H2ConnPool`/`AcpIdlePool`), `pkg/schedule` (already transitive — retry backoff/jitter), `pkg/log` & `pkg/otel` (replacing hand-rolled stderr logging in `observability.blood` and adding OTLP trace spans), and `pkg/watch` (for `~/.config/bloodgate/auth.json` hot-reload).

---

## Wave 4 — Observability, Documentation & Ecosystem Polish (`v0.7` → `v1.0`)

- [ ] **Refresh `docs/assets/architecture.svg` & add `CHANGELOG.md`:** Update the architecture diagram to show `AcpMuxHost`, `AccountPoolState`, `config.json` (`custom_acp_backends`), and `/metrics`; add a release `CHANGELOG.md` tracking `v0.1.0` onward.
- [ ] **End-to-end distributed tracing & custom backend diagnostics:** Propagate `traceparent` / `x-request-id` across HTTP → loopback MCP → ACP/H2 turns and add per-backend health/usage checks for `custom_acp_backends` in `bloodgate doctor` and `/health`.
- [ ] **Keep CLI/env docs drift-free:** Document all flags and env overrides (`--allow-insecure-local`, `--vscdb`, `BLOODGATE_CURSOR_VSCDB`, `BLOODGATE_SKILL_MD`, `CURSOR_*` overrides) and add a test verifying `--help` stays in sync with `CliAction`.

---

## Upstream Blood Platform Tracking

- **Audited TLS & Crypto:** Blood `pkg/tls` and `std.crypto` security audit (currently pre-alpha/unaudited, restricting `bloodgate` to loopback `127.0.0.1`).
- **HTTP Server Streaming & WebSockets:** First-class raw-fd SSE streaming, WebSocket upgrade, and dual-listener ergonomics in `pkg/http` `http.Reactor`/`http.Router` (allowing retirement of hand-rolled accept/keep-alive loops in `server.blood` / `http_codec.blood`).
- **Streamable HTTP MCP:** Upstream `pkg/mcp` support for Streamable HTTP transport and suspended tool calls (currently stdio-focused).
- **CLI Argument Parsing:** Native first-party Blood CLI parser package to replace the CC-302 hand-rolled `parse_cli` in `main.blood`.