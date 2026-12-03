#!/usr/bin/env python3
"""Collect monthly outbound traffic metrics from GCP Cloud Monitoring API."""

from __future__ import annotations

import argparse
import calendar
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"

GIB_BYTES = 1024 ** 3
METRIC_SENT_BYTES = "compute.googleapis.com/instance/network/sent_bytes_count"
METRIC_UPTIME = "compute.googleapis.com/instance/uptime"
DEFAULT_EGRESS_USD_PER_GIB = 0.23

# Match active nodes by (zone, instance_name) to avoid historical deleted instances.
# Pricing uses GCP on-demand public rates (USD):
# - Compute: regional E2 shared-core hourly rate
# - IPv4: $0.005/hr for in-use external IPv4 on Standard VM
# - Disk: regional pd-standard monthly rate per GiB
# - Egress: $0.23/GiB (Premium Tier to Mainland China, first 1 TiB)
NODE_SPECS = [
    {
        "id": "sg",
        "label": "新加坡",
        "region": "asia-southeast1",
        "match_zone": "asia-southeast1-b",
        "match_instance_name": "vpn-sg",
        "machine_type": "e2-small",
        "disk_gb": 10,
        "created_at": "2026-11-29T15:11:59Z",
        "deleted_at": "2026-12-03T06:52:00Z",
        "color": "#38bdf8",
        "limit_gib": 50,
        "pricing": {
            "compute_per_hour_usd": 0.0207,
            "ipv4_per_hour_usd": 0.005,
            "disk_per_gib_month_usd": 0.044,
            "egress_per_gib_usd": DEFAULT_EGRESS_USD_PER_GIB,
        },
    },
    {
        "id": "us",
        "label": "美国",
        "region": "us-west2",
        "match_zone": "us-west2-a",
        "match_instance_name": "vpn-us",
        "machine_type": "e2-medium",
        "disk_gb": 10,
        "created_at": "2026-11-29T15:20:37Z",
        "color": "#34d399",
        "limit_gib": 50,
        "pricing": {
            "compute_per_hour_usd": 0.0402,
            "ipv4_per_hour_usd": 0.005,
            "disk_per_gib_month_usd": 0.048,
            "egress_per_gib_usd": DEFAULT_EGRESS_USD_PER_GIB,
        },
    },
    {
        "id": "tw",
        "label": "台湾",
        "region": "asia-east1",
        "match_zone": "asia-east1-b",
        "match_instance_name": "vpn-tw",
        "machine_type": "e2-small",
        "disk_gb": 10,
        "created_at": "2026-12-01T07:13:38Z",
        "color": "#a78bfa",
        "limit_gib": 50,
        "pricing": {
            "compute_per_hour_usd": 0.0194,
            "ipv4_per_hour_usd": 0.005,
            "disk_per_gib_month_usd": 0.040,
            "egress_per_gib_usd": DEFAULT_EGRESS_USD_PER_GIB,
        },
    },
]


def get_access_token() -> str:
    """Return an OAuth2 access token from env or local gcloud CLI."""
    token = os.environ.get("GCP_ACCESS_TOKEN", "").strip()
    if token:
        return token

    gcloud_bin = shutil.which("gcloud") or shutil.which("gcloud.cmd")
    if not gcloud_bin:
        raise RuntimeError(
            "GCP_ACCESS_TOKEN is not set and gcloud CLI was not found in PATH."
        )

    proc = subprocess.run(
        [gcloud_bin, "auth", "print-access-token"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        err = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise RuntimeError(f"Failed to obtain gcloud access token: {err}")
    return proc.stdout.strip()


def parse_iso_utc(iso_str: str) -> datetime:
    """Parse ISO-8601 UTC timestamp ending in Z."""
    return datetime.strptime(iso_str, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def month_bounds(
    month_str: str, now_utc: datetime
) -> tuple[datetime, datetime, datetime, int, int]:
    """Compute UTC start/end/next-month datetimes and day counts for YYYY-MM."""
    try:
        year_s, mon_s = month_str.split("-", 1)
        year = int(year_s)
        mon = int(mon_s)
        if not (1 <= mon <= 12):
            raise ValueError
    except ValueError as exc:
        raise ValueError(f"Invalid --month '{month_str}', expected YYYY-MM.") from exc

    days_in_month = calendar.monthrange(year, mon)[1]
    start_dt = datetime(year, mon, 1, 0, 0, 0, tzinfo=timezone.utc)
    if mon == 12:
        next_month_dt = datetime(year + 1, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    else:
        next_month_dt = datetime(year, mon + 1, 1, 0, 0, 0, tzinfo=timezone.utc)

    current_month = now_utc.strftime("%Y-%m")
    if month_str == current_month:
        end_dt = now_utc
        days_elapsed = now_utc.day
    elif start_dt < now_utc:
        end_dt = next_month_dt
        days_elapsed = days_in_month
    else:
        end_dt = start_dt
        days_elapsed = 0

    return start_dt, end_dt, next_month_dt, days_in_month, days_elapsed


def fetch_time_series(
    project_id: str,
    token: str,
    metric_type: str,
    start_iso: str,
    end_iso: str,
) -> list[dict[str, Any]]:
    """Query Cloud Monitoring timeSeries with pagination."""
    if start_iso >= end_iso:
        return []

    base_url = f"https://monitoring.googleapis.com/v3/projects/{project_id}/timeSeries"
    params: dict[str, str] = {
        "filter": f'metric.type="{metric_type}"',
        "interval.startTime": start_iso,
        "interval.endTime": end_iso,
        "aggregation.alignmentPeriod": "3600s",
        "aggregation.perSeriesAligner": "ALIGN_SUM",
        "pageSize": "1000",
    }

    series: list[dict[str, Any]] = []
    page_token = ""
    while True:
        query_params = dict(params)
        if page_token:
            query_params["pageToken"] = page_token
        url = f"{base_url}?{urllib.parse.urlencode(query_params)}"
        req = urllib.request.Request(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"Cloud Monitoring API HTTP {exc.code}: {body[:400]}"
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Cloud Monitoring API request failed: {exc}") from exc

        series.extend(payload.get("timeSeries", []))
        page_token = payload.get("nextPageToken", "")
        if not page_token:
            break

    return series


def extract_point_number(point: dict[str, Any]) -> float:
    """Extract numeric value from a Cloud Monitoring TypedValue point."""
    val = point.get("value", {})
    if "int64Value" in val:
        return float(val["int64Value"])
    if "doubleValue" in val:
        return float(val["doubleValue"])
    return 0.0


def estimate_node_cost(
    spec: dict[str, Any],
    uptime_hours: float,
    egress_gib: float,
    start_dt: datetime,
    end_dt: datetime,
    next_month_dt: datetime,
) -> dict[str, float]:
    """Estimate current and month-end projected USD cost for a single VM."""
    pricing = spec["pricing"]
    month_total_hours = max(1.0, (next_month_dt - start_dt).total_seconds() / 3600.0)
    remaining_hours = max(0.0, (next_month_dt - end_dt).total_seconds() / 3600.0)

    created_dt = parse_iso_utc(spec["created_at"]) if spec.get("created_at") else start_dt
    deleted_dt = parse_iso_utc(spec["deleted_at"]) if spec.get("deleted_at") else None
    effective_start = max(start_dt, created_dt)
    effective_end = min(end_dt, deleted_dt) if deleted_dt else end_dt
    is_retired = deleted_dt is not None and deleted_dt <= end_dt

    disk_hours = max(0.0, (effective_end - effective_start).total_seconds() / 3600.0)
    capped_uptime = min(uptime_hours, disk_hours) if disk_hours > 0 else 0.0

    compute_usd = capped_uptime * pricing["compute_per_hour_usd"]
    ipv4_usd = capped_uptime * pricing["ipv4_per_hour_usd"]
    disk_monthly_usd = spec["disk_gb"] * pricing["disk_per_gib_month_usd"]
    disk_usd = disk_monthly_usd * (disk_hours / month_total_hours)
    egress_usd = egress_gib * pricing["egress_per_gib_usd"]
    total_usd = compute_usd + ipv4_usd + disk_usd + egress_usd

    if not is_retired and remaining_hours > 0 and disk_hours > 0:
        active_ratio = min(1.0, capped_uptime / max(disk_hours, 1e-6))
        rem_uptime = remaining_hours * active_ratio
        proj_compute = compute_usd + rem_uptime * pricing["compute_per_hour_usd"]
        proj_ipv4 = ipv4_usd + rem_uptime * pricing["ipv4_per_hour_usd"]
        proj_disk = disk_monthly_usd * ((disk_hours + remaining_hours) / month_total_hours)
        hourly_gib = egress_gib / max(disk_hours, 1.0)
        proj_egress = egress_usd + hourly_gib * remaining_hours * pricing["egress_per_gib_usd"]
        projected_usd = proj_compute + proj_ipv4 + proj_disk + proj_egress
    else:
        projected_usd = total_usd

    return {
        "total_usd": round(total_usd, 2),
        "projected_usd": round(projected_usd, 2),
        "compute_usd": round(compute_usd, 2),
        "ipv4_usd": round(ipv4_usd, 2),
        "disk_usd": round(disk_usd, 2),
        "egress_usd": round(egress_usd, 2),
    }


def build_snapshot(
    month_str: str,
    now_utc: datetime,
    traffic_series: list[dict[str, Any]],
    uptime_series: list[dict[str, Any]],
    prev_snapshot_count: int,
    start_dt: datetime,
    end_dt: datetime,
    next_month_dt: datetime,
    days_in_month: int,
    days_elapsed: int,
) -> dict[str, Any]:
    """Aggregate time series into sanitized public JSON snapshot."""
    active_specs = [
        spec
        for spec in NODE_SPECS
        if (not spec.get("created_at") or parse_iso_utc(spec["created_at"]) < end_dt)
        and (not spec.get("deleted_at") or parse_iso_utc(spec["deleted_at"]) > start_dt)
    ]
    match_lookup = {
        (spec["match_zone"], spec["match_instance_name"]): spec["id"]
        for spec in active_specs
    }
    node_totals: dict[str, int] = {spec["id"]: 0 for spec in active_specs}
    node_uptime_sec: dict[str, float] = {spec["id"]: 0.0 for spec in active_specs}
    daily_map: dict[str, dict[str, int]] = {}

    for ts in traffic_series:
        zone = ts.get("resource", {}).get("labels", {}).get("zone", "")
        inst_name = ts.get("metric", {}).get("labels", {}).get("instance_name", "")
        node_id = match_lookup.get((zone, inst_name))
        if not node_id:
            continue

        for pt in ts.get("points", []):
            b = int(round(extract_point_number(pt)))
            if b <= 0:
                continue
            node_totals[node_id] += b

            end_time = pt.get("interval", {}).get("endTime", "")
            date_key = end_time[:10] if len(end_time) >= 10 else ""
            if date_key:
                entry = daily_map.setdefault(
                    date_key,
                    {f"{spec['id']}_bytes": 0 for spec in active_specs},
                )
                entry[f"{node_id}_bytes"] += b

    for ts in uptime_series:
        zone = ts.get("resource", {}).get("labels", {}).get("zone", "")
        inst_name = ts.get("metric", {}).get("labels", {}).get("instance_name", "")
        node_id = match_lookup.get((zone, inst_name))
        if not node_id:
            continue

        for pt in ts.get("points", []):
            sec = extract_point_number(pt)
            if sec > 0:
                node_uptime_sec[node_id] += sec

    nodes_out = []
    total_bytes = 0
    total_limit_gib = 0
    cost_total_usd = 0.0
    cost_projected_usd = 0.0
    cost_compute_usd = 0.0
    cost_ipv4_usd = 0.0
    cost_disk_usd = 0.0
    cost_egress_usd = 0.0

    for spec in active_specs:
        node_id = spec["id"]
        b = node_totals[node_id]
        gib = b / GIB_BYTES
        uptime_hours = round(node_uptime_sec[node_id] / 3600.0, 2)
        node_cost = estimate_node_cost(
            spec=spec,
            uptime_hours=uptime_hours,
            egress_gib=gib,
            start_dt=start_dt,
            end_dt=end_dt,
            next_month_dt=next_month_dt,
        )

        total_bytes += b
        total_limit_gib += spec["limit_gib"]
        cost_total_usd += node_cost["total_usd"]
        cost_projected_usd += node_cost["projected_usd"]
        cost_compute_usd += node_cost["compute_usd"]
        cost_ipv4_usd += node_cost["ipv4_usd"]
        cost_disk_usd += node_cost["disk_usd"]
        cost_egress_usd += node_cost["egress_usd"]

        deleted_dt = parse_iso_utc(spec["deleted_at"]) if spec.get("deleted_at") else None
        is_retired = deleted_dt is not None and deleted_dt <= end_dt

        nodes_out.append(
            {
                "id": node_id,
                "label": spec["label"],
                "region": spec["region"],
                "machine_type": spec["machine_type"],
                "retired": is_retired,
                "color": spec["color"],
                "limit_gib": spec["limit_gib"],
                "bytes": b,
                "gib": round(gib, 4),
                "uptime_hours": uptime_hours,
                "cost": node_cost,
            }
        )

    daily_out = []
    for date_key in sorted(daily_map.keys()):
        day_entry: dict[str, Any] = {"date": date_key}
        day_total = 0
        for spec in active_specs:
            key = f"{spec['id']}_bytes"
            val = daily_map[date_key].get(key, 0)
            day_entry[key] = val
            day_total += val
        day_entry["total_bytes"] = day_total
        daily_out.append(day_entry)

    return {
        "month": month_str,
        "updated_at": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "snapshot_count": prev_snapshot_count + 1,
        "source": "官方出站计量",
        "days_in_month": days_in_month,
        "days_elapsed": days_elapsed,
        "total_bytes": total_bytes,
        "total_gib": round(total_bytes / GIB_BYTES, 4),
        "total_limit_gib": total_limit_gib,
        "cost": {
            "currency": "USD",
            "egress_rate_usd_per_gib": DEFAULT_EGRESS_USD_PER_GIB,
            "model": "GCP 官方按需单价 + Monitoring 运行时长估算（不含赠金）",
            "total_usd": round(cost_total_usd, 2),
            "projected_usd": round(cost_projected_usd, 2),
            "breakdown": {
                "compute_usd": round(cost_compute_usd, 2),
                "ipv4_usd": round(cost_ipv4_usd, 2),
                "disk_usd": round(cost_disk_usd, 2),
                "egress_usd": round(cost_egress_usd, 2),
            },
        },
        "nodes": nodes_out,
        "daily": daily_out,
    }


def write_json(path: Path, data: Any) -> None:
    """Write formatted UTF-8 JSON with trailing newline."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def update_index(now_utc: datetime) -> None:
    """Scan data/*.json monthly files and write data/index.json."""
    months = sorted(
        (
            p.stem
            for p in DATA_DIR.glob("????-??.json")
            if p.stem[:4].isdigit() and p.stem[5:7].isdigit()
        ),
        reverse=True,
    )
    index_data = {
        "updated_at": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "latest_month": months[0] if months else now_utc.strftime("%Y-%m"),
        "months": months,
    }
    write_json(DATA_DIR / "index.json", index_data)


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect GCP VPN outbound traffic.")
    parser.add_argument(
        "--month",
        default="",
        help="Target month in YYYY-MM format (default: current UTC month).",
    )
    args = parser.parse_args()

    project_id = os.environ.get("GCP_PROJECT_ID", "").strip()
    if not project_id:
        print("Error: GCP_PROJECT_ID environment variable is required.", file=sys.stderr)
        return 1

    now_utc = datetime.now(timezone.utc)
    month_str = args.month.strip() or now_utc.strftime("%Y-%m")
    start_dt, end_dt, next_month_dt, days_in_month, days_elapsed = month_bounds(
        month_str, now_utc
    )
    start_iso = start_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    end_iso = end_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    token = get_access_token()
    traffic_series = fetch_time_series(
        project_id, token, METRIC_SENT_BYTES, start_iso, end_iso
    )
    uptime_series = fetch_time_series(
        project_id, token, METRIC_UPTIME, start_iso, end_iso
    )

    month_file = DATA_DIR / f"{month_str}.json"
    prev_snapshot_count = 0
    if month_file.exists():
        try:
            prev_data = json.loads(month_file.read_text(encoding="utf-8"))
            prev_snapshot_count = int(prev_data.get("snapshot_count", 0))
        except (ValueError, OSError):
            prev_snapshot_count = 0

    snapshot = build_snapshot(
        month_str=month_str,
        now_utc=now_utc,
        traffic_series=traffic_series,
        uptime_series=uptime_series,
        prev_snapshot_count=prev_snapshot_count,
        start_dt=start_dt,
        end_dt=end_dt,
        next_month_dt=next_month_dt,
        days_in_month=days_in_month,
        days_elapsed=days_elapsed,
    )
    write_json(month_file, snapshot)
    update_index(now_utc)

    print(
        f"Collected {month_str}: total={snapshot['total_gib']:.4f} GiB, "
        f"est_cost=${snapshot['cost']['total_usd']:.2f} "
        f"(proj=${snapshot['cost']['projected_usd']:.2f}, snapshot #{snapshot['snapshot_count']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
