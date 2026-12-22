# CLAUDE.md — Down Range Ballistics Core Engineering Governance

- **Organization:** `Stack-BAGG` (`https://github.com/Stack-BAGG`)
- **Repository:** `downrange-ballistics-core` (Public, MIT License)
- **Companion Unity Plugin:** `Stack-BAGG/downrange-ballistics-unity`
- **Mission:** Provide an engine-agnostic, mathematically honest, open-source 3D ballistics simulation core (C++17 + `extern "C"` ABI), composable JSON schemas (`firearm + mods + ammo + environment + measured`), and deterministic golden test vectors for game engines (Unity, Unreal, Godot) and physics education.

## Scope & Safety Boundaries
- **Simulation, game development, and physics education only.** Do not frame outputs as real-world fire-control or aiming solutions.
- **No CAD or manufacturing files.** Store only physics and game simulation parameters (barrel length, twist rate, mass, sight height, caliber, cyclic rate). Never commit receiver blueprints, CAD meshes, or manufacturing tolerances.
- **Clean data provenance.** Every dataset must clearly label `"provenance": "nominal_estimate"` or `"provenance": "measured_range_test"`. Never copy or redistribute proprietary/unlicensed third-party tables (BBTI, SAAMI PDFs, JBM, proprietary Doppler datasets).
- **Zero-dependency C++17 core.** Keep `include/` and `src/` strictly free of external runtime dependencies so Unreal, Unity, Godot, Python, and WebAssembly consumers can compile directly.
