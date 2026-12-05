"""Unit tests for the packet codec (feature F1, Member B)."""
import struct
import zlib

import pytest

from rft import packet as P


def make_raw(ptype, plen, tid, seq, payload):
    """Build a packet by hand with a correct CRC, so one field can be wrong on purpose."""
    header = struct.pack("!BBHIII", 1, ptype, plen, tid, seq, 0)
    crc = zlib.crc32(header + payload) & 0xFFFFFFFF
    return struct.pack("!BBHIII", 1, ptype, plen, tid, seq, crc) + payload


# ---------------------------------------------------------------- good packets
def test_round_trip_for_every_packet_type():
    for ptype in range(P.SYN, P.ERROR + 1):
        raw = P.encode(ptype, 0xDEADBEEF, 7, b"hello")
        pkt = P.decode(raw)
        assert pkt.ptype == ptype
        assert pkt.transfer_id == 0xDEADBEEF
        assert pkt.seq == 7
        assert pkt.payload == b"hello"


def test_header_is_16_bytes():
    assert P.HEADER_LEN == 16
    assert len(P.encode(P.ACK, 1, 1)) == 16


def test_empty_payload():
    pkt = P.decode(P.encode(P.ACK, 1, 5))
    assert pkt.payload == b""


def test_largest_payload_is_accepted():
    data = bytes(range(256)) * 6
    data = data[:1400]
    pkt = P.decode(P.encode(P.DATA, 1, 0, data))
    assert pkt.payload == data


def test_largest_id_and_sequence_numbers():
    pkt = P.decode(P.encode(P.DATA, 0xFFFFFFFF, 0xFFFFFFFF, b"x"))
    assert pkt.transfer_id == 0xFFFFFFFF
    assert pkt.seq == 0xFFFFFFFF


def test_packet_supports_tuple_unpacking():
    ptype, tid, seq, payload = P.decode(P.encode(P.DATA, 9, 3, b"abc"))
    assert (ptype, tid, seq, payload) == (P.DATA, 9, 3, b"abc")


def test_header_fields_are_in_network_byte_order():
    raw = P.encode(P.DATA, 0x01020304, 0x0A0B0C0D, b"ab")
    assert raw[0] == 1                       # version
    assert raw[1] == P.DATA                  # type
    assert raw[2:4] == b"\x00\x02"           # payload length
    assert raw[4:8] == b"\x01\x02\x03\x04"   # transfer ID
    assert raw[8:12] == b"\x0a\x0b\x0c\x0d"  # sequence number


def test_badpacket_is_an_alias_of_packeterror():
    assert P.BadPacket is P.PacketError


# ---------------------------------------------------------------- bad packets
def test_wrong_version_is_rejected():
    raw = bytearray(P.encode(P.DATA, 1, 0, b"abc"))
    raw[0] = 2
    with pytest.raises(P.PacketError, match="version"):
        P.decode(bytes(raw))


def test_unknown_type_is_rejected():
    with pytest.raises(P.PacketError, match="type"):
        P.decode(make_raw(0, 0, 1, 0, b""))
    with pytest.raises(P.PacketError, match="type"):
        P.decode(make_raw(8, 0, 1, 0, b""))


def test_flipped_payload_bit_fails_crc():
    raw = bytearray(P.encode(P.DATA, 1, 0, b"abcdef"))
    raw[-1] ^= 0x01
    with pytest.raises(P.PacketError, match="CRC"):
        P.decode(bytes(raw))


def test_flipped_header_bit_fails_crc():
    raw = bytearray(P.encode(P.DATA, 1, 5, b"abcdef"))
    raw[11] ^= 0x01                          # last byte of the sequence number
    with pytest.raises(P.PacketError, match="CRC"):
        P.decode(bytes(raw))


def test_packet_shorter_than_header_is_rejected():
    raw = P.encode(P.DATA, 1, 0, b"abc")
    with pytest.raises(P.PacketError, match="short"):
        P.decode(raw[:10])
    with pytest.raises(P.PacketError, match="short"):
        P.decode(b"")


def test_truncated_payload_is_rejected():
    raw = P.encode(P.DATA, 1, 0, b"abcdef")
    with pytest.raises(P.PacketError, match="length"):
        P.decode(raw[:-1])


def test_extra_bytes_after_payload_are_rejected():
    raw = P.encode(P.DATA, 1, 0, b"abcdef")
    with pytest.raises(P.PacketError, match="length"):
        P.decode(raw + b"x")


def test_length_field_that_disagrees_with_payload_is_rejected():
    raw = make_raw(P.DATA, 10, 1, 0, b"abc")     # says 10 bytes, carries 3
    with pytest.raises(P.PacketError, match="length"):
        P.decode(raw)


def test_oversized_payload_is_rejected_by_decoder():
    payload = b"x" * 1401
    raw = make_raw(P.DATA, 1401, 1, 0, payload)
    with pytest.raises(P.PacketError, match="large"):
        P.decode(raw)


def test_decode_rejects_text_input():
    with pytest.raises(P.PacketError):
        P.decode("not bytes")


# ---------------------------------------------------------------- encoder checks
def test_encoder_rejects_bad_packet_type():
    with pytest.raises(ValueError):
        P.encode(0, 1, 0)
    with pytest.raises(ValueError):
        P.encode(8, 1, 0)


def test_encoder_rejects_out_of_range_numbers():
    with pytest.raises(ValueError):
        P.encode(P.DATA, -1, 0)
    with pytest.raises(ValueError):
        P.encode(P.DATA, 2 ** 32, 0)
    with pytest.raises(ValueError):
        P.encode(P.DATA, 1, -1)
    with pytest.raises(ValueError):
        P.encode(P.DATA, 1, 2 ** 32)


def test_encoder_rejects_oversized_payload():
    with pytest.raises(ValueError):
        P.encode(P.DATA, 1, 0, b"x" * 1401)


def test_encoder_rejects_non_bytes_payload():
    with pytest.raises(TypeError):
        P.encode(P.DATA, 1, 0, "text")
        