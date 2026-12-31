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

## Wave 2 — Pure-Core Workspace Split & Complexity Burn-Down (`v0.5.0` — Complete)

### Track B2 — 2-Package Blood Workspace (`bloodgate-core` + `bloodgate` — Complete)
- [x] **Untangle the 5 purity/layering edges:**
  1. Split pure DTOs (`ProxyConfig`, `PendingToolCall`, `ExecReplyKind`, `RunCommand`, `RunStepEvent`, `ConversationRecord`, `ResponseRecord`, `ModelCatalogCache`) into `pkg/bloodgate-core/types.blood`, separating them from linear runtime state (`HeldRunPool`, `ProxyHandles`, `ProxyState`) in `pkg/bloodgate/held_runs.blood`.
  2. Broke `cursor_proto.blood` → `held_runs.blood` and `config.blood` ↔ `held_runs.blood` cycles; moved file I/O config/setup loaders into `pkg/bloodgate/config_io.blood`.
  3. Decoupled `errors.blood` from `auth.blood` and `transport.blood` (moved `classify_auth_error` to `pkg/bloodgate/auth.blood` and `classify_transport_error` to `pkg/bloodgate/transport.blood`).
  4. Extracted `run_acp_spike`, CLI lookup, `build_health_json`, `fetch_antigravity_usage`, and `fetch_grok_usage_raw` into `pkg/bloodgate/acp_cli.blood`, and moved `random_sip_key` + the 2 `Fs` helpers + host header/UUID helpers into `pkg/bloodgate/host_helpers.blood`.
- [x] **Split into a 2-package workspace:** Created root `workspace.blood` (`toolchain: "0.0.28"`) with `pkg/bloodgate-core` (`name: "bloodgate_core"`, `caps: []`, `11,327` LOC across `17` files, `43` pure unit/PBT/`@budget`/`pkg/verify` tests passing on `BLOOD_TEST_VM=1`) and `pkg/bloodgate` (`name: "bloodgate"`, explicit OS `caps`, `23,092` LOC across `26` files, `64` native tests) enforced by `bandage.toml` `[[boundary]]` rules (`bandage arch` clean).

### Track B3 — Zero-Finding Bandage Ratchet & App-Level Service Seams (Complete)
- [x] **Burn down `bandage-baseline.json` (`55` → `0`) and gate CI:** Decomposed all `55` high-complexity functions across `pkg/bloodgate-core` and `pkg/bloodgate` below `[complexity] max = 35` (`0` findings across `46` files), deleted `bandage-baseline.json`, tightened `duplication.threshold` (`5.0` → `2.0`, `0.0%` duplication), and added `bandage --fail-on warn`, `bandage complexity --fail-on warn`, and `bandage arch` to `.github/workflows/ci.yml`.
- [x] **App-level `service`/`layer` abstractions:** Introduced `AuthStore` (`Live` / `Memory`), `Upstream` (`Live` / `Stub` + `UpstreamStubCtrl`), and `AcpRuntime` (`Live` / `Stub`) services in `pkg/bloodgate/services.blood`, wired them through auth/usage/models/health/setup/doctor/CLI/server/run-manager call sites, and added deterministic in-process tests in `pkg/bloodgate/services_tests.blood`.

---

## Wave 3 — Verification Expansion, Performance & `.Blood` Convergence (`v0.6.0` — Complete)

### Track B4 — Formal Verification, CLI Testing & CI Gates (Complete)
- [x] **Expand `pkg/verify` to ACP & H2 pools:** Added stateful `Model`/`Sut` exploration, conformance, `verify.refine_out` refinement checks, and `verify.breaks` fail-first mutation gates for `AcpUsageTracker` (`pkg/bloodgate-core/acp_usage_verify_tests.blood`), `McpBridgeRegistry`, `AcpMuxHost`, `AcpIdlePool` (`pkg/bloodgate/acp_verify_tests.blood`), and `H2ConnPool` (`pkg/bloodgate/h2_pool_verify_tests.blood`), extracting pure planning helpers (`acp_idle_plan_checkout`/`checkin`, `h2_pool_plan_checkout`/`checkin`).
- [x] **CLI tests with `std.sys.Stdio.Capture`:** Added `5` deterministic captured-stdio CLI tests in `pkg/bloodgate/cli_stdio_tests.blood` covering `--help` (`print_usage`), `auth status`/`auth use`/`logout`, `setup opencode` (dry-run, `MemFs` write, idempotency, errors), `usage` (Antigravity/Grok text+JSON and missing binaries), and `doctor` (text/JSON and ready vs unready exit codes) with zero real disk writes, subprocesses, or network I/O.
- [x] **Strengthen CI coverage:** Split `.github/workflows/ci.yml` into `fast-gate` (`blood check`, `blood lint --dead`, `bandage`, `BLOOD_TEST_VM=1` `bloodgate-core`, `--skip-tag slow` `bloodgate`, `blood bench` smoke on `pkg/bloodgate-core/bench.blood`, dev build), `slow-and-sanitizers` (`--tag slow` + `--guard`/`--asan`/`--tsan`), `opencode-code-mode` (SHA-256 verified OpenCode `2.6.7` + `bwrap` running `scripts/test_opencode_code_mode.py`), and `docs`.

### Track B5 — Concurrency, Microbenchmarks & Upstream `.Blood` Adoption (Complete)
- [x] **Concurrency & hot-path optimization:**
  - Eliminated hot-path `ProxyState` mutex contention for immutable config reads via lock-free `std.sync.Shared<ProxyConfig>` on `ProxyHandles` (Blood `0.0.28` `std.sync` does not yet expose `RwLock`), and added `GatewayAtomics` (`observability.blood`) with `std.sync.CachePadded<std.sync.Atomic<u64>>` (`@align(128)`) hot counters for active connections, active requests, and total requests (verified under `--tsan`).
  - Annotated `29` error classification, retry, `401` token-refresh, overload `503`, timeout, abort, and WS disconnect helpers with `@cold` across `auth.blood`, `transport.blood`, `run_manager.blood`, `acp.blood`, `acp_mux.blood`, `http_codec.blood`, and `ws_channel.blood`.
  - Expanded native `blood bench` microbenchmarks to `8` (`7` in `pkg/bloodgate-core/bench.blood` covering `FrameBuffer`, `ResponseStreamBuilder` text delta & tool-call SSE, `cursor_proto` `PbValue` & `decode_server_message`, `AcpUsageTracker`, `acp_proto` prompt encode; plus `bench_http_codec_parse_and_sse_frame` in `pkg/bloodgate/http_codec.blood`), expanded `@budget` contracts to `6`, and wired `blood bench` + `blood profile --prove` (`81.2%` loop-proved) + `blood profile --alloc --heap-live --save/--compare` (`0 B` live at exit) into `.github/workflows/ci.yml`.
- [x] **Adopted & evaluated official `.Blood` packages:**
  - Adopted `pkg/log` (`source: .Blood`) + `std.Log` (`log.Stderr` in production, `log.Memory` in tests), replacing hand-rolled stderr logging in `observability.blood` and dropping unused `std.sys.Stdio` capabilities from runtime/handler signatures.
  - Evaluated remaining packages: `pkg/pool` does not support Blood `linear` handles (`IdleH2Conn`/`AcpChild`), `pkg/schedule` is a cron/timer scheduler rather than retry backoff, `pkg/otel` is deferred to Wave 4 distributed tracing, and `pkg/watch` is unnecessary because `auth.json` already reloads on miss/refresh.

---

## Wave 4 — Observability, Documentation & Ecosystem Polish (`v0.7.0` — Complete)

- [x] **Refresh `docs/assets/architecture.svg` & add `CHANGELOG.md`:** Refreshed `docs/assets/architecture.svg` (and synced `docs/public/assets/architecture.svg`) to illustrate the Blood `0.0.28` two-package workspace (`pkg/bloodgate-core` `caps: []` + `pkg/bloodgate` shell), `AcpMuxHost`, `AcpIdlePool`, `AccountPoolState`, `config.json` (`custom_acp_backends`), `Upstream`/`AcpRuntime`/`AuthStore` services, W3C `traceparent`/`x-request-id` propagation, and `/health` + `/metrics`; added root [`CHANGELOG.md`](CHANGELOG.md) tracking `v0.1.0` through `Unreleased`.
- [x] **End-to-end distributed tracing & custom backend diagnostics:** Added pure zero-capability W3C Trace Context Level 1 `traceparent` + `x-request-id` correlation in `pkg/bloodgate-core/tracing.blood` (built on `std.log.SpanContext`), propagating across inbound HTTP/SSE/WebSocket responses, structured `std.Log` events (`request_id`, `trace_id`, `SpanContext`), loopback MCP bridge callbacks (`/_internal/mcp/*` and ACP `mcpServers[].headers`), ACP `session/prompt` `_meta`, and outbound Cursor HTTP/2 & unary Connect-RPC calls; added `custom_acp_backends` health & usage diagnostics across `GET /health` (`custom_backends`), `bloodgate doctor`, `GET /<slug>/v1/usage`, and `bloodgate usage --backend <slug>`.
- [x] **Keep CLI/env docs drift-free:** Audited and synchronized all CLI flags and environment overrides (`--allow-insecure-local`, `--vscdb`, `BLOODGATE_CURSOR_VSCDB`, `BLOODGATE_LOG_FORMAT`, `BLOODGATE_SKILL_MD`, `CURSOR_*`, `OPENCODE_AUTH_CONTENT`) across `--help`, `README.md`, `skill.blood`, and Bloody docs, guarded by an automated `Stdio.Capture` `--help` drift-sync test in `pkg/bloodgate/cli_stdio_tests.blood`.

---

## Wave 5 — Ecosystem Extraction, Official & BloodPkg Adoptions, Module Decomposition & `v0.4.0` Release (In Progress)

All Waves 1–5 ship together in **`v0.4.0`** (first Blood `0.0.28` workspace release, flipping BloodPkg from `watch` to `ok` across all 4 workspace packages).

### Track 5A — Reusable `caps: []` Workspace Sub-Packages & BloodPkg Hygiene
- [ ] **Extract `pkg/connect-rpc` (`connect_rpc`, `caps: []`):** Move Connect-RPC 5-byte streaming envelope codec, gzip/image sniff, `FrameBuffer`, and `EndStreamError` / protobuf `ErrorDetails` decoder out of `pkg/bloodgate-core/framing.blood` into a clean reusable workspace package.
- [ ] **Extract `pkg/openai-responses` (`openai_responses`, `caps: []`):** Move OpenAI Responses API request parser (with `pkg/pdf` text extraction), `ResponseStreamBuilder` state machine, and SSE serializer out of `pkg/bloodgate-core/responses.blood` into a decomposed reusable workspace package (`types.blood`, `parse.blood`, `stream.blood`, `sse.blood`, tests).
- [ ] **Workspace, Bandage & BloodPkg hygiene:** Add `pkg/connect-rpc` and `pkg/openai-responses` to `workspace.blood`, `bandage.toml` (`public_packages` + `[[boundary]]` rules), `.github/workflows/ci.yml`, add `///` package doc comments to every `package.blood` (including `pkg/bloodgate`), and add root `.bloodpkg.json` metadata.

### Track 5B — Official Blood `0.0.28` Package Adoptions
- [ ] **`pkg/pool` (`KeyedPool<K, T: ?Discard>`):** Replace hand-rolled linear `H2ConnPool` in `transport.blood` (retiring redundant custom pool planner/verify suite) and adopt/evaluate for `AcpIdlePool` in `acp_pool.blood`.
- [ ] **`std.cli` (`@derive(cli.Command)`):** Replace ~350 LOC hand-rolled `parse_cli` and `print_usage` in `main.blood`, preserving `--config-file` precedence (`defaults < config.json < env < CLI flags`) and keeping the `Stdio.Capture` `--help` drift-sync test green.
- [ ] **`pkg/otel` + `pkg/otel.http`:** Add opt-in OTLP/HTTP trace span export (`--otel-endpoint` / `OTEL_EXPORTER_OTLP_ENDPOINT` / `config.json` `otel_endpoint`) bridged from `tracing.blood` / `observability.blood` with non-blocking delivery and graceful drain.
- [ ] **`pkg/ratelimit` (`AtomicLimiter` / `KeyedLimiter`):** Add opt-in inbound gateway rate limiting (`--rate-limit-rps` / `--rate-limit-burst` / `config.json` `rate_limit_rps`/`rate_limit_burst`) returning OpenAI-shaped HTTP `429` + `Retry-After` + Prometheus metrics.

### Track 5C — Vetted `mark: ok` BloodPkg Community Library Adoptions
- [ ] **`AnonJon/blood-jsonc` (`v0.1.0`, `caps: []`):** Replace ~367 LOC hand-rolled JSONC comment/comma parser and surgical editor in `pkg/bloodgate-core/setup.blood`.
- [ ] **`Blood-Libs/acp` (`v0.2.0`, `caps: []`):** Adopt ACP v1 `LineFramer`, `encode_ndjson_line`, `ErrorCode`, and lossless wire primitives across `acp_proto.blood` / `acp_pool.blood` / `acp_mux.blood` while preserving `session/resume`, `session/close`, `_meta`, and `rawInput` compatibility.
- [ ] **`thevilledev/blood-incantation#pkg/bpe` (`v0.3.0`, `caps: []`):** Wire BPE token-count fallback when ACP backends omit prompt/completion usage (using an embedded compact BPE vocabulary with optional `.tiktoken` override).

### Track 5D — Full Module Decomposition (<800 LOC Target) & Zero Bandage Advice
- [ ] **Split >1,300 LOC source & mock test files:** Decompose `run_manager.blood`, `acp.blood`, `cursor_proto.blood`, `acp_mux.blood`, `acp_proto.blood`, `models.blood`, `main.blood`, `server.blood`, `acp_pool.blood`, `auth.blood`, `mock_acp_tests.blood`, and `mock_cursor_tests.blood` into focused, cohesive modules (`0` Bandage errors/warnings, `0.0%` duplication, complexity ≤ 35).
- [ ] **Burn down Bandage `advice` suggestions (`10` → `0`):** Clean up all `needless-clone` and `swappable-str-params` suggestions.

### Track 5E — Docs, Full CI/Sanitizer Gate & `v0.4.0` Release
- [ ] **Sync docs & rebuild Bloody site:** Update `ARCHITECTURE.md`, `CHANGELOG.md`, `README.md`, `AGENTS.md`, `skills/bloodgate/SKILL.md`, `docs/content/*`, `docs/assets/architecture.svg` (+ `docs/public/assets/architecture.svg`), and rebuild `docs/out` (`bloody build`).
- [ ] **Full verification gate:** Pass `blood check --all-errors`, `blood lint --dead`, `bandage --fail-on warn`, `bandage complexity --fail-on warn`, `bandage arch`, `BLOOD_TEST_VM=1 blood test` on all pure packages, full + `--tag slow` `blood test pkg/bloodgate`, `--guard`/`--asan`/`--tsan`, `blood bench`, `blood profile --prove` & `--alloc --heap-live --save/--compare`, and `scripts/test_opencode_code_mode.py`.
- [ ] **Cut & push `v0.4.0`:** Bump all 4 `package.blood` versions + `BLOODGATE_VERSION` to `0.4.0`, merge to `main`, push `main`, and push annotated tag `v0.4.0`.

---

## Upstream Blood Platform Tracking

Local PR branches prepared against `anomalyco/blood` (`upstream/dev`):
- **`pr/http-wire-pure-split`:** Split pure wire/SSE/WebSocket/chunked/retry codecs in `pkg/http` into `pkg/http/wire` (`caps: []`) so pure-core crates (`openai_responses`, `bloodgate_core`) can reuse them.
- **`pr/proto-wkt-value-struct`:** Add `google.protobuf.Value` / `Struct` / `ListValue` + bidirectional JSON conversion to `pkg/proto` (replacing 225 LOC in `cursor_proto`).
- **`pr/mcp-legacy-revisions`:** Add legacy MCP protocol revision negotiation (`2024-11-05`, `2025-03-26`) and stateless HTTP tool-dispatch helper to `pkg/mcp` so `acp_mcp.blood` can adopt it.
- **`pr/jwt-peek-and-retry-after-ms`:** Add unverified `peek_claims` to `pkg/jwt` and `retry-after-ms` + fractional `Retry-After` parsing to `pkg/http/client/retry.blood`.
- **Remaining platform tracking:** Audited `pkg/tls` & `std.crypto` (currently pre-alpha/unaudited, restricting `bloodgate` to loopback `127.0.0.1`), and ergonomic dual-listener + mixed HTTP/SSE/WS mid-stream interrupt polling in `pkg/http` `BoundServer`.
