---
title: Roadmap
description: Completed v0.1.0–v0.5.2 milestones (Waves 1–5 plus Blood 0.0.30 hardening) and upstream Blood platform tracking toward v1.0.0.
icon: check
---

`0.x` tracks backend reliability, OpenCode V2 parity, and deep **Blood `0.0.30`** architectural alignment. **`1.0.0`** is reserved for a pure-core workspace split, zero Bandage baseline findings, full ACP/H2 formal verification, and audited TLS/crypto.

## Completed Milestones (`v0.1.0` – `v0.5.2`)

- **v0.1.0 – v0.2.2:** Native pure-Blood HTTP/2 Connect-RPC Cursor backend, official ACP backends (`antigravity`, `cursor-acp`, `grok`) with loopback HTTP MCP bridge and isolated `agy --gemini-dir`, held-run tool continuation, standalone Cursor OAuth PKCE & multi-account CLI, `bloodgate setup opencode`, and bundled `SKILL.md`.
- **v0.2.3 – v0.2.4:** Security/conformance pass, structured `log_event`, `x-request-id` correlation, `SIGINT`/`SIGTERM` graceful shutdown draining, and Blood `0.0.23` upgrade.
- **v0.3.0:** Sticky/round-robin/fill-first Cursor account pool with windowed cooldown failover & WS `1012`, `--import-cursor` native `state.vscdb` import, `config.json` `custom_acp_backends` registry, cross-restart `acp-resp-*.json` persistence, TTFT vs idle stream timeouts, Prometheus `/metrics`, `bloodgate doctor`, and `bloodgate bench`.
- **v0.3.1 – v0.3.2:** Persistent shared `AcpMuxHost` (up to `64` resident sessions, `session/resume`, `--no-acp-multiplex`), dedicated loopback MCP listener/worker pool eliminating HTTP 503 starvation, raised default ACP timeouts (`--acp-idle-secs 3600`), and Blood `0.0.24`.
- **v0.3.3:** OpenCode Code Mode continuations & ACP history reuse (`scripts/test_opencode_code_mode.py`); Blood `0.0.25` adoption of `pkg/http`, `pkg/cache`, `pkg/metrics`, and `pkg/jsonrpc`.
- **v0.3.4:** Upgraded to Blood `0.0.26`, eliminated all `blood-lint.json` suppressions (`{}`), added `17` `linear` types, and added `protocol_pbt_tests.blood` (`14` PBT + `2` `@budget`) & `state_machine_verify_tests.blood` (`3` stateful specs, `14` `verify.breaks` mutation gates).
- **Blood `0.0.28` & Bloody Docs:** Upgraded toolchain and official `.Blood` packages to `0.0.28` (explicit `tls.Tls` / `tls.Unaudited` capability wiring, `bsqlite` `.Random`, root `Grant` `source: .Blood`) and added this in-repo Bloody documentation site.
- **v0.5.0:** Blood `0.0.30` toolchain and 19 official package upgrades, typed `Blood-Libs/acp` wire encoders, RFC 6455 WebSocket fragmentation/UTF-8/idle-ping hardening, absolute HTTP read deadlines and HTTP/1.0 framing fixes, seeded PBT/fuzz/campaign lanes, and expanded `pkg/verify` mutation gates.
- **v0.5.1:** Grok MCP permission approval & `_meta` usage, ACP effort/config/resume hardening and full tool-continuation transcript persistence, HTTP `408` body timeout & MCP keep-alive reuse, WS idle/active-turn probing, hot-path parse/clone reductions, and `std.sync.SingleFlight` / `http.Client` / wide-math cleanups.
- **v0.5.2:** CLI-scoped `http.Client.Reactor` policy fixing `bloodgate doctor` loopback `/health` probes and `--allow-insecure-local` propagation while keeping default commands fail-closed, plus live loopback doctor tests (`123` tests across `91` `.blood` files).

## Wave 1 — Security, Capability Pinning & Resource Hygiene (`v0.4.0` — Complete)

- [x] **Pin explicit `caps` in `package.blood`:** Pinned explicit `caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio]` (dropping unused `.Db` and `.Tty`; no extra `test_caps` needed).
- [x] **HashDoS hardening with `std.SecureMap`:** Migrated client/upstream-keyed maps across `held_runs.blood`, `blobs.blood`, `acp_mcp.blood`, `acp_mux.blood`, `acp_pool.blood`, `cursor_proto.blood`, and `acp_proto.blood` to `std.SecureMap` seeded with OS `std.sys.Random` (`random_sip_key()`) at runtime and deterministic `SipKey` defaults in pure tests.
- [x] **`defer` / `errdefer` cleanup sweep & typed ACP/config/setup errors:** Replaced repeated manual teardown branches across `acp*.blood`, `transport.blood`, and `ws_channel.blood` with `defer`/`errdefer`, and migrated `acp*.blood` (`AcpError`), `config.blood` (`ConfigError`), and `setup.blood` (`SetupError`) to typed `fails { ... }` error enums.
- [x] **Scoped scratch arenas (`provide { std.mem.Arena }`) & contracts (`requires`/`ensures`):** Wrapped hot Responses JSON parsing, SSE event serialization, Connect-RPC 5-byte framing, and Cursor protobuf encode/decode in scoped `std.mem.Arena` regions, and added checked `requires`/`ensures` contracts on `framing.blood`, `blobs.blood`, `http_codec.blood`, `auth_pool.blood`, and `acp_proto.blood`.

## Wave 2 — Pure-Core Workspace Split & Complexity Burn-Down (`v0.5.0` — Complete)

- [x] **Untangle 5 purity edges & split into 2 packages (Track B2 — Complete):** Created `workspace.blood` with `pkg/bloodgate-core` (`name: "bloodgate_core"`, `caps: []`, `11.7k` LOC, `44` pure unit/PBT/`@budget`/`pkg/verify` tests passing on `BLOOD_TEST_VM=1`) and `pkg/bloodgate` (explicit OS `caps`, `24.8k` LOC, `67` native tests) enforced by `bandage.toml` `[[boundary]]` rules.
- [x] **Burn down `bandage-baseline.json` (`55` → `0`) and gate CI (Track B3 — Complete):** Decomposed all `55` high-complexity hotspots across `bloodgate-core` and `bloodgate` below `complexity.max = 35`, deleted `bandage-baseline.json`, tightened `duplication.threshold` (`5.0` → `2.0`, currently `0.0%`), and gated `.github/workflows/ci.yml` with `bandage --fail-on warn`, `bandage complexity --fail-on warn`, and `bandage arch`.
- [x] **App-level `service`/`layer` seams (Track B3 — Complete):** Added `AuthStore` (`Live` / `Memory`), `Upstream` (`Live` / `Stub`), and `AcpRuntime` (`Live` / `Stub`) services in `pkg/bloodgate/services.blood` with deterministic in-process unit tests (`pkg/bloodgate/services_tests.blood`) exercising auth lifecycle, Cursor usage/spend pagination, health, setup CSV, and doctor checks without sockets or subprocesses.

## Wave 3 — Verification Expansion, Performance & `.Blood` Convergence (`v0.6.0` — Complete)

- [x] **Expand `pkg/verify` to ACP & H2 pools (Track B4 — Complete):** Added stateful `Model`/`Sut` exploration, conformance, `verify.refine_out`, and `verify.breaks` fail-first mutation gates for `AcpUsageTracker` (`pkg/bloodgate-core/acp_usage_verify_tests.blood`), `McpBridgeRegistry`, `AcpMuxHost`, `AcpIdlePool` (`pkg/bloodgate/acp_verify_tests.blood`), and `H2ConnPool` (`pkg/bloodgate/h2_pool_verify_tests.blood`).
- [x] **CLI tests with `std.sys.Stdio.Capture` & CI lanes (Track B4 — Complete):** Added `5` captured-stdio CLI tests (`pkg/bloodgate/cli_stdio_tests.blood`), `blood bench` microbenchmarks, and CI lanes for `BLOOD_TEST_VM=1`, `--skip-tag slow` / `--tag slow`, `--guard`/`--asan`/`--tsan`, `blood bench`, and automated OpenCode `2.6.7` Code Mode round-trip testing (`scripts/test_opencode_code_mode.py`).
- [x] **Concurrency, microbenchmarks & `blood profile` (Track B5 — Complete):** Moved immutable `ProxyConfig` reads onto lock-free `std.sync.Shared<ProxyConfig>`, added `GatewayAtomics` (`std.sync.CachePadded<Atomic<u64>>` hot counters, verified under `--tsan`), annotated `29` error/retry/refresh/timeout/disconnect helpers with `@cold`, expanded native `blood bench` to `8` benchmarks (`7` core + `1` `http_codec`) and `@budget` contracts to `6`, and gated CI with `blood profile --prove` and `blood profile --alloc --heap-live --save/--compare`.
- [x] **Official `.Blood` package adoption (Track B5 — Complete):** Adopted `pkg/log` (`std.Log` with `log.Stderr` / `log.Memory`) for structured gateway logging; evaluated `pkg/pool` (non-linear), `pkg/schedule` (cron scheduler), `pkg/otel` (deferred to Wave 4), and `pkg/watch` (not needed).

## Wave 4 — Observability, Documentation & Ecosystem Polish (`v0.7.0` — Complete)

- Refreshed `docs/assets/architecture.svg` (and synced `docs/public/assets/architecture.svg`) to show the Blood `0.0.28` two-package workspace, `AcpMuxHost`, `AcpIdlePool`, `AccountPoolState`, `custom_acp_backends`, `Upstream`/`AcpRuntime`/`AuthStore` services, W3C `traceparent`/`x-request-id` propagation, and `/health` + `/metrics`, and added `CHANGELOG.md` tracking `v0.1.0` onward.
- Implemented pure W3C Trace Context Level 1 `traceparent` + `x-request-id` correlation in `pkg/bloodgate-core/tracing.blood` (`std.log.SpanContext`), propagating end-to-end across HTTP/SSE/WebSocket responses, structured `std.Log` events, loopback MCP bridge callbacks, ACP `session/prompt` `_meta`, and outbound Cursor H2/unary RPCs, plus `custom_acp_backends` health & usage diagnostics in `GET /health`, `bloodgate doctor`, `GET /<slug>/v1/usage`, and `bloodgate usage --backend <slug>`.
- Audited all CLI flags and environment overrides (`--allow-insecure-local`, `--vscdb`, `BLOODGATE_CURSOR_VSCDB`, `BLOODGATE_LOG_FORMAT`, `BLOODGATE_SKILL_MD`, `CURSOR_*`, `OPENCODE_AUTH_CONTENT`) and added an automated `Stdio.Capture` test in `cli_stdio_tests.blood` verifying `--help` stays in sync with `CliAction`.

### Wave 5 — Ecosystem Extraction, Official & BloodPkg Adoptions & Full Decomposition (`v0.4.0` — Complete)

- [x] **Extracted reusable `caps: []` workspace packages:** `pkg/connect-rpc` (`connect_rpc`) and `pkg/openai-responses` (`openai_responses`) added to `workspace.blood`, `bandage.toml` (`public_packages` + `[[boundary]]`), CI, and root `.bloodpkg.json`.
- [x] **Adopted official Blood `0.0.28` stdlib & packages:** `pkg/pool` (`KeyedPool` replacing custom linear `H2ConnPool`), `std.cli` (`@derive(cli.Command)` declarative CLI & auto-generated `--help`), `pkg/ratelimit` (`AtomicLimiter` HTTP `429` + `Retry-After`), and `pkg/otel` + `pkg/otel.http` (opt-in OTLP/HTTP trace export).
- [x] **Adopted vetted `mark: ok` BloodPkg community libraries (`caps: []`):** `AnonJon/blood-jsonc` (`v0.1.0`), `Blood-Libs/acp` (`v0.2.0` `LineFramer` + NDJSON primitives), and `thevilledev/blood-incantation#pkg/bpe` (`v0.3.0` fallback token counting).
- [x] **Full module decomposition, >50% LOC compression & zero Bandage advice:** Decomposed and compressed all modules across the `90`-file workspace from `40.2k` to **`19.4k` LOC** (every file **≤ 537 LOC**), achieving **0 Bandage errors, 0 warnings, 0 advice, 0.0% duplication**, and **0 `blood lint --dead` findings**, with **118 passing tests** (`44` VM + `74` native), sanitizers, `0B` leaked heap at exit, and bubblewrap OpenCode Code Mode verification.

## Upstream Blood Platform Tracking

- **Audited TLS & Crypto:** Security audit of Blood `pkg/tls` and `std.crypto` (currently pre-alpha/unaudited, restricting `bloodgate` to `127.0.0.1`).
- **HTTP Server Streaming & WebSockets:** First-class raw-fd SSE streaming, WebSocket upgrade, and dual-listener ergonomics in `pkg/http`.
- **Streamable HTTP MCP:** Upstream `pkg/mcp` support for Streamable HTTP transport and suspended tool calls.
- **CLI Argument Parsing:** Native first-party Blood CLI parser package.