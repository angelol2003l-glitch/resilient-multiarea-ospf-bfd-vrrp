"""Validate FRR, keepalived, Prometheus, Alertmanager, and Grafana lab artifacts.

Usage:
    python scripts/validate_configs.py          # validates present artifacts
    python scripts/validate_configs.py --strict # requires all artifacts present
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

ROOT = Path(__file__).resolve().parent.parent

CORE_ROUTERS = ["R1", "R2", "R3", "R4"]
EDGE_ROUTERS = ["EDGE-W1", "EDGE-W2", "EDGE-E1", "EDGE-E2"]
ALL_ROUTERS = CORE_ROUTERS + EDGE_ROUTERS

EXPECTED_VRRP = {
    "EDGE-W1": ("10", "MASTER", "172.16.10.1/24"),
    "EDGE-W2": ("10", "BACKUP", "172.16.10.1/24"),
    "EDGE-E1": ("20", "MASTER", "172.16.20.1/24"),
    "EDGE-E2": ("20", "BACKUP", "172.16.20.1/24"),
}


def check_frr(errors: list[str], checked: list[str], strict: bool) -> None:
    frr_dir = ROOT / "configs" / "frr"
    for name in ALL_ROUTERS:
        path = frr_dir / f"{name}-frr.conf"
        if not path.exists():
            if strict:
                errors.append(f"Missing FRR config: {path.relative_to(ROOT)}")
            continue
        text = path.read_text(encoding="utf-8")
        if "router ospf" not in text:
            errors.append(f"{path.name}: missing 'router ospf'")
        if "profile fast-ring" not in text or "ip ospf bfd" not in text:
            errors.append(f"{path.name}: missing BFD fast-ring config")
        if name in CORE_ROUTERS and "area 0 authentication message-digest" not in text:
            errors.append(f"{path.name}: missing Area 0 MD5 authentication")
        checked.append(str(path.relative_to(ROOT)))


def check_keepalived(errors: list[str], checked: list[str], strict: bool) -> None:
    kp_dir = ROOT / "configs" / "keepalived"
    for name, (vrid, state, vip) in EXPECTED_VRRP.items():
        path = kp_dir / f"keepalived-{name}.conf"
        if not path.exists():
            if strict:
                errors.append(f"Missing keepalived config: {path.relative_to(ROOT)}")
            continue
        text = path.read_text(encoding="utf-8")
        for token in (f"virtual_router_id {vrid}", f"state {state}", vip, "unicast_peer"):
            if token not in text:
                errors.append(f"{path.name}: missing '{token}'")
        checked.append(str(path.relative_to(ROOT)))


def check_yaml(errors: list[str], checked: list[str], strict: bool) -> None:
    prom_path = ROOT / "configs" / "monitoring" / "prometheus.yml"
    alerts_path = ROOT / "configs" / "monitoring" / "alerts.yml"

    if prom_path.exists():
        if yaml is None:
            errors.append("PyYAML is required to validate prometheus.yml")
        else:
            data = yaml.safe_load(prom_path.read_text(encoding="utf-8"))
            jobs = {j.get("job_name"): j for j in data.get("scrape_configs", [])}
            if "frr-fabric" not in jobs:
                errors.append("prometheus.yml: missing job 'frr-fabric'")
            else:
                targets = jobs["frr-fabric"].get("static_configs", [])
                if len(targets) != 8:
                    errors.append(f"prometheus.yml: expected 8 frr-fabric targets, got {len(targets)}")
            if "blackbox-icmp" not in jobs:
                errors.append("prometheus.yml: missing job 'blackbox-icmp'")
            checked.append(str(prom_path.relative_to(ROOT)))
    elif strict:
        errors.append(f"Missing Prometheus config: {prom_path.relative_to(ROOT)}")

    if alerts_path.exists():
        if yaml is None:
            errors.append("PyYAML is required to validate alerts.yml")
        else:
            data = yaml.safe_load(alerts_path.read_text(encoding="utf-8"))
            rules = []
            for group in data.get("groups", []):
                rules.extend(group.get("rules", []))
            names = {r.get("alert") for r in rules}
            expected = {"BFDPeerDown", "OSPFNeighborLost", "RouterDown", "EndpointUnreachable"}
            missing = sorted(expected - names)
            if missing:
                errors.append(f"alerts.yml: missing rules {missing}")
            checked.append(str(alerts_path.relative_to(ROOT)))
    elif strict:
        errors.append(f"Missing alerts config: {alerts_path.relative_to(ROOT)}")


def check_json(errors: list[str], checked: list[str], strict: bool) -> None:
    targets = [
        ROOT / "configs" / "monitoring" / "grafana-dashboard.json",
        ROOT / "evidence" / "alerts-firing.json",
        ROOT / "evidence" / "alerts-resolved.json",
    ]
    for path in targets:
        if not path.exists():
            if strict:
                errors.append(f"Missing JSON artifact: {path.relative_to(ROOT)}")
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"{path.relative_to(ROOT)}: invalid JSON ({exc})")
            continue
        if path.name == "grafana-dashboard.json":
            panels = payload.get("dashboard", {}).get("panels", [])
            if len(panels) < 6:
                errors.append(f"grafana-dashboard.json: expected >= 6 panels, got {len(panels)}")
        checked.append(str(path.relative_to(ROOT)))


def check_docker(errors: list[str], checked: list[str], strict: bool) -> None:
    df = ROOT / "docker" / "frr-lab" / "Dockerfile"
    sh = ROOT / "docker" / "frr-lab" / "start-frr-lab.sh"
    for path in (df, sh):
        if not path.exists():
            if strict:
                errors.append(f"Missing Docker file: {path.relative_to(ROOT)}")
            continue
        raw = path.read_bytes()
        if path.suffix == ".sh" and b"\r\n" in raw:
            errors.append(f"{path.relative_to(ROOT)}: contains CRLF line endings")
        checked.append(str(path.relative_to(ROOT)))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--strict", action="store_true", help="Fail if any expected artifact is missing.")
    args = parser.parse_args()

    errors: list[str] = []
    checked: list[str] = []

    check_docker(errors, checked, args.strict)
    check_frr(errors, checked, args.strict)
    check_keepalived(errors, checked, args.strict)
    check_yaml(errors, checked, args.strict)
    check_json(errors, checked, args.strict)

    print(f"Validated {len(checked)} artifact(s) (strict={args.strict}).")
    for item in checked:
        print(f"  OK  {item}")

    if errors:
        print("\nValidation errors:", file=sys.stderr)
        for err in errors:
            print(f"  FAIL  {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
