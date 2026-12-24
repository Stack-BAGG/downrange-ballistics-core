# Down Range Ballistics Core

Engine-agnostic, open-source 3D ballistics physics core (**C++17** with an **`extern "C"` ABI**), composable JSON schemas (`Firearm + Modifications + Ammo + Environment`), and deterministic golden trajectory vectors for game engines (**Unity**, **Unreal**, **Godot**) and physics education.

Built by [Stack-BAGG](https://stackbagg.com). Companion Unity Package Manager (UPM) plugin: [`Stack-BAGG/downrange-ballistics-unity`](https://github.com/Stack-BAGG/downrange-ballistics-unity).

> **Educational & game-simulation software only.** This library models external, muzzle, recoil, and simplified game-surface physics for games and classroom exploration. Never use it as a real-world aiming or fire-control tool. Always follow real-world firearm safety rules.

---

## Architecture: Composable Parameters, Generic Physics

The physics kernel contains **no hardcoded firearm or ammunition names**. Every shot is resolved by stacking four open JSON layers:

```text
Firearm Profile  +  Modifications (optional)  +  Ammo Profile  +  Environment
                               │
                               ▼  (+ optional Measured Range Pairing override)
                    Effective Shot Parameters
                               │
                               ▼
       3D RK4 Solver · Dispersion (MOA / MV SD) · Free Recoil · Surface Model
```

- **Zero external runtime dependencies:** Compiles directly inside **Unreal Engine** (C++17), binds cleanly via `include/downrange.h` (`extern "C"`) to **Unity / Godot / Python / Rust / WASM**, and locks downstream ports (like the pure-C# Unity UPM package) to `vectors/golden-trajectories.json`.
- **Honest provenance from Day 1:** Starter profiles ship clearly labeled `"provenance": "nominal_estimate"`. Real chronograph + rest measurements (`N >= 10` shots) drop cleanly into `data/measured/` as `"provenance": "measured_range_test"`.

## What's Included in v0.1

- **Drag tables (`data/drag/`):** Public-domain standard `G1`, `G7`, and `GS` (smooth sphere) Mach-vs-CD tables.
- **Starter catalog (`data/`):** 13 real-world starter loads (pistols, rifles, shotguns — matching the loads validated on `stackbagg.com/pillars/guns/bullet-flight`), 11 firearm physics profiles, 8 stackable physical modifications (barrel swaps, suppressors, muzzle brakes, optics/risers, shotgun chokes), and 4 atmosphere/wind presets.
- **C++17 + C ABI library (`include/`, `src/`):**
  - 3D point-mass **RK4** trajectory integrator with gravity, `G1`/`G7`/`GS` Mach-indexed drag, ICAO altitude/temperature/pressure atmosphere, and 3D wind vectors.
  - Barrel-length velocity scaling + **free-recoil** impulse, recoil velocity, and recoil energy (including propellant gas jet effect and suppressor/brake modifiers).
  - Deterministic seeded **2D Gaussian mechanical dispersion** ($\sigma_x, \sigma_y$ in MOA), muzzle velocity **SD** sampling, and shotgun pellet cone spread.
  - Simplified parametric game-surface impact model (penetration threshold, exit velocity, ricochet deflection).
- **Community measurement tools:** [`docs/data-collection-guide.md`](docs/data-collection-guide.md) and [`tools/compute_stats.py`](tools/compute_stats.py) convert raw range CSVs (`N >= 10` shots) into schema-valid JSON files.
- **Complete developer & parameter reference:** [`docs/architecture-and-parameters.md`](docs/architecture-and-parameters.md) documents the 5-stage simulation pipeline, every parameter across JSON/C++/C/Unity, 1-axis $\sigma$ MOA group conversions, and integration recipes (paired with [`docs/physics-spec.md`](docs/physics-spec.md)).

## Quick Build & Test

Requires a C++17 compiler (`clang++` / `g++` / `MSVC`), `CMake >= 3.16`, and `python3`.

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build
ctest --test-dir build --output-on-failure
python3 tests/validate_data.py
```

### Minimal C ABI Example (`include/downrange.h`)

```c
#include "downrange.h"
#include <stdio.h>

int main(void) {
    dr_effective_shot shot = dr_default_effective_shot();
    shot.muzzle_velocity_mps = 359.664; /* ~1,180 fps (9mm 115 gr) */
    shot.bc_imperial = 0.12;
    shot.drag_model = DR_DRAG_G1;
    shot.bullet_mass_kg = 0.007452;     /* 115 gr */

    dr_environment env = dr_default_environment(); /* ICAO sea level, 15 C */
    dr_vec3 pos = {0.0, 1.524, 0.0};               /* 5 ft above flat ground */
    dr_vec3 dir = {0.838671, 0.544639, 0.0};       /* 33 degrees elevation */

    dr_projectile_state state = dr_init_projectile(&shot, pos, dir);
    while (state.position.y > 0.0 && state.time_s < 60.0) {
        dr_step_rk4(&state, &shot, &env, 0.01);
    }
    printf("Impact range: %.1f m (%.1f yd) in %.2f s\n",
           state.position.x, state.position.x / 0.9144, state.time_s);
    return 0;
}
```

## Contributing Real Range Data

Want to contribute chronograph or mechanical precision measurements? Read [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`docs/data-collection-guide.md`](docs/data-collection-guide.md), then run:

```bash
python3 tools/compute_stats.py --help
```

## License

MIT — see [`LICENSE`](LICENSE). Manufacturer and caliber names identify physical compatibility and nominal reference loads only; Stack-BAGG is not affiliated with or endorsed by any firearm or ammunition maker.
