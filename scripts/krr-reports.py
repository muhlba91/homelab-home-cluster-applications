#!/usr/bin/env python3
"""Fetch KRR pod logs, merge runs and generate a Markdown report."""

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import NoReturn

BYTES_PER_MIB = 1024 * 1024
MILLICORES_PER_CORE = 1000
POD_FILE_RE = re.compile(r"^krr-(\d{8}-\d{4})-pod-(\d+)$")
PLAIN_FILE_RE = re.compile(r"^krr-(\d{8}-\d{4})$")


def _die(msg: str) -> NoReturn:
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def _run(cmd: list[str]) -> str:
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        _die(f"command failed: {' '.join(cmd)}\n{result.stderr.strip()}")
    return result.stdout


def _extract_val(v: object) -> float | None:
    if v is None or v == "?" or v == "null":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _get_nested(node: object, *path: str) -> object:
    for key in path:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


def _max_val(a: float | None, b: float | None) -> float | None:
    if a is None:
        return b
    if b is None:
        return a
    return max(a, b)


def _fmt_cpu(v: float | None) -> str:
    return "-" if v is None else f"{int(v * MILLICORES_PER_CORE + 0.5)}m"


def _fmt_mem(v: float | None) -> str:
    return "-" if v is None else f"{int(v / BYTES_PER_MIB + 0.5)} MiB"


def _is_off(cur: float | None, rec: float | None, threshold: float) -> bool:
    if rec is None:
        return False
    if cur is None or cur == 0:
        return rec > 0
    return abs(cur - rec) / cur > threshold / 100


def _merge_scans(
    all_scan_lists: list[list[dict[str, object]]],
) -> list[dict[str, object]]:
    """Merge chronological KRR scan lists using latest current allocations and max recommendations."""
    best: dict[tuple[str, str, str, str], dict[str, object]] = {}

    for scan_list in all_scan_lists:
        for scan in scan_list:
            obj = scan.get("object") or {}
            if not isinstance(obj, dict):
                continue
            key = (
                str(obj.get("namespace") or ""),
                str(obj.get("kind") or ""),
                str(obj.get("name") or ""),
                str(obj.get("container") or ""),
            )
            cpu_req_cur = _extract_val(
                _get_nested(obj, "allocations", "requests", "cpu")
            )
            mem_req_cur = _extract_val(
                _get_nested(obj, "allocations", "requests", "memory")
            )
            mem_lim_cur = _extract_val(
                _get_nested(obj, "allocations", "limits", "memory")
            )
            cpu_req_rec = _extract_val(
                _get_nested(scan, "recommended", "requests", "cpu", "value")
            )
            mem_req_rec = _extract_val(
                _get_nested(scan, "recommended", "requests", "memory", "value")
            )

            if key not in best:
                best[key] = {
                    "cpu_req_cur": cpu_req_cur,
                    "mem_req_cur": mem_req_cur,
                    "mem_lim_cur": mem_lim_cur,
                    "cpu_req_rec": cpu_req_rec,
                    "mem_req_rec": mem_req_rec,
                    "_raw": scan,
                }
            else:
                b = best[key]
                b["cpu_req_cur"] = cpu_req_cur
                b["mem_req_cur"] = mem_req_cur
                b["mem_lim_cur"] = mem_lim_cur
                b["cpu_req_rec"] = _max_val(b["cpu_req_rec"], cpu_req_rec)
                b["mem_req_rec"] = _max_val(b["mem_req_rec"], mem_req_rec)
                b["_raw"] = scan

    result: list[dict[str, object]] = []
    for key in sorted(best.keys()):
        b = best[key]
        merged = json.loads(json.dumps(b["_raw"]))

        obj = merged.setdefault("object", {})
        alloc = obj.setdefault("allocations", {})
        req = alloc.setdefault("requests", {})
        lim = alloc.setdefault("limits", {})
        rec = merged.setdefault("recommended", {})
        rec_req = rec.setdefault("requests", {})

        req["cpu"] = b["cpu_req_cur"]
        req["memory"] = b["mem_req_cur"]
        lim["memory"] = b["mem_lim_cur"]
        if not isinstance(rec_req.get("cpu"), dict):
            rec_req["cpu"] = {}
        if not isinstance(rec_req.get("memory"), dict):
            rec_req["memory"] = {}
        rec_req["cpu"]["value"] = b["cpu_req_rec"]
        rec_req["memory"]["value"] = b["mem_req_rec"]

        result.append(merged)

    return result


def _select_existing_files(
    report_dir: Path, max_pods: int
) -> tuple[list[Path], str | None]:
    pod_runs: dict[str, list[tuple[int, Path]]] = {}
    for path in report_dir.glob("krr-[0-9]*-pod-*.json"):
        match = POD_FILE_RE.match(path.stem)
        if match:
            pod_runs.setdefault(match.group(1), []).append((int(match.group(2)), path))

    if pod_runs:
        latest_ts = max(pod_runs.keys())
        ordered = [p for _, p in sorted(pod_runs[latest_ts], key=lambda item: item[0])]
        if max_pods != -1:
            ordered = ordered[-max_pods:]
        return ordered, latest_ts

    plain = sorted(report_dir.glob("krr-[0-9]*.json"))
    if plain:
        selected = [plain[-1]]
        match = PLAIN_FILE_RE.match(selected[0].stem)
        ts = match.group(1) if match else None
        return selected, ts

    if (report_dir / "krr.json").exists():
        return [report_dir / "krr.json"], None

    return [], None


def _diff_summary(
    rows: list[tuple[str, float | None, float | None, float | None, float | None]],
) -> list[str]:
    total_cpu_diff = sum(r - (c or 0.0) for _, c, _, r, _ in rows if r is not None)
    total_mem_diff = sum(r - (c or 0.0) for _, _, c, _, r in rows if r is not None)

    def fmt_diff_cpu(v: float) -> str:
        sign = "+" if v >= 0 else ""
        return f"{sign}{int(v * MILLICORES_PER_CORE + (0.5 if v >= 0 else -0.5))}m"

    def fmt_diff_mem(v: float) -> str:
        sign = "+" if v >= 0 else ""
        return f"{sign}{int(v / BYTES_PER_MIB + (0.5 if v >= 0 else -0.5))} MiB"

    return [
        "",
        f"**CPU difference (rec - cur):** {fmt_diff_cpu(total_cpu_diff)}  ",
        f"**Memory difference (rec - cur):** {fmt_diff_mem(total_mem_diff)}",
    ]


def main() -> None:
    """Collect KRR pod logs or local JSON files and write a Markdown report."""
    parser = argparse.ArgumentParser(
        description="Merge KRR pod logs and generate a Markdown report."
    )
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="reuse existing JSON files instead of hitting the cluster",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=10.0,
        help="deviation threshold in %% before a container is flagged (default: 10)",
    )
    parser.add_argument(
        "--pods",
        type=int,
        default=-1,
        help="max number of most-recent KRR pods to use (-1 = all, default: -1)",
    )
    args = parser.parse_args()

    if args.threshold <= 0:
        _die(f"--threshold must be a positive number, got: {args.threshold}")

    if args.pods != -1 and args.pods < 1:
        _die(f"--pods must be -1 or a positive integer, got: {args.pods}")

    script_dir = Path(__file__).resolve().parent
    repo_root = script_dir.parent
    report_dir = repo_root / "resource-reports"
    report_dir.mkdir(exist_ok=True)

    now_utc = datetime.now(UTC)
    ts = now_utc.strftime("%Y%m%d-%H%M")
    header_ts = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

    json_files: list[Path] = []

    if not args.skip_fetch:
        if not shutil.which("kubectl"):
            _die("missing dependency: kubectl")

        print("fetching KRR pod list")
        raw_pods = _run(
            [
                "kubectl",
                "get",
                "pods",
                "-n",
                "krr",
                "-l",
                "job-name",
                "--field-selector=status.phase=Succeeded",
                "--sort-by=.metadata.creationTimestamp",
                "-o",
                "jsonpath={.items[*].metadata.name}",
            ]
        )
        pods = raw_pods.strip().split() if raw_pods.strip() else []

        if not pods:
            _die("no succeeded KRR pods found in namespace 'krr'")

        if args.pods != -1:
            pods = pods[-args.pods :]

        print(f"  using {len(pods)} pod(s): {', '.join(pods)}")

        saved_idx = 0
        for pod in pods:
            print(f"  fetching log: {pod}")
            log = _run(["kubectl", "logs", "-n", "krr", pod])
            lines_out = log.strip().splitlines()
            if not lines_out:
                print(f"  warning: empty log from pod {pod}; skipping", file=sys.stderr)
                continue
            try:
                data = json.loads(lines_out[-1])
            except json.JSONDecodeError as e:
                print(
                    f"  warning: failed to parse JSON from pod {pod}: {e}; skipping",
                    file=sys.stderr,
                )
                continue

            saved_idx += 1
            pod_json = report_dir / f"krr-{ts}-pod-{saved_idx}.json"
            pod_json.write_text(json.dumps(data, indent=2))
            print(f"  saved: {pod_json}")
            json_files.append(pod_json)

        if not json_files:
            _die("no valid JSON logs retrieved from KRR pods")
        if len(json_files) < len(pods):
            print(
                f"  warning: merged {len(json_files)} of {len(pods)} requested pod(s)",
                file=sys.stderr,
            )
    else:
        candidates, existing_ts = _select_existing_files(report_dir, args.pods)
        if not candidates:
            _die(f"no KRR JSON found in {report_dir}; run without --skip-fetch first")

        json_files = candidates
        if existing_ts:
            try:
                header_ts = (
                    datetime.strptime(existing_ts, "%Y%m%d-%H%M")
                    .replace(tzinfo=UTC)
                    .strftime("%Y-%m-%dT%H:%M:%SZ")
                )
                ts = existing_ts
            except ValueError:
                pass

        print(f"  reusing {len(json_files)} file(s):")
        for f in json_files:
            print(f"    {f}")

    all_scan_lists: list[list[dict[str, object]]] = []
    last_doc: dict[str, object] | None = None

    for jf in json_files:
        try:
            data = json.loads(Path(jf).read_text())
        except json.JSONDecodeError as e:
            _die(f"failed to parse {jf}: {e}")
        last_doc = data
        all_scan_lists.append(data.get("scans") or [])

    if not all_scan_lists or last_doc is None:
        _die("no scan data found in any JSON file")

    merged_scans = _merge_scans(all_scan_lists)

    krr_json = report_dir / f"krr-{ts}.json"
    merged_doc = {**last_doc, "scans": merged_scans}
    krr_json.write_text(json.dumps(merged_doc, indent=2))
    print(f"merged JSON: {krr_json}")

    out_path = report_dir / f"krr-report-{ts}.md"

    table_header = (
        "| Namespace | Kind | Name | Container"
        " | CPU Req (cur) | CPU Req (rec)"
        " | Mem Req (cur) | Mem Req (rec)"
        " | Mem Lim (cur) |"
    )
    table_sep = (
        "| --------- | ---- | ---- | ---------"
        " | :-----------: | :-----------:"
        " | :-----------: | :-----------:"
        " | :-----------: |"
    )

    over_rows: list[
        tuple[str, float | None, float | None, float | None, float | None]
    ] = []
    good_rows: list[
        tuple[str, float | None, float | None, float | None, float | None]
    ] = []

    for scan in merged_scans:
        obj = scan.get("object") or {}
        if not isinstance(obj, dict):
            continue
        ns = obj.get("namespace", "")
        kind = obj.get("kind", "")
        name = obj.get("name", "")
        ctr = obj.get("container", "")

        ccpu = _extract_val(_get_nested(obj, "allocations", "requests", "cpu"))
        cmem = _extract_val(_get_nested(obj, "allocations", "requests", "memory"))
        clim = _extract_val(_get_nested(obj, "allocations", "limits", "memory"))
        rcpu = _extract_val(
            _get_nested(scan, "recommended", "requests", "cpu", "value")
        )
        rmem = _extract_val(
            _get_nested(scan, "recommended", "requests", "memory", "value")
        )

        row = (
            f"| {ns} | {kind} | {name} | {ctr}"
            f" | {_fmt_cpu(ccpu)} | {_fmt_cpu(rcpu)}"
            f" | {_fmt_mem(cmem)} | {_fmt_mem(rmem)}"
            f" | {_fmt_mem(clim)} |"
        )

        entry = (row, ccpu, cmem, rcpu, rmem)
        if _is_off(ccpu, rcpu, args.threshold) or _is_off(cmem, rmem, args.threshold):
            over_rows.append(entry)
        else:
            good_rows.append(entry)

    thr = (
        int(args.threshold) if args.threshold == int(args.threshold) else args.threshold
    )

    lines = [
        f"# KRR Resource Report ({header_ts})",
        "",
        f"## Out of Range (>{thr} % Off Recommendation)",
        "",
        f"Containers whose current CPU or memory requests deviate from the KRR recommendation by more than {thr} % or are unset.",
        "",
        table_header,
        table_sep,
        *sorted(r for r, *_ in over_rows),
        *_diff_summary(over_rows),
        "",
        f"## Within Range (<={thr} % of Recommendation)",
        "",
        "Containers that are already well-tuned.",
        "",
        table_header,
        table_sep,
        *sorted(r for r, *_ in good_rows),
        *_diff_summary(good_rows),
        "",
    ]

    out_path.write_text("\n".join(lines))
    print(f"written to: {out_path}")


if __name__ == "__main__":
    main()
