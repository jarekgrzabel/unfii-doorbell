"""Short-lived, outbound-only UniFi Protect Opus RTP transport."""

import base64
import ipaddress
import secrets
import socket
import struct
from urllib.parse import urlsplit

PRIVATE = tuple(
    ipaddress.ip_network(block)
    for block in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


def destination(session) -> tuple[str, int]:
    """Only accept the numeric private RTP endpoint supplied by Protect."""
    parsed = urlsplit(session.url)
    if (
        session.codec.lower() != "opus"
        or parsed.scheme != "rtp"
        or parsed.port != 7004
        or parsed.username is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError
    address = ipaddress.IPv4Address(parsed.hostname)
    if not any(address in net for net in PRIVATE) or address.packed[-1] in (0, 255):
        raise ValueError
    return str(address), 7004


def decode_frame(encoded: str) -> bytes:
    """Accept one mono 20 ms Opus frame, no bundled or stereo frames."""
    if not isinstance(encoded, str) or not 4 <= len(encoded) <= 1704:
        raise ValueError
    frame = base64.b64decode(encoded, validate=True)
    if not 2 <= len(frame) <= 1276:
        raise ValueError
    # RFC 6716 section 3.1. Low three bits encode stereo and frame count.
    # 20 ms configurations: SILK, hybrid, then CELT at four bandwidths.
    if frame[0] & 7 or frame[0] >> 3 not in (1, 5, 9, 13, 15, 19, 23, 27, 31):
        raise ValueError
    return frame


class Sender:
    """One speech direction, RFC 7587, dynamic payload type 97 for G4."""

    def __init__(self, session, now: float) -> None:
        self.target = destination(session)
        self.sequence = secrets.randbits(16)
        self.timestamp = secrets.randbits(32)
        self.ssrc = secrets.randbits(32)
        self.next_time = now
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setblocking(False)

    def send(self, encoded: list[str], now: float) -> int:
        if not isinstance(encoded, list) or not 1 <= len(encoded) <= 5:
            raise ValueError
        # Bound bursts caused by a delayed WebSocket. Never queue stale speech.
        if self.next_time - now > 0.3:
            raise ValueError
        frames = [decode_frame(item) for item in encoded]
        self.next_time = max(now, self.next_time) + len(frames) * 0.020
        for frame in frames:
            header = struct.pack(
                "!BBHII", 0x80, 97, self.sequence, self.timestamp, self.ssrc
            )
            self.sock.sendto(header + frame, self.target)
            self.sequence = (self.sequence + 1) & 0xFFFF
            self.timestamp = (self.timestamp + 960) & 0xFFFFFFFF
        return len(frames)

    def close(self) -> None:
        self.sock.close()
