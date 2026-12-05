"""CAN communication tests: REQ-BMS-005/006/013/016."""
import pytest


@pytest.mark.req("REQ-BMS-005")
@pytest.mark.parametrize("name", ["BMS_Status", "BMS_Cells", "BMS_Fault"])
def test_REQ_BMS_005_cycle_time(bench, name):
    frames = bench.capture(name, 2.0)
    times = [t for t, _ in frames]
    assert len(times) >= 15, f"too few {name} frames: {len(times)}"
    gaps = [b - a for a, b in zip(times, times[1:])]
    mean = sum(gaps) / len(gaps)
    assert 0.080 <= mean <= 0.120, f"mean cycle {mean * 1000:.1f} ms"
    assert max(gaps) < 0.250, f"max gap {max(gaps) * 1000:.1f} ms"


@pytest.mark.req("REQ-BMS-006")
def test_REQ_BMS_006_alive_counter_increments_and_wraps(bench):
    counters = [s["AliveCounter"] for _, s in bench.capture("BMS_Status", 2.5)]
    assert len(counters) >= 20
    assert all((b - a) % 16 == 1 for a, b in zip(counters, counters[1:])), counters
    assert 0 in counters and 15 in counters, "counter must wrap 15 -> 0"


@pytest.mark.req("REQ-BMS-013")
def test_REQ_BMS_013_can_and_uds_values_consistent(bench):
    bench.set(pack_v=400.5, soc=72.5)
    assert bench.wait(lambda: abs(bench.frame("BMS_Status")["PackVoltage"] - 400.5) < 0.06)
    assert abs(bench.frame("BMS_Status")["SoC"] - 72.5) < 0.3
    assert bench.uds(b"\x22\x01\x00") == bytes.fromhex("6201000fa5")  # 4005 = 0x0FA5
    assert bench.uds(b"\x22\x01\x01") == bytes.fromhex("62010191")    # 145 = 0x91


@pytest.mark.req("REQ-BMS-016")
def test_REQ_BMS_016_malformed_uds_does_not_disturb_cyclic_tx(bench):
    garbage = [b"\x10", b"\x22", b"\x19", b"\x14", b"\x99\x01\x02", b"\x22\xFF",
               b"\x19\x02", b"\x14\xFF", b"\x10\xFF", b"\x3E\x00", b"\x27\x01\x02\x03"]
    for _ in range(3):
        for req in garbage:
            assert bench.uds(req) is not None, f"ECU did not answer {req.hex()}"
    frames = bench.capture("BMS_Status", 1.0)
    assert len(frames) >= 8, "cyclic transmission disturbed by malformed requests"
