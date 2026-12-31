---
name: bloodgate
description: Authenticate Cursor, Antigravity, Cursor ACP, and Grok Build accounts, configure OpenCode V2 per-backend providers, check live quota/usage, and manage the local bloodgate OpenAI Responses API gateway via the bloodgate CLI. Use when asked to log in to bloodgate, switch bloodgate accounts, configure OpenCode for bloodgate, check usage/allowance, or troubleshoot the bloodgate daemon.
---

# bloodgate

`bloodgate` is a standalone local multi-backend OpenAI Responses API gateway (`http://127.0.0.1:8787/<backend>/v1`). Each backend has its own isolated endpoint and lazy-loads on first request (with automatic idle reaping of warm ACP child processes):

- `cursor` → `http://127.0.0.1:8787/cursor/v1` (native HTTP/2 Connect-RPC)
- `antigravity` → `http://127.0.0.1:8787/antigravity/v1` (official `agy acp` + MCP bridge)
- `cursor-acp` → `http://127.0.0.1:8787/cursor-acp/v1` (official `cursor-agent acp` + MCP bridge)
- `grok` → `http://127.0.0.1:8787/grok/v1` (official `grok agent stdio` + MCP bridge)

## Common CLI workflows

### Configure OpenCode V2 automatically

```sh
bloodgate setup opencode                           # auto-detect installed backends
bloodgate setup opencode --backends cursor,antigravity
bloodgate setup opencode --print                   # preview merged opencode.jsonc
```

### Check auth status & saved Cursor accounts

```sh
bloodgate auth status
bloodgate auth status --json
```

Shows the active Cursor account, credential source, and all saved accounts (type, `sub`, expiry) without exposing tokens.

### Sign in (Cursor, Antigravity, Cursor ACP, or Grok Build)

```sh
bloodgate login                                    # Cursor browser OAuth PKCE
bloodgate login --account work --no-open           # Headless Cursor login
bloodgate login --import-cursor [--account work]   # Import Cursor Desktop OAuth from state.vscdb
printf '%s' "$CURSOR_API_KEY" | bloodgate login --account ci --api-key -
bloodgate login --backend antigravity              # Official `agy acp --login`
bloodgate login --backend cursor-acp               # Official `cursor-agent login`
bloodgate login --backend grok                     # Official `grok login`
```

When running Cursor login headless or from an agent shell, pass `--no-open`, surface the `https://cursor.com/loginDeepControl?...` URL to the user so they can approve sign-in in their browser, and wait for the command to finish saving the session.

### Switch or remove Cursor accounts

```sh
bloodgate auth use work
bloodgate auth logout old-account
```

A running `bloodgate` daemon watches `~/.config/bloodgate/auth.json` and hot-reloads the active account on the next request—no restart needed.

### Check live quota / allowance

```sh
bloodgate usage
bloodgate usage --json
bloodgate usage --backend antigravity
bloodgate usage --backend grok --json
```

### Run, diagnose, benchmark, or smoke-test the local gateway

```sh
bloodgate --host 127.0.0.1 --port 8787               # optional: --account-routing sticky|round-robin|fill-first, --config-file PATH, --no-acp-multiplex
bloodgate skill install                            # install/update this SKILL.md
bloodgate doctor                                   # check daemon, CLIs, auth, isolated profile, cache
bloodgate bench --requests 100                     # in-process mock benchmark (p50/p99, req/s, RSS)
curl -sf http://127.0.0.1:8787/health
curl -sf http://127.0.0.1:8787/metrics             # Prometheus metrics
bloodgate --spike --backend cursor
bloodgate --spike --backend antigravity
```

If running via `systemd --user` on Linux:

```sh
systemctl --user status bloodgate.service --no-pager
systemctl --user restart bloodgate.service
```
