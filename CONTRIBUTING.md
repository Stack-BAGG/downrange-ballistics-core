# Contributing to Down Range Ballistics Core

Contributions are welcome — especially **measured range datasets**, **engine bindings**, **physics tests**, and **documentation improvements**.

## Ground Rules

1. **No CAD, 3D-printable meshes, or manufacturing specs.** Only physics parameters (barrel length, twist rate, firearm mass, sight height, caliber, cyclic rate, drag coefficients, velocities, and statistical dispersion).
2. **No copyrighted third-party tables.** Do not copy tables from Ballistics by the Inch (BBTI), SAAMI PDFs, JBM, or commercial radar databases. Submit only public-domain constants, nominal manufacturer-published reference figures (with attribution), or **your own original range measurements** released under MIT.
3. **Honest provenance tags.** Never mark an estimate as measured. Every entry carries `"provenance": "nominal_estimate"` or `"provenance": "measured_range_test"`.
4. **Statistical rigor for measured data:**
   - Minimum **`N >= 10` shots** per measured string (`N >= 20` preferred). Cherry-picked 3-shot or 5-shot groups are automatically rejected by `tests/validate_data.py`.
   - Include firearm details, exact barrel length, any attached modifications, ammunition brand/weight/lot, chronograph type, target distance, rest type, and ambient conditions.
   - Use `tools/compute_stats.py` to generate exact `mean_mv_fps`, `mv_sd_fps`, `mv_es_fps`, `mean_radius_moa`, `horizontal_sigma_moa`, and `vertical_sigma_moa` from your raw shot CSV.

## Pull Request Checklist

```bash
cmake -S . -B build && cmake --build build
ctest --test-dir build --output-on-failure
python3 tests/validate_data.py
```

If you change physics math or starter loads, regenerate golden vectors (`./build/downrange_gen_vectors > vectors/golden-trajectories.json`) and note the numerical deltas in your PR description.
