# Architecture & Parameter Reference (`downrange-ballistics-core` v0.2)

This guide explains **how the Down Range simulation pipeline works** and documents **every input parameter, unit, default, and output structure** across the JSON schemas, C++17 API (`downrange::*`), C11 FFI (`dr_*`), and companion Unity C# package (`com.stackbagg.downrange`).

For the underlying differential equations, physical constants, and omitted higher-order effects, see [`docs/physics-spec.md`](physics-spec.md). For instructions on recording real chronograph and group data at the range, see [`docs/data-collection-guide.md`](data-collection-guide.md).

> **Educational & game-simulation software only.** This engine models external, muzzle, recoil, and simplified game-surface physics for games and classroom exploration. Never use it as a real-world aiming, doping, or fire-control tool, and never treat `SurfaceSpec` barriers as real-world ballistic cover ratings.

---

## 1. How the Simulation Works (5-Stage Pipeline)

The solver contains **zero hardcoded firearm or cartridge names**. Every shot flows through five deterministic stages:

```text
┌──────────────────┐   ┌───────────────────────┐   ┌──────────────────┐
│  1. FirearmSpec  │ + │ 2. ModSpec[] (0..N)   │ + │   3. AmmoSpec    │
└────────┬─────────┘   └───────────┬───────────┘   └────────┬─────────┘
         └─────────────────────────┼────────────────────────┘
                                   ▼  (+ optional MeasuredOverride)
                     ┌───────────────────────────┐
                     │ Stage 1: resolve_shot()   │
                     │  • Barrel-length MV scale │
                     │  • Quadrature dispersion  │
                     │  • SAAMI/NRA free recoil  │
                     └─────────────┬─────────────┘
                                   ▼  EffectiveShot
                     ┌───────────────────────────┐
                     │ Stage 2: sample_shot()    │  ◀── 64-bit deterministic seed
                     │  • Gaussian MV (mv_sd)    │      (splitmix64 + Box-Muller)
                     │  • 2D Gaussian bore cone  │
                     │  • Shotgun pellet pattern │
                     └─────────────┬─────────────┘
                                   ▼  ProjectileState (t = 0)
         ┌─────────────────────────┴─────────────────────────┐
         ▼  Environment (elevation, temp, pressure, 3D wind) │
┌────────────────────────────────────────────────────────────┴────────┐
│ Stages 3 & 4: atmosphere_at(y)  +  step_rk4(dt)                     │
│  • ICAO pressure/temperature lapse -> air density ρ(y) & Mach 1 c(y)│
│  • 3D relative airspeed v_rel = v - wind                            │
│  • Mach-indexed drag table lookup (G1 / G7 / GS) scaled by BC       │
│  • 4th-order Runge-Kutta position/velocity update + transonic flag  │
└──────────────────────────────────┬──────────────────────────────────┘
                                   ▼  On raycast / collider hit
                     ┌───────────────────────────┐
                     │ Stage 5: evaluate_impact()│  ◀── SurfaceSpec + surface normal
                     │  • Grazing ricochet check │
                     │  • Poncelet-inspired drag │
                     │  • Stopped / Pierced exit │
                     └───────────────────────────┘
```

### Coordinate System & Unit Convention
- **Axes:** `-Y` is gravity (`9.80665 m/s²` straight down). Horizontal axes `X` and `Z` are user-defined in 3D space:
  - In `simulate_to_ground()` (2D/3D range tables), `+X` is downrange, `+Y` is altitude, and `+Z` is crossrange lateral drift.
  - In Unity (`BallisticWorld`), `+Z` (`Transform.forward`) is downrange, `+Y` is up, and `+X` is right crosswind.
- **Units at the Boundary vs. Kernel:**
  - **Catalog JSON & Spec inputs** use familiar shooter units where industry data is published in imperial (`grains`, `inches`, `fps`, `MOA`, `lb/in²` imperial BC) alongside `kg`, `°C`, and `m/s` for firearm mass and atmosphere.
  - **Runtime physics** (`EffectiveShot`, `ProjectileState`, `step_rk4`) converts everything once inside `resolve_shot()` into strict **SI units** (`kg`, `m`, `m/s`, `Pa`, `K`, `J`, `N·s`, `radians`).

---

## 2. Complete Parameter Dictionary

### 2.1 Firearm Parameters (`FirearmSpec`)

Schema: [`schemas/firearm.schema.json`](../schemas/firearm.schema.json). Describes the bare host firearm prior to mounting attachments.

| JSON Key | C++ (`FirearmSpec`) / C (`dr_firearm_spec`) | Unity C# (`FirearmSpec`) | Unit | Valid / Typical | Physical Role |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `id`, `name` | *(catalog metadata)* | Asset name / `DisplayName` | string | `^[a-z0-9-]+$` | Identifier & human-readable label. |
| `category` | *(catalog filter)* | `FirearmCategory` | enum | `pistol`, `rifle`, `shotgun` | Controls compatible modification slots. |
| `action_type` | *(catalog metadata)* | `ActionType` | enum | `semi_auto`, `bolt`, `pump`, `revolver`, `lever` | Metadata for audio/VFX/ejection logic. |
| `provenance` | `Provenance` | `Provenance` | enum | `nominal_estimate` or `measured_range_test` | Tracks whether values are nominal or empirically measured. |
| `barrel_length_in` | `barrel_length_in` | `BarrelLengthIn` | inches | `> 0` (`2.0–32.0`) | Compared against `AmmoSpec.test_barrel_in` to scale muzzle velocity. |
| `twist_rate_in` | `twist_rate_in` | `TwistRateIn` | in/turn | `>= 0` (`0` = smoothbore) | Rifling twist rate (`7.0` = `1:7"`). Recorded metadata; not yet used in flight physics. |
| `mass_kg` | `mass_kg` | `MassKg` | kg | `> 0` (`0.35–14.0`) | Unloaded host mass; higher mass lowers free-recoil velocity & energy. |
| `sight_height_in` | `sight_height_in` | `SightHeightIn` | inches | `>= 0` (`0.5–3.5`) | Mechanical height-over-bore offset resolved onto `EffectiveShot.effective_sight_height_m`. Recorded for downstream sightline/zero solvers; not yet applied by `FirearmEmitter` or the 3D Range bore-axis zero. |
| `base_dispersion_moa` | `base_dispersion_moa` | `BaseDispersionMoa` | **1-axis σ MOA** | `>= 0` (`0.15–1.5`) | Intrinsic 1-axis angular standard deviation (σ) of the firearm platform (see §3). |

---

### 2.2 Ammunition Parameters (`AmmoSpec`)

Schema: [`schemas/ammo.schema.json`](../schemas/ammo.schema.json). Describes an ammunition cartridge load and its published reference test-barrel performance.

| JSON Key | C++ (`AmmoSpec`) / C (`dr_ammo_spec`) | Unity C# (`AmmoSpec`) | Unit | Valid / Typical | Physical Role |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `drag_model` | `drag_model` | `DragModel` | enum | `G1`, `G7`, `GS` | Standard drag curve: `G1` (flat-base/FMJ), `G7` (boat-tail match — lower drag overall), `GS` (round sphere pellets). |
| `bc_imperial` | `bc_imperial` | `BcImperial` | lb/in² | `(0, 2.0]` | Ballistic Coefficient relative to `drag_model` (converted to SI via `× 703.0696 kg/m²`). Higher BC = less drag & less wind drift. |
| `bullet_weight_gr` | `bullet_weight_gr` | `BulletWeightGr` | grains | `> 0` (`1.25–750`) | Single-projectile (or single-pellet) mass (`1 gr = 64.79891 mg`). Sets kinetic energy and bullet momentum. |
| `bullet_diameter_in` | `bullet_diameter_in` | `BulletDiameterIn` | inches | `> 0` (`0.095–0.729`) | Projectile caliber diameter; determines frontal area `A = π × (d / 2)²` for barrier perforation work. |
| `muzzle_velocity_fps` | `muzzle_velocity_fps` | `MuzzleVelocityFps` | ft/s | `> 0` (`700–4200`) | Nominal muzzle velocity when fired from a barrel of length `test_barrel_in`. |
| `mv_sd_fps` | `mv_sd_fps` | `MvSdFps` | ft/s | `>= 0` (`8–30`) | Shot-to-shot muzzle velocity standard deviation (`σ_v`); drives vertical stringing at long range. |
| `test_barrel_in` | `test_barrel_in` | `TestBarrelIn` | inches | `> 0` (`4.0–30.0`) | SAAMI/manufacturer test-barrel length for `muzzle_velocity_fps` (typically `4"`–`5"` pistol, `24"` rifle, `28"`–`30"` shotgun). |
| `velocity_per_inch_fps` | `velocity_per_inch_fps` | `VelocityPerInchFps` | fps / in | `>= 0` (`8–55`) | Linear velocity gain/loss per inch difference between effective firearm barrel and `test_barrel_in`. |
| `powder_charge_gr` | `powder_charge_gr` | `PowderChargeGr` | grains | `>= 0` (`1.5–95`) | Propellant charge mass `m_p`; drives the gas-jet recoil term `η_gas × m_p × v_g`. |
| `gas_velocity_mps` | `gas_velocity_mps` | `GasVelocityMps` | m/s | `> 0` (`1220–1450`) | Effective propellant gas exit speed (`~1220 m/s` pistol/shotgun, `~1430 m/s` high-pressure rifle). |
| `pellet_count` | `pellet_count` | `PelletCount` | count | `>= 1` (`1`, `8`, `350`) | Projectiles per trigger pull (`1` for bullets/slugs; `> 1` for buckshot/birdshot, multiplying total payload mass in recoil). |
| `ammo_dispersion_moa` | `ammo_dispersion_moa` | `AmmoDispersionMoa` | **1-axis σ MOA** | `>= 0` (`0.12–1.1`) | Intrinsic 1-axis angular standard deviation (σ) of the cartridge (see §3). |
| `base_pattern_moa` | `base_pattern_moa` | `BasePatternMoa` | MOA | `>= 0` (`0` or `28–45`) | Multi-pellet shotgun cone parameter. Code samples each pellet with 1-axis `σ_pellet = base_pattern_moa × choke_mult / 2`, so ~95% of pellets fall inside a full pattern diameter of `≈ 2.45 × base_pattern_moa × choke_mult`. |

---

### 2.3 Stackable Modifications (`ModSpec`)

Schema: [`schemas/modification.schema.json`](../schemas/modification.schema.json). Zero or more `ModSpec` entries can be stacked onto a firearm in `resolve_shot()`. Additive deltas sum; positive multipliers multiply; positive overrides replace base firearm fields.

| JSON Key | C++ (`ModSpec`) / C (`dr_mod_spec`) | Unity C# (`ModSpec`) | Default (No-Op) | Effect When Applied |
| :--- | :--- | :--- | :--- | :--- |
| `delta_mass_kg` | `delta_mass_kg` | `DeltaMassKg` | `0.0` kg | Added to `FirearmSpec.mass_kg` (total firearm mass clamped `≥ 0.15 kg`). Suppressors & scopes add mass and reduce free-recoil velocity. |
| `override_barrel_length_in` | `override_barrel_length_in` | `OverrideBarrelLengthIn` | `<= 0` (`null` in JSON) | If `> 0`, replaces `FirearmSpec.barrel_length_in` (e.g., `11.5"` SBR or `20"` rifle upper swap). |
| `override_twist_rate_in` | `override_twist_rate_in` | `OverrideTwistRateIn` | `< 0` (`null` in JSON) | If `>= 0`, replaces `FirearmSpec.twist_rate_in` (recorded metadata; not yet used in flight). |
| `override_sight_height_in` | `override_sight_height_in` | `OverrideSightHeightIn` | `< 0` (`null` in JSON) | If `>= 0`, replaces `FirearmSpec.sight_height_in` on `EffectiveShot.effective_sight_height_m` (e.g., `2.9"` high-riser red dot). |
| `muzzle_velocity_delta_fps` | `muzzle_velocity_delta_fps` | `MuzzleVelocityDeltaFps` | `0.0` fps | Direct additive velocity shift (e.g., `+15` to `+25 fps` suppressor freebore boost). |
| `gas_recoil_multiplier` | `gas_recoil_multiplier` | `GasRecoilMultiplier` | `1.0` | Multiplies propellant gas recoil impulse (`~0.55` for a 2-port brake, `~0.72` for a suppressor; combined product clamped to `[0.1, 1.5]`). |
| `dispersion_multiplier` | `dispersion_multiplier` | `DispersionMultiplier` | `1.0` | Multiplies combined rifle+ammo `σ_eff` whenever `> 0` (no upper/lower clamp in C++ or Unity). |
| `pattern_spread_multiplier` | `pattern_spread_multiplier` | `PatternSpreadMultiplier` | `1.0` | Scales shotgun `base_pattern_moa` whenever `> 0` (e.g., `0.58` for a 12-gauge Full Choke tube). |
| `audio_tag` | `audio_tag` | `AudioTag` | `Standard` | When multiple mods are stacked, the **last non-`Standard` mod** in the list sets `EffectiveShot.audio_tag` (`Suppressed` or `Braked`). |

---

### 2.4 Atmosphere & Wind (`Environment`)

Schema: [`schemas/environment.schema.json`](../schemas/environment.schema.json).

| JSON Key | C++ (`Environment`) / C (`dr_environment`) | Unity C# (`EnvironmentSpec`) | Unit | Default | Physical Role |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `elevation_ft` *(JSON)* / `elevation_m` *(API)* | `elevation_m` | `ElevationM` | ft (JSON) / m (API) | `0.0` | Ground elevation above mean sea level; reduces barometric pressure `P_g` via the ICAO barometric formula. |
| `temperature_c` | `ground_temp_c` | `GroundTempC` | °C | `15.0` °C (`59 °F`) | Local ground air temperature; warmer air is less dense (lower drag) and raises Mach 1 speed of sound. |
| `pressure_pa_override` | `pressure_pa_override` | `PressurePaOverride` | Pascals | `0.0` (`null` in JSON) | When `> 0`, overrides ICAO station pressure `P_g` directly with a measured weather-station barometer reading. |
| `wind_mps` | `wind_mps` (`Vec3`) | `WindMps` (`BallisticVec3`) | m/s | `(0, 0, 0)` | 3D ambient wind velocity vector (`1 mph = 0.44704 m/s`). Drives lateral crosswind drift and headwind/tailwind range shifts. |

---

### 2.5 Empirical Range Override (`MeasuredOverride`)

Schema: [`schemas/measured-pairing.schema.json`](../schemas/measured-pairing.schema.json). When real chronograph and/or group measurements exist for a specific `(firearm, mods, ammo)` combination, passing `MeasuredOverride` with `enabled = true` applies each positive field independently (leaving `0` fields at their resolved nominal values) and flips `provenance` to `Measured` whenever at least one field overrides:

| Field | Unit | Override Behavior |
| :--- | :--- | :--- |
| `mean_mv_fps` | ft/s | If `> 0`, overrides `EffectiveShot.muzzle_velocity_mps`. |
| `mv_sd_fps` | ft/s | If `> 0`, overrides `EffectiveShot.mv_sd_mps`. |
| `horizontal_sigma_moa` | 1-axis σ MOA | If `> 0`, overrides `EffectiveShot.horizontal_sigma_moa` (allowing anisotropic horizontal vs. vertical dispersion). |
| `vertical_sigma_moa` | 1-axis σ MOA | If `> 0`, overrides `EffectiveShot.vertical_sigma_moa`. |

Generate schema-valid measured JSON files from raw range CSVs with [`tools/compute_stats.py`](../tools/compute_stats.py).

---

### 2.6 Illustrative Game-Surface Model (`SurfaceSpec` / `BallisticSurface`)

Evaluates fast, deterministic material perforation, energy loss, and shallow-angle ricochet using a simplified **Poncelet-inspired** game-surface model for interactive 3D scenes:

```text
E_req = (H + k_v × v²) × A_bullet × (t_eff / 5 cm)
t_eff = t / max(0.25, sin(θ_g))
```

| C++ (`SurfaceSpec`) / C (`dr_surface_spec`) | Unity C# (`SurfaceSpec`) | Unit | Default | Physical Role |
| :--- | :--- | :--- | :--- | :--- |
| `hardness_j_per_cm2` | `HardnessJPerCm2` | J/cm² per 5 cm | `250.0` | Static material crush resistance `H` (Unity presets: `40` drywall, `85` pine wood, `4000` dirt berm, `6000` AR500 steel). |
| `drag_j_per_cm2_mps2` | `DragJPerCm2Mps2` | J / (cm² · (m/s)²) | `0.0` | Poncelet-inspired velocity-squared hydrodynamic resistance `k_v` (e.g., `0.0019` for softwood so faster rounds incur steeper energy loss; `0.0` keeps static hardness only). |
| `thickness_cm` | `ThicknessCm` | cm | `5.0` | Nominal slab thickness `t`; oblique hits increase path length `t_eff = t / max(0.25, sin(θ_g))`. |
| `ricochet_max_grazing_deg` | `RicochetMaxGrazingDeg` | degrees | `12.0` | Shallow grazing threshold `θ_g`. Ricochet triggers whenever `grazing_angle_deg <= ricochet_max_grazing_deg` and `ricochet_speed_retention > 0` (no hardness gate; set either to `0` to disable ricochet, as on `Drywall`). |
| `ricochet_speed_retention` | `RicochetSpeedRetention` | `[0, 1]` | `0.65` | Fraction of impact speed retained after a shallow grazing ricochet (clamped to `[0.05, 0.95]` when `> 0`). |
| `exit_scatter_deg` | `ExitScatterDeg` | degrees | `2.0` | Post-perforation deflection scale; code applies a 2D Gaussian exit angle with 1-axis `σ_exit = 0.5 × exit_scatter_deg`. |

---

## 3. Mechanical Dispersion: 1-Axis σ (MOA) vs. Group Size

A common pitfall in ballistics software is storing `"1.5 MOA"` without specifying whether it means a 3-shot group, a 5-shot group, a 10-shot group, or a standard deviation. **Extreme Spread (center-to-center distance between the two widest shots) grows larger as you fire more rounds from the exact same rifle.**

To stay mathematically consistent across 1-shot, 5-shot, 10-shot, and 30-shot strings, **Down Range defines `base_dispersion_moa` and `ammo_dispersion_moa` strictly as 1-axis angular standard deviations (σ in MOA)**:

```text
σ_eff = m_mod × √(σ_gun² + σ_ammo²)
```

For an isotropic 2D Gaussian shot distribution (`σ_x = σ_y = σ_eff`), use these standard statistical multipliers when converting published test data into Down Range catalog parameters:

| Published Metric | Relation to `σ_eff` | To Convert Published Value → `σ_eff` | Example (`1.50 MOA` 5-shot rifle+ammo) |
| :--- | :--- | :--- | :--- |
| **1-Axis Standard Deviation (σ)** | `1.000 × σ_eff` | `σ_eff = value` | `0.49 MOA` |
| **50% Circular Error Probable (CEP₅₀)** | `1.177 × σ_eff` | `σ_eff = CEP₅₀ / 1.177` | `0.58 MOA` radius |
| **Mean Radius (MR)** | `1.253 × σ_eff` | `σ_eff = MR / 1.253` | `0.61 MOA` mean radius |
| **3-Shot Extreme Spread (avg ES₃)** | `≈ 2.41 × σ_eff` | `σ_eff ≈ ES₃ / 2.41` | `1.18 MOA` avg 3-shot ES |
| **5-Shot Extreme Spread (avg ES₅)** | `≈ 3.06 × σ_eff` | `σ_eff ≈ ES₅ / 3.06` | **1.50 MOA avg 5-shot ES** |
| **10-Shot Extreme Spread (avg ES₁₀)** | `≈ 3.81 × σ_eff` | `σ_eff ≈ ES₁₀ / 3.81` | `1.87 MOA` avg 10-shot ES |
| **20-Shot Extreme Spread (avg ES₂₀)** | `≈ 4.45 × σ_eff` | `σ_eff ≈ ES₂₀ / 4.45` | `2.18 MOA` avg 20-shot ES |

**Worked Example (`.223` 16" Carbine + 55 gr FMJ):**
- Rifle `base_dispersion_moa = 0.48`, Ammo `ammo_dispersion_moa = 0.42`.
- Combined `σ_eff = √(0.48² + 0.42²) = 0.638 MOA`.
- Expected 5-shot group average: `3.06 × 0.638 ≈ 1.95 MOA` (`~2.04"` at `100 yd`).

---

## 4. Integration Recipes

### 4.1 C++17 Full Pipeline (`include/downrange/engine.hpp`)

```cpp
#include "downrange/engine.hpp"
#include <cstdio>

int main() {
    using namespace downrange;

    FirearmSpec carbine{};
    carbine.barrel_length_in = 16.0;
    carbine.twist_rate_in = 7.0;
    carbine.mass_kg = 3.10;
    carbine.sight_height_in = 2.60;
    carbine.base_dispersion_moa = 0.48;

    AmmoSpec m193{};
    m193.drag_model = DragModel::G1;
    m193.bc_imperial = 0.269;
    m193.bullet_weight_gr = 55.0;
    m193.bullet_diameter_in = 0.224;
    m193.muzzle_velocity_fps = 3240.0;
    m193.mv_sd_fps = 26.0;
    m193.test_barrel_in = 24.0;
    m193.velocity_per_inch_fps = 35.0;
    m193.powder_charge_gr = 25.0;
    m193.gas_velocity_mps = 1430.0;
    m193.ammo_dispersion_moa = 0.42;

    ModSpec suppressor{};
    suppressor.delta_mass_kg = 0.42;
    suppressor.muzzle_velocity_delta_fps = 20.0;
    suppressor.gas_recoil_multiplier = 0.72;
    suppressor.audio_tag = AudioTag::Suppressed;

    EffectiveShot shot = resolve_shot(carbine, m193, {suppressor});

    Environment env{};
    env.elevation_m = 0.0;
    env.ground_temp_c = 15.0;
    env.wind_mps = {0.0, 0.0, 4.4704}; // 10 mph crosswind along +Z

    // Sample deterministic shot #1 and step at 2 ms intervals until 100 yd (91.44 m)
    ProjectileState st = sample_shot(shot, {0.0, 1.524, 0.0}, {1.0, 0.001, 0.0}, /*seed=*/42ULL);
    while (st.active && st.position.x < 91.44) {
        step_rk4(st, shot, env, 0.002);
    }

    std::printf("100 yd speed=%.1f m/s | energy=%.0f J | wind+spread Z=%.3f m | recoil=%.2f N*s\n",
                st.speed_mps, st.kinetic_energy_j, st.position.z, shot.recoil.impulse_ns);
    return 0;
}
```

### 4.2 C11 ABI (`include/downrange.h` — Rust / Python / Godot / Unreal FFI)

`include/downrange.h` exposes plain C structs (`dr_firearm_spec`, `dr_ammo_spec`, `dr_mod_spec`, `dr_effective_shot`, `dr_environment`, `dr_projectile_state`, `dr_surface_spec`) and `noexcept` functions (`dr_resolve_shot`, `dr_sample_shot`, `dr_step_rk4`, `dr_simulate_to_ground`, `dr_evaluate_impact`) with zero heap allocations across the ABI boundary.
