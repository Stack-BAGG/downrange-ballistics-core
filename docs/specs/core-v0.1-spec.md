# Spec: `downrange-ballistics-core` v0.1

**Status**: v0.1 APPROVED 2026-12-22
**Repository**: `Stack-BAGG/downrange-ballistics-core` (Public, MIT License)

## 1. Goals
1. Provide a clean, zero-dependency **C++17** 3D ballistics library with an **`extern "C"` ABI** (`include/downrange.h`) suitable for direct integration in **Unreal Engine**, native plugins, Godot/Python/Rust/WASM bindings, and reference verification of **Unity** pure-C# implementations.
2. Separate generic simulation math completely from firearm/ammo data via versioned JSON schemas (`drag-table`, `ammo`, `firearm`, `modification`, `environment`, `measured-pairing`).
3. Ship the 13 validated starter loads from `stackbagg.com` Down Range, 11 starter firearm profiles, stackable physical modifications, and `G1`/`G7`/`GS` drag tables—all transparently labeled `"provenance": "nominal_estimate"`.
4. Support community-contributed real range measurements (`data/measured/`, `N >= 10` shots) with `docs/data-collection-guide.md`, `tools/compute_stats.py`, and CI schema validation.
5. Publish deterministic `vectors/golden-trajectories.json` cross-checked against `js-ballistics` (`<= 0.25%` parity on standard 2D/3D ground-impact benchmarks) so `downrange-ballistics-unity` stays mathematically locked to the C++ core.

## 2. Non-Goals
- No CAD files, receiver geometries, or firearm manufacturing specs.
- No real-world fire-control or aiming tool claims.
- No redistribution of unlicensed third-party datasets.
- No runtime dependencies (no Boost, Eigen, or third-party JSON parsers inside the C++ core library).

## 3. Coordinate System & Units
- **SI units everywhere inside the physics kernel** (`m`, `m/s`, `kg`, `s`, `Pa`, `K`, `N·s`, `J`, `rad`).
- **Right-handed Y-up / Unity-friendly 3D coordinates** (convertible cleanly to Unreal Z-up at the adapter boundary):
  - `+Z` or `+X` horizontal downrange (generic 3D vector `(x, y, z)` — gravity always acts along `-Y`: `(0, -9.80665, 0)`).
- JSON catalog files use familiar domain units with explicit suffixes (`_fps`, `_in`, `_gr`, `_kg`, `_ft`, `_c`, `_moa`, `_mph`) and convert to SI at load/resolve time.

## 4. Acceptance Criteria
1. `cmake --build build && ctest --test-dir build` passes 100% of C++17 and strict C11 ABI tests on macOS Apple Silicon (`clang`) and Linux CI (`gcc`/`clang`).
2. `python3 tests/validate_data.py` validates every JSON file, cross-reference, drag table monotonicity, and measured-data minimum sample size (`N >= 10`).
3. `vectors/golden-trajectories.json` matches `js-ballistics@3.1.0` RK4 within `0.25%` across all 13 starter loads at sea level and 5,000 ft / 30°C.
4. `tools/compute_stats.py` converts sample range CSVs into schema-valid measured JSON with verified summary statistics.
