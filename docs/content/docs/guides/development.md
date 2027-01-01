---
title: Development & Testing
description: Build bloodgate with Blood 0.0.30, run fast and E2E test suites, check lint and Bandage gates, and run benchmarks.
icon: code
---

`bloodgate` pins **Blood `0.0.30`** in `workspace.blood` (`pkg/connect-rpc`, `pkg/openai-responses`, `pkg/bloodgate-core` [all `caps: []`] + `pkg/bloodgate`) and builds natively with zero external C dependencies.

## Build & Verification Loop

```sh
# Fetch locked official .Blood dependencies
blood pkg fetch

# Fast compile + type + capability check across the 4-package workspace
blood check --all-errors

# Zero-suppression lint & dead-code check
blood lint --dead

# Run all 44 pure core tests on the Blood VM (zero OS caps)
BLOOD_TEST_VM=1 blood test pkg/connect-rpc pkg/openai-responses pkg/bloodgate-core

# Run all 73 native runtime, service-layer, CLI & loopback E2E tests
blood test pkg/bloodgate

# Native microbenchmarks & profiling
blood bench pkg/bloodgate-core --samples 3 --warmup-ms 10 --min-ms 10
blood bench pkg/bloodgate -k bench_http_codec --samples 3 --warmup-ms 10 --min-ms 10
blood profile pkg/bloodgate-core --prove
blood profile bloodgate.main --alloc --heap-live --runs 2 --warmup 1 --no-checksum -- --version

# Fast dev build smoke test
blood build --dev pkg/bloodgate -o /tmp/opencode/bloodgate-dev
/tmp/opencode/bloodgate-dev --version
/tmp/opencode/bloodgate-dev --help

# Optimized release binary
blood build pkg/bloodgate -o bloodgate
```

### Targeted Test Runs

Use Blood's cohort filters while iterating:

```sh
# Skip slow loopback E2E tests
blood test --skip-tag slow

# Run only formal pkg/verify property & state-machine suites
BLOOD_TEST_VM=1 blood test pkg/connect-rpc pkg/openai-responses pkg/bloodgate-core/protocol_pbt_tests.blood pkg/bloodgate-core/state_machine_verify_tests.blood
blood test pkg/bloodgate/runtime_pbt_tests.blood pkg/bloodgate/state_machine_verify_tests.blood

# Seeded PBT sweep and raw-tape fuzz lane (pure VM)
BLOOD_TEST_VM=1 blood test --seeds 0:16 -k pbt pkg/connect-rpc pkg/openai-responses pkg/bloodgate-core
BLOOD_TEST_VM=1 blood test --engine vm --fuzz 2s -k "fuzz:" pkg/connect-rpc pkg/openai-responses pkg/bloodgate-core

# Re-run only previously failing tests
blood test --failed
```

## Static Analysis (`bandage`)

`bandage.toml` enforces security, boundary, duplication, and complexity gates (`new-access = "error"`, `complexity.max = 35`, `duplication.threshold = 2.0`) with zero baseline findings in CI:

```sh
bandage --fail-on warn
bandage complexity --fail-on warn
bandage arch
```

## Benchmarks

Run the reproducible in-process zero-latency mock benchmark (`bench.blood`):

```sh
bloodgate bench --requests 100
bloodgate bench --requests 200 --json
```

Reference baseline (`bloodgate bench --requests 100`, Linux x86\_64):

- **Cold start:** `~0.9 ms` to first `/health` 200 OK
- **RSS:** `~10 MB` in-process (gateway + mock HTTP/2 upstream)

| Workload | p50 (ms) | p99 (ms) | req/s |
| --- | ---: | ---: | ---: |
| `GET /health` (keep-alive) | `0.01` | `0.02` | `~55,000` |
| `POST /cursor/v1/responses` (JSON, pooled H2) | `0.08` | `0.18` | `~10,700` |
| `POST /cursor/v1/responses` (chunked SSE, pooled H2) | `0.13` | `0.20` | `~7,400` |

## OpenCode Code Mode Loopback Fixture

To verify OpenCode `2.6.7` + Linux `bubblewrap` Code Mode continuations end-to-end against a local build:

```sh
blood build pkg/bloodgate -o ./bloodgate
python3 scripts/test_opencode_code_mode.py --bloodgate ./bloodgate
```

## Documentation Site (Bloody)

This site lives in `docs/` and builds with [Bloody](https://bloodydocs.com):

```sh
cd docs
bloody dev            # live preview at http://localhost:3000
bloody check --strict # validate links, frontmatter, icons, and directives
bloody build          # output static site to docs/out/
```