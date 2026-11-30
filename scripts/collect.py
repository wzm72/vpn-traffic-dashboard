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
METRIC_TYPE = "compute.googleapis.com/instance/network/sent_bytes_count"

# Match active nodes by (zone, instance_name) to avoid historical deleted instances.
NODE_SPECS = [
    {
        "id": "sg",
        "label": "新加坡",
        "region": "asia-southeast1",
        "match_zone": "asia-southeast1-b",
        "match_instance_name": "vpn-sg",
        "color": "#38bdf8",
        "limit_gib": 50,
    },
    {
        "id": "us",
        "label": "美国",
        "region": "us-west2",
        "match_zone": "us-west2-a",
        "match_instance_name": "vpn-us",
        "color": "#34d399",
        "limit_gib": 50,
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


def month_bounds(month_str: str, now_utc: datetime) -> tuple[str, str, int, int]:
    """Compute UTC ISO start/end timestamps and day counts for YYYY-MM."""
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

    return (
        start_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        end_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        days_in_month,
        days_elapsed,
    )


def fetch_time_series(
    project_id: str, token: str, start_iso: str, end_iso: str
) -> list[dict[str, Any]]:
    """Query Cloud Monitoring timeSeries with pagination."""
    if start_iso >= end_iso:
        return []

    base_url = f"https://monitoring.googleapis.com/v3/projects/{project_id}/timeSeries"
    params: dict[str, str] = {
        "filter": f'metric.type="{METRIC_TYPE}"',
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


def extract_point_bytes(point: dict[str, Any]) -> int:
    """Extract integer byte value from a Cloud Monitoring TypedValue point."""
    val = point.get("value", {})
    if "int64Value" in val:
        return int(val["int64Value"])
    if "doubleValue" in val:
        return int(round(float(val["doubleValue"])))
    return 0


def build_snapshot(
    month_str: str,
    now_utc: datetime,
    series: list[dict[str, Any]],
    prev_snapshot_count: int,
    days_in_month: int,
    days_elapsed: int,
) -> dict[str, Any]:
    """Aggregate time series into sanitized public JSON snapshot."""
    match_lookup = {
        (spec["match_zone"], spec["match_instance_name"]): spec["id"]
        for spec in NODE_SPECS
    }
    node_totals: dict[str, int] = {spec["id"]: 0 for spec in NODE_SPECS}
    daily_map: dict[str, dict[str, int]] = {}

    for ts in series:
        zone = ts.get("resource", {}).get("labels", {}).get("zone", "")
        inst_name = ts.get("metric", {}).get("labels", {}).get("instance_name", "")
        node_id = match_lookup.get((zone, inst_name))
        if not node_id:
            continue

        for pt in ts.get("points", []):
            b = extract_point_bytes(pt)
            if b <= 0:
                continue
            node_totals[node_id] += b

            end_time = pt.get("interval", {}).get("endTime", "")
            date_key = end_time[:10] if len(end_time) >= 10 else ""
            if date_key:
                entry = daily_map.setdefault(
                    date_key,
                    {"sg_bytes": 0, "us_bytes": 0},
                )
                entry[f"{node_id}_bytes"] += b

    nodes_out = []
    total_bytes = 0
    total_limit_gib = 0
    for spec in NODE_SPECS:
        b = node_totals[spec["id"]]
        total_bytes += b
        total_limit_gib += spec["limit_gib"]
        nodes_out.append(
            {
                "id": spec["id"],
                "label": spec["label"],
                "region": spec["region"],
                "color": spec["color"],
                "limit_gib": spec["limit_gib"],
                "bytes": b,
                "gib": round(b / GIB_BYTES, 4),
            }
        )

    daily_out = []
    for date_key in sorted(daily_map.keys()):
        sg_b = daily_map[date_key]["sg_bytes"]
        us_b = daily_map[date_key]["us_bytes"]
        daily_out.append(
            {
                "date": date_key,
                "sg_bytes": sg_b,
                "us_bytes": us_b,
                "total_bytes": sg_b + us_b,
            }
        )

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
    start_iso, end_iso, days_in_month, days_elapsed = month_bounds(month_str, now_utc)

    token = get_access_token()
    series = fetch_time_series(project_id, token, start_iso, end_iso)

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
        series=series,
        prev_snapshot_count=prev_snapshot_count,
        days_in_month=days_in_month,
        days_elapsed=days_elapsed,
    )
    write_json(month_file, snapshot)
    update_index(now_utc)

    print(
        f"Collected {month_str}: total={snapshot['total_gib']:.4f} GiB "
        f"(snapshot #{snapshot['snapshot_count']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
