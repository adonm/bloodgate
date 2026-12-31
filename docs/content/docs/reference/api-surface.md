---
title: API Surface
description: Complete HTTP/1.1, SSE, WebSocket, and Prometheus endpoint reference for bloodgate.
icon: terminal
---

Every built-in (`cursor`, `antigravity`, `cursor-acp`, `grok`) and custom ACP backend is mounted on its own isolated `/<backend>/v1` prefix and lazy-loaded only when requested.

## Daemon Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Daemon status, version, active `backends`, per-backend `endpoints` map, configured `custom_backends` diagnostics, and live `runtime` pool/cache stats (spawns zero children) |
| `GET` | `/metrics` | Prometheus exposition format (`bloodgate_requests_total`, `bloodgate_ttft_milliseconds`, `bloodgate_turn_events_total`, `bloodgate_continuation_wait_milliseconds`, `bloodgate_account_failovers_total`, pool/cache gauges) |

## Per-Backend OpenAI Responses Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/<backend>/v1/models` | OpenAI / OpenRouter model catalog with clean unprefixed model IDs, context/output limits, modalities, pricing, and `reasoning.supported_efforts` |
| `GET` | `/<backend>/v1/models/<id>` | Retrieve a single published model object by ID |
| `GET` | `/<backend>/v1/model/info` | LiteLLM-compatible model metadata catalog for `<backend>` |
| `POST` | `/<backend>/v1/responses` | OpenAI Responses API (`stream: true` chunked SSE or `stream: false` JSON) |
| `GET` | `/<backend>/v1/responses` | RFC 6455 Responses WebSocket channel (`OpenAI-Beta: responses_websockets=2026-02-06`) with incremental `previous_response_id` continuation and live mid-stream interrupt |
| `GET` | `/<backend>/v1/responses/<id>` | Retrieve a backend-scoped stored response object by ID |
| `GET` | `/<backend>/v1/responses/<id>/input_items` | List stored input items for `<id>` |
| `POST` | `/<backend>/v1/responses/<id>/cancel` | Abort an active held run for `<id>` |
| `DELETE` | `/<backend>/v1/responses/<id>` | Delete a backend-scoped stored response and abort any active held run |
| `GET` | `/<backend>/v1/usage` | Live backend quota / allowance snapshot (15 s TTL cache), or structured health/usage diagnostics for configured `custom_acp_backends` |

:::tip[No unprefixed `/v1` route]
Requests to `/v1/*` without a backend prefix return `404` intentionally so OpenCode providers stay strictly isolated per backend.
:::

## Distributed Tracing & Correlation Headers

Every inbound HTTP, SSE, WebSocket upgrade, and loopback MCP request resolves `x-request-id` and W3C Trace Context Level 1 `traceparent` (`00-<32hex>-<16hex>-<2hex>`):

- **Response echo:** `X-Request-Id` and `traceparent` (preserving inbound `trace-id` with a fresh local child `span-id`, or minting a new valid W3C root span when absent/malformed) are echoed on JSON, SSE, error, CORS preflight, and WebSocket `101` responses.
- **Structured logs:** `std.Log` events attach `request_id`, `trace_id`, and native `std.log.SpanContext` (rendered in `text`, `pretty`, and `json` formats via `pkg/log`).
- **Upstream & MCP propagation:** Outbound Cursor HTTP/2 Run streams and unary Connect-RPC calls forward `x-request-id` and a child `traceparent`; ACP `session/new` / `session/resume` include `mcpServers[].headers` and `session/prompt` attaches `_meta` trace fields; loopback `/_internal/mcp/*` callbacks correlate against the parent turn's trace context.

## Continuation Error Semantics

- **Duplicate continuation:** Recent duplicate tool-result submissions return **`409 continuation_already_submitted`**.
- **Missing or evicted run:** If a held run is gone and the follow-up lacks replayable history, the gateway returns **`previous_response_not_found`** so clients can retry with the full conversation and tool results.
- **Content refusal / non-retryable errors:** Mapped cleanly with `x-should-retry: false` where appropriate.
- **Account failover on WebSocket:** Returns close code `1012` when rotating Cursor accounts.

## Key Prometheus Metrics

| Metric | Meaning |
| --- | --- |
| `bloodgate_turn_events_total` | Counts continuation resumes, misses, duplicate submissions, held-run evictions, and stream outcomes by backend |
| `bloodgate_continuation_wait_milliseconds` | Measures time from parking a held run to accepting tool results (including client tool execution) |
| `bloodgate_ttft_milliseconds` | Time-to-first-token histogram per backend |
| `bloodgate_requests_total` | Total gateway requests by route/backend/status |
| `bloodgate_account_failovers_total` | Cursor multi-account cooldown failovers |