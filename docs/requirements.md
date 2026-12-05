# BMS ECU Requirements Specification

Virtual EV Battery Management System ECU (test bench project). Each requirement has a unique ID.
Tests reference these IDs with `@pytest.mark.req("REQ-BMS-xxx")` and test names containing the ID;
`docs/traceability.md` is generated automatically after every test run.

CAN IDs: BMS_Status 0x100, BMS_Cells 0x101, BMS_Fault 0x102 (see `dbc/bms.dbc`). UDS: request 0x7E0, response 0x7E8.

## Functional requirements (fault handling)

| ID | Requirement | Priority |
|---|---|---|
| REQ-BMS-001 | If max cell voltage > 4.25 V, the BMS shall set OverVoltage=1, store DTC 0x0A0001 and open the contactor (ContactorClosed=0). | High |
| REQ-BMS-002 | If min cell voltage < 2.80 V, the BMS shall set UnderVoltage=1, store DTC 0x0A0002 and open the contactor. | High |
| REQ-BMS-003 | If max cell temperature > 60 degC, the BMS shall set OverTemp=1, store DTC 0x0A0003 and open the contactor. | High |
| REQ-BMS-004 | If cell voltage spread (max - min) > 0.10 V, the BMS shall set Imbalance=1 and store DTC 0x0A0004; the contactor shall stay closed (warning only). | Medium |
| REQ-BMS-007 | Fault thresholds shall be exclusive: a value exactly at the limit shall not raise a fault; a value just beyond it shall. | High |
| REQ-BMS-014 | When a fault condition disappears, the fault flag shall clear and the contactor shall close again; the DTC shall remain stored with status 0x08 (confirmed, not active). | High |
| REQ-BMS-015 | With several simultaneous faults, all corresponding flags and DTCs shall be set and the contactor shall be open. | High |

## Functional requirements (CAN communication)

| ID | Requirement | Priority |
|---|---|---|
| REQ-BMS-005 | BMS_Status, BMS_Cells and BMS_Fault shall be transmitted cyclically every 100 ms (mean 100 ms +/- 20 ms, no gap above 250 ms). | High |
| REQ-BMS-006 | The AliveCounter in BMS_Status shall increment by 1 per frame and wrap from 15 to 0. | Medium |
| REQ-BMS-013 | Values on CAN and over UDS shall be consistent: PackVoltage (0.1 V/bit) and SoC (0.5 %/bit) signals shall match DIDs 0x0100 and 0x0101. | Medium |
| REQ-BMS-016 | Malformed or unsupported UDS requests shall not disturb cyclic CAN transmission. | High |

## Diagnostic requirements (UDS, ISO 14229)

| ID | Requirement | Priority |
|---|---|---|
| REQ-BMS-008 | Service 0x10 shall support sessions 0x01 (default) and 0x03 (extended); unknown sub-function shall return NRC 0x12, wrong length NRC 0x13. | High |
| REQ-BMS-009 | Service 0x22 shall return DIDs 0xF190 (VIN), 0x0100 (pack voltage), 0x0101 (SoC), also several DIDs in one request; unknown DID shall return NRC 0x31, wrong length NRC 0x13. | High |
| REQ-BMS-010 | Service 0x19 sub-function 0x02 shall return stored DTCs filtered by status mask; other sub-functions shall return NRC 0x12, wrong length NRC 0x13. | High |
| REQ-BMS-011 | Service 0x14 shall clear all DTCs (group 0xFFFFFF) only in the extended session (otherwise NRC 0x7F); an invalid group shall return NRC 0x31, wrong length NRC 0x13; an active fault shall re-set its DTC after clearing. | High |
| REQ-BMS-012 | Unsupported services shall return NRC 0x11 (serviceNotSupported). | Medium |
