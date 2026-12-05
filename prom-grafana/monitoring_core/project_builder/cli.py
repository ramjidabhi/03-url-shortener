#!/usr/bin/env python3
"""Universal Auto-Monitoring Platform — Project CLI (Prometheus + Grafana Core)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..registry import reconcile_prometheus_dir
from ..verifier import build_readiness_report
from .detector import detect_project
from .generator import apply_project, build_plan, remove_project


def _default_prometheus_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "prometheus"


def _resolve_default_project(project_arg: Path | None) -> Path:
    if project_arg is not None:
        return project_arg.expanduser().resolve()
    platform_root = Path(__file__).resolve().parents[2]
    cwd = Path.cwd().resolve()
    if cwd == platform_root or platform_root in cwd.parents:
        return platform_root.parent
    return cwd


def print_report(report: dict) -> None:
    print("\n========== PROJECT ANALYSIS ==========")
    for key in ("project_name", "project_id", "languages", "frameworks", "databases", "instrumentation"):
        print(f"{key.replace('_', ' ').title():<22}: {report.get(key)}")
    print(f"{'Confidence':<22}: {report.get('confidence')} ({report.get('confidence_score', '?')}/100)")
    print(f"{'Port Confidence':<22}: {report.get('port_confidence')} (hints: {report.get('port_hints') or 'none'})")
    print(f"{'Override File':<22}: {'.monitoring.yml loaded' if report.get('override_file_used') else 'none'}")
    print(f"{'Evidence Files':<22}: {report.get('evidence')}")
    if report.get("evidence_details"):
        print("Evidence Details:")
        for item in report["evidence_details"][:12]:
            print(f"  - [{item['category']}] {item['value']} <- {item['source']} ({item['signal']})")


def print_readiness(readiness: dict) -> None:
    print("\n========== MONITORING READINESS REPORT ==========")
    print(f"Overall Status   : {readiness.get('overall_status')}")
    print(f"Detected Contract: {readiness.get('detected_contract')}")
    prom = readiness.get("prometheus_targets", {})
    print(f"Prometheus Target: {prom.get('up', 0)}/{prom.get('total', 0)} UP")
    graf = readiness.get("grafana", {})
    print(f"Grafana Health   : {'healthy' if graf.get('healthy') else 'unreachable'} ({graf.get('dashboard_status')})")
    print("Panel Readiness:")
    for panel_name, info in (readiness.get("panels") or {}).items():
        print(f"  - {panel_name:<22}: [{info['state']}] {info['reason']}")


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="monitoring_cli.py project",
        description="Prometheus + Grafana automatic detection, target registration & dashboard generator.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="Detect languages, frameworks, databases, ports, and confidence.")
    scan.add_argument("project", nargs="?", type=Path, default=None)
    scan.add_argument("--project-id")
    scan.add_argument("--json", action="store_true")

    plan = sub.add_parser("plan", help="Preview generated files and warnings; makes no changes.")
    plan.add_argument("project", nargs="?", type=Path, default=None)
    plan.add_argument("--project-id")
    plan.add_argument("--auto", action="store_true", help="Auto-fill metrics-target from detected port.")
    plan.add_argument("--port", type=int, default=None)
    plan.add_argument("--metrics-target")
    plan.add_argument("--metrics-path", default="/metrics")
    plan.add_argument("--environment", default="development")

    apply = sub.add_parser("apply", help="Create monitoring bundle, File-SD target, alert rules & Grafana dashboard.")
    apply.add_argument("project", nargs="?", type=Path, default=None)
    apply.add_argument("--prometheus-dir", type=Path, default=_default_prometheus_dir())
    apply.add_argument("--project-id")
    apply.add_argument("--auto", action="store_true", help="Auto-fill metrics-target from detected port.")
    apply.add_argument("--port", type=int, default=None)
    apply.add_argument("--metrics-target")
    apply.add_argument("--metrics-path", default="/metrics")
    apply.add_argument("--environment", default="development")
    apply.add_argument("--prometheus-container", default="universal-prometheus")
    apply.add_argument("--reload", action="store_true")
    apply.add_argument("--overwrite", action="store_true")
    apply.add_argument("--inject", action="store_true", help="Opt-in: inject monitoring hook into supported Flask/FastAPI/Express source.")
    apply.add_argument("--rebuild-app", action="store_true", help="Rebuild/restart project docker-compose app after --inject so running containers expose /metrics.")
    apply.add_argument("--generate-patch", action="store_true")
    apply.add_argument("--allow-pending", action="store_true")
    apply.add_argument("--skip-live-check", action="store_true")
    apply.add_argument("--allow-port-reuse", action="store_true")
    apply.add_argument("--hide-unavailable-panels", action="store_true")
    apply.add_argument("--wait-scrape-sec", type=float, default=0.0)
    apply.add_argument("--yes", action="store_true")

    verify = sub.add_parser("verify", help="Verify live /metrics, Prometheus targets, PromQL samples, and Grafana.")
    verify.add_argument("project", nargs="?", type=Path, default=None)
    verify.add_argument("--project-id")
    verify.add_argument("--metrics-target")
    verify.add_argument("--metrics-path", default="/metrics")
    verify.add_argument("--json", action="store_true")

    reconcile = sub.add_parser("reconcile", help="Audit (and optionally archive) duplicate static jobs and port collisions.")
    reconcile.add_argument("--prometheus-dir", type=Path, default=_default_prometheus_dir())
    reconcile.add_argument("--archive-duplicates", action="store_true")

    remove = sub.add_parser("remove", help="Remove only this project's generated monitoring files and registry entry.")
    remove.add_argument("project", nargs="?", type=Path, default=None)
    remove.add_argument("--prometheus-dir", type=Path, default=_default_prometheus_dir())
    remove.add_argument("--project-id")

    args = parser.parse_args()

    if args.command == "reconcile":
        res = reconcile_prometheus_dir(args.prometheus_dir.expanduser().resolve(), archive_static_duplicates=args.archive_duplicates)
        print(json.dumps(res, indent=2))
        return 0

    project = _resolve_default_project(getattr(args, "project", None))
    if not project.exists() or not project.is_dir():
        print(f"ERROR: Project directory not found: {project}", file=sys.stderr)
        return 2

    report = detect_project(project, getattr(args, "project_id", None))

    def _auto_fill_target() -> tuple[str | None, str]:
        m_target = getattr(args, "metrics_target", None)
        m_path = getattr(args, "metrics_path", "/metrics")
        if getattr(args, "auto", False) and not m_target:
            from ..detector import detect_project as legacy_detect
            legacy_info = legacy_detect(project, port_override=getattr(args, "port", None))
            chosen_port = getattr(args, "port", None) or (
                report["port_hints"][0] if report.get("port_hints") else (
                    legacy_info.get("port") if legacy_info.get("confidence") != "LOW" else None
                )
            )
            if not chosen_port:
                raise ValueError("Cannot auto-select port when confidence is LOW. Pass --port or --metrics-target.")
            m_target = f"host.docker.internal:{chosen_port}"
            if m_path == "/metrics" and legacy_info.get("metrics_path"):
                m_path = legacy_info["metrics_path"]
        return m_target, m_path

    if args.command == "scan":
        print(json.dumps(report, indent=2)) if args.json else print_report(report)
        return 0

    if args.command == "plan":
        try:
            m_target, m_path = _auto_fill_target()
            plan_data = build_plan(report, metrics_target=m_target, metrics_path=m_path, environment=args.environment)
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        print_report(report)
        print("\n========== DRY-RUN PLAN (NO FILES WRITTEN) ==========")
        for item in plan_data["outputs"]:
            print(f"- {item}")
        for warning in plan_data["warnings"]:
            print(f"WARNING: {warning}")
        for note in plan_data["notes"]:
            print(f"INFO: {note}")
        return 0

    if args.command == "verify":
        manifest_path = project / ".monitoring" / "manifest.json"
        mon = {}
        if manifest_path.is_file():
            try:
                mon = json.loads(manifest_path.read_text(encoding="utf-8")).get("monitoring", {})
            except Exception:
                mon = {}
        port_hint = (report.get("port_hints") or [None])[0]
        m_target = args.metrics_target or mon.get("metrics_target") or (f"host.docker.internal:{port_hint}" if port_hint else None)
        m_path = args.metrics_path or mon.get("metrics_path") or "/metrics"
        readiness = build_readiness_report(
            project_id=report["project_id"],
            metrics_target=m_target,
            metrics_path=m_path,
            dashboard_uid=mon.get("dashboard_uid") or f"umb-{report['project_id'][:36]}",
            check_live=True,
        )
        print(json.dumps(readiness, indent=2)) if args.json else print_readiness(readiness)
        return 0 if readiness["overall_status"] == "READY" else 1

    if args.command == "apply":
        try:
            m_target, m_path = _auto_fill_target()
            result = apply_project(
                report=report,
                project=project,
                prometheus_dir=args.prometheus_dir.expanduser().resolve(),
                metrics_target=m_target,
                metrics_path=m_path,
                environment=args.environment,
                prometheus_container=args.prometheus_container,
                reload_prometheus=args.reload,
                overwrite=args.overwrite,
                verify_live=not args.skip_live_check,
                allow_pending=args.allow_pending,
                allow_port_reuse=args.allow_port_reuse,
                yes=args.yes,
                auto_inject=args.inject,
                rebuild_app=args.rebuild_app,
                generate_patch=args.generate_patch,
                hide_unavailable_panels=args.hide_unavailable_panels,
                wait_scrape_sec=args.wait_scrape_sec,
            )
        except (ValueError, FileExistsError, FileNotFoundError, RuntimeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        print_report(report)
        print("\n========== APPLIED ==========")
        for message in result["messages"]:
            print(f"- {message}")
        for warning in result["warnings"]:
            print(f"WARNING: {warning}")
        print_readiness(result["readiness"])
        print(f"\nProject monitoring bundle: {result['bundle_dir']}")
        return 0

    if args.command == "remove":
        try:
            messages = remove_project(
                project=project,
                project_id=report["project_id"],
                prometheus_dir=args.prometheus_dir.expanduser().resolve(),
            )
        except (ValueError, FileNotFoundError, RuntimeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        print("\n========== REMOVED GENERATED PROJECT FILES ==========")
        for message in messages:
            print(f"- {message}")
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
