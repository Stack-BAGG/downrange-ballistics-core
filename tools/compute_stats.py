#!/usr/bin/env python3
"""Convert raw chronograph & target coordinate CSVs into schema-valid measured JSON.

Usage:
  python3 tools/compute_stats.py --csv shots.csv --id measured-example \
    --firearm pistol-compact-9mm --ammo 9mm-115-fmj --distance-yd 25 \
    --rest ransom_rest --out data/measured/measured-example.json
"""
import argparse
import csv
import json
import math
import statistics
import sys
from datetime import date
from pathlib import Path

INCHES_PER_MOA_AT_100YD = 1.0471975511965976  # 100 yd * 36 in/yd * tan(1/60 deg)


def compute_from_rows(rows, distance_yd):
    if len(rows) < 10:
        raise ValueError(f"Minimum sample size is 10 consecutive shots (got {len(rows)}).")

    velocities = [float(r["velocity_fps"]) for r in rows]
    xs = [float(r["x_in"]) for r in rows]
    ys = [float(r["y_in"]) for r in rows]

    mean_mv = statistics.fmean(velocities)
    mv_sd = statistics.stdev(velocities)
    mv_es = max(velocities) - min(velocities)

    # Center coordinates on Mean Point of Impact (MPI).
    cx = statistics.fmean(xs)
    cy = statistics.fmean(ys)
    dx = [x - cx for x in xs]
    dy = [y - cy for y in ys]

    inches_per_moa = INCHES_PER_MOA_AT_100YD * (distance_yd / 100.0)
    radii_in = [math.hypot(x, y) for x, y in zip(dx, dy)]
    mean_radius_moa = statistics.fmean(radii_in) / inches_per_moa
    sigma_x_moa = statistics.stdev(dx) / inches_per_moa
    sigma_y_moa = statistics.stdev(dy) / inches_per_moa

    max_dist_in = 0.0
    for i in range(len(dx)):
        for j in range(i + 1, len(dx)):
            d = math.hypot(dx[i] - dx[j], dy[i] - dy[j])
            if d > max_dist_in:
                max_dist_in = d
    extreme_spread_moa = max_dist_in / inches_per_moa

    return {
        "sample_size": len(rows),
        "mean_mv_fps": round(mean_mv, 1),
        "mv_sd_fps": round(mv_sd, 1),
        "mv_es_fps": round(mv_es, 1),
        "mean_radius_moa": round(mean_radius_moa, 3),
        "horizontal_sigma_moa": round(sigma_x_moa, 3),
        "vertical_sigma_moa": round(sigma_y_moa, 3),
        "extreme_spread_moa": round(extreme_spread_moa, 3),
    }


def main():
    p = argparse.ArgumentParser(description="Compute chronograph and 2D dispersion stats from raw shot CSV.")
    p.add_argument("--csv", required=True, help="CSV with columns: shot,velocity_fps,x_in,y_in")
    p.add_argument("--id", required=True, help="Kebab-case dataset ID")
    p.add_argument("--firearm", required=True, help="Firearm ID from data/firearms/")
    p.add_argument("--ammo", required=True, help="Ammo ID from data/ammo/")
    p.add_argument("--mods", nargs="*", default=[], help="Installed modification IDs")
    p.add_argument("--distance-yd", type=float, required=True, help="Target distance in yards")
    p.add_argument("--rest", required=True, choices=["ransom_rest", "bench_bags", "bipod_rear_bag", "rail_rest"])
    p.add_argument("--barrel-in", type=float, default=None, help="Measured barrel length in inches")
    p.add_argument("--chrono", default="", help="Chronograph model")
    p.add_argument("--chrono-dist-ft", type=float, default=0.0, help="Chronograph distance from muzzle (ft)")
    p.add_argument("--temp-c", type=float, default=15.0, help="Ambient temperature (C)")
    p.add_argument("--elevation-ft", type=float, default=0.0, help="Range elevation (ft)")
    p.add_argument("--ammo-lot", default="", help="Ammo lot number")
    p.add_argument("--contributor", default="", help="Contributor handle or name")
    p.add_argument("--notes", default="", help="Test notes")
    p.add_argument("--out", default="-", help="Output JSON path (or '-' for stdout)")
    args = p.parse_args()

    with open(args.csv, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    stats = compute_from_rows(rows, args.distance_yd)
    doc = {
        "schema_version": "0.1.0",
        "id": args.id,
        "provenance": "measured_range_test",
        "firearm_id": args.firearm,
        "mod_ids": args.mods,
        "ammo_id": args.ammo,
        "ammo_lot": args.ammo_lot,
        "distance_yd": args.distance_yd,
        "rest_type": args.rest,
        "chronograph": args.chrono,
        "chronograph_distance_ft": args.chrono_dist_ft,
        "temperature_c": args.temp_c,
        "elevation_ft": args.elevation_ft,
        **stats,
        "date": date.today().isoformat(),
        "contributor": args.contributor,
        "notes": args.notes,
    }
    if args.barrel_in is not None:
        doc["barrel_length_in"] = args.barrel_in

    rendered = json.dumps(doc, indent=2) + "\n"
    if args.out == "-":
        sys.stdout.write(rendered)
    else:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
        print(f"Wrote {out_path} ({stats['sample_size']} shots, MR={stats['mean_radius_moa']} MOA, MV={stats['mean_mv_fps']} fps, SD={stats['mv_sd_fps']} fps)")


if __name__ == "__main__":
    main()
