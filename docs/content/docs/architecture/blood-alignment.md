---
title: Blood 0.0.30 Alignment
description: Package graph, explicit tls.Tls capability wiring, linear types, pkg/verify formal suites, and the 4-package workspace roadmap.
icon: code
---

`bloodgate` is written in **100% pure Blood (`0.0.30`)** with zero `unsafe`, zero C/FFI shims, and zero `blood lint` suppressions (`blood-lint.json` is `{}`).

## Official `.Blood` Package Graph

`workspace.blood`, `pkg/bloodgate-core/package.blood`, and `pkg/bloodgate/package.blood` depend exclusively on official first-party Blood packages (`source: .Blood`):

- **9 direct dependencies:** `proto`, `tls` (`caps: [.Fs]`), `http` (`caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler]`), `bsqlite` (`caps: [.Clock, .Fs, .Random, .Stdio]`), `pdf`, `cache`, `metrics`, `jsonrpc`, `log` (`std.Log` with `log.Stderr` / `log.Memory`).
- **3 transitive dependencies:** `html`, `schedule` (granted `[.Clock]`), `tls.io` (granted `[.Fs, .Net]`), with `source: .Blood` on root `Grant` entries as required by Blood `0.0.30`.
- **Test dependency:** `verify` (`pkg/verify` property testing, stateful model exploration, linearizability, liveness, and mutation gates).

### Blood `0.0.30` Capability Ceiling, Hardening & Hygiene

- **Explicit per-package `caps`:** `pkg/bloodgate-core/package.blood` enforces `caps: []` (zero OS capabilities), while `pkg/bloodgate/package.blood` pins `caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio]` (dropping unused `.Db` and `.Tty`).
- **Explicit `tls.Tls` wiring:** `tls.io` and HTTP/2 socket operations propagate `needs { tls.Tls }` through `transport.blood`, `cursor_exec.blood`, `run_manager.blood`, `server.blood`, `bench.blood`, and `main.blood`, while root entrypoints provide `tls.Unaudited` and CLI-scoped `http.Client.Reactor(client_cfg)` explicitly (fail-closed by default; loopback HTTP permitted for `doctor` and `--allow-insecure-local`).
- **HashDoS defense (`std.SecureMap`):** Client- and upstream-keyed lookup tables (`held_runs.blood`, `blobs.blood`, `acp_mcp.blood`, `acp_mux.blood`, `acp_pool.blood`, `cursor_proto.blood`, `acp_proto.blood`) use `std.SecureMap` seeded from `std.sys.Random` at runtime and deterministic `SipKey` defaults in pure tests.
- **Structured cleanup & typed errors:** `defer` and `errdefer` manage channel/socket/subprocess teardown across `acp*.blood`, `transport.blood`, and `ws_channel.blood`; typed `fails { ... }` error enums (`AcpError`, `ConfigError`, `SetupError`, `AuthError`, `TransportError`, `FramingError`, `ParseRequestError`) replace string error results.
- **Scoped arenas & checked contracts:** Hot Responses JSON parsing, SSE serialization, Connect-RPC 5-byte framing, and Cursor protobuf encode/decode use scoped `provide { std.mem.Arena }` scratch slices, while `requires`/`ensures` contracts enforce framing, blob store, HTTP codec, cooldown ladder, and ACP history budget invariants.

## Linear Resource Ownership (`17` Types)

Live OS handles, leases, and pools are modeled with Blood's `linear` types so forgetting to release or close them is a compile-time error:

- **HTTP/2 & Runs:** `IdleH2Conn`, `H2ConnPool`, `HeldRunEntry`, `HeldRunPool`, `SpawnRunRequest`, `ProxyHandles`
- **ACP Processes & Leases:** `AcpChild`, `AcpIdlePool`, `AcpSessionLease`, `AcpCacheLease`, `SpawnAcpRunRequest`
- **ACP Multiplexer & MCP Bridge:** `AcpMuxCmd`, `MuxRpcWaiter`, `MuxPromptSub`, `McpToolInvocation`, `McpBridgeSlot`, `McpBridgeRegistry`

## Formal Verification & Static Analysis

- **Test suite (`123` tests across `91` `.blood` files):** `45` pure VM tests (`BLOOD_TEST_VM=1 blood test pkg/connect-rpc pkg/openai-responses pkg/bloodgate-core`) + `78` native tests (`blood test pkg/bloodgate`, including in-process service-layer tests in `services_tests.blood`, `Stdio.Capture` CLI & `--help` drift-sync tests in `cli_stdio_tests.blood`, and `24` `@tag("slow")` E2E tests).
- **Property, budget & perf verification:** `25` `verify.property` suites (`21` pure VM + `4` runtime), `3` raw-tape `fuzz:` roots, `25` `@tag("pbt")` tests, `6` `@budget` allocation/copy guards (`ResponseStreamBuilder`, `FrameBuffer`, `AcpUsageTracker`, `cursor_proto`, `format_sse_event`, `http_codec`), `8` native `blood bench` microbenchmarks, `26` `@cold` slow-path annotations, lock-free `Shared<ProxyConfig>` + `CachePadded<Atomic<u64>>` (`GatewayAtomics`), and CI `blood profile --prove` + `--alloc --heap-live --save/--compare` gates.
- **Stateful `pkg/verify` suites:** `8` stateful `Model`/`Sut` specs (`ResponseStreamBuilder`, `AcpUsageTracker`, and `AccountPoolState` in pure VM core; `HeldRunPool` + linearizability, `McpBridgeRegistry`, `AcpMuxHost`, and `AcpIdlePool` in runtime shell) with seeded `verify.Spec.campaign` histories and `28` `verify.breaks()` mutation gates.
- **App-level `service`/`layer` seams & fake test layers:** `AuthStore` (`Live` / `Memory`), `Upstream` (`Live` / `Stub`), and `AcpRuntime` (`Live` / `Stub`) in `pkg/bloodgate/services.blood` plus stdlib `MemFs`, `Clock.Test`, `Env.Fixed`, `Env.Test`, `Random.Fixed`, `http.Client.Stub`, and linear `TempDir` isolate unit tests without sockets or subprocesses.
- **Lint & Bandage (Zero Baseline):** `blood lint --dead` enforces zero lint findings and zero dead definitions in CI. `bandage.toml` enforces `new-access = "error"`, `package-cycle = "error"`, `boundary-violation = "error"`, `unused-dependency = "error"`, `unlisted-dependency = "error"`, `[[boundary]]` core/shell rules, `complexity.max = 35`, and `duplication.threshold = 2.0` with **zero errors, zero warnings, zero baseline file, and `0.0%` duplication**, gated in CI (`bandage --fail-on warn`, `bandage complexity --fail-on warn`, `bandage arch`).

## 4-Package Pure-Core Workspace Split (Complete)

Root `workspace.blood` splits `bloodgate` into four capability-isolated packages (`20,088` LOC across `91` `.blood` files, every file ≤ 537 LOC):

1. **`pkg/connect-rpc` (`connect_rpc`, `caps: []`, `380` LOC) & `pkg/openai-responses` (`openai_responses`, `caps: []`, `1,082` LOC):** Reusable zero-capability codecs for Connect-RPC 5-byte envelopes and OpenAI Responses API parsing/streaming/SSE.
2. **`pkg/bloodgate-core` (`bloodgate_core`, `caps: []`, `4,828` LOC):** Holds pure DTOs, W3C `traceparent`/`x-request-id` correlation, JSON/protobuf helpers, error classification, header/checksum/UUID derivation, content-addressed `BlobStore`, Cursor & ACP protocol codecs, model catalog normalization, account pool routing state machine, declarative JSON config & JSONC merge, and usage snapshot normalization — `45` total pure VM tests across the 3 `caps: []` packages.
3. **`pkg/bloodgate` (`bloodgate`, explicit OS `caps`, `13,786` LOC):** Owns HTTP/1.1 + SSE/WS server, HTTP/2 Connect-RPC transport (`pkg/pool`), held-run linear runtime pool, unified ACP process/mux/MCP runtime, app-level `AuthStore`/`Upstream`/`AcpRuntime` services, `@derive(cli.Command)` CLI, OAuth/vscdb auth, disk session cache, `pkg/log` + `pkg/metrics` + `pkg/otel.http` + `pkg/ratelimit`, and `78` native tests.
4. **Boundary enforcement:** `bandage.toml` `[[boundary]]` rules isolate the three pure packages from `bloodgate` and OS/IO dependencies (`http`, `tls`, `bsqlite`, `metrics`, `log`, `schedule`, `otel`, `otel.http`).

See the [Roadmap](../reference/roadmap.md) for Waves 1–5 tracking these improvements.