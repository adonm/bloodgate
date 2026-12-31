---
title: CLI & Account Management
description: Authenticate Cursor and ACP backends, manage multi-account routing, check live usage, and run diagnostics.
icon: terminal
---

`bloodgate` maintains a standalone multi-account Cursor credential store at `~/.config/bloodgate/auth.json` (`0600`, respecting `$XDG_CONFIG_HOME` and `$BLOODGATE_AUTH_FILE`) and delegates ACP backend login to each official CLI (`agy`, `cursor-agent`, `grok`).

## Command Reference

| Command | Description |
| --- | --- |
| `bloodgate [serve] [OPTIONS]` | Start the local HTTP/1.1 + SSE + WebSocket gateway |
| `bloodgate setup opencode [OPTIONS]` | Add/update per-backend providers in `opencode.jsonc` (`--backends`, `--config`, `--format`, `--print`) |
| `bloodgate login [--account NAME] [--no-open]` | Browser OAuth PKCE sign-in to Cursor |
| `bloodgate login [--account NAME] --api-key <KEY\|->` | Save a Cursor API key (`-` reads from stdin) |
| `bloodgate login --import-cursor [--account NAME] [--vscdb PATH]` | Import Cursor Desktop OAuth tokens natively from `state.vscdb` |
| `bloodgate login --backend <antigravity\|cursor-acp\|grok>` | Official CLI sign-in (`agy acp --login`, `cursor-agent login`, `grok login`) |
| `bloodgate auth status [--json]` | Show active Cursor credential source and saved accounts (never prints tokens) |
| `bloodgate auth use <NAME>` | Switch active Cursor account (running daemon hot-reloads automatically) |
| `bloodgate auth logout [<NAME>]` | Remove a saved Cursor account (defaults to active) |
| `bloodgate usage [--backend NAME] [--json]` | Fetch live quota / allowance for `cursor`, `antigravity`, `cursor-acp`, `grok`, or a `custom_acp_backends` slug |
| `bloodgate doctor [--json]` | Check daemon `/health`, CLI versions, custom ACP backends, auth expiry, isolated `--gemini-dir`, and cache dir |
| `bloodgate bench [--requests N] [--json]` | Run reproducible in-process mock benchmark (`p50`/`p99`, `req/s`, cold start, RSS) |
| `bloodgate skill install [--dir PATH]` | Install or update the `bloodgate` agent skill (`SKILL.md`, rendered from `BLOODGATE_SKILL_MD`) |
| `bloodgate --spike [--backend NAME]` | Run live backend smoke test (`cursor`, `antigravity`, `cursor-acp`, `grok`, or custom slug) and exit |

## Multi-Account Cursor Workflows

```sh
# Sign in to multiple named accounts
bloodgate login --account personal
bloodgate login --account work --no-open
bloodgate login --import-cursor --account desktop
printf '%s' "$CURSOR_API_KEY" | bloodgate login --account ci --api-key -

# Inspect saved accounts and switch the active one (no daemon restart required)
bloodgate auth status
bloodgate auth use work
bloodgate auth logout old-account
```

A running `bloodgate` daemon watches `~/.config/bloodgate/auth.json` and hot-reloads the active account on the next request.

### Multi-Account Pool Routing

Pass `--account-routing` (or set `BLOODGATE_ACCOUNT_ROUTING` / `account_routing` in `config.json`) to distribute requests across all saved Cursor accounts with automatic windowed quota cooldown failover:

- `sticky` *(default)* — Stay on the active account until rate-limited or quota-exhausted, then fail over.
- `round-robin` — Rotate across healthy accounts per new run.
- `fill-first` — Prefer the highest-priority healthy account before spilling over.

When rotating accounts during a WebSocket session, `bloodgate` sends WebSocket close code `1012` so clients reconnect cleanly.

### Cursor Credential Resolution Order

1. `--auth-file <path>` (`BLOODGATE_AUTH_FILE`)
2. `--account <name>` (`BLOODGATE_ACCOUNT`) in `~/.config/bloodgate/auth.json`
3. `CURSOR_ACCESS_TOKEN`, `CURSOR_API_KEY`, or `OPENCODE_AUTH_CONTENT` (`crsr_` / `grok_` keys exchanged automatically)
4. Active account in `~/.config/bloodgate/auth.json`
5. Fallback stores if no bloodgate account is saved: `~/.local/share/opencode/opencode.db`, `~/.local/share/opencode/auth.json`, `~/.config/cursor/auth.json`

OAuth tokens renew automatically via `POST /oauth/token` under a serialized mutex and persist atomically (`0600`) back to `~/.config/bloodgate/auth.json`. `cursor-acp` inherits the resolved Cursor token via `CURSOR_AUTH_TOKEN` when present; `grok` is strictly isolated from Cursor tokens.

## Usage, Health & Diagnostics

```sh
bloodgate usage                        # Cursor live allowance
bloodgate usage --backend antigravity
bloodgate usage --backend grok --json
bloodgate usage --backend my-agent     # Diagnostics for a custom_acp_backends entry
bloodgate doctor                       # Daemon health, CLI versions, custom backends, auth expiry, sandbox profile
bloodgate doctor --json
```