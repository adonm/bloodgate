---
title: Blood 0.0.28 Alignment
description: Package graph, explicit tls.Tls capability wiring, linear types, pkg/verify formal suites, and the 2-package workspace roadmap.
icon: code
---

`bloodgate` is written in **100% pure Blood (`0.0.28`)** with zero `unsafe`, zero C/FFI shims, and zero `blood lint` suppressions (`blood-lint.json` is `{}`).

## Official `.Blood` Package Graph

`package.blood` depends exclusively on official first-party Blood packages (`source: .Blood`):

- **8 direct dependencies:** `proto`, `tls` (`caps: [.Fs]`), `http` (`caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler]`), `bsqlite` (`caps: [.Clock, .Fs, .Random, .Stdio]`), `pdf`, `cache`, `metrics`, `jsonrpc`.
- **3 transitive dependencies:** `html`, `schedule` (granted `[.Clock]`), `tls.io` (granted `[.Fs, .Net]`), with `source: .Blood` on root `Grant` entries as required by Blood `0.0.28`.
- **Test dependency:** `verify` (`pkg/verify` property testing, stateful model exploration, linearizability, liveness, and mutation gates).

### Blood `0.0.28` Capability Ceiling, Hardening & Hygiene

- **Explicit root `caps`:** `package.blood` pins `caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio]` (dropping unused `.Db` and `.Tty`).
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

- **Test suite (`104` tests across `26` files):** `81` fast tests + `23` `@tag("slow")` E2E tests (`14` in `mock_cursor_tests.blood`, `9` in `mock_acp_tests.blood`).
- **`protocol_pbt_tests.blood`:** `14` `verify.property` suites + `2` `@budget` allocation guards (`ResponseStreamBuilder` delta: `max_heap_allocs: 16, max_buffer_copies: 4`; `FrameBuffer` decode: `max_heap_allocs: 8, max_buffer_copies: 4`).
- **`state_machine_verify_tests.blood`:** `3` stateful `Model`/`Sut` specs (`HeldRunPool`, `AccountPoolState`, `ResponseStreamBuilder`) with `8` `.explore()`, `4` `.conform()`, `1` `.linearizable()`, `2` `.liveness()`, and `14` `verify.breaks()` mutation gates.
- **Fake test layers:** `MemFs`, `Clock.Test`, `Env.Test`, `Random.Fixed`, `http.Client.Stub`, and linear `TempDir` isolate unit tests for auth, cache store, skill installer, and account pool routing.
- **Lint & Bandage:** `blood lint --dead` enforces zero lint findings and zero dead definitions in CI. `bandage.toml` enforces `new-access = "error"`, `complexity.max = 35`, and `duplication.threshold = 5.0` against `bandage-baseline.json` (`55` legacy complexity entries targeted for burn-down in Wave 2).

## Workspace Split Assessment

Roughly `~10k` lines of pure protocol codecs, model catalog normalization, JSONC merging, and state machines can move into a pure `caps: []` `pkg/bloodgate-core` package (runnable on `BLOOD_TEST_VM=1`) once five coupling edges are untangled:

1. Split pure DTOs (`ProxyConfig`, `PendingToolCall`, `ExecReplyKind`, `RunCommand`, `RunStepEvent`, `ConversationRecord`, `ResponseRecord`) out of `held_runs.blood` from linear runtime state (`HeldRunPool`, `ProxyHandles`).
2. Break `cursor_proto.blood` → `held_runs.blood` (currently only for `ExecReplyKind`).
3. Decouple `errors.blood` from `auth.blood` (`AuthError`) and `transport.blood` (`TransportError`).
4. Move `run_acp_spike` out of `acp_proto.blood` (which currently imports `acp_pool.blood` and `acp_mcp.blood`).
5. Break `config.blood` ↔ `held_runs.blood` cross-references and move the two `Fs` helpers out of `json_helpers.blood`.

See the [Roadmap](../reference/roadmap.md) for Waves 1–4 tracking these improvements.