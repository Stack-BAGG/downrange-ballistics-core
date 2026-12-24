# Architecture & Parameter Reference (`downrange-ballistics-core` v0.2)

This guide explains **how the Down Range simulation pipeline works** and documents **every input parameter, unit, default, and output structure** across the JSON schemas, C++17 API (`downrange::*`), C11 FFI (`dr_*`), and companion Unity C# package (`com.stackbagg.downrange`).

For the underlying differential equations and physical constants, see [`docs/physics-spec.md`](physics-spec.md). For instructions on recording real chronograph and group data at the range, see [`docs/data-collection-guide.md`](data-collection-guide.md).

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
                     │  • Poncelet (H + k_v v²)  │
                     │  • Stopped / Pierced exit │
                     └───────────────────────────┘
```

### Coordinate System & Unit Convention
- **Axes:** `-Y` is gravity (`9.80665 m/s²` straight down). Horizontal axes `X` and `Z` are user-defined in 3D space:
  - In `simulate_to_ground()` (2D/3D range tables), `+X` is downrange, `+Y` is altitude, and `+Z` is crossrange lateral drift.
  - In Unity (`BallisticWorld`), `+Z` (`Transform.forward`) is downrange, `+Y` is up, and `+X` is right crosswind.
- **Units at the Boundary vs. Kernel:**
  - **Catalog JSON & Spec inputs** use familiar shooter units where industry data is published in imperial (`grains`, `inches`, `fps`, `MOA`, `lb/in²` imperial BC) alongside `kg`, `°C`, and `m/s` for firearm mass and atmosphere.
  - **Runtime physics (`EffectiveShot`, `ProjectileState`, `step_rk4`)** converts everything once inside `resolve_shot()` into strict **SI units** (`kg`, `m`, `m/s`, `Pa`, `K`, `J`, `N·s`, `radians`).

---

## 2. Complete Parameter Dictionary

### 2.1 Firearm Parameters (`FirearmSpec` / [`schemas/firearm.schema.json`](../schemas/firearm.schema.json))

Describes the bare host firearm prior to mounting attachments.

| JSON Key | C++ (`FirearmSpec`) / C (`dr_firearm_spec`) | Unity C# (`FirearmSpec`) | Unit | Valid / Typical | Physical Role |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `id`, `name` | *(catalog metadata)* | Asset name / `DisplayName` | string | `^[a-z0-9-]+$` | Identifier & human-readable label. |
| `category` | *(catalog filter)* | `FirearmCategory` | enum | `pistol`, `rifle`, `shotgun` | Controls compatible modification slots. |
| `action_type` | *(catalog metadata)* | `ActionType` | enum | `semi_auto`, `bolt`, `pump`, `revolver`, `lever` | Metadata for audio/VFX/ejection logic. |
| `provenance` | `Provenance` | `Provenance` | enum | `nominal_estimate` or `measured_range_test` | Tracks whether values are nominal or empirically measured. |
| `barrel_length_in` | `barrel_length_in` | `BarrelLengthIn` | inches | `> 0` (`2.0–32.0`) | Compared against `AmmoSpec.test_barrel_in` to scale muzzle velocity. |
| `twist_rate_in` | `twist_rate_in` | `TwistRateIn` | in/turn | `>= 0` (`0` = smoothbore) | Rifling twist rate (`7.0` = `1:7"`). Recorded for stability/spin extensions. |
| `mass_kg` | `mass_kg` | `MassKg` | kg | `> 0` (`0.35–14.0`) | Unloaded host mass; higher mass lowers free-recoil velocity & energy. |
| `sight_height_in` | `sight_height_in` | `SightHeightIn` | inches | `>= 0` (`0.5–3.5`) | Mechanical height-over-bore offset from barrel axis to optic/iron sightline. |
| `base_dispersion_moa` | `base_dispersion_moa` | `BaseDispersionMoa` | **1-axis $\sigma$ MOA** | `>= 0` (`0.15–1.5`) | Intrinsic 1-axis angular standard deviation ($\sigma$) of the firearm platform (see §3). |

---

### 2.2 Ammunition Parameters (`AmmoSpec` / [`schemas/ammo.schema.json`](../schemas/ammo.schema.json))

Describes an ammunition cartridge load and its published reference test-barrel performance.

| JSON Key | C++ (`AmmoSpec`) / C (`dr_ammo_spec`) | Unity C# (`AmmoSpec`) | Unit | Valid / Typical | Physical Role |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `drag_model` | `drag_model` | `DragModel` | enum | `G1`, `G7`, `GS` | Standard drag curve: `G1` (flat-base/FMJ), `G7` (boat-tail match), `GS` (round sphere pellets). |
| `bc_imperial` | `bc_imperial` | `BcImperial` | $\text{lb/in}^2$ | `(0, 2.0]` | Ballistic Coefficient relative to `drag_model` (converted to SI via $\times 703.0696\text{ kg/m}^2$). Higher BC = less drag & less wind drift. |
| `bullet_weight_gr` | `bullet_weight_gr` | `BulletWeightGr` | grains | `> 0` (`1.25–750`) | Single-projectile (or single-pellet) mass ($1\text{ gr} = 64.79891\text{ mg}$). Sets kinetic energy and bullet momentum. |
| `bullet_diameter_in` | `bullet_diameter_in` | `BulletDiameterIn` | inches | `> 0` (`0.095–0.729`) | Projectile caliber diameter; determines frontal area $A = \pi (d/2)^2$ for barrier perforation work. |
| `muzzle_velocity_fps` | `muzzle_velocity_fps` | `MuzzleVelocityFps` | ft/s | `> 0` (`700–4200`) | Nominal muzzle velocity when fired from a barrel of length `test_barrel_in`. |
| `mv_sd_fps` | `mv_sd_fps` | `MvSdFps` | ft/s | `>= 0` (`8–30`) | Shot-to-shot muzzle velocity standard deviation ($\sigma_v$); drives vertical stringing at long range. |
| `test_barrel_in` | `test_barrel_in` | `TestBarrelIn` | inches | `> 0` (`4.0–30.0`) | SAAMI/manufacturer test-barrel length for `muzzle_velocity_fps` (typically `4"`–`5"` pistol, `24"` rifle, `28"`–`30"` shotgun). |
| `velocity_per_inch_fps` | `velocity_per_inch_fps` | `VelocityPerInchFps` | fps / in | `>= 0` (`8–55`) | Linear velocity gain/loss per inch difference between effective firearm barrel and `test_barrel_in`. |
| `powder_charge_gr` | `powder_charge_gr` | `PowderChargeGr` | grains | `>= 0` (`1.5–95`) | Propellant charge mass $m_p$; drives the gas-jet recoil term $\eta_{\text{gas}} m_p v_g$. |
| `gas_velocity_mps` | `gas_velocity_mps` | `GasVelocityMps` | m/s | `> 0` (`1220–1450`) | Effective propellant gas exit speed (`~1220 m/s` pistol/shotgun, `~1430 m/s` high-pressure rifle). |
| `pellet_count` | `pellet_count` | `PelletCount` | count | `>= 1` (`1`, `8`, `350`) | Projectiles per trigger pull (`1` for bullets/slugs; `> 1` for buckshot/birdshot, multiplying total payload mass in recoil). |
| `ammo_dispersion_moa` | `ammo_dispersion_moa` | `AmmoDispersionMoa` | **1-axis $\sigma$ MOA** | `>= 0` (`0.12–1.1`) | Intrinsic 1-axis angular standard deviation ($\sigma$) of the cartridge (see §3). |
| `base_pattern_moa` | `base_pattern_moa` | `BasePatternMoa` | MOA | `>= 0` (`0` or `28–45`) | Multi-pellet shotgun 95% cone diameter in MOA (`pattern_sigma = base_pattern_moa * choke_mult / 4`). |

---

### 2.3 Stackable Modifications (`ModSpec` / [`schemas/modification.schema.json`](../schemas/modification.schema.json))

Zero or more `ModSpec` entries can be stacked onto a firearm in `resolve_shot()`. Additive deltas sum; multipliers multiply; positive overrides replace base firearm fields.

| JSON Key | C++ (`ModSpec`) / C (`dr_mod_spec`) | Unity C# (`ModSpec`) | Default (No-Op) | Effect When Applied |
| :--- | :--- | :--- | :--- | :--- |
| `delta_mass_kg` | `delta_mass_kg` | `DeltaMassKg` | `0.0` kg | Added to `FirearmSpec.mass_kg` (clamped $\ge 0.1\text{ kg}$). Suppressors & scopes add mass and reduce free-recoil velocity. |
| `override_barrel_length_in` | `override_barrel_length_in` | `OverrideBarrelLengthIn` | `<= 0` (`null` in JSON) | If `> 0`, replaces `FirearmSpec.barrel_length_in` (e.g., `11.5"` SBR or `20"` rifle upper swap). |
| `override_twist_rate_in` | `override_twist_rate_in` | `OverrideTwistRateIn` | `< 0` (`null` in JSON) | If `>= 0`, replaces `FirearmSpec.twist_rate_in`. |
| `override_sight_height_in` | `override_sight_height_in` | `OverrideSightHeightIn` | `< 0` (`null` in JSON) | If `>= 0`, replaces `FirearmSpec.sight_height_in` (e.g., `2.9"` high-riser red dot). |
| `muzzle_velocity_delta_fps` | `muzzle_velocity_delta_fps` | `MuzzleVelocityDeltaFps` | `0.0` fps | Direct additive velocity shift (e.g., `+15` to `+25 fps` suppressor freebore boost). |
| `gas_recoil_multiplier` | `gas_recoil_multiplier` | `GasRecoilMultiplier` | `1.0` | Multiplies propellant gas recoil impulse (`~0.55` for a 2-port brake, `~0.72` for a suppressor; total clamped to `[0.15, 1.5]`). |
| `dispersion_multiplier` | `dispersion_multiplier` | `DispersionMultiplier` | `1.0` | Scales combined rifle+ammo $\sigma_{\text{eff}}$ (clamped to `[0.25, 3.0]`). |
| `pattern_spread_multiplier` | `pattern_spread_multiplier` | `PatternSpreadMultiplier` | `1.0` | Scales shotgun `base_pattern_moa` (e.g., `0.58` for a 12-gauge Full Choke tube). |
| `audio_tag` | `audio_tag` | `AudioTag` | `Standard` | Resolves to `Suppressed` (highest priority), `Braked`, or `Standard` for downstream audio/VFX hooks. |

---

### 2.4 Atmosphere & Wind (`Environment` / [`schemas/environment.schema.json`](../schemas/environment.schema.json))

| JSON Key | C++ (`Environment`) / C (`dr_environment`) | Unity C# (`EnvironmentSpec`) | Unit | Default | Physical Role |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `elevation_ft` *(JSON)* / `elevation_m` *(API)* | `elevation_m` | `ElevationM` | ft (JSON) / m (API) | `0.0` | Ground elevation above mean sea level; reduces barometric pressure $P_g$ via the ICAO barometric formula. |
| `temperature_c` | `ground_temp_c` | `GroundTempC` | °C | `15.0` °C (`59 °F`) | Local ground air temperature; warmer air is less dense (lower drag) and raises Mach 1 speed of sound. |
| `pressure_pa_override` | `pressure_pa_override` | `PressurePaOverride` | Pascals | `0.0` (`null` in JSON) | When `> 0`, overrides ICAO station pressure $P_g$ directly with a measured weather-station barometer reading. |
| `wind_mps` | `wind_mps` (`Vec3`) | `WindMps` (`BallisticVec3`) | m/s | `(0, 0, 0)` | 3D ambient wind velocity vector ($1\text{ mph} = 0.44704\text{ m/s}$). Drives lateral crosswind drift and headwind/tailwind range shifts. |

---

### 2.5 Empirical Range Override (`MeasuredOverride` / [`schemas/measured-pairing.schema.json`](../schemas/measured-pairing.schema.json))

When real chronograph and group measurements ($N \ge 10$ shots) exist for a specific `(firearm, mods, ammo)` combination, passing `MeasuredOverride` with `enabled = true` bypasses the nominal barrel-slope and quadrature formulas:

| Field | Unit | Override Behavior |
| :--- | :--- | :--- |
| `mean_mv_fps` | ft/s | If `> 0`, directly sets `EffectiveShot.muzzle_velocity_mps` and flips `provenance` to `Measured`. |
| `mv_sd_fps` | ft/s | If `>= 0`, directly sets `EffectiveShot.mv_sd_mps`. |
| `horizontal_sigma_moa` | 1-axis $\sigma$ MOA | If `> 0`, directly sets `EffectiveShot.horizontal_sigma_moa` (allowing anisotropic horizontal vs. vertical dispersion). |
| `vertical_sigma_moa` | 1-axis $\sigma$ MOA | If `> 0`, directly sets `EffectiveShot.vertical_sigma_moa`. |

Generate schema-valid measured JSON files from raw range CSVs with [`tools/compute_stats.py`](../tools/compute_stats.py).

---

### 2.6 Illustrative Game-Surface Model (`SurfaceSpec` / `BallisticSurface`)

Evaluates fast, deterministic material perforation, energy loss, and shallow-angle ricochet for interactive 3D scenes:

$$E_{\text{req}} = \left(H + k_v v^2\right) \cdot A_{\text{bullet}} \cdot \frac{t_{\text{eff}}}{5\text{ cm}}, \qquad t_{\text{eff}} = \frac{t}{\max(0.15,\; \sin\theta_g)}$$

| C++ (`SurfaceSpec`) / C (`dr_surface_spec`) | Unity C# (`SurfaceSpec`) | Unit | Default | Physical Role |
| :--- | :--- | :--- | :--- | :--- |
| `hardness_j_per_cm2` | `HardnessJPerCm2` | $\text{J/cm}^2$ per $5\text{ cm}$ | `250.0` | Static material crush resistance $H$ (e.g., `40` drywall, `85` pine wood, `150000` AR500 steel). |
| `drag_j_per_cm2_mps2` | `DragJPerCm2Mps2` | $\text{J / (cm}^2 \cdot (\text{m/s})^2\text{)}$ | `0.0` | Poncelet velocity-squared hydrodynamic resistance $k_v$ (e.g., `0.0019` for 4" pine wood so high-velocity rifle rounds lose ~58% energy; `0.0` keeps linear resistance). |
| `thickness_cm` | `ThicknessCm` | cm | `5.0` | Nominal slab thickness $t$; oblique hits increase path length $t_{\text{eff}} = t / \sin\theta_g$. |
| `ricochet_max_grazing_deg` | `RicochetMaxGrazingDeg` | degrees | `12.0` | Shallow grazing threshold $\theta_g$ below which rigid materials (`hardness >= 800`) deflect the projectile into a ricochet. |
| `ricochet_speed_retention` | `RicochetSpeedRetention` | `[0, 1]` | `0.65` | Fraction of impact speed retained after a shallow grazing ricochet. |
| `exit_scatter_deg` | `ExitScatterDeg` | degrees | `2.0` | 1-axis Gaussian angular deflection applied to projectiles exiting the back face of a perforated barrier. |

---

## 3. Mechanical Dispersion: 1-Axis $\sigma$ (MOA) vs. Group Size

A common pitfall in ballistics software is storing `"1.5 MOA"` without specifying whether it means a 3-shot group, a 5-shot group, a 10-shot group, or a standard deviation. **Extreme Spread (center-to-center distance between the two widest shots) grows larger as you fire more rounds from the exact same rifle.**

To stay mathematically consistent across 1-shot, 5-shot, 10-shot, and 30-shot strings, **Down Range defines `base_dispersion_moa` and `ammo_dispersion_moa` strictly as 1-axis angular standard deviations ($\sigma$ in MOA)**:

$$\sigma_{\text{eff}} = m_{\text{mod}} \sqrt{\sigma_{\text{gun}}^2 + \sigma_{\text{ammo}}^2}$$

For an isotropic 2D Gaussian shot distribution ($\sigma_x = \sigma_y = \sigma_{\text{eff}}$), use these standard statistical multipliers when converting published test data into Down Range catalog parameters:

| Published Metric | Relation to $\sigma_{\text{eff}}$ | To Convert Published Value $\to \sigma_{\text{eff}}$ | Example (`1.50 MOA` 5-shot rifle+ammo) |
| :--- | :--- | :--- | :--- |
| **1-Axis Standard Deviation ($\sigma$)** | $1.000 \times \sigma_{\text{eff}}$ | $\sigma_{\text{eff}} = \text{value}$ | `0.49 MOA` |
| **50% Circular Error Probable ($\text{CEP}_{50}$)** | $1.177 \times \sigma_{\text{eff}}$ | $\sigma_{\text{eff}} = \text{CEP}_{50} / 1.177$ | `0.58 MOA` radius |
| **Mean Radius ($\text{MR}$)** | $1.253 \times \sigma_{\text{eff}}$ | $\sigma_{\text{eff}} = \text{MR} / 1.253$ | `0.61 MOA` mean radius |
| **3-Shot Extreme Spread ($\mathbb{E}[\text{ES}_3]$)** | $\approx 2.35 \times \sigma_{\text{eff}}$ | $\sigma_{\text{eff}} \approx \text{ES}_3 / 2.35$ | `1.15 MOA` avg 3-shot ES |
| **5-Shot Extreme Spread ($\mathbb{E}[\text{ES}_5]$)** | $\approx 3.06 \times \sigma_{\text{eff}}$ | $\sigma_{\text{eff}} \approx \text{ES}_5 / 3.06$ | **`1.50 MOA` avg 5-shot ES** |
| **10-Shot Extreme Spread ($\mathbb{E}[\text{ES}_{10}]$)** | $\approx 3.74 \times \sigma_{\text{eff}}$ | $\sigma_{\text{eff}} \approx \text{ES}_{10} / 3.74$ | `1.83 MOA` avg 10-shot ES |

**Worked Example (`.223` 16" Carbine + 55 gr FMJ):**
- Rifle `base_dispersion_moa = 0.48`, Ammo `ammo_dispersion_moa = 0.42`.
- Combined $\sigma_{\text{eff}} = \sqrt{0.48^2 + 0.42^2} = 0.638\text{ MOA}$.
- Expected 5-shot group average: $3.06 \times 0.638 \approx \mathbf{1.95\text{ MOA}}$ (`~2.04"` at `100 yd`).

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
