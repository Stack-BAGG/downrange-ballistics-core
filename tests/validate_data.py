#!/usr/bin/env python3
"""Zero-dependency validator for Down Range Ballistics Core schemas, catalog cross-refs, and measured datasets."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ID_RE = re.compile(r"^[a-z0-9-]+$")
errors = []


def check(cond, msg):
    if not cond:
        errors.append(msg)


def load_json(rel):
    p = ROOT / rel
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"{rel}: invalid JSON ({exc})")
        return None


# 1. Validate schemas parse cleanly
for sf in sorted((ROOT / "schemas").glob("*.schema.json")):
    load_json(sf.relative_to(ROOT))

# 2. Validate drag tables
drag_ids = set()
for df in sorted((ROOT / "data/drag").glob("*.json")):
    doc = load_json(df.relative_to(ROOT))
    if not doc:
        continue
    drag_ids.add(doc["id"])
    pts = doc.get("points", [])
    check(len(pts) >= 20, f"{df.name}: expected >= 20 points")
    for i, pt in enumerate(pts):
        check(len(pt) == 2 and pt[0] >= 0 and pt[1] > 0, f"{df.name}: bad row {i}")
        if i > 0:
            check(pt[0] > pts[i - 1][0], f"{df.name}: Mach not strictly increasing at row {i}")

# 3. Validate ammo loads
ammo_doc = load_json("data/ammo/starter-loads.json")
ammo_by_id = {}
if ammo_doc:
    for load in ammo_doc.get("loads", []):
        lid = load.get("id", "")
        check(bool(ID_RE.match(lid)), f"ammo invalid id: {lid}")
        check(lid not in ammo_by_id, f"duplicate ammo id: {lid}")
        ammo_by_id[lid] = load
        check(load.get("provenance") in ("nominal_estimate", "measured_range_test"), f"{lid}: bad provenance")
        check(load.get("drag_model") in drag_ids, f"{lid}: unknown drag_model {load.get('drag_model')}")
        check(load.get("bc_imperial", 0) > 0, f"{lid}: bc_imperial <= 0")
        check(load.get("muzzle_velocity_fps", 0) > 0, f"{lid}: muzzle_velocity_fps <= 0")
        check(load.get("bullet_weight_gr", 0) > 0, f"{lid}: bullet_weight_gr <= 0")
        check(load.get("pellet_count", 0) >= 1, f"{lid}: pellet_count < 1")
    check(len(ammo_by_id) == 13, f"expected 13 starter loads, got {len(ammo_by_id)}")

# 4. Validate firearms
fw_doc = load_json("data/firearms/starter-firearms.json")
fw_by_id = {}
if fw_doc:
    for fw in fw_doc.get("firearms", []):
        fid = fw.get("id", "")
        check(bool(ID_RE.match(fid)), f"firearm invalid id: {fid}")
        check(fid not in fw_by_id, f"duplicate firearm id: {fid}")
        fw_by_id[fid] = fw
        check(fw.get("category") in ("pistol", "rifle", "shotgun"), f"{fid}: bad category")
        check(fw.get("provenance") in ("nominal_estimate", "measured_range_test"), f"{fid}: bad provenance")
        check(fw.get("mass_kg", 0) > 0, f"{fid}: mass_kg <= 0")
        check(fw.get("barrel_length_in", 0) > 0, f"{fid}: barrel_length_in <= 0")
        def_ammo = fw.get("default_ammo_id")
        check(def_ammo in ammo_by_id, f"{fid}: default_ammo_id {def_ammo} not in starter-loads.json")
        if def_ammo in ammo_by_id:
            check(
                ammo_by_id[def_ammo]["caliber"] in fw.get("compatible_calibers", []),
                f"{fid}: default_ammo caliber mismatch",
            )

# 5. Validate modifications
mod_doc = load_json("data/mods/starter-mods.json")
mod_by_id = {}
if mod_doc:
    for m in mod_doc.get("modifications", []):
        mid = m.get("id", "")
        check(bool(ID_RE.match(mid)), f"mod invalid id: {mid}")
        check(mid not in mod_by_id, f"duplicate mod id: {mid}")
        mod_by_id[mid] = m
        check(m.get("slot") in ("barrel", "muzzle", "optic", "choke", "chassis"), f"{mid}: bad slot")
        check(0.1 <= m.get("gas_recoil_multiplier", 1.0) <= 1.5, f"{mid}: gas_recoil_multiplier out of bounds")

# 6. Validate environments
env_doc = load_json("data/environments/presets.json")
if env_doc:
    env_ids = set()
    for e in env_doc.get("environments", []):
        eid = e.get("id", "")
        check(bool(ID_RE.match(eid)) and eid not in env_ids, f"env invalid/duplicate id: {eid}")
        env_ids.add(eid)
        check(len(e.get("wind_mps", [])) == 3, f"{eid}: wind_mps must have 3 elements")

# 7. Validate any measured datasets (strict N >= 10 rule)
for mf in sorted((ROOT / "data/measured").glob("*.json")):
    m = load_json(mf.relative_to(ROOT))
    if not m:
        continue
    check(m.get("provenance") == "measured_range_test", f"{mf.name}: provenance must be measured_range_test")
    check(m.get("sample_size", 0) >= 10, f"{mf.name}: sample_size must be >= 10")
    check(m.get("firearm_id") in fw_by_id, f"{mf.name}: unknown firearm_id")
    check(m.get("ammo_id") in ammo_by_id, f"{mf.name}: unknown ammo_id")

# 8. Smoke-test tools/compute_stats.py math
sys.path.insert(0, str(ROOT / "tools"))
import compute_stats  # noqa: E402

sample_rows = [
    {"velocity_fps": 1170 + (i % 5) * 5, "x_in": (i % 3 - 1) * 0.25, "y_in": ((i // 3) % 3 - 1) * 0.25}
    for i in range(12)
]
stats = compute_stats.compute_from_rows(sample_rows, 25.0)
check(stats["sample_size"] == 12 and stats["mean_radius_moa"] > 0 and stats["mv_sd_fps"] > 0, "compute_stats smoke failed")

if errors:
    print("Data validation FAILED:")
    for e in errors:
        print(f"  - {e}")
    sys.exit(1)

print(
    f"Data validation passed: {len(drag_ids)} drag tables, {len(ammo_by_id)} starter loads, "
    f"{len(fw_by_id)} firearms, {len(mod_by_id)} mods, compute_stats OK."
)
