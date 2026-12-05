"""Manual UDS check. Start the ECU first, then run: python tests/uds_check.py"""
import can
import isotp

bus = can.Bus(interface="udp_multicast", channel="224.0.0.1")
notifier = can.Notifier(bus, [])
addr = isotp.Address(isotp.AddressingMode.Normal_11bits, rxid=0x7E8, txid=0x7E0)
stack = isotp.NotifierBasedCanStack(bus=bus, notifier=notifier, address=addr)
stack.start()


def req(data):
    stack.send(bytes(data))
    r = stack.recv(block=True, timeout=2)
    print(bytes(data).hex(), "->", bytes(r).hex() if r else "NO RESPONSE")


for r in ([0x10, 0x03], [0x22, 0x01, 0x00], [0x22, 0xF1, 0x90], [0x19, 0x02, 0xFF],
          [0x14, 0xFF, 0xFF, 0xFF], [0x10, 0x99], [0x22, 0x99, 0x99], [0x27, 0x01]):
    req(r)

stack.stop()
notifier.stop()
bus.shutdown()
