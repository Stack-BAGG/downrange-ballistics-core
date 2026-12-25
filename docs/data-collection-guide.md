# Range Data Collection Guide (Community Contributors)

This guide explains how to measure real muzzle velocity and mechanical dispersion safely and consistently so your dataset can be merged into `data/measured/` as `"provenance": "measured_range_test"`.

## 1. Safety First
- Follow the four universal firearm safety rules at all times and obey all range rules and local laws.
- **Never rigidly clamp a firearm barrel or semi-auto frame in a bare steel vise.** Rigid clamping alters barrel harmonics and can prevent semi-auto actions from cycling safely.
  - **Handguns:** Use a calibrated pivoting handgun machine rest (such as a Ransom Rest) bolted to a stable bench, or a solid sandbag rest (mark `rest_type` honestly!).
  - **Rifles:** Use front and rear sandbags or a proper free-recoil benchrest.

## 2. Minimum Sample Size & Statistical Uncertainty
Small 3-shot and 5-shot groups have extreme statistical noise and systematically underestimate true dispersion.

- **`N = 10` consecutive shots is the minimum entry threshold** enforced by `tests/validate_data.py`—not a high-precision sample. Even at `N = 10` shots, a sample standard deviation (`σ_x` or `σ_y`) still carries **roughly ±25% relative 1-SD uncertainty** (its 95% confidence interval spans roughly `0.69×` to `1.83×` the true `σ`).
- **`N = 20` to `30` shots is strongly preferred** (e.g., two or three 10-shot strings shot in the same session, letting the barrel cool consistently between strings).
- **Do not throw out flyers** unless there was an unambiguous equipment malfunction (document any excluded shot in `notes`).
- **Target measurement:** Measure `(x, y)` coordinates of every shot hole relative to an arbitrary origin on the target (in inches or mm) — `tools/compute_stats.py` automatically centers them on the group Mean Point of Impact (MPI) and computes:
  - **Mean Radius (MR)** in inches and MOA (the most statistically stable dispersion metric)
  - **Horizontal & Vertical Standard Deviation** (`σ_x, σ_y` in MOA)
  - **Extreme Spread (ES)** in MOA
  - **Mean MV, Velocity SD, and Velocity ES** in fps

## 3. Chronograph Placement & Muzzle-Velocity Correction
Record the exact chronograph model (Doppler radar or optical) and distance from the muzzle:

- **Doppler radar chronographs** (e.g., Garmin Xero C1 Pro, LabRadar) report extrapolated muzzle velocity (`0 ft`) directly.
- **Optical sky-screen chronographs** are typically placed **10–15 ft downrange** so muzzle blast does not trigger false readings. Over `10–15 ft`, a bullet already sheds measurable speed before crossing the screens—roughly **3–8 fps** for typical pistol/rifle rounds and **10–18 fps** for high-velocity small-bore bullets (like `.223 Rem`) or low-BC shotgun pellets.
- **How to back-correct optical readings to the muzzle (`0 ft`):**
  1. Always log the raw optical distance in `chronograph_distance_ft` (e.g., `12`) and note whether you corrected the CSV velocities in `notes`.
  2. To estimate true muzzle velocity `v₀` from measured speed `v_d` at distance `d` (in feet), compute one short-range drag step using the load's `BC` and air density `ρ`:
     ```text
     Δv ≈ (ρ × π / 8) × (C_D(M) / (BC_imp × 703.0696)) × v_d × (d × 0.3048 m/ft)
     v₀ ≈ v_d + Δv
     ```
     Or equivalently, run the `downrange` solver (or any G1/G7 calculator) forward `10–15 ft` from a trial `v₀` and bump `v₀` up by the exact velocity lost over those `10–15 ft` until the simulated speed at `d` matches your chronograph mean.

## 4. Recording Conditions
Record:
- Firearm ID / model, exact measured barrel length (inches), and all installed modifications
- Ammunition brand, product SKU, bullet weight (grains), and lot number (if stamped)
- Target distance (e.g., `25 yd` pistol, `100 yd` rifle)
- Ambient temperature (°C or °F), elevation (ft), and estimated wind (mph)

## 5. Generating a Schema-Valid JSON File

Prepare a simple CSV file (`shots.csv`):

```csv
shot,velocity_fps,x_in,y_in
1,1142,0.45,-0.20
2,1155,-0.30,0.55
...
```

Run our helper script (use a valid `id` from `data/firearms/starter-firearms.json` and `data/ammo/starter-loads.json`):

```bash
python3 tools/compute_stats.py \
  --csv shots.csv \
  --id "measured-glock19-ae9dp-2026-12" \
  --firearm "pistol-compact-9mm" \
  --ammo "9mm-115-fmj" \
  --distance-yd 25 \
  --rest ransom_rest \
  --temp-c 20 \
  --elevation-ft 800 \
  --out data/measured/measured-glock19-ae9dp-2026-12.json
```

Then validate and open a PR:

```bash
python3 tests/validate_data.py
```
