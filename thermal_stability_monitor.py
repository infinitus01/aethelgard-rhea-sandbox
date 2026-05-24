import csv
import json
import math
import os
import threading
from dataclasses import dataclass
from datetime import datetime


file_lock = threading.Lock()


@dataclass
class MonitorConfig:
    drift_threshold: float = 0.05
    watch_threshold: float = 0.03
    collapse_limit: float = 0.50
    default_alpha: float = 0.007458
    default_beta: float = 0.043979


class ActionRouter:
    """Maps sandbox monitor states to simulated command recommendations."""

    @staticmethod
    def dispatch(battery_id, status, drift, brittleness, row_data):
        ambient_temp = float(row_data.get("ambient_temp_c") or row_data.get("cell_temp_c") or 25.0)

        if status == "FIELD_RECALL":
            return {
                "command_id": f"CMD-RECALL-{battery_id}",
                "operation": "PHYSICAL_RECALL",
                "parameters": {
                    "max_charge_rate": 0.0,
                    "terminal_lock_state": "LOCKED_AT_STATION",
                    "fault_code": "ERR-LATTICE-COLLAPSE-0x3",
                    "notify_maintenance": True,
                },
            }

        if (status == "FIELD_RISK" or brittleness > 0.40) and ambient_temp < 15.0:
            return {
                "command_id": f"CMD-WARMING-{battery_id}",
                "operation": "GEN_OPER_LOW_TEMP",
                "parameters": {
                    "max_charge_rate": 0.3,
                    "preheat_elements_active": True,
                    "vibration_damping_active": True,
                    "warning_code": "WRN-BRITTLE-RHEA-LOWTEMP",
                },
            }

        if status == "FIELD_RISK":
            return {
                "command_id": f"CMD-COOLING-{battery_id}",
                "operation": "DEGRADED_CHARGE_ACTIVE_COOLING",
                "parameters": {
                    "max_charge_rate": 0.5,
                    "cooling_fan_duty": 1.0,
                    "target_temp_c": 22.0,
                    "terminal_lock_state": "UNLOCKED",
                },
            }

        if status == "WATCH":
            return {
                "command_id": f"CMD-MONITOR-{battery_id}",
                "operation": "RE_ANNEAL_SUGGESTED",
                "parameters": {
                    "max_charge_rate": 1.0,
                    "schedule_thermal_recovery": True,
                },
            }

        return {
            "command_id": f"CMD-NORMAL-{battery_id}",
            "operation": "CONTINUE_MONITORING",
            "parameters": {
                "max_charge_rate": 2.0,
                "preheat_elements_active": False,
            },
        }


class ThermalStabilityMonitor:
    def __init__(self, config):
        self.config = config
        self.coefficients = self._load_coefficients()
        self.alloy_spec = self._load_alloy_spec()

    def _load_coefficients(self):
        if os.path.exists("calibrated_coefficients.json"):
            try:
                with open("calibrated_coefficients.json", "r", encoding="utf-8") as f:
                    data = json.load(f)
                alpha = data.get("alpha") or data.get("alpha_temperature_coefficient") or self.config.default_alpha
                beta = data.get("beta") or data.get("beta_charge_rate_coefficient") or self.config.default_beta
                print(f"[Twin] Loaded calibrated coefficients: alpha={alpha:.6f}, beta={beta:.6f}")
                return {"alpha": alpha, "beta": beta}
            except Exception as exc:
                print(f"[Warning] Failed to load calibrated coefficients, reverting to defaults: {exc}")

        return {"alpha": self.config.default_alpha, "beta": self.config.default_beta}

    def _load_alloy_spec(self):
        if os.path.exists("alloy_spec.json"):
            try:
                with open("alloy_spec.json", "r", encoding="utf-8") as f:
                    spec = json.load(f)
                print(
                    "[Material-Gen] Active Specification: "
                    f"{spec['alloy_generation']} "
                    f"(RSI: {spec['refractory_stabilization_index']})"
                )
                return spec
            except Exception as exc:
                print(f"[Warning] Failed to load alloy spec, reverting to Gen-1 behavior: {exc}")

        return None

    def _estimate_drift_rhea(self, row):
        temp = float(row.get("cell_temp_c", 25.0))
        charge_rate = float(row.get("charge_rate_c", 1.0))
        cycle = int(row.get("cycle_count", 0))
        ambient_temp = float(row.get("ambient_temp_c") or row.get("cell_temp_c") or 25.0)

        alpha = self.coefficients["alpha"]
        beta = self.coefficients["beta"]

        base_drift = ((temp * alpha) + (charge_rate * beta)) * (1.0 + cycle * 0.0008)

        if self.alloy_spec and self.alloy_spec.get("alloy_generation") == "GEN-2-REFRACTORY":
            rsi = self.alloy_spec["refractory_stabilization_index"]
            gamma = 0.45
            thermal_mitigation = 1.0 - (gamma * rsi * (max(0.0, temp - 25.0) / 100.0))
            drift = base_drift * max(0.2, thermal_mitigation)
        else:
            drift = base_drift

        baseline_brittleness = self.alloy_spec.get("brittleness_baseline", 0.15) if self.alloy_spec else 0.15
        cycle_fatigue = 0.06 * math.log(cycle + 1)
        low_temp_embrittlement = 0.018 * max(0.0, 20.0 - ambient_temp)
        brittleness = baseline_brittleness + cycle_fatigue + low_temp_embrittlement

        return round(drift, 4), round(brittleness, 4)

    def _determine_status(self, drift, brittleness):
        if drift >= self.config.collapse_limit:
            return "FIELD_RECALL"

        brittle_limit = self.alloy_spec.get("brittleness_threshold", 0.42) if self.alloy_spec else 0.42
        if brittleness >= brittle_limit:
            return "FIELD_RISK"

        if drift > self.config.drift_threshold:
            return "FIELD_RISK"
        if drift > self.config.watch_threshold:
            return "WATCH"
        return "STABLE"

    def _log_audit_entry(self, battery_id, status, drift, brittleness, row_timestamp=None):
        entry = {
            "battery_id": battery_id,
            "status": status,
            "estimated_drift": drift,
            "estimated_brittleness": brittleness,
            "log_timestamp": row_timestamp or datetime.utcnow().isoformat() + "Z",
        }
        with file_lock:
            with open("auditor_audit_log.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")

    def process_telemetry(self, csv_path):
        reports = []
        commands = []

        if not os.path.exists(csv_path):
            print(f"[Error] Telemetry file '{csv_path}' not found.")
            return reports, commands

        with open(csv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                battery_id = row["battery_id"]
                drift, brittleness = self._estimate_drift_rhea(row)
                status = self._determine_status(drift, brittleness)
                ambient_temp = float(row.get("ambient_temp_c") or row.get("cell_temp_c") or 25.0)

                health_score = round(max(0.0, 1.0 - drift - (brittleness * 0.3)), 2)
                if status == "FIELD_RECALL":
                    health_score = 0.0

                if status == "FIELD_RECALL":
                    recommended_action = "isolate_and_recall"
                elif status == "FIELD_RISK":
                    recommended_action = "apply_low_temp_preheat" if ambient_temp < 15.0 else "restrict_charge_and_cool"
                elif status == "WATCH":
                    recommended_action = "schedule_thermal_recovery"
                else:
                    recommended_action = "continue_monitoring"

                report = {
                    "battery_id": battery_id,
                    "thermal_stability_score": health_score,
                    "estimated_crystalline_drift": drift,
                    "estimated_brittleness": brittleness,
                    "status": status,
                    "recommended_action": recommended_action,
                }
                command = ActionRouter.dispatch(battery_id, status, drift, brittleness, row)

                reports.append(report)
                commands.append(command)
                self._log_audit_entry(battery_id, status, drift, brittleness, row.get("timestamp"))

        return reports, commands


if __name__ == "__main__":
    test_csv = "telemetry_data.csv"

    if not os.path.exists(test_csv):
        with open(test_csv, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["battery_id", "timestamp", "cell_temp_c", "ambient_temp_c", "charge_rate_c", "cycle_count"])
            writer.writerow(["BAT-RHEA-004", "2026-05-23T08:00:00Z", "18.5", "10.0", "2.0", "240"])

    monitor = ThermalStabilityMonitor(MonitorConfig())
    reports, commands = monitor.process_telemetry(test_csv)

    print("\n--- [Aethelgard Audit Report] ---")
    print(json.dumps(reports, indent=2))

    print("\n--- [ActionRouter Dispatched Commands] ---")
    print(json.dumps(commands, indent=2))

    with open("aethelgard_thermal_reports.json", "w", encoding="utf-8") as f:
        json.dump(reports, f, indent=2)

    with open("aethelgard_action_commands.json", "w", encoding="utf-8") as f:
        json.dump(commands, f, indent=2)

