"""Small loopback Connect-RPC peer for the OpenCode Code Mode test."""

from contextlib import contextmanager, suppress
import socket
import struct
from concurrent.futures import ThreadPoolExecutor


CALL_ID = "call_cursor_execute"


def varint(value):
    encoded = bytearray()
    while value >= 128:
        encoded.append((value & 127) | 128)
        value >>= 7
    encoded.append(value)
    return bytes(encoded)


def field(number, value):
    if isinstance(value, int):
        return varint(number << 3) + varint(value)
    if isinstance(value, str):
        value = value.encode()
    return varint((number << 3) | 2) + varint(len(value)) + value


def execute_request(script):
    # AgentServerMessage.exec -> ExecServerMessage.mcp -> McpArgs.arguments["input"].
    arg = field(1, "input") + field(2, field(3, script))
    mcp = field(1, "proxy-execute") + field(2, arg) + field(3, CALL_ID) + field(4, "proxy")
    return field(2, field(1, 7) + field(15, "execute-7") + field(11, mcp))


def serve(listener, script, prompt, marker, final_text):
    """Run one h2c stream. Support only the frame shapes the fixture uses."""
    def read_exact(source, count):
        data = source.read(count)
        if len(data) != count:
            raise EOFError("Cursor closed the stream before the tool round-trip")
        return data

    with listener.accept()[0] as peer, peer.makefile("rb") as source:
        peer.settimeout(35)

        def send_frame(kind, flags=0, stream=0, data=b""):
            header = len(data).to_bytes(3, "big") + struct.pack(">BBI", kind, flags, stream)
            peer.sendall(header + data)

        def send_connect(data, end=False):
            body = struct.pack(">BI", 2 if end else 0, len(data)) + data
            send_frame(0, int(end), stream, body)

        def send_headers():
            content_type = b"application/connect+proto"
            # HPACK static :status=200 and indexed name content-type with a literal value.
            headers = b"\x88\x0f\x10" + bytes([len(content_type)]) + content_type
            send_frame(1, flags=4, stream=stream, data=headers)

        def read_message():
            while len(buffer) < 5 or len(buffer) < 5 + int.from_bytes(buffer[1:5], "big"):
                header = read_exact(source, 9)
                kind, flags, frame_stream = struct.unpack(">BBI", header[3:])
                data = read_exact(source, int.from_bytes(header[:3], "big"))
                if kind == 4 and not flags & 1:  # SETTINGS
                    send_frame(4, flags=1)
                elif kind == 6 and not flags & 1:  # PING
                    send_frame(6, flags=1, data=data)
                elif kind == 1 and frame_stream == stream:  # HEADERS
                    send_headers()
                elif kind == 0 and frame_stream == stream and data:  # DATA
                    buffer.extend(data)
                    for target in (0, stream):
                        send_frame(8, stream=target, data=struct.pack(">I", len(data)))
            flags, length = struct.unpack_from(">BI", buffer)
            if flags:
                raise AssertionError(f"Unexpected Connect frame flags: {flags}")
            message = bytes(buffer[5:5 + length])
            del buffer[:5 + length]
            return message

        preface = b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"
        if read_exact(source, len(preface)) != preface:
            raise AssertionError("Expected a Cursor h2c connection")
        send_frame(4)  # SETTINGS
        stream = 1  # First and only request on this connection.
        buffer = bytearray()
        agent_run = read_message()
        if prompt.encode() not in agent_run or b"execute" not in agent_run:
            raise AssertionError("Cursor did not receive the prompt and declared execute tool")
        send_connect(execute_request(script))
        # A held Cursor stream may receive heartbeats before the execute result.
        for _ in range(12):
            result = read_message()
            if result.startswith(b"\x12"):
                if marker.encode() not in result:
                    raise AssertionError(f"Bad Cursor execute output: {result!r}")
                break
        else:
            raise AssertionError(f"Cursor did not receive execute output: {result!r}")
        # AgentServerMessage.update -> InteractionUpdate.text_delta / turn_ended.
        send_connect(field(1, field(1, field(1, final_text))))
        send_connect(field(1, field(14, field(1, 25) + field(2, 5))))
        send_connect(b"{}", end=True)
        with suppress(ConnectionResetError):
            peer.shutdown(socket.SHUT_WR)
            while peer.recv(65536):
                pass


@contextmanager
def mock_cursor(script, prompt, marker, final_text):
    with socket.socket() as listener, ThreadPoolExecutor(max_workers=1) as pool:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(30)
        future = pool.submit(serve, listener, script, prompt, marker, final_text)
        try:
            yield listener.getsockname()[1]
        except Exception:
            if future.done():
                future.result()
            raise
        else:
            future.result(timeout=2)
