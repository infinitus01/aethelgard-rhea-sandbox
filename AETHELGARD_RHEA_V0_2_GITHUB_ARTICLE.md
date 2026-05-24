# Aethelgard RHEA v0.2: Sandbox Digital-Twin Monitor for Thermal Drift and Low-Temperature Brittleness Routing

Status: engineering note  
Date: 2026-05-23  
Scope: local sandbox prototype, not production safety validation

## Summary

Aethelgard RHEA v0.2 is a local sandbox prototype for reviewing how a battery-pack digital-twin workflow could separate two risk channels:

- estimated crystalline drift under thermal and charge-rate stress
- low-temperature mechanical brittleness risk represented by a proxy brittleness index

The current workspace models a refractory-stabilized HEA variant containing W/Mo additions through a configurable material specification. The model introduces a refractory stabilization index (RSI) as a drift-mitigation term and a brittleness index (BI) as a low-temperature mechanical risk signal.

This repository state should be read as an engineering scaffold. It is not safety certification, regulatory approval, production release approval, or physical proof of real metallurgical behavior.

## Why This Prototype Exists

Battery swapping and fleet charging workflows repeatedly expose packs to charging, handling, storage, connector insertion, and environmental changes. A single thermal-risk score can hide different failure mechanisms. In this sandbox, thermal drift and low-temperature brittleness are represented as separate channels so that the controller can route different responses:

- high drift at normal temperature can route to restricted charge and active cooling
- high brittleness under cold ambient conditions can route to low-temperature preheat behavior
- severe drift can route to an isolation or recall-style simulated command

The purpose is to test control-loop structure and audit traceability before any stronger material or hardware claim is made.

## Current Model Inputs

The current v0.2 run uses the following local files:

| File | Role |
| --- | --- |
| `alloy_spec.json` | Defines the active material assumptions, including RSI and brittleness thresholds. |
| `calibrated_coefficients.json` | Provides calibrated drift coefficients for the sandbox monitor. |
| `telemetry_data.csv` | Sequential telemetry input with cell temperature, ambient temperature, charge rate, and cycle count. |
| `thermal_stability_monitor.py` | Computes estimated drift, estimated brittleness, state, recommendation, command output, and audit logs. |
| `aethelgard_thermal_reports.json` | Latest monitor report output. |
| `aethelgard_action_commands.json` | Latest simulated ActionRouter command output. |
| `auditor_audit_log.jsonl` | Append-only audit trail using event-derived timestamps when available. |

The active telemetry schema includes:

```text
battery_id,timestamp,cell_temp_c,ambient_temp_c,charge_rate_c,cycle_count
```

For the current RHEA cold-condition test case, `BAT-RHEA-004` uses `ambient_temp_c = 10.0`.

## Model Behavior

The monitor estimates crystalline drift from cell temperature, charge rate, cycle count, and calibrated coefficients. When the active material specification is `GEN-2-REFRACTORY`, RSI applies a modeled mitigation term to the thermal drift estimate.

The brittleness index is computed from:

- a baseline brittleness value from `alloy_spec.json`
- a cycle-dependent fatigue term
- a low-temperature embrittlement term based on ambient temperature below 20 C

The status logic currently uses:

- `FIELD_RECALL` when estimated drift reaches the collapse limit
- `FIELD_RISK` when brittleness exceeds the configured threshold or drift exceeds the risk threshold
- `WATCH` for lower drift warning states
- `STABLE` otherwise

The ActionRouter then maps status and ambient conditions to simulated command recommendations.

## Verified v0.2 Runtime Snapshot

The current local run completed with syntax and runtime checks:

```powershell
C:\PY\venv\Scripts\python.exe -m py_compile thermal_stability_monitor.py
C:\PY\venv\Scripts\python.exe thermal_stability_monitor.py
```

The latest output contains 20 command events:

| Operation | Count |
| --- | ---: |
| `DEGRADED_CHARGE_ACTIVE_COOLING` | 11 |
| `PHYSICAL_RECALL` | 4 |
| `GEN_OPER_LOW_TEMP` | 5 |

For `BAT-RHEA-004`, all five cold-condition telemetry rows routed to:

```json
{
  "battery_id": "BAT-RHEA-004",
  "status": "FIELD_RISK",
  "recommended_action": "apply_low_temp_preheat",
  "operation": "GEN_OPER_LOW_TEMP"
}
```

The observed RHEA proxy values in this run were:

| Metric | Observed Range |
| --- | ---: |
| estimated crystalline drift | 0.2693 to 0.3004 |
| estimated brittleness | 0.6591 |
| ambient temperature | 10.0 C |

This confirms that the cold-condition branch is reachable from the active telemetry file and that the monitor no longer depends on fallback inference from `cell_temp_c` for this scenario.

## What The Current Validation Does And Does Not Prove

The current validation proves local software consistency for this sandbox configuration:

- the telemetry schema includes `ambient_temp_c`
- calibrated coefficient keys are mapped correctly
- the monitor runs without a dataclass import failure
- the demo-data block does not overwrite existing telemetry when `telemetry_data.csv` exists
- low-temperature RHEA rows route to `GEN_OPER_LOW_TEMP`
- generated reports and command output agree on `apply_low_temp_preheat`
- audit log entries preserve source event timestamps

It does not prove:

- that W/Mo additions physically provide the modeled RSI benefit
- that BI directly measures crack initiation or crack growth
- that preheat behavior prevents brittle fracture in a real pack
- that the simulated ActionRouter command was accepted by real BMS hardware
- that the system is ready for field deployment

The current outputs are suitable for software review and next-stage experiment planning, not for safety approval.

## Known Engineering Caveat

In v0.2, `command_id` represents the current command recommendation type for a pack. Multiple telemetry rows can therefore produce repeated IDs such as:

```text
CMD-WARMING-BAT-RHEA-004
```

This is acceptable if downstream consumers treat `command_id` as a stable command class. It is not sufficient if downstream event streaming or historical storage requires a unique event key.

The proposed v0.3 direction is to separate these fields:

| Field | Purpose |
| --- | --- |
| `command_id` | Stable command class, useful for grouping current recommendation type. |
| `event_id` | Unique event identifier for event streams and historical databases. |
| `source_timestamp` | Telemetry-derived timestamp. |
| `schema_version` | Explicit command schema version, for example `action_command.v0.3`. |

Example:

```json
{
  "command_id": "CMD-WARMING-BAT-RHEA-004",
  "event_id": "CMD-WARMING-BAT-RHEA-004-20260523T080000Z-a13f92c1",
  "source_timestamp": "2026-05-23T08:00:00Z",
  "schema_version": "action_command.v0.3"
}
```

## v0.3 Priorities

The next engineering pass should focus on:

1. adding unique `event_id` generation for ActionRouter output
2. adding BI hysteresis or trend filtering to avoid single-window threshold noise
3. adding a BMS handshake abstraction with accepted, rejected, overridden, and failed command states
4. adding uncertainty fields for drift, BI, and route confidence
5. preserving conservative wording in reports and dashboard labels

## Repository Positioning

This project is best presented on GitHub as a reproducible engineering prototype:

- a sandbox digital-twin state machine
- a telemetry-to-command routing example
- a structured audit artifact for future validation work

It should not be presented as a validated RHEA battery material, commercial BMS product, field-ready safety system, or certified pack-control method.

## Minimal Reproduction

From the repository/workspace root:

```powershell
C:\PY\venv\Scripts\python.exe thermal_stability_monitor.py
```

Expected generated files:

```text
aethelgard_thermal_reports.json
aethelgard_action_commands.json
auditor_audit_log.jsonl
```

For review, inspect the RHEA rows in:

```text
telemetry_data.csv
aethelgard_thermal_reports.json
aethelgard_action_commands.json
```

