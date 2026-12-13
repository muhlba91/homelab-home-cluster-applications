#!/usr/bin/env python3
"""Generate a Markdown snapshot of trivy-operator findings from the current context."""

import argparse
import json
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import NoReturn

MAX_LISTED_ITEMS = 5

# namespaces whose critical/high config-audit findings are expected by design
# (CNI, storage operator) and therefore separated into a low-priority subsection
STRUCTURAL_NAMESPACES: frozenset[str] = frozenset({"cilium", "rook-ceph"})

SEVERITY_RANK: dict[str, int] = {
    "CRITICAL": 4,
    "HIGH": 3,
    "MEDIUM": 2,
    "LOW": 1,
    "UNKNOWN": 0,
}


def _die(msg: str) -> NoReturn:
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def _kubectl_items(
    *args: str, required: bool = True
) -> tuple[list[dict[str, object]], str | None]:
    result = subprocess.run(
        ["kubectl", *args, "-o", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        err = result.stderr.strip() or f"exit code {result.returncode}"
        msg = f"kubectl {' '.join(args)} failed: {err}"
        if required:
            _die(msg)
        print(f"warning: {msg}", file=sys.stderr)
        return [], err
    return json.loads(result.stdout).get("items") or [], None


def _current_context() -> str:
    result = subprocess.run(
        ["kubectl", "config", "current-context"],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else "unknown"


def _format_image(artifact: dict[str, object]) -> str:
    repo = str(artifact.get("repository") or "?")
    tag = artifact.get("tag")
    digest = artifact.get("digest")
    if tag:
        return f"{repo}:{tag}"
    if digest:
        return f"{repo}@{digest}"
    return repo


def _md_table(headers: list[str], rows: list[list[object]]) -> str:
    if not rows:
        return "_No entries._\n"

    def esc(cell: object) -> str:
        return str(cell).replace("|", "\\|").replace("\r", "").replace("\n", " ")

    header_line = "|" + "|".join(esc(h) for h in headers) + "|"
    sep_line = "|" + "|".join("---" for _ in headers) + "|"
    lines = [header_line, sep_line]
    for row in rows:
        lines.append("|" + "|".join(esc(c) for c in row) + "|")
    return "\n".join(lines) + "\n"


def _unavailable(err: str) -> str:
    clean = err.replace("\r", "").replace("\n", " ")
    return f"_Unavailable: {clean}_\n"


def _truncated_list(items: list[str]) -> str:
    if len(items) <= MAX_LISTED_ITEMS:
        return ", ".join(items)
    shown = ", ".join(items[:MAX_LISTED_ITEMS])
    return f"{shown}, +{len(items) - MAX_LISTED_ITEMS} more"


def main() -> None:
    """Query trivy-operator CRDs and write a Markdown report to trivy-reports/."""
    parser = argparse.ArgumentParser(
        description="Snapshot trivy-operator findings as markdown."
    )
    parser.add_argument(
        "threshold",
        nargs="?",
        type=float,
        default=7.0,
        help="minimum CVSS score for the deduped vulnerability section (default: 7.0)",
    )
    args = parser.parse_args()

    if not shutil.which("kubectl"):
        _die("missing dependency: kubectl")

    crd_check = subprocess.run(
        ["kubectl", "get", "crd", "vulnerabilityreports.aquasecurity.github.io"],
        capture_output=True,
        text=True,
        check=False,
    )
    if crd_check.returncode != 0:
        _die(f"trivy-operator CRDs not found in current context ({_current_context()})")

    script_dir = Path(__file__).resolve().parent
    repo_root = script_dir.parent
    out_dir = repo_root / "trivy-reports"
    out_dir.mkdir(exist_ok=True)
    now_utc = datetime.now(UTC)
    out_path = out_dir / f"trivy-reports-{now_utc.strftime('%Y%m%d-%H%M')}.md"

    sections: list[tuple[str, str]] = []

    compliance, compliance_err = _kubectl_items(
        "get", "clustercompliancereports", required=False
    )
    cluster_rbac, cluster_rbac_err = _kubectl_items(
        "get", "clusterrbacassessmentreports", required=False
    )
    vuln_reports, _ = _kubectl_items("get", "vulnerabilityreports", "-A")
    secret_reports, secret_err = _kubectl_items(
        "get", "exposedsecretreports", "-A", required=False
    )
    ns_rbac, ns_rbac_err = _kubectl_items(
        "get", "rbacassessmentreports", "-A", required=False
    )
    config_audit, config_audit_err = _kubectl_items(
        "get", "configauditreports", "-A", required=False
    )

    if compliance_err is not None:
        sections.append(
            ("Compliance Summary (CIS / NSA / PSS)", _unavailable(compliance_err))
        )
        sections.append(
            (
                "Failing Compliance Checks (Sorted by Count, All Frameworks)",
                _unavailable(compliance_err),
            )
        )
    else:
        rows: list[list[object]] = []
        for item in compliance:
            summary = (item.get("status") or {}).get("summary")
            name = item["metadata"]["name"]
            if summary:
                rows.append(
                    [name, summary.get("passCount", "-"), summary.get("failCount", "-")]
                )
            else:
                rows.append([name, "no data yet", "no data yet"])
        sections.append(
            (
                "Compliance Summary (CIS / NSA / PSS)",
                _md_table(["Framework", "Pass", "Fail"], rows),
            )
        )

        fail_rows: list[list[object]] = []
        for item in compliance:
            framework = item["metadata"]["name"]
            checks = ((item.get("status") or {}).get("summaryReport") or {}).get(
                "controlCheck", []
            )
            for check in checks or []:
                total_fail = check.get("totalFail", 0) or 0
                if total_fail > 0:
                    fail_rows.append(
                        [
                            framework,
                            check.get("id", ""),
                            check.get("severity", ""),
                            total_fail,
                            check.get("name", ""),
                        ]
                    )
        fail_rows.sort(key=lambda r: -int(r[3]))
        sections.append(
            (
                "Failing Compliance Checks (Sorted by Count, All Frameworks)",
                _md_table(
                    ["Framework", "Check ID", "Severity", "Fails", "Name"], fail_rows
                ),
            )
        )

    structural_ns_label = ", ".join(sorted(STRUCTURAL_NAMESPACES))
    if config_audit_err is not None:
        unavail = _unavailable(config_audit_err)
        sections.append(
            (
                "Config Audit: Failing Checks (Deduped by Check ID, Actionable Workloads Only)",
                unavail,
            )
        )
        sections.append(
            (
                f"Config Audit: Failing Checks in Structural Namespaces ({structural_ns_label}, Awareness Only)",
                unavail,
            )
        )
        sections.append(("Config Audit: Critical/High Actionable Findings", unavail))
        sections.append(
            (
                f"Config Audit: Critical/High Structural Findings ({structural_ns_label}, Expected by Design)",
                unavail,
            )
        )
    else:
        # structural namespaces are excluded from actionable counts so the table
        # reflects genuine remediation targets; a compact structural summary follows
        check_map: dict[str, dict[str, object]] = {}
        check_map_structural: dict[str, dict[str, object]] = {}
        for report in config_audit:
            ns = report["metadata"]["namespace"]
            name = report["metadata"]["name"]
            workload_ref = f"{ns}/{name}"
            target = check_map_structural if ns in STRUCTURAL_NAMESPACES else check_map
            for check in (report.get("report") or {}).get("checks") or []:
                if check.get("success", True):
                    continue
                cid = check.get("checkID", "?")
                entry = target.setdefault(
                    cid,
                    {
                        "title": check.get("title", ""),
                        "severity": check.get("severity", ""),
                        "remediation": check.get("remediation", ""),
                        "workloads": set(),
                    },
                )
                entry["workloads"].add(workload_ref)

        audit_dedup_rows: list[list[object]] = []
        for cid, e in check_map.items():
            wl = sorted(e["workloads"])
            audit_dedup_rows.append(
                [
                    cid,
                    e["severity"],
                    len(wl),
                    e["title"],
                    e["remediation"],
                    _truncated_list(wl),
                ]
            )
        audit_dedup_rows.sort(key=lambda r: -int(r[2]))
        sections.append(
            (
                "Config Audit: Failing Checks (Deduped by Check ID, Actionable Workloads Only)",
                _md_table(
                    [
                        "Check ID",
                        "Severity",
                        "Affected Workloads",
                        "Title",
                        "Remediation",
                        "Workload examples",
                    ],
                    audit_dedup_rows,
                ),
            )
        )

        audit_structural_dedup_rows: list[list[object]] = []
        for cid, e in check_map_structural.items():
            audit_structural_dedup_rows.append(
                [cid, e["severity"], len(e["workloads"]), e["title"]]
            )
        audit_structural_dedup_rows.sort(key=lambda r: -int(r[2]))
        sections.append(
            (
                f"Config Audit: Failing Checks in Structural Namespaces ({structural_ns_label}, Awareness Only)",
                _md_table(
                    ["Check ID", "Severity", "Affected Workloads", "Title"],
                    audit_structural_dedup_rows,
                ),
            )
        )

        audit_actionable: list[list[object]] = []
        audit_structural: list[list[object]] = []
        for report in config_audit:
            ns = report["metadata"]["namespace"]
            name = report["metadata"]["name"]
            for check in (report.get("report") or {}).get("checks") or []:
                if check.get("success", True):
                    continue
                sev = (check.get("severity") or "").upper()
                if sev not in ("CRITICAL", "HIGH"):
                    continue
                messages = "; ".join(check.get("messages") or [])
                row: list[object] = [
                    ns,
                    name,
                    sev,
                    check.get("checkID", "?"),
                    check.get("title", ""),
                    check.get("remediation", ""),
                    messages,
                ]
                if ns in STRUCTURAL_NAMESPACES:
                    audit_structural.append(row)
                else:
                    audit_actionable.append(row)

        sev_key = ["CRITICAL", "HIGH"].index
        audit_actionable.sort(key=lambda r: (str(r[0]), str(r[1]), sev_key(str(r[2]))))
        audit_structural.sort(key=lambda r: (str(r[0]), str(r[1]), sev_key(str(r[2]))))

        audit_headers = [
            "Namespace",
            "Workload",
            "Severity",
            "Check ID",
            "Title",
            "Remediation",
            "Details",
        ]
        sections.append(
            (
                "Config Audit: Critical/High Actionable Findings",
                _md_table(audit_headers, audit_actionable),
            )
        )
        sections.append(
            (
                f"Config Audit: Critical/High Structural Findings ({structural_ns_label}, Expected by Design)",
                _md_table(audit_headers, audit_structural),
            )
        )

    cve_map: dict[str, dict[str, object]] = {}
    for report in vuln_reports:
        rep = report.get("report") or {}
        artifact = rep.get("artifact") or {}
        image = _format_image(artifact)
        for vuln in rep.get("vulnerabilities") or []:
            score = vuln.get("score") or 0
            sev = (vuln.get("severity") or "").upper()
            if score < args.threshold and not (
                score == 0 and sev in ("CRITICAL", "HIGH")
            ):
                continue
            vid = vuln.get("vulnerabilityID", "?")
            entry = cve_map.setdefault(
                vid,
                {
                    "title": vuln.get("title", ""),
                    "severity": sev,
                    "score": score,
                    "fixed_versions": set(),
                    "resources": set(),
                    "images": set(),
                },
            )
            entry["score"] = max(entry["score"], score)
            if SEVERITY_RANK.get(sev, 0) > SEVERITY_RANK.get(str(entry["severity"]), 0):
                entry["severity"] = sev
            if not entry["title"] and vuln.get("title"):
                entry["title"] = vuln["title"]
            if vuln.get("fixedVersion"):
                entry["fixed_versions"].add(str(vuln["fixedVersion"]))
            if vuln.get("resource"):
                entry["resources"].add(str(vuln["resource"]))
            entry["images"].add(image)

    vuln_rows: list[list[object]] = []
    for vid, e in cve_map.items():
        images = sorted(e["images"])
        score_display: object = e["score"] if e["score"] else "-"
        vuln_rows.append(
            [
                vid,
                e["title"],
                e["severity"],
                score_display,
                ", ".join(sorted(e["fixed_versions"])),
                ", ".join(sorted(e["resources"])),
                len(images),
                _truncated_list(images),
            ]
        )
    vuln_rows.sort(
        key=lambda r: (
            -(float(r[3]) if isinstance(r[3], (int, float)) else 0.0),
            -SEVERITY_RANK.get(str(r[2]), 0),
        )
    )
    sections.append(
        (
            f"Unique Vulnerability Findings: Score >= {args.threshold} or Unscored Critical/High (Deduped by CVE)",
            _md_table(
                [
                    "CVE",
                    "Title",
                    "Severity",
                    "Score",
                    "Fixed Version",
                    "Resource",
                    "Affected Images",
                    "Examples",
                ],
                vuln_rows,
            ),
        )
    )

    if secret_err is not None:
        sections.append(
            ("Exposed Secret Reports (Critical/High Only)", _unavailable(secret_err))
        )
    else:
        secret_rows: list[list[object]] = []
        for item in secret_reports:
            summary = (item.get("report") or {}).get("summary") or {}
            crit = summary.get("criticalCount") or 0
            high = summary.get("highCount") or 0
            if crit > 0 or high > 0:
                secret_rows.append(
                    [
                        item["metadata"]["namespace"],
                        item["metadata"]["name"],
                        crit,
                        high,
                        summary.get("mediumCount") or 0,
                        summary.get("lowCount") or 0,
                    ]
                )
        secret_rows.sort(key=lambda r: (-int(r[2]), -int(r[3])))
        sections.append(
            (
                "Exposed Secret Reports (Critical/High Only)",
                _md_table(
                    ["Namespace", "Name", "Critical", "High", "Medium", "Low"],
                    secret_rows,
                ),
            )
        )

    if cluster_rbac_err is not None:
        sections.append(
            ("RBAC Assessment: Cluster Scoped", _unavailable(cluster_rbac_err))
        )
    else:
        rbac_cluster_rows: list[list[object]] = []
        for item in cluster_rbac:
            s = (item.get("report") or {}).get("summary") or {}
            rbac_cluster_rows.append(
                [
                    item["metadata"]["name"],
                    s.get("criticalCount") or 0,
                    s.get("highCount") or 0,
                    s.get("mediumCount") or 0,
                    s.get("lowCount") or 0,
                ]
            )
        rbac_cluster_rows.sort(key=lambda r: (-int(r[1]), -int(r[2])))
        sections.append(
            (
                "RBAC Assessment: Cluster Scoped",
                _md_table(
                    ["Name", "Critical", "High", "Medium", "Low"], rbac_cluster_rows
                ),
            )
        )

    if ns_rbac_err is not None:
        sections.append(("RBAC Assessment: Namespaced", _unavailable(ns_rbac_err)))
    else:
        rbac_ns_rows: list[list[object]] = []
        for item in ns_rbac:
            s = (item.get("report") or {}).get("summary") or {}
            rbac_ns_rows.append(
                [
                    item["metadata"]["namespace"],
                    item["metadata"]["name"],
                    s.get("criticalCount") or 0,
                    s.get("highCount") or 0,
                    s.get("mediumCount") or 0,
                    s.get("lowCount") or 0,
                ]
            )
        rbac_ns_rows.sort(key=lambda r: (-int(r[2]), -int(r[3])))
        sections.append(
            (
                "RBAC Assessment: Namespaced",
                _md_table(
                    ["Namespace", "Name", "Critical", "High", "Medium", "Low"],
                    rbac_ns_rows,
                ),
            )
        )

    vr_rows: list[list[object]] = []
    for report in vuln_reports:
        rep = report.get("report") or {}
        artifact = rep.get("artifact") or {}
        image = _format_image(artifact)
        s = rep.get("summary") or {}
        vr_rows.append(
            [
                report["metadata"]["namespace"],
                report["metadata"]["name"],
                image,
                s.get("criticalCount") or 0,
                s.get("highCount") or 0,
                s.get("mediumCount") or 0,
                s.get("lowCount") or 0,
                s.get("unknownCount") or 0,
            ]
        )
    vr_rows.sort(key=lambda r: (-int(r[3]), -int(r[4])))
    sections.append(
        (
            "Vulnerability Reports: Summary by Workload",
            _md_table(
                [
                    "Namespace",
                    "Workload",
                    "Image",
                    "Critical",
                    "High",
                    "Medium",
                    "Low",
                    "Unknown",
                ],
                vr_rows,
            ),
        )
    )

    with out_path.open("w") as f:
        f.write(
            f"# Trivy Report Snapshot ({now_utc.strftime('%Y-%m-%dT%H:%M:%SZ')})\n\n"
        )
        f.write(f"cluster: {_current_context()}\n")
        f.write(f"score threshold: {args.threshold}\n")
        for title, body in sections:
            f.write(f"\n## {title}\n\n{body}")

    print(f"written to: {out_path}")


if __name__ == "__main__":
    main()
