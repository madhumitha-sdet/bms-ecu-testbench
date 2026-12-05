"""UDS server (ISO 14229 over ISO-TP). Request ID 0x7E0, response ID 0x7E8.
Services: 0x10 session control, 0x22 read DID, 0x19 read DTC (sub 0x02), 0x14 clear DTC."""
import threading
import can
import isotp

REQ_ID, RESP_ID = 0x7E0, 0x7E8
VIN = b"BMSTESTBENCH00001"  # 17 bytes

# NRC codes
NRC_SERVICE_NOT_SUPPORTED = 0x11
NRC_SUBFUNC_NOT_SUPPORTED = 0x12
NRC_BAD_LENGTH = 0x13
NRC_OUT_OF_RANGE = 0x31
NRC_NOT_IN_SESSION = 0x7F


def nrc(sid, code):
    return bytes([0x7F, sid, code])


class UdsServer(threading.Thread):
    def __init__(self, ecu):
        super().__init__(daemon=True)
        self.ecu = ecu
        self.session = 0x01
        self.running = True
        self.notifier = can.Notifier(ecu.bus, [])
        addr = isotp.Address(isotp.AddressingMode.Normal_11bits, rxid=REQ_ID, txid=RESP_ID)
        self.stack = isotp.NotifierBasedCanStack(bus=ecu.bus, notifier=self.notifier, address=addr)

    def run(self):
        self.stack.start()
        while self.running:
            data = self.stack.recv(block=True, timeout=0.1)
            if data:
                resp = self.handle(bytes(data))
                if resp:
                    self.stack.send(resp)
        self.stack.stop()
        self.notifier.stop()

    def stop(self):
        self.running = False

    def read_did(self, did):
        s = self.ecu.state
        if did == 0xF190:
            return VIN
        if did == 0x0100:  # pack voltage, 0.1 V/bit
            return int(s["pack_v"] * 10).to_bytes(2, "big")
        if did == 0x0101:  # SoC, 0.5 %/bit
            return int(s["soc"] * 2).to_bytes(1, "big")
        return None

    def handle(self, req):
        sid = req[0]
        if sid == 0x10:
            if len(req) != 2:
                return nrc(sid, NRC_BAD_LENGTH)
            sub = req[1] & 0x7F
            if sub not in (0x01, 0x03):
                return nrc(sid, NRC_SUBFUNC_NOT_SUPPORTED)
            self.session = sub
            return bytes([0x50, sub, 0x00, 0x32, 0x01, 0xF4])
        if sid == 0x22:
            if len(req) < 3 or (len(req) - 1) % 2:
                return nrc(sid, NRC_BAD_LENGTH)
            out = bytearray([0x62])
            for i in range(1, len(req), 2):
                did = int.from_bytes(req[i:i + 2], "big")
                val = self.read_did(did)
                if val is None:
                    return nrc(sid, NRC_OUT_OF_RANGE)
                out += did.to_bytes(2, "big") + val
            return bytes(out)
        if sid == 0x19:
            if len(req) < 2:
                return nrc(sid, NRC_BAD_LENGTH)
            if req[1] != 0x02:
                return nrc(sid, NRC_SUBFUNC_NOT_SUPPORTED)
            if len(req) != 3:
                return nrc(sid, NRC_BAD_LENGTH)
            mask = req[2]
            out = bytearray([0x59, 0x02, 0xFF])
            for code, status in sorted(self.ecu.dtcs.items()):
                if status & mask:
                    out += code.to_bytes(3, "big") + bytes([status])
            return bytes(out)
        if sid == 0x14:
            if len(req) != 4:
                return nrc(sid, NRC_BAD_LENGTH)
            if self.session != 0x03:
                return nrc(sid, NRC_NOT_IN_SESSION)
            if req[1:4] != b"\xff\xff\xff":
                return nrc(sid, NRC_OUT_OF_RANGE)
            self.ecu.dtcs.clear()
            return bytes([0x54])
        return nrc(sid, NRC_SERVICE_NOT_SUPPORTED)
