# Measured Range Datasets (`data/measured/`)

This directory holds **real, original chronograph and mechanical-dispersion measurements** collected by Stack-BAGG and community contributors under the MIT License.

- No synthetic or estimated data belongs in this folder (estimates live in `data/ammo/` and `data/firearms/` with `"provenance": "nominal_estimate"`).
- Every JSON file here must validate against `schemas/measured-pairing.schema.json` and include at least **`N >= 10` consecutive shots**.
- See [`docs/data-collection-guide.md`](../../docs/data-collection-guide.md) and run `python3 tools/compute_stats.py --help` to generate a dataset from your raw range CSV.
