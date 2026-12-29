"""Minimal RFC 6455 WebSocket client (stdlib only).

Implements the client side of the WebSocket protocol: the HTTP upgrade
handshake, masked text frames, fragmented messages, ping/pong and the
closing handshake. Used by the WSOCKET module.
"""

import base64
import hashlib
import os
import socket
import ssl
import struct
import threading
import urllib.parse

_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class WebSocketError(Exception):
    pass


class WebSocket:
    def __init__(self, url, headers=None, timeout=10.0):
        parsed = urllib.parse.urlparse(url)
        scheme = parsed.scheme.lower()
        if scheme == "ws":
            default_port, use_tls = 80, False
        elif scheme == "wss":
            default_port, use_tls = 443, True
        else:
            raise WebSocketError(f"unsupported WebSocket URL '{url}'")
        host = parsed.hostname
        if not host:
            raise WebSocketError(f"WebSocket URL has no host: '{url}'")
        port = parsed.port or default_port
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query

        self._lock = threading.Lock()
        self.closed = False
        self._close_sent = False
        self._sock = socket.create_connection((host, port),
                                              timeout=timeout)
        if use_tls:
            context = ssl.create_default_context()
            self._sock = context.wrap_socket(self._sock,
                                             server_hostname=host)
        self._sock.settimeout(timeout)

        key = base64.b64encode(os.urandom(16)).decode("ascii")
        lines = [
            f"GET {path} HTTP/1.1",
            f"Host: {host}" + ("" if port == default_port
                               else f":{port}"),
            "Upgrade: websocket",
            "Connection: Upgrade",
            f"Sec-WebSocket-Key: {key}",
            "Sec-WebSocket-Version: 13",
        ]
        for name, value in (headers or {}).items():
            lines.append(f"{name}: {value}")
        self._sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())

        response = b""
        while b"\r\n\r\n" not in response:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise WebSocketError(
                    "connection closed during WebSocket handshake")
            response += chunk
            if len(response) > 65536:
                raise WebSocketError("oversized WebSocket handshake response")
        head, _, rest = response.partition(b"\r\n\r\n")
        status_line = head.split(b"\r\n", 1)[0].decode("latin-1")
        if " 101 " not in status_line + " ":
            raise WebSocketError(
                f"WebSocket handshake rejected: {status_line}")
        accept = base64.b64encode(
            hashlib.sha1((key + _GUID).encode("ascii")).digest()
        ).decode("ascii")
        header_names = {name.split(":", 1)[0].strip().upper(): True
                        for name in head.decode("latin-1").split("\r\n")[1:]}
        if "SEC-WEBSOCKET-ACCEPT" not in header_names:
            raise WebSocketError("WebSocket handshake missing "
                                 "Sec-WebSocket-Accept")
        expected = f"Sec-WebSocket-Accept: {accept}".encode("latin-1")
        if expected not in head:
            raise WebSocketError("WebSocket handshake key mismatch")
        self._buffer = rest

    # -- frames ------------------------------------------------------------

    def _read_exact(self, count):
        data = self._buffer[:count]
        self._buffer = self._buffer[count:]
        while len(data) < count:
            chunk = self._sock.recv(count - len(data))
            if not chunk:
                raise WebSocketError("connection closed")
            data += chunk
        return data

    def _send_frame(self, opcode, payload=b""):
        with self._lock:
            if self.closed:
                raise WebSocketError("WebSocket is closed")
            mask = os.urandom(4)
            masked = bytes(b ^ mask[i % 4]
                           for i, b in enumerate(payload))
            length = len(payload)
            if length < 126:
                header = struct.pack("!BB", 0x80 | opcode, 0x80 | length)
            elif length < 65536:
                header = struct.pack("!BBH", 0x80 | opcode, 0x80 | 126,
                                     length)
            else:
                header = struct.pack("!BBQ", 0x80 | opcode, 0x80 | 127,
                                     length)
            try:
                self._sock.sendall(header + mask + masked)
            except OSError as exc:
                self.closed = True
                raise WebSocketError(f"send failed: {exc}") from None

    def send_text(self, text):
        self._send_frame(0x1, text.encode("utf-8"))

    def close(self):
        with self._lock:
            if self._close_sent or self.closed:
                self.closed = True
                return
            self._close_sent = True
        try:
            self._send_frame(0x8, struct.pack("!H", 1000))
        except WebSocketError:
            pass
        try:
            self._sock.settimeout(2.0)
            deadline_frames = 0
            while not self.closed and deadline_frames < 8:
                self._recv_frame()
                deadline_frames += 1
        except Exception:
            pass
        self.closed = True
        try:
            self._sock.close()
        except OSError:
            pass

    def _recv_frame(self):
        """Read one frame; returns (fin, opcode, payload) for data
        frames, or None for control frames handled internally."""
        hdr = self._read_exact(2)
        first = hdr[0]
        fin = bool(first & 0x80)
        opcode = first & 0x0F
        length = hdr[1] & 0x7F
        if length == 126:
            length = struct.unpack("!H", self._read_exact(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", self._read_exact(8))[0]
        payload = self._read_exact(length) if length else b""
        if opcode == 0x9:  # ping -> pong
            self._send_frame(0xA, payload)
            return None
        if opcode == 0xA:  # unsolicited pong
            return None
        if opcode == 0x8:  # close
            with self._lock:
                if not self._close_sent:
                    self._close_sent = True
                    try:
                        self._send_frame(0x8, payload[:2])
                    except WebSocketError:
                        pass
                self.closed = True
            raise WebSocketError("connection closed by server")
        if opcode in (0x1, 0x2, 0x0):
            return fin, opcode, payload
        raise WebSocketError(f"unsupported WebSocket opcode {opcode}")

    def recv_text(self, timeout):
        """Receive the next text message, aggregating fragments.
        Returns None when nothing arrives within `timeout` seconds.
        Raises WebSocketError when the connection is closed."""
        self._sock.settimeout(timeout)
        parts = []
        while True:
            try:
                frame = self._recv_frame()
            except socket.timeout:
                if parts:
                    continue
                return None
            except (OSError, WebSocketError):
                with self._lock:
                    self.closed = True
                raise
            if frame is None:
                continue
            fin, opcode, payload = frame
            if parts and opcode not in (0x0, 0x1, 0x2):
                continue
            parts.append(payload)
            if fin:
                try:
                    return b"".join(parts).decode("utf-8")
                except UnicodeDecodeError:
                    raise WebSocketError(
                        "WebSocket message is not valid UTF-8") from None
