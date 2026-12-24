---
name: bloodgate
description: Authenticate Cursor accounts, switch active sessions, check live plan usage and 7-day spend, and manage the local bloodgate OpenAI Responses API gateway via the bloodgate CLI. Use when asked to log in to bloodgate, switch bloodgate accounts, check Cursor usage/allowance via bloodgate, or troubleshoot the bloodgate daemon.
---

# bloodgate

`bloodgate` is a standalone local OpenAI Responses API gateway (`http://127.0.0.1:8787/v1`) with its own multi-account credential store (`~/.config/bloodgate/auth.json`, respecting `$XDG_CONFIG_HOME` / `$BLOODGATE_AUTH_FILE`). It works independently of OpenCode.

## Common CLI workflows

### Check auth status & saved accounts

```sh
bloodgate auth status
bloodgate auth status --json
```

Shows the active account, credential source, and all saved accounts (type, `sub`, expiry) without exposing tokens.

### Sign in (browser OAuth or API key)

Browser OAuth PKCE login (prints a Cursor login URL and polls until approved):

```sh
bloodgate login
bloodgate login --account work
bloodgate login --account florian --no-open
```

When running headless or from an agent shell, pass `--no-open`, surface the `https://cursor.com/loginDeepControl?...` URL to the user so they can approve sign-in in their browser, and wait for the command to finish saving the session.

API key login (read from stdin with `--api-key -` to keep the key out of shell history):

```sh
printf '%s' "$CURSOR_API_KEY" | bloodgate login --account work --api-key -
```

### Switch or remove accounts

```sh
bloodgate auth use florian
bloodgate auth logout work
```

A running `bloodgate` daemon watches `~/.config/bloodgate/auth.json` and hot-reloads the active account on the next request—no restart needed.

### Check live Cursor allowance & 7-day spend

Works directly against Cursor's dashboard RPCs even when the gateway daemon is stopped:

```sh
bloodgate usage
bloodgate usage --json
bloodgate usage --account florian
```

### Run or check the local gateway

```sh
bloodgate --host 127.0.0.1 --port 8787
curl -sf http://127.0.0.1:8787/health
```

If running via `systemd --user` on Linux:

```sh
systemctl --user status bloodgate.service --no-pager
systemctl --user restart bloodgate.service
```
