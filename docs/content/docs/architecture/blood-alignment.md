---
title: Blood 0.0.28 Alignment
description: Package graph, explicit tls.Tls capability wiring, linear types, pkg/verify formal suites, and the 2-package workspace roadmap.
icon: code
---

`bloodgate` is written in **100% pure Blood (`0.0.28`)** with zero `unsafe`, zero C/FFI shims, and zero `blood lint` suppressions (`blood-lint.json` is `{}`).

## Official `.Blood` Package Graph

`workspace.blood`, `pkg/bloodgate-core/package.blood`, and `pkg/bloodgate/package.blood` depend exclusively on official first-party Blood packages (`source: .Blood`):

- **8 direct dependencies:** `proto`, `tls` (`caps: [.Fs]`), `http` (`caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler]`), `bsqlite` (`caps: [.Clock, .Fs, .Random, .Stdio]`), `pdf`, `cache`, `metrics`, `jsonrpc`.
- **3 transitive dependencies:** `html`, `schedule` (granted `[.Clock]`), `tls.io` (granted `[.Fs, .Net]`), with `source: .Blood` on root `Grant` entries as required by Blood `0.0.28`.
- **Test dependency:** `verify` (`pkg/verify` property testing, stateful model exploration, linearizability, liveness, and mutation gates).

### Blood `0.0.28` Capability Ceiling, Hardening & Hygiene

- **Explicit per-package `caps`:** `pkg/bloodgate-core/package.blood` enforces `caps: []` (zero OS capabilities), while `pkg/bloodgate/package.blood` pins `caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio]` (dropping unused `.Db` and `.Tty`).
- **Explicit `tls.Tls` wiring:** `tls.io` and HTTP/2 socket operations propagate `needs { tls.Tls }` through `transport.blood`, `cursor_exec.blood`, `run_manager.blood`, `server.blood`, `bench.blood`, and `main.blood`, while root entrypoints provide `provide { tls.Unaudited, http.Client.Host } { ... }` explicitly.
- **HashDoS defense (`std.SecureMap`):** Client- and upstream-keyed lookup tables (`held_runs.blood`, `blobs.blood`, `acp_mcp.blood`, `acp_mux.blood`, `acp_pool.blood`, `cursor_proto.blood`, `acp_proto.blood`) use `std.SecureMap` seeded from `std.sys.Random` at runtime and deterministic `SipKey` defaults in pure tests.
- **Structured cleanup & typed errors:** `defer` and `errdefer` manage channel/socket/subprocess teardown across `acp*.blood`, `transport.blood`, and `ws_channel.blood`; typed `fails { ... }` error enums (`AcpError`, `ConfigError`, `SetupError`, `AuthError`, `TransportError`, `FramingError`, `ParseRequestError`) replace string error results.
- **Scoped arenas & checked contracts:** Hot Responses JSON parsing, SSE serialization, Connect-RPC 5-byte framing, and Cursor protobuf encode/decode use scoped `provide { std.mem.Arena }` scratch slices, while `requires`/`ensures` contracts enforce framing, blob store, HTTP codec, cooldown ladder, and ACP history budget invariants.

## Linear Resource Ownership (`17` Types)

Live OS handles, leases, and pools are modeled with Blood's `linear` types so forgetting to release or close them is a compile-time error:

- **HTTP/2 & Runs:** `IdleH2Conn`, `H2ConnPool`, `HeldRunEntry`, `HeldRunPool`, `SpawnRunRequest`, `ProxyHandles`
- **ACP Processes & Leases:** `AcpChild`, `AcpIdlePool`, `AcpSessionLease`, `AcpCacheLease`, `SpawnAcpRunRequest`
- **ACP Multiplexer & MCP Bridge:** `AcpMuxCmd`, `MuxRpcWaiter`, `MuxPromptSub`, `McpToolInvocation`, `McpBridgeSlot`, `McpBridgeRegistry`

## Formal Verification & Static Analysis

- **Test suite (`107` tests across `29` files):** `43` pure VM tests (`BLOOD_TEST_VM=1 blood test pkg/bloodgate-core`) + `64` native tests (`blood test pkg/bloodgate`, including `23` `@tag("slow")` E2E tests: `14` in `mock_cursor_tests.blood`, `9` in `mock_acp_tests.blood`).
- **Property & budget tests:** `14` `verify.property` suites (`11` pure VM in `pkg/bloodgate-core/protocol_pbt_tests.blood` + `3` runtime in `pkg/bloodgate/runtime_pbt_tests.blood`) + `2` `@budget` allocation guards (`ResponseStreamBuilder` delta: `max_heap_allocs: 16, max_buffer_copies: 4`; `FrameBuffer` decode: `max_heap_allocs: 8, max_buffer_copies: 4`).
- **Stateful `pkg/verify` suites:** `3` stateful `Model`/`Sut` specs (`AccountPoolState` & `ResponseStreamBuilder` in pure VM core; `HeldRunPool` in runtime shell) with `8` `.explore()`, `4` `.conform()`, `1` `.linearizable()`, `2` `.liveness()`, and `14` `verify.breaks()` mutation gates.
- **Fake test layers:** `MemFs`, `Clock.Test`, `Env.Test`, `Random.Fixed`, `http.Client.Stub`, and linear `TempDir` isolate unit tests for auth, cache store, skill installer, and account pool routing.
- **Lint & Bandage:** `blood lint --dead` enforces zero lint findings and zero dead definitions in CI. `bandage.toml` enforces `new-access = "error"`, `package-cycle = "error"`, `boundary-violation = "error"`, `unused-dependency = "error"`, `unlisted-dependency = "error"`, `[[boundary]]` core/shell rules, `complexity.max = 35`, and `duplication.threshold = 5.0` against `bandage-baseline.json` (`55` legacy complexity entries targeted for burn-down in Track B3).

## 2-Package Pure-Core Workspace Split (Complete)

Track B2 untangled all five coupling edges and split `bloodgate` into root `workspace.blood` with two capability-isolated packages:

1. **`pkg/bloodgate-core` (`bloodgate_core`, `caps: []`, `11,327` LOC):** Holds pure DTOs (`types.blood`), JSON/protobuf helpers (`json_helpers.blood`), pure error classification (`errors.blood`), pure header/checksum/UUID derivation (`headers.blood`), Connect-RPC framing (`framing.blood`), content-addressed `BlobStore` (`blobs.blood`), Cursor & ACP protocol codecs (`cursor_proto.blood`, `acp_proto.blood`), Responses API parser & pure SSE builder (`responses.blood`), model catalog normalization (`models.blood`), account pool routing state machine (`auth_pool.blood`), declarative JSON config & JSONC merge (`config.blood`, `setup.blood`), usage snapshot normalization (`usage_codec.blood`), and `43` pure tests runnable on `BLOOD_TEST_VM=1`.
2. **`pkg/bloodgate` (`bloodgate`, explicit OS `caps`, `23,092` LOC):** Owns HTTP/1.1 + SSE/WS server, HTTP/2 Connect-RPC transport, held-run linear runtime pool, ACP process/mux/MCP runtime, CLI/host helpers (`host_helpers.blood`, `config_io.blood`, `acp_cli.blood`), OAuth/vscdb auth, disk session cache, and `64` native tests.
3. **Boundary enforcement:** `bandage.toml` `[[boundary]]` rules guarantee `bloodgate_core` cannot depend on `bloodgate`, `http`, `tls`, `bsqlite`, or `metrics`, while restricting `http`, `tls`, and `bsqlite` exclusively to `bloodgate`.

See the [Roadmap](../reference/roadmap.md) for Waves 1–4 tracking these improvements.