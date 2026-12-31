#!/usr/bin/env python3
"""Offline OpenCode 2.6.7 → Bloodgate → mock upstream Code Mode test (Linux).

Run: python3 scripts/test_opencode_code_mode.py --bloodgate /path/to/bloodgate
Pass --opencode /path/to/opencode if it is not on PATH. The test needs bubblewrap
with network namespace support and does not install or download anything.
By default both backends run in separate sandboxes; --backend selects one.
"""

import argparse
from contextlib import closing, contextmanager
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request


VERSION = "2.6.7"
MODEL = "gemini-4-neon"
PROMPT = "Run the Code Mode round-trip fixture."
MARKER = "bloodgate-fixture-7391"
FINAL_TEXT = f"Upstream saw tool output: {MARKER}"
SCRIPT = """// @options: {"timeout": 10000}
// @input: fixture <<'FIXTURE'
fixture.txt
FIXTURE
const result = await tools.read({ path: inputs.fixture.trim() });
return result.content;"""


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def mock_acp():
    """Serve enough Antigravity ACP to call execute through Bloodgate's MCP bridge."""
    def send(**fields):
        print(json.dumps({"jsonrpc": "2.0", **fields}), flush=True)

    def mcp(method, params=None):
        data = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})
        req = urllib.request.Request(
            mcp_url, data.encode(), {"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=30) as reply:
            message = json.load(reply)
            require("result" in message, f"MCP {method}: {message}")
            return message["result"]

    mcp_url = None
    for line in sys.stdin:
        request = json.loads(line)
        method = request["method"]
        request_id = request.get("id")
        params = request.get("params", {})
        result = {}
        if method == "initialize":
            result = {"protocolVersion": 1}
        elif method == "session/new":
            mcp_url = next((server["url"] for server in params.get("mcpServers", [])), None)
            result = {
                "sessionId": "mock-acp-session",
                "models": {"availableModels": [{"modelId": MODEL, "name": MODEL}]},
            }
        elif method == "session/prompt":
            require(mcp_url, "ACP prompt did not get a Bloodgate MCP bridge")
            require(
                any(PROMPT in item.get("text", "") for item in params["prompt"]),
                "ACP prompt did not contain the original user message",
            )
            mcp("initialize", {"protocolVersion": "2025-03-26"})
            tools = mcp("tools/list")["tools"]
            execute, = [tool for tool in tools if tool["name"] == "execute"]
            require(execute["inputSchema"]["properties"]["input"]["type"] == "string", tools)
            result = mcp("tools/call", {"name": "execute", "arguments": {"input": SCRIPT}})
            output = result["content"][0]["text"]
            require(not result["isError"] and MARKER in output, f"Bad MCP result: {result!r}")
            send(
                method="session/update",
                params={
                    "sessionId": params["sessionId"],
                    "update": {
                        "sessionUpdate": "agent_message_chunk",
                        "content": {"type": "text", "text": FINAL_TEXT},
                    },
                },
            )
            result = {"stopReason": "end_turn"}
        elif method in ("session/set_config_option", "session/set_model"):
            result = {"configOptions": []}
        if request_id is not None:
            send(id=request_id, result=result)


@contextmanager
def record_responses():
    """Stream through Bloodgate unchanged while retaining the two Responses turns."""
    turns = []

    class Relay(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if self.path == "/aiserver.v1.AiService/AvailableModels":
                catalog = json.dumps({"models": [{"name": MODEL}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(catalog)))
                self.end_headers()
                self.wfile.write(catalog)
                return
            turn = {"path": self.path, "request": json.loads(body), "events": []}
            turns.append(turn)
            try:
                with closing(http.client.HTTPConnection(
                    "127.0.0.1", self.server.gateway_port, timeout=35
                )) as gateway:
                    gateway.request(
                        "POST", self.path, body,
                        {key: value for key, value in self.headers.items()
                         if key.lower() not in ("connection", "host")},
                    )
                    with gateway.getresponse() as response:
                        turn["status"] = response.status
                        self.send_response(response.status)
                        self.send_header("Content-Type", response.headers["Content-Type"])
                        self.end_headers()
                        for line in iter(response.readline, b""):
                            if line.startswith(b"data: ") and line.strip() != b"data: [DONE]":
                                turn["events"].append(json.loads(line[6:]))
                            if response.status != 200:
                                turn["error"] = line.decode(errors="replace").strip()
                            self.wfile.write(line)
                            self.wfile.flush()
            except Exception as error:
                turn["error"] = repr(error)

    with ThreadingHTTPServer(("127.0.0.1", 0), Relay) as relay:
        thread = threading.Thread(target=relay.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        try:
            yield relay, turns
        finally:
            relay.shutdown()
            thread.join()


@contextmanager
def run_gateway(binary, env, scratch, backend, relay_port, cursor_port=None):
    command = [
        binary, "--host", "127.0.0.1", "--port", "0", "--no-cursor-acp", "--no-grok",
    ]
    if backend == "cursor":
        config = scratch / "bloodgate.json"
        config.write_text(json.dumps({
            "agent_url": f"http://127.0.0.1:{cursor_port}",
            "api_base": f"http://127.0.0.1:{relay_port}",
            "compress_runs": False,
        }))
        command += ["--config-file", str(config), "--allow-insecure-local", "--no-antigravity"]
        env = {**env, "CURSOR_ACCESS_TOKEN": "local-test-token"}
    else:
        wrapper = scratch / "mock-agy"
        wrapper.write_text(f"#!/bin/sh\nexec {shlex.join([sys.executable, __file__, '--mock-acp'])}\n")
        wrapper.chmod(0o700)
        command += [
            "--no-cursor", "--agy-bin", str(wrapper), "--agy-profile", str(scratch / "agy"),
            "--acp-ttft-timeout-secs", "8", "--acp-timeout-secs", "30",
        ]
    log_path = scratch / "gateway.log"
    with log_path.open("w") as log:
        process = subprocess.Popen(command, env=env, stdout=log, stderr=log)
        try:
            deadline = time.monotonic() + 10
            while process.poll() is None and time.monotonic() < deadline:
                match = re.search(
                    r"listening on http://127\.0\.0\.1:(\d+)",
                    log_path.read_text(),
                )
                if match:
                    break
                time.sleep(0.02)
            else:
                raise RuntimeError("Bloodgate did not start")
            yield int(match[1])
        except Exception:
            print(log_path.read_text(), file=sys.stderr)
            raise
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def verify_turns(turns, backend):
    require(len(turns) == 2, f"Expected two Responses requests, got {len(turns)}")
    for turn in turns:
        require(turn["path"] == f"/{backend}/v1/responses", turn["path"])
        require(turn.get("status") == 200 and "error" not in turn, turn.get("error", turn.get("status")))
        require(
            any(event["type"] == "response.completed" for event in turn["events"]),
            "Missing response.completed event",
        )
    first, second = turns
    execute, = [tool for tool in first["request"]["tools"] if tool.get("name") == "execute"]
    require(execute["type"] == "custom", execute)
    require(execute["format"]["type"] == "grammar", execute["format"])
    call, = [
        event["item"] for event in first["events"]
        if event["type"] == "response.output_item.done"
        and event["item"]["type"] == "custom_tool_call"
    ]
    require(call["name"] == "execute" and call["input"] == SCRIPT and call["call_id"], call)
    deltas = [
        event["delta"] for event in first["events"]
        if event["type"] == "response.custom_tool_call_input.delta"
    ]
    require("".join(deltas) == SCRIPT, "Streamed execute input did not match the multiline script")
    require(first["request"]["store"] is False, "Expected stateless OpenCode Responses requests")
    followup = second["request"]["input"]
    previous_call, = [item for item in followup if item["type"] == "custom_tool_call"]
    for key in ("call_id", "name", "input"):
        require(previous_call[key] == call[key], f"The continuation changed execute {key}")
    output, = [item for item in followup if item["type"] == "custom_tool_call_output"]
    require(output["call_id"] == call["call_id"], "The execute output changed call_id")
    require(MARKER in json.dumps(output["output"]), output)


def verify_metrics(port, backend):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics", timeout=5) as response:
        lines = response.read().decode().splitlines()
    samples = dict(line.split()[:2] for line in lines if line and not line.startswith("#"))
    for event, expected in (
        ("continuation_resumed", 1),
        ("stream_paused", 1),
        ("stream_completed", 1),
        ("continuation_miss", 0),
        ("stream_failed", 0),
    ):
        name = f'bloodgate_turn_events_total{{backend="{backend}",event="{event}"}}'
        observed = float(samples.get(name, "0"))
        require(observed == expected, f"{name}: expected {expected}, got {observed:g}")
    name = f'bloodgate_continuation_wait_milliseconds_count{{backend="{backend}"}}'
    count = float(samples.get(name, "0"))
    require(count == 1, f"{name}: expected 1, got {count:g}")
    name = f'bloodgate_continuation_wait_milliseconds_sum{{backend="{backend}"}}'
    wait_ms = float(samples.get(name, "nan"))
    require(0 <= wait_ms < float("inf"), f"{name}: expected a finite nonnegative sum, got {wait_ms:g}")
    print(f"{backend}: park-to-resume {wait_ms:g} ms")


def run_test(bloodgate, opencode, scratch, backend):
    env = dict(os.environ)
    for key, path in env.items():
        if key == "HOME" or key.startswith("XDG_") or key == "TMPDIR":
            Path(path).mkdir(mode=0o700, parents=True, exist_ok=True)
    workspace = scratch / "workspace"
    workspace.mkdir()
    (workspace / "fixture.txt").write_text(MARKER + "\n")
    version = subprocess.run(
        [opencode, "--version"], env=env, text=True, capture_output=True, check=True, timeout=15
    ).stdout.strip()
    expected_ver = os.environ.get("OPENCODE_EXPECTED_VERSION", VERSION)
    if expected_ver != "any":
        require(version == f"opencode v{expected_ver}", f"Expected OpenCode {expected_ver}, got {version!r}")
    if backend == "cursor":
        from mock_opencode_cursor import mock_cursor

        with mock_cursor(SCRIPT, PROMPT, MARKER, FINAL_TEXT) as cursor_port:
            run_round_trip(bloodgate, opencode, scratch, env, workspace, backend, cursor_port)
    else:
        run_round_trip(bloodgate, opencode, scratch, env, workspace, backend)
    print(f"PASS: OpenCode {VERSION} freeform execute round-trip through Bloodgate ({backend})")


def run_round_trip(bloodgate, opencode, scratch, env, workspace, backend, cursor_port=None):
    with record_responses() as (relay, turns), run_gateway(
        bloodgate, env, scratch, backend, relay.server_port, cursor_port
    ) as port:
        relay.gateway_port = port
        config = {
            "providers": {
                "bloodgate-test": {
                    "package": "@opencode/ai/providers/openai-compatible/responses",
                    "settings": {
                        "baseURL": f"http://127.0.0.1:{relay.server_port}/{backend}/v1",
                        "apiKey": "fixture",
                    },
                    "models": {MODEL: {
                        "name": MODEL,
                        "capabilities": {"freeform": ["text", "lark"]},
                        "limit": {"context": 100000, "output": 8192},
                    }},
                },
            },
        }
        Path(env["OPENCODE_CONFIG"]).write_text(json.dumps(config))
        result = None
        try:
            result = subprocess.run(
                [
                    opencode, "run", "--standalone", "--auto", "--model", f"bloodgate-test/{MODEL}",
                    # A supplied title avoids an unrelated background title model request.
                    "--format", "json", "--title", "Code Mode fixture", PROMPT,
                ],
                cwd=workspace, env=env, stdin=subprocess.DEVNULL,
                text=True, capture_output=True, timeout=45,
            )
            require(result.returncode == 0, f"OpenCode exited {result.returncode}")
            verify_turns(turns, backend)
            events = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
            execute, = [event["part"] for event in events if event["type"] == "tool_use"]
            require(execute["tool"] == "execute", execute["tool"])
            state = execute["state"]
            require(state["status"] == "completed" and state["output"] == MARKER + "\n", state)
            require(state["input"]["timeout"] == 10000, "OpenCode did not decode the @options line")
            blocks = [event["part"]["text"] for event in events if event["type"] == "text"]
            require(blocks == [FINAL_TEXT], f"Unexpected final assistant text: {blocks!r}")
            verify_metrics(port, backend)
        except Exception as error:
            for turn in turns:
                print(
                    turn["path"], turn.get("status"), turn.get("error", ""),
                    [event["type"] for event in turn["events"]], file=sys.stderr,
                )
            capture = error if isinstance(error, subprocess.TimeoutExpired) else result
            if capture:
                print(capture.stdout, capture.stderr, file=sys.stderr)
            raise


def main():
    if sys.argv[1:] == ["--mock-acp"]:
        mock_acp()
        return 0
    if len(sys.argv) == 6 and sys.argv[1] == "--isolated":
        _, _, bloodgate, opencode, scratch, backend = sys.argv
        run_test(bloodgate, opencode, Path(scratch), backend)
        return 0

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bloodgate", required=True, help="path to a locally built Bloodgate")
    parser.add_argument("--opencode", default="opencode", help=f"path to OpenCode {VERSION}")
    parser.add_argument("--backend", choices=("antigravity", "cursor"), help="run only one backend")
    args = parser.parse_args()
    binaries = [shutil.which(name) for name in (args.bloodgate, args.opencode, "bwrap")]
    for name, binary in zip((args.bloodgate, args.opencode, "bwrap"), binaries):
        if not binary:
            parser.error(f"Cannot find executable: {name}")
    bloodgate, opencode, bwrap = map(os.path.abspath, binaries)
    backends = (args.backend,) if args.backend else ("antigravity", "cursor")
    for backend in backends:
        exit_code = run_isolated(bwrap, bloodgate, opencode, backend)
        if exit_code:
            return exit_code
    return 0


def run_isolated(bwrap, bloodgate, opencode, backend):
    base = Path("/tmp/opencode")
    with tempfile.TemporaryDirectory(prefix="bloodgate-code-mode-", dir=base if base.is_dir() else None) as path:
        scratch = Path(path)
        # Clear inherited provider/auth settings, and allow writes only in scratch.
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(scratch / "home"),
            "XDG_DATA_HOME": str(scratch / "data"),
            "XDG_CONFIG_HOME": str(scratch / "config"),
            "XDG_CACHE_HOME": str(scratch / "cache"),
            "XDG_STATE_HOME": str(scratch / "state"),
            "XDG_RUNTIME_DIR": str(scratch / "runtime"),
            "XDG_CONFIG_DIRS": str(scratch / "config"),
            "XDG_DATA_DIRS": str(scratch / "data"),
            "TMPDIR": str(scratch / "tmp"),
            "GIT_CONFIG_NOSYSTEM": "1",
            "BLOODGATE_LOG": "debug",
            "OPENCODE_CONFIG": str(scratch / "opencode.json"),
            "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
            "OPENCODE_DISABLE_AUTOUPDATE": "1",
            "OPENCODE_DISABLE_MODELS_FETCH": "1",
            "OPENCODE_FLAGS": "full_codemode",
            "PYTHONDONTWRITEBYTECODE": "1",
            "OPENCODE_EXPECTED_VERSION": os.environ.get("OPENCODE_EXPECTED_VERSION", VERSION),
        }
        return subprocess.run(
            [
                bwrap, "--unshare-net", "--unshare-pid", "--die-with-parent",
                "--ro-bind", "/", "/", "--bind", path, path, "--proc", "/proc", "--dev", "/dev",
                "--chdir", path, sys.executable, str(Path(__file__).resolve()), "--isolated",
                bloodgate, opencode, path, backend,
            ],
            env=env,
        ).returncode


if __name__ == "__main__":
    sys.exit(main())
