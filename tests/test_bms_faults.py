"""Fault handling tests: REQ-BMS-001/002/003/004/007/014/015."""
import pytest

FLAGS = ["OverVoltage", "UnderVoltage", "OverTemp", "Imbalance"]


def active_flags(bench):
    f = bench.frame("BMS_Fault")
    return {n for n in FLAGS if f[n] == 1}


def req(rid):
    return pytest.mark.req(rid)


FAULT_CASES = [
    pytest.param(dict(max_cell=4.30, min_cell=4.28), "OverVoltage", 0x0A0001, 0,
                 id="REQ-BMS-001_overvoltage", marks=req("REQ-BMS-001")),
    pytest.param(dict(max_cell=2.80, min_cell=2.75), "UnderVoltage", 0x0A0002, 0,
                 id="REQ-BMS-002_undervoltage", marks=req("REQ-BMS-002")),
    pytest.param(dict(max_t=65), "OverTemp", 0x0A0003, 0,
                 id="REQ-BMS-003_overtemp", marks=req("REQ-BMS-003")),
    pytest.param(dict(max_cell=4.10, min_cell=3.90), "Imbalance", 0x0A0004, 1,
                 id="REQ-BMS-004_imbalance_contactor_stays_closed", marks=req("REQ-BMS-004")),
]


@pytest.mark.parametrize("state,flag,dtc,contactor", FAULT_CASES)
def test_fault_sets_flag_dtc_and_contactor(bench, state, flag, dtc, contactor):
    assert active_flags(bench) == set(), "precondition: no fault active"
    bench.set(**state)
    assert bench.wait(lambda: bench.frame("BMS_Fault")[flag] == 1), f"{flag} not raised"
    assert active_flags(bench) == {flag}, "only the expected fault may be active"
    assert bench.frame("BMS_Fault")["ContactorClosed"] == contactor
    resp = bench.uds(b"\x19\x02\xFF")
    assert dtc.to_bytes(3, "big") + b"\x09" in resp, "DTC missing or wrong status over UDS"


BOUNDARY_CASES = [
    pytest.param(dict(max_cell=4.25, min_cell=4.24), "OverVoltage", 0, id="OV_at_limit_no_fault"),
    pytest.param(dict(max_cell=4.251, min_cell=4.24), "OverVoltage", 1, id="OV_just_above_fault"),
    pytest.param(dict(max_cell=2.85, min_cell=2.80), "UnderVoltage", 0, id="UV_at_limit_no_fault"),
    pytest.param(dict(max_cell=2.85, min_cell=2.799), "UnderVoltage", 1, id="UV_just_below_fault"),
    pytest.param(dict(max_t=60), "OverTemp", 0, id="OT_at_limit_no_fault"),
    pytest.param(dict(max_t=61), "OverTemp", 1, id="OT_just_above_fault"),
]


@req("REQ-BMS-007")
@pytest.mark.parametrize("state,flag,expected", BOUNDARY_CASES)
def test_REQ_BMS_007_threshold_boundaries(bench, state, flag, expected):
    bench.set(**state)
    if expected:
        assert bench.wait(lambda: bench.frame("BMS_Fault")[flag] == 1)
    else:
        bench.wait(lambda: False, timeout=0.5)  # allow >= 3 cycles to pass
        assert bench.frame("BMS_Fault")[flag] == 0
        assert bench.frame("BMS_Fault")["ContactorClosed"] == 1


@req("REQ-BMS-014")
def test_REQ_BMS_014_recovery_closes_contactor_and_keeps_history(bench):
    bench.set(max_cell=4.30, min_cell=4.28)
    assert bench.wait(lambda: bench.frame("BMS_Fault")["ContactorClosed"] == 0)
    bench.set(max_cell=3.95, min_cell=3.93)  # fault disappears
    assert bench.wait(lambda: bench.frame("BMS_Fault")["OverVoltage"] == 0)
    assert bench.frame("BMS_Fault")["ContactorClosed"] == 1
    stored = bench.uds(b"\x19\x02\xFF")
    assert bytes.fromhex("0a000108") in stored, "healed DTC must stay with status 0x08"
    assert bench.uds(b"\x19\x02\x01") == bytes.fromhex("5902ff"), "no testFailed DTC expected"


@req("REQ-BMS-015")
def test_REQ_BMS_015_multiple_simultaneous_faults(bench):
    bench.set(max_cell=4.30, min_cell=4.28, max_t=65)
    assert bench.wait(lambda: active_flags(bench) == {"OverVoltage", "OverTemp"})
    assert bench.frame("BMS_Fault")["ContactorClosed"] == 0
    resp = bench.uds(b"\x19\x02\xFF")
    assert bytes.fromhex("0a000109") in resp and bytes.fromhex("0a000309") in resp
    assert len(resp) == 3 + 2 * 4


@req("REQ-BMS-001")
def test_REQ_BMS_001_fault_toggling_stress(bench):
    """Rapidly toggle the fault: flag and contactor must always follow the condition."""
    for _ in range(5):
        bench.set(max_cell=4.30, min_cell=4.28)
        assert bench.wait(lambda: bench.frame("BMS_Fault")["OverVoltage"] == 1)
        bench.set(max_cell=3.95, min_cell=3.93)
        assert bench.wait(lambda: bench.frame("BMS_Fault")["OverVoltage"] == 0)
        assert bench.frame("BMS_Fault")["ContactorClosed"] == 1
