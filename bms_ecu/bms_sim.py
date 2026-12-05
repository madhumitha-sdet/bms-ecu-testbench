"""Virtual BMS ECU: periodic CAN frames, fault logic, DTC store.
Run:  python bms_ecu/bms_sim.py   (from project root)"""
import time
import cantools
import can

DBC = "dbc/bms.dbc"
CYCLE = 0.1  # 100 ms

# Fault thresholds (REQ-BMS-001..004)
OV_LIMIT = 4.25    # V per cell
UV_LIMIT = 2.80    # V per cell
OT_LIMIT = 60      # degC
IMB_LIMIT = 0.10   # V max-min cell spread

# DTC codes (3 bytes) for each fault flag
DTC_TABLE = {
    "OverVoltage": 0x0A0001,
    "UnderVoltage": 0x0A0002,
    "OverTemp": 0x0A0003,
    "Imbalance": 0x0A0004,
}
# UDS status byte: 0x09 = testFailed + confirmed (active), 0x08 = confirmed only (healed)
ACTIVE, HEALED = 0x09, 0x08


class BmsEcu:
    def __init__(self, channel="224.0.0.1"):
        self.db = cantools.database.load_file(DBC)
        self.bus = can.Bus(interface="udp_multicast", channel=channel, receive_own_messages=False)
        self.counter = 0
        self.dtcs = {}  # dtc_code -> status
        # Simulated physical state (tests change these to inject faults)
        self.state = dict(pack_v=380.0, pack_i=20.0, soc=80.0,
                          max_t=30, min_t=28, max_cell=3.95, min_cell=3.93)

    def faults(self):
        s = self.state
        return dict(
            OverVoltage=int(s["max_cell"] > OV_LIMIT),
            UnderVoltage=int(s["min_cell"] < UV_LIMIT),
            OverTemp=int(s["max_t"] > OT_LIMIT),
            Imbalance=int(s["max_cell"] - s["min_cell"] > IMB_LIMIT),
        )

    def update_dtcs(self, faults):
        for name, code in DTC_TABLE.items():
            if faults[name]:
                self.dtcs[code] = ACTIVE
            elif code in self.dtcs:
                self.dtcs[code] = HEALED

    def send(self, name, data):
        msg = self.db.get_message_by_name(name)
        self.bus.send(can.Message(arbitration_id=msg.frame_id,
                                  data=msg.encode(data), is_extended_id=False))

    def step(self):
        s = self.state
        f = self.faults()
        self.update_dtcs(f)
        contactor = int(not (f["OverVoltage"] or f["UnderVoltage"] or f["OverTemp"]))
        self.send("BMS_Status", dict(PackVoltage=s["pack_v"], PackCurrent=s["pack_i"],
                                     SoC=s["soc"], AliveCounter=self.counter))
        self.send("BMS_Cells", dict(MaxCellTemp=s["max_t"], MinCellTemp=s["min_t"],
                                    MaxCellVoltage=s["max_cell"], MinCellVoltage=s["min_cell"]))
        self.send("BMS_Fault", dict(**f, ContactorClosed=contactor))
        self.counter = (self.counter + 1) % 16

    def run(self):
        try:
            from .uds_server import UdsServer
        except ImportError:
            from uds_server import UdsServer
        UdsServer(self).start()
        print("BMS ECU + UDS server running. Ctrl+C to stop.")
        while True:
            self.step()
            time.sleep(CYCLE)


if __name__ == "__main__":
    BmsEcu().run()
