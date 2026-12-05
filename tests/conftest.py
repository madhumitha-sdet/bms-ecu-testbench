"""Test bench: starts the virtual ECU + UDS server in-process, attaches a tester node
(CAN listener + ISO-TP client) and generates docs/traceability.md after each run."""
import pathlib
import re
import threading
import time

import can
import isotp
import pytest

from bms_ecu.bms_sim import BmsEcu
from bms_ecu.uds_server import UdsServer, REQ_ID, RESP_ID

CHANNEL = "224.0.0.1"
DEFAULT_STATE = dict(pack_v=380.0, pack_i=20.0, soc=80.0,
                     max_t=30, min_t=28, max_cell=3.95, min_cell=3.93)


class Capture(can.Listener):
    """Records every decoded BMS frame with a monotonic timestamp."""

    def __init__(self, db):
        self.db = db
        self.log = []      # (timestamp, name, signals)
        self.latest = {}   # name -> signals

    def on_message_received(self, msg):
        try:
            m = self.db.get_message_by_frame_id(msg.arbitration_id)
        except KeyError:
            return
        sig = m.decode(msg.data)
        self.latest[m.name] = sig
        self.log.append((time.monotonic(), m.name, sig))


class EcuLoop(threading.Thread):
    def __init__(self, ecu):
        super().__init__(daemon=True)
        self.ecu = ecu
        self.stop_evt = threading.Event()

    def run(self):
        while not self.stop_evt.is_set():
            self.ecu.step()
            time.sleep(0.1)


class Bench:
    def __init__(self, ecu, server, cap, stack):
        self.ecu, self.server, self.cap, self.stack = ecu, server, cap, stack

    # --- stimulation / observation
    def set(self, **state):
        self.ecu.state.update(state)

    def frame(self, name):
        return self.cap.latest.get(name)

    def wait(self, cond, timeout=2.0, step=0.02):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                if cond():
                    return True
            except (TypeError, KeyError):
                pass
            time.sleep(step)
        return False

    def capture(self, name, seconds):
        start = len(self.cap.log)
        time.sleep(seconds)
        return [(t, s) for (t, n, s) in self.cap.log[start:] if n == name]

    # --- UDS
    def _drain(self):
        while self.stack.available():
            self.stack.recv()

    def uds(self, req, timeout=1.0):
        self._drain()
        self.stack.send(bytes(req))
        r = self.stack.recv(block=True, timeout=timeout)
        return bytes(r) if r else None

    def reset(self):
        self.ecu.state.update(DEFAULT_STATE)
        time.sleep(0.3)
        self.ecu.dtcs.clear()
        self.server.session = 0x01
        self._drain()


@pytest.fixture(scope="session")
def bench():
    ecu = BmsEcu(CHANNEL)
    loop = EcuLoop(ecu)
    loop.start()
    server = UdsServer(ecu)
    server.start()
    bus = can.Bus(interface="udp_multicast", channel=CHANNEL)
    cap = Capture(ecu.db)
    notifier = can.Notifier(bus, [cap])
    addr = isotp.Address(isotp.AddressingMode.Normal_11bits, rxid=RESP_ID, txid=REQ_ID)
    stack = isotp.NotifierBasedCanStack(bus=bus, notifier=notifier, address=addr)
    stack.start()
    time.sleep(0.5)
    yield Bench(ecu, server, cap, stack)
    # Stop all threads that read from a bus BEFORE shutting the buses down
    loop.stop_evt.set()
    loop.join(timeout=2)
    server.stop()
    server.join(timeout=2)
    stack.stop()
    notifier.stop()
    bus.shutdown()
    ecu.bus.shutdown()


@pytest.fixture(autouse=True)
def clean_state(bench):
    bench.reset()
    yield


# ---------------- requirement traceability ----------------
RESULTS = {}  # requirement id -> [(test name, outcome)]


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.when == "call" or (rep.when == "setup" and rep.outcome != "passed"):
        for marker in item.iter_markers("req"):
            for rid in marker.args:
                RESULTS.setdefault(rid, []).append((item.name, rep.outcome))


def pytest_sessionfinish(session, exitstatus):
    reqs = {}
    req_file = pathlib.Path("docs/requirements.md")
    if req_file.exists():
        for line in req_file.read_text().splitlines():
            m = re.match(r"\|\s*(REQ-BMS-\d{3})\s*\|\s*([^|]+)\|", line)
            if m:
                reqs[m.group(1)] = m.group(2).strip()
    out = ["# Requirements Traceability Matrix (auto-generated)", "",
           f"Generated: {time.strftime('%Y-%m-%d %H:%M')}", "",
           "| Requirement | Description | Tests | Result |", "|---|---|---|---|"]
    for rid in sorted(set(reqs) | set(RESULTS)):
        tests = RESULTS.get(rid, [])
        passed = sum(1 for _, o in tests if o == "passed")
        if not tests:
            result = "NOT COVERED"
        elif passed == len(tests):
            result = f"PASS ({passed}/{len(tests)})"
        else:
            result = f"FAIL ({passed}/{len(tests)} passed)"
        names = "<br>".join(n for n, _ in tests) or "-"
        out.append(f"| {rid} | {reqs.get(rid, '(not in requirements.md)')} | {names} | {result} |")
    pathlib.Path("docs").mkdir(exist_ok=True)
    pathlib.Path("docs/traceability.md").write_text("\n".join(out) + "\n")
