"""UDS tests: REQ-BMS-008/009/010/011/012. Positive and negative paths."""
import pytest

VIN_HEX = b"BMSTESTBENCH00001".hex()
OV = dict(max_cell=4.30, min_cell=4.28)
HEALTHY = dict(max_cell=3.95, min_cell=3.93)


def inject_ov(bench):
    bench.set(**OV)
    assert bench.wait(lambda: bench.frame("BMS_Fault")["OverVoltage"] == 1)


# ---- REQ-BMS-008 session control
@pytest.mark.req("REQ-BMS-008")
@pytest.mark.parametrize("req,expected", [
    ("1001", "5001003201f4"),
    ("1003", "5003003201f4"),
    ("1099", "7f1012"),
    ("10", "7f1013"),
    ("100301", "7f1013"),
], ids=["default_session", "extended_session", "bad_subfunction", "too_short", "too_long"])
def test_REQ_BMS_008_session_control(bench, req, expected):
    assert bench.uds(bytes.fromhex(req)) == bytes.fromhex(expected)


# ---- REQ-BMS-009 read data by identifier
@pytest.mark.req("REQ-BMS-009")
@pytest.mark.parametrize("req,expected", [
    ("22f190", "62f190" + VIN_HEX),
    ("220100", "6201000ed8"),
    ("220101", "620101a0"),
    ("2201000101", "6201000ed80101a0"),  # multi-DID: 62 + (DID+data) + (DID+data)
    ("229999", "7f2231"),
    ("22", "7f2213"),
    ("2201", "7f2213"),
    ("220100f190" + "00", "7f2213"),
], ids=["vin", "pack_voltage", "soc", "multi_did", "unknown_did", "no_did", "odd_length", "odd_length_2"])
def test_REQ_BMS_009_read_did(bench, req, expected):
    assert bench.uds(bytes.fromhex(req)) == bytes.fromhex(expected)


# ---- REQ-BMS-010 read DTC
@pytest.mark.req("REQ-BMS-010")
def test_REQ_BMS_010_no_dtc_stored(bench):
    assert bench.uds(b"\x19\x02\xFF") == bytes.fromhex("5902ff")


@pytest.mark.req("REQ-BMS-010")
def test_REQ_BMS_010_active_dtc_reported(bench):
    inject_ov(bench)
    assert bench.uds(b"\x19\x02\xFF") == bytes.fromhex("5902ff" + "0a000109")


@pytest.mark.req("REQ-BMS-010")
def test_REQ_BMS_010_status_mask_filters(bench):
    inject_ov(bench)
    bench.set(**HEALTHY)
    assert bench.wait(lambda: bench.frame("BMS_Fault")["OverVoltage"] == 0)
    assert bench.uds(b"\x19\x02\x01") == bytes.fromhex("5902ff"), "testFailed mask must hide healed DTC"
    assert bench.uds(b"\x19\x02\x08") == bytes.fromhex("5902ff" + "0a000108")


@pytest.mark.req("REQ-BMS-010")
@pytest.mark.parametrize("req,expected", [
    ("1901ff", "7f1912"),
    ("1902", "7f1913"),
    ("19", "7f1913"),
    ("1902ff00", "7f1913"),
], ids=["unsupported_subfunction", "missing_mask", "missing_subfunction", "too_long"])
def test_REQ_BMS_010_negative_responses(bench, req, expected):
    assert bench.uds(bytes.fromhex(req)) == bytes.fromhex(expected)


# ---- REQ-BMS-011 clear DTC
@pytest.mark.req("REQ-BMS-011")
def test_REQ_BMS_011_clear_rejected_in_default_session(bench):
    inject_ov(bench)
    assert bench.uds(b"\x14\xFF\xFF\xFF") == bytes.fromhex("7f147f")
    assert bytes.fromhex("0a000109") in bench.uds(b"\x19\x02\xFF"), "DTC must still be stored"


@pytest.mark.req("REQ-BMS-011")
def test_REQ_BMS_011_clear_in_extended_session(bench):
    inject_ov(bench)
    bench.set(**HEALTHY)
    assert bench.wait(lambda: bench.frame("BMS_Fault")["OverVoltage"] == 0)
    assert bench.uds(b"\x10\x03") is not None
    assert bench.uds(b"\x14\xFF\xFF\xFF") == bytes.fromhex("54")
    assert bench.uds(b"\x19\x02\xFF") == bytes.fromhex("5902ff")


@pytest.mark.req("REQ-BMS-011")
def test_REQ_BMS_011_active_fault_redetected_after_clear(bench):
    inject_ov(bench)
    bench.uds(b"\x10\x03")
    assert bench.uds(b"\x14\xFF\xFF\xFF") == bytes.fromhex("54")
    assert bench.wait(lambda: bytes.fromhex("0a000109") in bench.uds(b"\x19\x02\xFF"))


@pytest.mark.req("REQ-BMS-011")
@pytest.mark.parametrize("req,expected", [
    ("14000001", "7f1431"),
    ("14ff", "7f1413"),
    ("14ffffffff", "7f1413"),
], ids=["invalid_group", "too_short", "too_long"])
def test_REQ_BMS_011_negative_responses(bench, req, expected):
    bench.uds(b"\x10\x03")
    assert bench.uds(bytes.fromhex(req)) == bytes.fromhex(expected)


# ---- REQ-BMS-012 unsupported services
@pytest.mark.req("REQ-BMS-012")
@pytest.mark.parametrize("sid", [0x27, 0x2E, 0x31, 0x3E, 0x85, 0x99, 0xFF],
                         ids=lambda s: f"sid_{s:02X}")
def test_REQ_BMS_012_unsupported_service(bench, sid):
    assert bench.uds(bytes([sid, 0x01])) == bytes([0x7F, sid, 0x11])
