"""MIT License

Copyright (c) 2024-2025 gunyu1019

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

import functools

from urllib.parse import parse_qs
from .packet import Packet


class Payload:
    max_decode_packets = 16

    def __init__(self, packets=None):
        self.packets: list[Packet] = packets or []

    def encode(self, jsonp_index=None):
        encoded_payload = b""
        for packet in self.packets:
            # The length is the size in bytes, which differs from the characters
            # of a text outside ASCII.
            encoded_packet = packet.encode().encode("utf-8")
            content_length = len(encoded_packet)
            encoded_content_length = b""
            while content_length > 0:
                encoded_content_length = (content_length % 10).to_bytes(
                    1, "big"
                ) + encoded_content_length
                content_length //= 10

            encoded_payload += (
                b"\x00"  # Binrary Key
                + encoded_content_length
                + b"\xff"
                + encoded_packet
            )
        if jsonp_index is not None:
            encoded_payload = (
                b"___eio["
                + jsonp_index.encode()
                + b"]("
                + encoded_payload.replace(b'"', b'\\"')
                + b");"
            )
        return encoded_payload

    @staticmethod
    def _text_packet_end(text: str, start: int, length: int) -> int:
        """Returns the index in ``text`` where a packet of ``length`` ends.

        Engine.IO counts a text packet the way JavaScript does, in UTF-16 code units:
        a character outside the BMP (e.g. an emoji) is one character here but counts as two.
        """
        end = start
        while length > 0 and end < len(text):
            length -= 2 if text[end] > "\uffff" else 1
            end += 1
        if length < 0:
            raise ValueError("Invalid payload: packet length splits a character")
        return end

    @classmethod
    def decode(cls, encoded_payload: bytes):
        if len(encoded_payload) == 0:
            # Nothing has been sent yet (e.g. a polling response without packets).
            return cls()

        # JSONP POST payload starts with 'd='
        if encoded_payload.startswith(b"d="):
            encoded_payload = parse_qs(encoded_payload)[b"d"][0]

        is_binrary = encoded_payload.find(b"\xff") > -1
        packets = []
        index = 0

        if not is_binrary:
            encoded_payload = encoded_payload.decode("utf-8")
            while index < len(encoded_payload):
                separator = encoded_payload.find(":", index)
                raw_content_length = (
                    encoded_payload[index:separator] if separator >= 0 else ""
                )
                if not raw_content_length.isdigit():
                    raise ValueError("Invalid payload: missing packet length")

                index = separator + 1
                end = cls._text_packet_end(
                    encoded_payload, index, int(raw_content_length)
                )
                packets.append(Packet.decode(encoded_payload[index:end]))
                index = end
        else:
            while index < len(encoded_payload):
                is_binrary = int(encoded_payload[index])
                index += 1

                raw_content_length, content = encoded_payload[index:].split(
                    b"\xff", maxsplit=1
                )

                index += len(raw_content_length) + 1
                content_length = functools.reduce(
                    lambda d, s: d * 10 + s, raw_content_length
                )

                # Binrary is not supported. (TODO)
                if not is_binrary:
                    content = content[: int(content_length)].decode("utf-8")
                    packets.append(Packet.decode(content))
                index += int(content_length)
        return cls(packets=packets)
