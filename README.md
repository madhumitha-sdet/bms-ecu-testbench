# BMS ECU Test Bench

![CI](https://github.com/madhumitha-sdet/bms-ecu-testbench/actions/workflows/ci.yml/badge.svg)

A virtual **EV Battery Management System (BMS) ECU** with a requirements-driven **CAN / UDS test bench**,
built to demonstrate automotive ECU validation without any hardware. Runs on a laptop (macOS/Linux) and in CI.

## What it demonstrates

- **Requirements-based testing:** 16 requirements (`docs/requirements.md`), each mapped to tests by ID.
- **Automatic traceability matrix:** `docs/traceability.md` is regenerated after every run (PASS / FAIL / NOT COVERED).
- **CAN communication:** own DBC file, cyclic frames, alive counter, cycle-time and jitter checks.
- **UDS diagnostics (ISO 14229):** services 0x10, 0x22, 0x19, 0x14 with positive and negative response codes (NRCs).
- **Fault injection and DTC handling:** over/undervoltage, over-temperature, cell imbalance, recovery, DTC status lifecycle.
- **Test design techniques:** boundary value analysis, negative testing, state transitions, combinations, robustness and stress.
- **CI:** every push runs the suite on GitHub Actions and publishes the HTML report.

## Architecture

```mermaid
flowchart LR
    subgraph Tester["Test bench (pytest)"]
        T[Test cases<br/>REQ-BMS-xxx]
        L[CAN listener<br/>cantools decode]
        U[UDS client<br/>ISO-TP]
    end
    subgraph ECU["Virtual BMS ECU"]
        S[Simulated pack state<br/>voltage, temperature, SoC]
        F[Fault logic + DTC store]
        D[UDS server<br/>0x10 0x22 0x19 0x14]
    end
    BUS((Virtual CAN bus<br/>python-can udp_multicast))
    T -- inject faults --> S
    S --> F
    F -- BMS_Status / Cells / Fault 100 ms --> BUS
    BUS --> L
    U -- 0x7E0 request --> BUS
    BUS -- 0x7E8 response --> U
    BUS <--> D
    D --- F
    L --> T
    U --> T
```

## CAN database (`dbc/bms.dbc`)

| Message | ID | Cycle | Signals |
|---|---|---|---|
| BMS_Status | 0x100 | 100 ms | PackVoltage, PackCurrent, SoC, AliveCounter |
| BMS_Cells | 0x101 | 100 ms | Max/Min cell temperature, Max/Min cell voltage |
| BMS_Fault | 0x102 | 100 ms | OverVoltage, UnderVoltage, OverTemp, Imbalance, ContactorClosed |

UDS: request ID 0x7E0, response ID 0x7E8.

## Fault logic

| Fault | Condition | DTC | Contactor |
|---|---|---|---|
| Overvoltage | max cell > 4.25 V | 0x0A0001 | opens |
| Undervoltage | min cell < 2.80 V | 0x0A0002 | opens |
| Over-temperature | max cell temp > 60 degC | 0x0A0003 | opens |
| Imbalance | max - min cell > 0.10 V | 0x0A0004 | stays closed (warning) |

DTC status: `0x09` = active, `0x08` = healed (kept until cleared with 0x14 in the extended session).

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest
```

Outputs: `reports/report.html` (test report) and `docs/traceability.md` (requirement to test matrix).

Run the ECU standalone and poke it manually:

```bash
python bms_ecu/bms_sim.py      # terminal 1
python tests/uds_check.py      # terminal 2
```

## Project layout

```
bms_ecu/        virtual ECU (bms_sim.py) and UDS server (uds_server.py)
dbc/            CAN database
tests/          pytest suite and test bench (conftest.py)
docs/           requirements.md, traceability.md (generated)
.github/        CI workflow
```

## Roadmap

- [ ] UDS 0x27 Security Access (seed/key, lockout) with brute-force tests
- [ ] CAN / UDS fuzzer
- [ ] SecOC-style message authentication demo with replay-attack test
- [ ] Short TARA (ISO/SAE 21434 threat analysis) for the BMS
- [ ] CAPL test scripts for CANoe (same DBC)
- [ ] LLM-assisted test generation from requirement text

## How this maps to real projects

The tests talk to the ECU only through CAN and UDS, so the same test logic can later run against a real ECU
through a hardware interface (e.g. a Vector or CANable adapter) in a HIL setup by swapping the bus configuration.
