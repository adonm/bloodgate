---
title: OpenCode V2 Setup
description: Configure OpenCode V2 per-backend providers with zero plugins, OpenRouter or LiteLLM discovery, and Code Mode continuations.
icon: globe
---

`bloodgate` integrates with [OpenCode V2](https://opencode.ai) using standard OpenAI Responses providers and built-in model autodiscovery — no custom OpenCode plugin is required.

## Automatic Setup

Run `bloodgate setup opencode` to generate or update per-backend provider blocks in `~/.config/opencode/opencode.jsonc`. Existing comments, plugins, MCP servers, and non-bloodgate providers are preserved safely:

```sh
bloodgate setup opencode                           # auto-detect available backends
bloodgate setup opencode --backends cursor,antigravity
bloodgate setup opencode --backends all            # configure all 4 built-in backends
bloodgate setup opencode --format litellm          # use /<backend>/v1/model/info discovery
bloodgate setup opencode --config ./opencode.jsonc # custom config path
bloodgate setup opencode --print                   # preview merged config without writing
```

## Manual `opencode.jsonc`

You can also add provider entries manually (matching `examples/opencode.jsonc`):

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "providers": {
    "bloodgate-cursor": {
      "name": "Bloodgate (Cursor)",
      "package": "@opencode/ai/providers/openai-compatible/responses",
      "settings": {
        "baseURL": "http://127.0.0.1:8787/cursor/v1",
        "apiKey": "bloodgate-local"
      },
      "discovery": {
        "format": "openrouter"
      }
    },
    "bloodgate-antigravity": {
      "name": "Bloodgate (Antigravity)",
      "package": "@opencode/ai/providers/openai-compatible/responses",
      "settings": {
        "baseURL": "http://127.0.0.1:8787/antigravity/v1",
        "apiKey": "bloodgate-local"
      },
      "discovery": {
        "format": "openrouter"
      }
    }
  }
}
```

:::tip[OpenRouter vs LiteLLM discovery]
Every `/<backend>/v1` prefix serves both OpenRouter-compatible `/models` (`"format": "openrouter"`, default) and LiteLLM-compatible `/model/info` (`"format": "litellm"`), including context/output windows, modalities, tool support, pricing, and `reasoning.supported_efforts`.
:::

## Selecting Models & Effort Tiers

Select any discovered model in `/models`, or target a backend, model, and reasoning effort directly from the CLI:

```sh
opencode run --model bloodgate-cursor/gemini-4-neon#high "Summarize this repo"
opencode run --model bloodgate-antigravity/gemini-4-neon#high "Summarize this repo"
opencode run --model bloodgate-antigravity/claude-opus-5-5 "Review this diff"
opencode run --model bloodgate-grok/grok-4.7 "Explain this stack trace"
```

Unsuffixed model IDs default to the largest context tier (`1M` or `500K`), while smaller base windows (`-300k`, `-272k`, `-256k`, `-200k`) and speed lanes (`-fast`) remain directly selectable. See [Backends & Routing](../architecture/backends.md#model-tiers-autodiscovery) for the full ID matrix.

## OpenCode Code Mode & Subagents

`bloodgate` supports OpenCode V2 Code Mode and concurrent subagent sessions out of the box:

- **Immediate `store: false` continuation:** Paused tool-call responses can be resumed as soon as `response.completed` arrives, even when `store: false` is set.
- **Subagent session isolation:** OpenCode's `x-opencode-session-id` header overrides shared `prompt_cache_key` routing so subagents receive isolated warm ACP leases without clobbering the parent session's checkpoint.
- **History rewrite detection:** For ACP backends, `bloodgate` verifies the transcript prefix (`history_fingerprint`) before reusing a warm session and replays edited histories cleanly into a fresh session.

## Installing the Agent Skill

Install the bundled `SKILL.md` so OpenCode agents know how to check auth status, inspect live usage, switch Cursor accounts, and run diagnostics:

```sh
bloodgate skill install
bloodgate skill install --dir ~/.agents/skills
```