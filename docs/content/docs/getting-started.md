---
title: Getting Started
description: Install bloodgate, authenticate backends, start the local gateway, and connect OpenCode V2.
icon: rocket
---

Prebuilt release tarballs (binary + `LICENSE` + `SKILL.md`) are published for **Linux (`x86_64`, `arm64`)** and **macOS (`arm64`)** with SHA-256 verification, or you can build directly from source with **Blood `0.0.28`**.

## Install

### Via `curl`

```sh
curl -fsSL https://raw.githubusercontent.com/adonm/bloodgate/main/install.sh | sh
```

Pin a release tag or custom install directory:

```sh
curl -fsSL https://raw.githubusercontent.com/adonm/bloodgate/main/install.sh | sh -s -- --version v0.4.0 --dir ~/.local/bin
```

`install.sh` also installs `SKILL.md` to `~/.config/opencode/skills/bloodgate/SKILL.md` automatically (pass `--no-skill` to skip or `--skill-dir DIR` to customize).

### Via `mise`

```sh
mise use -g github:adonm/bloodgate
```

Or run once without installing globally:

```sh
mise x github:adonm/bloodgate -- bloodgate --port 8787
```

### From source (Blood `0.0.28`)

`workspace.blood` pins `toolchain: "0.0.28"`, so `blood` selects or downloads the matching compiler automatically:

```sh
git clone https://github.com/adonm/bloodgate.git
cd bloodgate
blood pkg fetch
blood check --all-errors
BLOOD_TEST_VM=1 blood test pkg/connect-rpc pkg/openai-responses pkg/bloodgate-core
blood test pkg/bloodgate
blood build pkg/bloodgate -o bloodgate
install -m 0755 bloodgate ~/.local/bin/bloodgate
```

## Quick Start

:::steps
### Sign in to one or more backends

`bloodgate` manages Cursor OAuth PKCE credentials natively (`0600` at `~/.config/bloodgate/auth.json`) and delegates ACP login to each official CLI:

```sh
bloodgate login                                  # Cursor browser OAuth PKCE
bloodgate login --backend antigravity            # Official Antigravity CLI (`agy acp --login`)
bloodgate login --backend cursor-acp             # Official Cursor Agent CLI (`cursor-agent login`)
bloodgate login --backend grok                   # Official Grok Build CLI (`grok login`)
```

:::tip[Headless & multi-account Cursor login]
Pass `--no-open` on headless machines to print the `cursor.com/loginDeepControl` URL without launching a browser. Save multiple named accounts with `--account work`, import Cursor Desktop tokens with `--import-cursor`, or pipe an API key via stdin: `printf '%s' "$CURSOR_API_KEY" | bloodgate login --account ci --api-key -`.
:::

### Verify allowance and start the gateway

```sh
bloodgate usage
bloodgate usage --backend antigravity
bloodgate --host 127.0.0.1 --port 8787
```

Check `/health` and run a live backend smoke test:

```sh
curl -sf http://127.0.0.1:8787/health
bloodgate --spike --backend cursor
bloodgate --spike --backend antigravity
```

### Configure OpenCode V2

Merge per-backend providers into `~/.config/opencode/opencode.jsonc` automatically (preserving comments, plugins, MCP configs, and non-bloodgate providers):

```sh
bloodgate setup opencode                           # auto-detect available backends
bloodgate setup opencode --backends cursor,antigravity
bloodgate setup opencode --print                   # preview without writing
```

Run a prompt immediately:

```sh
opencode run --model bloodgate-cursor/gemini-4-neon#high "Summarize this repo"
opencode run --model bloodgate-antigravity/gemini-4-neon#high "Summarize this repo"
```

### Install the agent skill (optional)

For `mise` or source installs, install the bundled `SKILL.md` so your coding agent knows how to manage accounts, check usage, and troubleshoot the daemon:

```sh
bloodgate skill install
bloodgate skill install --dir ~/.agents/skills
```
:::

## Running as a Linux `systemd --user` Daemon

Create `~/.config/systemd/user/bloodgate.service`:

```ini
[Unit]
Description=bloodgate local multi-backend OpenAI Responses API gateway
After=network.target
StartLimitIntervalSec=0

[Service]
Type=simple
ExecStart=%h/.local/bin/bloodgate --host 127.0.0.1 --port 8787
Restart=on-failure
RestartSec=5s
TimeoutStopSec=10s

[Install]
WantedBy=default.target
```

Enable and start the service:

```sh
systemctl --user daemon-reload
systemctl --user enable --now bloodgate.service
systemctl --user status bloodgate.service --no-pager
```

Next, read the [OpenCode V2 Guide](./guides/opencode.md), [CLI & Accounts Guide](./guides/cli-and-accounts.md), or [Configuration Reference](./reference/configuration.md).