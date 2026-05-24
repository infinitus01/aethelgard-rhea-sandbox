# Aethelgard RHEA Sandbox

Aethelgard RHEA v0.2 is a reproducible sandbox prototype for a battery-pack digital-twin routing workflow. It separates estimated thermal crystalline drift from a low-temperature brittleness proxy, then maps the resulting risk state to simulated ActionRouter recommendations.

This repository is an engineering prototype. It is not safety certification, regulatory approval, production release approval, or physical proof of real metallurgical behavior.

## What Can Be Reproduced

The current files reproduce the local software workflow:

```text
telemetry_data.csv
  -> thermal_stability_monitor.py
  -> aethelgard_thermal_reports.json
  -> aethelgard_action_commands.json
  -> auditor_audit_log.jsonl
```

The included cold-condition RHEA example uses `BAT-RHEA-004` with `ambient_temp_c = 10.0`. Running the monitor should route those rows to:

```text
status = FIELD_RISK
recommended_action = apply_low_temp_preheat
operation = GEN_OPER_LOW_TEMP
```

## Files

| File | Purpose |
| --- | --- |
| `thermal_stability_monitor.py` | Main sandbox monitor and ActionRouter implementation. |
| `alloy_spec.json` | Material-assumption configuration for the refractory-stabilized HEA variant. |
| `calibrated_coefficients.json` | Drift coefficient configuration used by the monitor. |
| `telemetry_data.csv` | Sample telemetry input. |
| `aethelgard_thermal_reports.json` | Example monitor output from the validated v0.2 run. |
| `aethelgard_action_commands.json` | Example simulated command output from the validated v0.2 run. |
| `AETHELGARD_RHEA_V0_2_GITHUB_ARTICLE.md` | Engineering note describing scope, behavior, caveats, and v0.3 priorities. |

## Run

Use Python 3.11 or newer.

```powershell
python thermal_stability_monitor.py
```

The script reads `telemetry_data.csv` and writes:

```text
aethelgard_thermal_reports.json
aethelgard_action_commands.json
auditor_audit_log.jsonl
```

## Current Boundary

The current validation demonstrates local software consistency only. It does not prove:

- W/Mo additions physically provide the modeled RSI benefit
- the brittleness index directly detects crack initiation or crack growth
- low-temperature preheat prevents brittle fracture in real packs
- simulated commands are accepted by real BMS hardware
- the system is ready for field deployment

For details, see [AETHELGARD_RHEA_V0_2_GITHUB_ARTICLE.md](AETHELGARD_RHEA_V0_2_GITHUB_ARTICLE.md).

