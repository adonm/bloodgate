# Changelog

All notable changes to `bloodgate` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.5.2] - 2027-01-02

### Fixed
- **`bloodgate doctor` loopback `/health` probing:** Replaced the static fail-closed `http.Client.Host` wiring in `main.blood` with CLI-aware `http.Client.Reactor(live_http_client_config(cfg, action))` so `bloodgate doctor` permits cleartext loopback `/health` probes (with `max_idle_per_host: 0`) and `--allow-insecure-local` propagates to `http.Client.Reactor`, while default `serve`/`usage`/`login`/`spike` remain fail-closed (`allow_http: false`, `allow_private_ips: false`).

### Added
- **Live loopback doctor integration test:** Added `pkg/bloodgate/doctor_live_tests.blood` covering `live_http_client_config` policy, fail-closed `.Serve` rejection (`0` dials), live `127.0.0.1` and `0.0.0.0` `/health` probing through `run_main_cli(..., .Doctor)` with `Stdio.Capture`, and closed-port handling (`123` total tests across `91` `.blood` files).
## [0.5.1] - 2027-01-02

### Fixed
- **Grok ACP permissions, SSE ordering & usage:** Auto-approve `bloodgate__*` MCP bridge tool permissions on Grok, enforce monotonic OpenAI Responses SSE sequence ordering, and read `_meta` token usage counters.
- **ACP protocol, session config & resume:** Preserve distinct `none`/`minimal`/`max` reasoning efforts, traverse nested `configOptions` choice groups, parse `sessionCapabilities.resume` during ACP `initialize` for generic session resume, classify rejected config/param errors as HTTP `400`, reset Grok session config on model switch, distinguish warm vs. cold retry, and preserve non-`end_turn` stop reasons (including `max_turn_requests`).
- **ACP multi-step transcript persistence:** Emit `RunStepEvent.Transcript` so multi-step ACP tool continuations persist full conversation transcripts for fresh-session `previous_response_id` replay.
- **HTTP/MCP/WebSocket transport reliability:** Return HTTP `408 request_body_timeout` on stalled request bodies, enable loopback MCP keep-alive connection reuse, refresh WebSocket idle activity timestamps on received bytes, and probe WebSocket client frames non-blockingly during active turns.

### Changed
- **Performance & hot-path allocations:** Added a fast-path `input` parser in `pkg/openai-responses`, cached auth pool account listings by file stat signature, and removed redundant request, history, and checkpoint clones.
- **Stdlib & API cleanups:** Replaced the manual catalog refresh spin-lock with `std.sync.SingleFlight`, replaced the raw-socket `bloodgate doctor` health probe with `http.Client`, switched proportional usage rounding to `std.u64.mul_wide`/`div_rem_wide`, and consolidated 401 refresh retries, `CursorRetryBudget`, `StreamDriverOptions`, accept-loop enums, `handle_internal_mcp_request`, and `bloodgate_core.format_url_host` (`19,954` LOC across `90` `.blood` files, `122` tests = `45` VM + `77` native).

## [0.5.0] - 2027-01-01

### Added
- **Property tests & formal verification upgrades:** Added FillFirst to the formal `AccountPoolState` explore/conform/liveness suite, arbitrary-byte malformed-input properties for the Cursor protobuf decoder and Connect `FrameBuffer`/gzip payload codec, and a multiline SSE framing property for `format_sse_event`.

### Changed
- **Blood `0.0.30` upgrade:** Updated `workspace.blood`, regenerated `package.lock` (19 official `.Blood` dependencies to `refs/tags/v0.0.30`), migrated `pkg/metrics` to `Registry.with_config`/`Registry.register`, and bumped CI/release `BLOOD_VERSION` pins and active docs/SVGs to `0.0.30`.
- **Upstream alignment & code-size reductions:** Adopted `std.perf.rss_bytes`, `std.VecDeque` and `http.H2Field.named`/`http.h2.parse_status_bytes`, `std.sys.which`/`std.sys.Fs.resolve`/`std.sys.Fs.symlink`/`std.sys.config_dir`, `std.mime.sniff`, `std.bytes.utf8_safe_prefix_len`, `std.Uuid`, `std.json.object`, `std.text.eq_ignore_ascii_case`, and `std.u64.saturating_sub`; removed the redundant `GatewayRateLimiter` wrapper, duplicated `is_auth_rejection` checks, dead `bpe_tokens` module and unused `incantation.bpe`/`regex` dependencies (`19,378` LOC across `90` `.blood` files, `116` tests = `43` VM + `73` native).
- **Skill packaging:** Removed the duplicate tracked `skills/bloodgate/SKILL.md`; the release workflow now renders it from the canonical embedded `BLOODGATE_SKILL_MD` via `bloodgate skill install --dir skills`.

### Added
- **Bug-probe property tests & fuzz roots:** Seeded `(seed: u64)` wrappers on all property tests, `@tag("pbt")`/`@tag("budget")`/`@tag("fuzz")` tags, raw tape `fuzz:` roots for Connect framing/Cursor protobuf/Responses parsing, `ReachTracker`-guarded structured mutation tests with `t.show`-friendly branch coverage, full-range `AcpUsageTracker`/`TurnUsage`/account-cooldown properties, and `http_codec`/SSE/WS regression coverage. CI now runs `--seeds 0:16 -k pbt` and `--fuzz 2s -k fuzz:` in the pure VM lane.
- **Cursor wire fixtures & model campaigns:** Added full wire fixtures for every Cursor server-message/exec/KV decode branch and unknown-field ordering, `verify.Spec.campaign` seeded histories for state-machine specs, and pure WS fragmentation/UTF-8/idle-ping policy tests.

### Changed
- **HTTP/SSE/WS correctness & consolidation:** Lossy per-line header parsing (preserves headers alongside obs-text), absolute-form request targets via `http.path_bytes`, 204 `Content-Length` omission, exact WebSocket `Upgrade` token/GET gating and RFC `tchar` subprotocol validation, CR/LF-safe `format_sse_event` with data-line splitting, `std.json.Writer` for Cursor exec args, `models_resolve` wrapper removal, shared ACP/Cursor mock HTTP helper, and dropped `acp_child` `rx_pos` duplicate state.
- **Overflow & edge hardening:** Saturated arithmetic in `parse_context_tier`, `compute_next_account_cooldown`, `decode_jwt_expiry_ms`, `AcpUsageTracker`, and `ResponseStreamBuilder.usage_payload`; `BlobStore` hash classification now treats all C0 control bytes as binary; Cursor `ExecAbort` preserves abort across trailing unknown fields and `InteractionQuery` ignores unknown trailing fields.
- **WS/HTTP protocol hardening:** Shared RFC 6455 frame assembly validates fragmented text UTF-8 (close 1007), enforces fragment ordering and size across idle and active turns, applies ping/pong deadlines during active turns, tracks activity only on complete frames so trickled bytes cannot pin a worker, and closes unsupported binary frames with 1003; HTTP request heads/bodies now use absolute deadlines, HTTP/1.0 connections never use chunked keep-alive, no-body statuses never emit a body, `std.enc.push_percent_decode_lossy` replaces custom gRPC percent decoding, and `std.json.Writer` builds synthetic Connect end-stream errors.
- **Verification model cleanup:** Removed dead flag-only model invariants/actions in ResponseStream, MuxHost, HeldRunPool, and AcpUsageTracker models; added crash-leak, future-timestamp, expired-entry, duplicate-terminal, and reset-emitted mutation gates; shared CLI host display handles wildcard/IPv6 binds.
- **CLI/config helper consolidation:** Shared trimmed-optional and bounded-integer validation helpers across auth/config/CLI, reused ACP login profile args and AGY layout helpers, and built auth status JSON/text from one report.
- **ACP typed wire & usage semantics:** Adopted `Blood-Libs/acp` v0.2.0 typed wire encoders for ACP client requests, notifications, and permission responses (retaining tolerant custom decoders), reset `AcpUsageTracker.last_used` on zero `used` reports, aligned `ResponseStreamModel` with empty-payload tool-call sequence counts, and hardened `normalize_turn_usage` overflow-safe property and boundary checks.

### Fixed
- **Cursor empty responses:** Preserved `TextDelta`/`ThinkingDelta` frames when Cursor includes the new `InteractionUpdate` timestamp field or trailing unknown top-level protobuf fields, and hardened unknown scalar fields in `ExecServerMessage`.

## [0.4.0] - 2027-01-01

### Added
- **Wave 5 — 4-Package Pure Workspace, Official & BloodPkg Adoptions, Full Decomposition & >50% LOC Compression:**
  - Extracted two reusable, zero-capability (`caps: []`) Blood `0.0.28` workspace packages: `pkg/connect-rpc` (`connect_rpc`: 5-byte streaming envelope codec, gzip/image sniff, `FrameBuffer`, `EndStreamError` protobuf decoder) and `pkg/openai-responses` (`openai_responses`: OpenAI Responses API parser with `pkg/pdf`, `ResponseStreamBuilder`, SSE serializer), enforced via `bandage.toml` `[[boundary]]` rules and root `.bloodpkg.json`.
  - Adopted official Blood `0.0.28` stdlib/packages: `pkg/pool` (`KeyedPool<str, http.H2Socket>` replacing custom linear `H2ConnPool`), `std.cli` (`@derive(cli.Command)` declarative CLI & auto-generated `--help` in `pkg/bloodgate/cli.blood`), `pkg/ratelimit` (`AtomicLimiter` opt-in inbound rate limiting via `--rate-limit-rps` / `--rate-limit-burst` / `BLOODGATE_RATE_LIMIT_RPS` / `config.json` returning HTTP `429` + `Retry-After`), and `pkg/otel` + `pkg/otel.http` (opt-in OTLP/HTTP trace span export via `--otel-endpoint` / `OTEL_EXPORTER_OTLP_ENDPOINT` / `config.json`).
  - Adopted vetted `mark: ok` BloodPkg community libraries (all `caps: []`): `AnonJon/blood-jsonc` (`v0.1.0`) replacing hand-rolled JSONC editing in `setup.blood`, `Blood-Libs/acp` (`v0.2.0`) `LineFramer` + NDJSON/error primitives across ACP framing, and `thevilledev/blood-incantation#pkg/bpe` (`v0.3.0`) for BPE fallback token estimation when ACP backends omit usage.
  - Decomposed and compressed all source and mock test modules across the `91`-file workspace from `40.2k` LOC down to **`19.3k` LOC** (**every file ≤ 537 LOC**), unifying direct/mux ACP pipelines and burning down all Bandage findings to **0 errors, 0 warnings, 0 suggestions, 0.0% duplication** (complexity ≤ 35) and **0 `blood lint --dead` findings**.
  - Verified full gate: `104` tests (`32` pure VM tests + `72` native tests including `23` `@tag("slow")` E2E suites), `--guard`/`--asan`/`--tsan` sanitizers, `blood profile --alloc --heap-live` (**0B leaked at exit**), `blood bench` (1.93 ns `AcpUsageTracker`, 13.41 ns `FrameBuffer`), and offline bubblewrap OpenCode Code Mode round-trip.
- **Wave 4 — End-to-End Distributed Tracing & Custom Backend Diagnostics:**
  - Pure zero-capability W3C Trace Context Level 1 (`traceparent`) + `x-request-id` correlation module (`pkg/bloodgate-core/tracing.blood`) built directly on `std.log.SpanContext`, `std.log.TraceId`, and `std.log.SpanId`.
  - End-to-end `traceparent` and `x-request-id` propagation across inbound HTTP/SSE/WebSocket requests and responses (including CORS `Access-Control-Allow-Headers` / `Access-Control-Expose-Headers`), structured `std.Log` events (`request_id`, `trace_id`, and `SpanContext`), loopback MCP bridge callbacks (`/_internal/mcp/*` and ACP `mcpServers[].headers`), ACP `session/prompt` `_meta`, and outbound Cursor HTTP/2 & unary Connect-RPC calls.
  - Per-backend health and usage diagnostics for `custom_acp_backends` in `GET /health` (`custom_backends` array), `bloodgate doctor` (binary path, version, args count, `auth_method`, usage mode), `GET /<slug>/v1/usage`, and `bloodgate usage --backend <slug>`.
  - Automated `Stdio.Capture` CLI `--help` drift-sync test verifying every `CliAction` subcommand and documented CLI flag stays aligned with `parse_cli`.
  - Refreshed `docs/assets/architecture.svg` (and Bloody docs copy) illustrating the Blood `0.0.28` two-package workspace, `AcpMuxHost`, `AcpIdlePool`, `AccountPoolState`, `config.json` (`custom_acp_backends`), service seams, tracing, and `/health` + `/metrics`.
- **Wave 3 — Verification, Performance & Structured Logging:**
  - Adopted official `pkg/log` (`log.Stderr` + `log.Ring`) with `BLOODGATE_LOG_FORMAT` (`text | pretty | json | auto`) and `@inline`/`@cold` fast-path gating.
  - Added lock-free `std.sync.CachePadded` `GatewayAtomics` counters and snapshot `Shared<ProxyConfig>` / `std.sys.Env.Snapshot` hot-path reads.
  - Added `blood bench` microbenchmarks (`pkg/bloodgate-core/bench.blood`, `pkg/bloodgate/bench.blood`) and `blood profile --prove` / allocation profiling gates.
  - Expanded formal `pkg/verify` property-based and state-machine suites (`protocol_pbt_tests.blood`, `state_machine_verify_tests.blood`, `runtime_pbt_tests.blood`) and deterministic `Stdio.Capture` CLI tests (`cli_stdio_tests.blood`).
- **Wave 2 — Two-Package Workspace & Zero-Baseline Bandage:**
  - Split `bloodgate` into a 2-package Blood `0.0.28` workspace (`workspace.blood`): pure zero-capability `pkg/bloodgate-core` (`caps: []`, runnable on `BLOOD_TEST_VM=1`) and capability-isolated `pkg/bloodgate` runtime shell enforced by `bandage.toml` `[[boundary]]` rules.
  - Burned down the Bandage static analysis baseline to zero findings (`CC <= 35`, duplication `<= 2.0%`, `0` warnings/errors, `0` dead definitions).
  - Introduced app-level service/layer seams (`AuthStore`, `Upstream`, `AcpRuntime`) with deterministic in-memory `.Stub` layers for offline testing.
- **Wave 1 — Capability Pinning & Hardening:**
  - Upgraded Blood toolchain and official packages to `0.0.28` with explicit per-dependency `caps` pinning.
  - Hardened client- and upstream-keyed maps with `std.SecureMap` (runtime `SipKey` randomization), typed error enums (`AcpError`, `ConfigError`, `SetupError`, `AuthError`, `TransportError`, `FramingError`, `ParseRequestError`), `defer`/`errdefer` cleanup, scoped `std.mem.Arena` scratch regions, and `requires`/`ensures` contracts.
  - Added `ARCHITECTURE.md`, `ROADMAP.md`, and the Bloody documentation site under `docs/`.

### Changed
- Audited and synchronized CLI flags and environment variable documentation across `--help`, `README.md`, `skill.blood`, and Bloody docs (`--allow-insecure-local`, `--vscdb`, `BLOODGATE_CURSOR_VSCDB`, `BLOODGATE_LOG_FORMAT`, `CURSOR_*` overrides, and `BLOODGATE_SKILL_MD`).

## [0.3.4] - 2026-12-29

### Added
- Linear ACP session and cache leases (`AcpSessionLease`, `AcpCacheLease`) and formal `pkg/verify` verification suites.
- BloodPkg badge and package metadata.

### Changed
- Upgraded Blood toolchain and packages to `0.0.26` and eliminated all `blood lint` suppressions.

## [0.3.3] - 2026-12-28

### Added
- Official Blood `0.0.25` package adoptions: `pkg/http`, `pkg/cache`, `pkg/metrics`, and `pkg/jsonrpc`.

### Fixed
- OpenCode Code Mode continuations and ACP conversation history reuse across tool-call turns.

## [0.3.2] - 2026-12-27

### Added
- Expanded `/health`, `/metrics`, and `bloodgate doctor` runtime stats (including `acp_mux_*` counters and daemon version-drift warning).

### Fixed
- Eliminated loopback MCP 503 worker starvation under concurrent multiplexed sessions.
- Hardened `AcpMuxHost` and `HeldRunPool` lifecycle cleanup and upgraded Blood toolchain to `0.0.24`.

## [0.3.1] - 2026-12-26

### Added
- Shared multiplexed Antigravity ACP host (`AcpMuxHost`) hosting concurrent sessions in one persistent `agy` process (`--no-acp-multiplex` to opt out).
- Raised default ACP idle/stream timeouts and pinned Linux `x86_64` release runner to `ubuntu-24.04`.

## [0.3.0] - 2026-12-26

### Added
- Multi-account Cursor pool routing (`sticky`, `round-robin`, `fill-first`), windowed quota cooldown failover, WebSocket `1012` rotation, and `bloodgate login --import-cursor` (`state.vscdb` via `pkg/bsqlite`).
- Declarative `~/.config/bloodgate/config.json` and `custom_acp_backends` registry (`AcpBackendSpec`).
- Cross-restart ACP response/transcript disk persistence (`acp-resp-*.json`).
- Prometheus `GET /metrics`, `bloodgate doctor`, `bloodgate bench`, `x-request-id` correlation, and structured `log_event`.
- Split ACP TTFT vs. stream-idle timeouts, coalesced chunked keep-alive SSE, configurable `--acp-max-idle`, and `session/close` warm child recycling.

### Changed
- Decomposed `server.blood` and `run_manager.blood` along clean layer boundaries and gated zero high-signal `blood lint` findings in CI.

## [0.2.4] - 2026-12-26

### Added
- Graceful `SIGINT`/`SIGTERM` shutdown draining, expanded observability, and ACP parity improvements on Blood `0.0.23`.

## [0.2.3] - 2026-12-25

### Fixed
- Full conformance, security, and performance hardening pass across HTTP, SSE, WebSocket, and ACP transports.

## [0.2.2] - 2026-12-25

### Fixed
- Isolated parallel subagent sessions across ACP and Cursor via `x-opencode-session-id` preference over shared `prompt_cache_key`.

## [0.2.1] - 2026-12-24

### Added
- Dedicated loopback MCP HTTP listener/worker pool, isolated `agy --gemini-dir` sandboxing, ACP `session/resume`, and 15 s SSE `: keepalive` heartbeats.

## [0.2.0] - 2026-12-24

### Added
- Multi-backend ACP support (`antigravity`, `cursor-acp`, `grok`) alongside native Cursor HTTP/2 with per-backend lazy endpoints (`/<backend>/v1`).
- Accurate ACP per-step token usage delta tracking and updated architecture/flow diagrams.

## [0.1.2] - 2026-12-24

### Changed
- Upgraded Blood toolchain to `0.0.22` and added Apache-2.0 `LICENSE`.

## [0.1.1] - 2026-12-24

### Added
- Normalized token usage accounting, private (`0600`) atomic disk session cache, and HTTP/2 connection pooling (`H2ConnPool`).

## [0.1.0] - 2026-12-24

### Added
- Initial pure-Blood OpenAI Responses API gateway for Cursor (`api2.cursor.sh` / `agentn.*.cursor.sh` bidirectional HTTP/2 Connect-RPC) with OpenCode V2 autodiscovery (`/models`, `/model/info`), held-run tool continuations, standalone auth/usage CLI, and `bloodgate skill install`.