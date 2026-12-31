---
title: Custom ACP Backends
description: Register any ACP-compliant CLI agent declaratively in ~/.config/bloodgate/config.json.
icon: folder
---

In addition to the four built-in backends (`cursor`, `antigravity`, `cursor-acp`, `grok`), `bloodgate` supports user-defined ACP-compliant CLIs via the optional declarative config file (`~/.config/bloodgate/config.json`, or `--config-file <PATH>` / `BLOODGATE_CONFIG_FILE`).

## Config Precedence

Settings are layered in increasing order of priority:

1. Built-in defaults
2. Declarative `~/.config/bloodgate/config.json`
3. Environment variables (`BLOODGATE_*`, `CURSOR_*`)
4. CLI flags (`--port`, `--acp-workers`, etc.)

## Registering `custom_acp_backends`

Each entry in `custom_acp_backends` defines an `AcpBackendSpec` mounted automatically at `/<slug>/v1/*`:

```json
{
  "host": "127.0.0.1",
  "port": 8787,
  "account_routing": "sticky",
  "backends": {
    "cursor": true,
    "antigravity": true,
    "cursor-acp": true,
    "grok": true
  },
  "custom_acp_backends": [
    {
      "slug": "my-agent",
      "display_name": "My ACP Agent",
      "binary": "/usr/local/bin/my-agent",
      "args": ["acp", "--stdio"],
      "auth_method": "oauth",
      "enabled": true
    }
  ]
}
```

### Field Reference

| Field | Required | Default | Rules & Behavior |
| --- | --- | --- | --- |
| `slug` | Yes | — | Lowercase ASCII `[a-z0-9-_]`, 1–32 chars; cannot collide with built-in slugs (`cursor`, `antigravity`, `cursor-acp`, `grok`) or reserved paths (`health`, `metrics`, `v1`, `_internal`). Mounts at `/<slug>/v1`. |
| `binary` | Yes | — | Path or binary name resolved via `PATH`. |
| `display_name` | No | `slug` | Human-readable display label shown in discovery metadata. |
| `args` | No | `["acp"]` | Command-line arguments passed when spawning the ACP child process. |
| `auth_method` | No | *(none)* | Optional ACP `authenticate` method string advertised during handshake. |
| `enabled` | No | `true` | Set `false` to keep the definition in `config.json` without mounting its routes. |

Up to `64` custom ACP backends may be registered. Re-declaring the same `slug` later in the array replaces the earlier entry.

## Wiring into OpenCode V2

Point an OpenCode V2 provider at `http://127.0.0.1:8787/<slug>/v1`:

```jsonc
{
  "providers": {
    "bloodgate-my-agent": {
      "name": "Bloodgate (My ACP Agent)",
      "package": "@opencode/ai/providers/openai-compatible/responses",
      "settings": {
        "baseURL": "http://127.0.0.1:8787/my-agent/v1",
        "apiKey": "bloodgate-local"
      },
      "discovery": {
        "format": "openrouter"
      }
    }
  }
}
```

Custom ACP backends share the warm `AcpIdlePool`, dedicated loopback HTTP MCP listener/worker pool, held-run tool continuation, W3C `traceparent` / `x-request-id` propagation, and `acp-resp-*.json` disk persistence automatically.

## Health & Usage Diagnostics

Configured `custom_acp_backends` are diagnosed across both the daemon HTTP surface and the CLI:

- **`GET /health`:** Includes a `custom_backends` array listing every configured custom backend with `slug`, `display_name`, `enabled`, `ready`, `status` (`"ok" | "missing_binary" | "disabled"`), `binary`, `resolved_binary`, `auth_method`, and `endpoint` (zero child spawns).
- **`bloodgate doctor [--json]`:** Probes each enabled custom backend binary via `AcpRuntime`, reporting resolved binary path, version, configured `args` count, `auth_method`, and `usage=per-turn`.
- **`GET /<slug>/v1/usage` & `bloodgate usage --backend <slug> [--json]`:** Return structured health and usage metadata for the custom backend (noting that custom ACP backends report per-turn token usage on responses rather than exposing a provider quota API).