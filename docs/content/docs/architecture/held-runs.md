---
title: Held Runs & Token Accounting
description: How bloodgate suspends live Cursor H2 streams and ACP MCP calls across tool loops, persists state across restarts, and normalizes token usage.
icon: shield
---

OpenAI Responses clients expect every tool call to return a completed (or tool-paused) response, execute tools locally, and then submit `function_call_output` in a follow-up request referencing `previous_response_id` (or replaying full history with `store: false`). Upstream agent runtimes instead keep a single long-lived turn open while waiting for tool results. `bloodgate` bridges this impedance mismatch with **Held Runs**.

![bloodgate Held-Run Tool Continuation and Token Accounting Flow](/bloodgate/assets/held-run-flow.svg)

## Continuation Lifecycle (`held_runs.blood`)

1. **Tool call pause:** When a backend emits one or more tool calls:
   - **Cursor (`cursor`):** Parks the live HTTP/2 Connect-RPC stream inside `HeldRunPool` and keeps it alive with **3 s exec heartbeats** while preserving in-memory KV blobs (`blobs.blood`).
   - **ACP (`antigravity`, `cursor-acp`, `grok`, custom):** Suspends the inbound loopback HTTP MCP `POST /_internal/mcp/<id>` `tools/call` handler on its dedicated MCP worker pool while emitting **15 s SSE `: keepalive`** comments on the client stream if needed. Native mutating ACP tools are denied so execution always stays in the client.
2. **Client tool execution & resume:** When the client sends `function_call_output` with `previous_response_id` (or matching `store: false` history), `bloodgate` looks up the parked run, feeds tool outputs (and any synthetic user context appended alongside them) back into the suspended H2 stream or MCP waiter, and streams the next step.
3. **Concurrency & error contracts:**
   - Duplicate submissions for an already-resumed continuation return **`409 continuation_already_submitted`**.
   - If a held run was evicted and the follow-up lacks replayable history, `bloodgate` returns **`previous_response_not_found`** so the client can retry cleanly with full conversation history and tool results.
   - `bloodgate_turn_events_total` counts continuation resumes, misses, duplicate submissions, held-run evictions, and stream outcomes by backend; `bloodgate_continuation_wait_milliseconds` tracks pause-to-resume wall time.

## OpenCode Code Mode Continuations

OpenCode V2 Code Mode frequently sends `store: false` requests and resumes immediately upon receiving `response.completed`:

- A paused response becomes resumable as soon as the client receives `response.completed`, including under `store: false`.
- **Cursor:** Forwards declared tools and returns an upstream tool error whenever a native Cursor operation has no matching declared client tool.
- **ACP:** Verifies the transcript prefix (including in-place history edits via `history_fingerprint`) before reusing a warm session; if history was rewritten or diverged, `bloodgate` replays the updated history into a fresh ACP session automatically.
- Read-only / subagent isolation (`x-opencode-session-id` overriding shared `prompt_cache_key`) prevents subagents from clobbering the parent session's sticky checkpoint or warm child lease.

## Cross-Restart Persistence (`cache_store.blood`)

- Completed Cursor conversation state and KV blobs persist asynchronously as `0600` atomic gzip-compressed protobuf files (`.pb.gz`) under `~/.cache/bloodgate/sessions/`.
- ACP session IDs and transcripts persist atomically as `0600` `acp-resp-*.json` files in the same directory.
- On idle eviction or daemon restart, `bloodgate` lazily hydrates cached state from disk (24 h TTL with periodic disk GC and O(N log N) LRU+TTL memory eviction) and issues Antigravity `session/resume` or transcript replay seamlessly.

## Token Accounting & Normalization

- **Cursor:** Decodes `Checkpoint` field `#5` (`ConversationTokenDetails`) directly from upstream protobuf frames, normalizing multi-step `TurnEnded` and `StepPaused` occupancy accurately.
- **ACP (`AcpUsageTracker`):** Diffs cumulative `_meta.antigravity.turnUsage` / `result.usage` against per-step `usage_update.used` and deduplicates un-coalesced parallel tool pauses so `cached_tokens` never clamps `input_tokens` to `0` or double-counts output/reasoning tokens.