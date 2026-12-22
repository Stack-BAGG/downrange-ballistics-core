# Range Data Collection Guide (Community Contributors)

This guide explains how to measure real muzzle velocity and mechanical dispersion safely and consistently so your dataset can be merged into `data/measured/` as `"provenance": "measured_range_test"`.

## 1. Safety First
- Follow the four universal firearm safety rules at all times and obey all range rules and local laws.
- **Never rigidly clamp a firearm barrel or semi-auto frame in a bare steel vise.** Rigid clamping alters barrel harmonics and can prevent semi-auto actions from cycling safely.
  - **Handguns:** Use a calibrated pivoting handgun machine rest (such as a Ransom Rest) bolted to a stable bench, or a solid sandbag rest (mark `rest_type` honestly!).
  - **Rifles:** Use front and rear sandbags or a proper free-recoil benchrest.

## 2. Minimum Sample Size & Protocol
Small 3-shot and 5-shot groups have high statistical noise and systematically underestimate true dispersion. To keep our open dataset scientifically trustworthy:

- **Minimum `N = 10` consecutive shots** (`N = 20` preferred, e.g., two 10-shot strings).
- **Do not throw out flyers** unless there was an unambiguous equipment malfunction (document any excluded shot in `notes`).
- **Chronograph setup:** Record exact chronograph model (Doppler radar or optical) and distance from muzzle (`0 ft` for radar, typically `10–15 ft` for optical).
- **Target measurement:** Measure `(x, y)` coordinates of every shot hole relative to an arbitrary origin on the target (in inches or mm) — `tools/compute_stats.py` automatically centers them on the group Mean Point of Impact (MPI) and computes:
  - **Mean Radius (MR)** in inches and MOA (the most statistically stable dispersion metric)
  - **Horizontal & Vertical Standard Deviation** ($\sigma_x, \sigma_y$ in MOA)
  - **Extreme Spread (ES)** in MOA
  - **Mean MV, Velocity SD, and Velocity ES** in fps

## 3. Recording Conditions
Record:
- Firearm ID / model, exact measured barrel length (inches), and all installed modifications
- Ammunition brand, product SKU, bullet weight (grains), and lot number (if stamped)
- Target distance (e.g., `25 yd` pistol, `100 yd` rifle)
- Ambient temperature (°C or °F), elevation (ft), and estimated wind (mph)

## 4. Generating a Schema-Valid JSON File

Prepare a simple CSV file (`shots.csv`):

```csv
shot,velocity_fps,x_in,y_in
1,1142,0.45,-0.20
2,1155,-0.30,0.55
...
```

Run our helper script:

```bash
python3 tools/compute_stats.py \
  --csv shots.csv \
  --id "measured-glock19-ae9dp-2026-12" \
  --firearm "pistol-compact-9mm-4in" \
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
