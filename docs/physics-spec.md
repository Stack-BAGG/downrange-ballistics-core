# Down Range Physics Specification (v0.2)

This document defines the exact equations implemented by `downrange-ballistics-core` (C++17) and mirrored by `downrange-ballistics-unity` (C#). Any port passing `vectors/golden-trajectories.json` within `0.1%` is compliant.

## 1. Constants & Units

| Constant | Value | Description |
| :--- | :--- | :--- |
| `g` | `9.80665 m/s²` | Standard gravity (acts along `-Y`) |
| `R_air` | `287.05 J/(kg·K)` | Specific gas constant for dry air |
| `γ` | `1.4` | Ratio of specific heats for air |
| `L` | `0.0065 K/m` | ICAO tropospheric lapse rate |
| `P₀` | `101325 Pa` | Standard sea-level pressure |
| `T₀` | `288.15 K` | Standard sea-level temperature (`15 °C`) |
| `BC_TO_SI` | `703.0696 kg/m²` | Converts imperial BC (`lb/in²`) to SI |
| `GRAIN_TO_KG` | `0.00006479891 kg` | Exact troy/avoirdupois grain |
| `MOA_TO_RAD` | `0.0002908882086657 rad` | `1/60°` in radians (`π / 10800`) |

## 2. Atmosphere Model (ICAO Barometric + Local Ground Temperature)

Given local ground elevation `E` (m), ground temperature `T_g` (K), optional barometric pressure override `P_g` (Pa, defaulting to ICAO pressure at `E`), and projectile height above ground `y` (m):

```text
P_g  = P₀ × (1 - (L × E) / T₀)^(g / (R_air × L))
T(y) = max(216.65, T_g - L × y)
P(y) = P_g × (T(y) / T_g)^(g / (R_air × L))
ρ(y) = P(y) / (R_air × T(y))
c(y) = √(γ × R_air × T(y))
```

## 3. External Ballistics (3D Point-Mass RK4)

With projectile velocity vector `v`, ambient 3D wind vector `w`, relative air velocity `v_rel = v - w`, airspeed magnitude `|v_rel|`, and Mach number `M = |v_rel| / c(y)`:

```text
k       = (ρ(y) × π / 8) × (C_D(M) / (BC_imp × 703.0696)) × |v_rel|
a(y, v) = (0, -g, 0) - k × v_rel
```

Drag coefficient `C_D(M)` is linearly interpolated from the selected standard table (`G1`, `G7`, or `GS`) and clamped to the endpoints outside the table range. Integration advances `(p, v)` with classical 4th-order Runge-Kutta (`RK4`, default `Δt = 0.01 s` for long-range curves or per-frame game ticks).

## 4. Barrel-Length Velocity Scaling & Stackable Modifications

Given an ammo's published velocity `v_ref` from `test_barrel_in` (`L_ref`), local slope `velocity_per_inch_fps` (`s_barrel`), effective firearm barrel length `L_eff` (after barrel-swap modifiers), and additive suppressor/mod delta `Δv_mod`:

```text
v_eff = max(100 fps, v_ref + (L_eff - L_ref) × s_barrel + Δv_mod)
```

Total firearm mass is clamped to `≥ 0.15 kg`, combined `gas_recoil_multiplier` is clamped to `[0.1, 1.5]`, `dispersion_multiplier` multiplies whenever `> 0` without a clamp, and the last non-`Standard` `audio_tag` in the modification list wins. `sight_height_in` (and `override_sight_height_in`) is resolved onto `EffectiveShot.effective_sight_height_m` for downstream sightline solvers; `twist_rate_in` is currently stored as metadata.

If a `MeasuredOverride` is enabled, each positive field (`mean_mv_fps`, `mv_sd_fps`, `horizontal_sigma_moa`, `vertical_sigma_moa`) overrides its nominal value independently and flips `provenance` to `Measured` whenever any field applies.

## 5. Free Recoil Impulse, Velocity & Energy

Using standard SAAMI/NRA free-recoil mechanics with projectile mass `m_b` (times `pellet_count`), muzzle velocity `v₀`, propellant charge mass `m_p`, effective gas-exit velocity `v_g` (default `1220 m/s` pistol/shotgun, `1430 m/s` rifle), total firearm mass `M_g` (including optic/suppressor/mod deltas, `≥ 0.15 kg`), and brake/suppressor gas-recoil multiplier `η_gas` in `[0.1, 1.5]`:

```text
J        = (m_b × v₀) + (η_gas × m_p × v_g)     [N·s]
v_recoil = J / M_g                               [m/s]
E_recoil = 0.5 × M_g × v_recoil² = J² / (2 M_g)  [J]
```

## 6. Mechanical Dispersion & Shotgun Patterning

- **Single projectile:** `base_dispersion_moa` (firearm) and `ammo_dispersion_moa` (ammunition) are defined as **sample-size-invariant 1-axis angular standard deviations (σ in MOA)**. Sample two independent standard normals `(z_x, z_y)` via deterministic seeded Box-Muller PRNG (`splitmix64`), scale by effective angular standard deviations `(σ_x, σ_y)` in radians (combining firearm base σ and ammo σ in quadrature: `σ_eff = m_mod × √(σ_gun² + σ_ammo²)`, or using measured `σ_x, σ_y` directly), and perturb the bore direction vector. For an isotropic 2D normal group:
  - Expected Mean Radius `≈ 1.253 × σ_eff`
  - Expected 3-shot Extreme Spread `≈ 2.41 × σ_eff`
  - Expected 5-shot Extreme Spread `≈ 3.06 × σ_eff`
  - Expected 10-shot Extreme Spread `≈ 3.81 × σ_eff`
  - Expected 20-shot Extreme Spread `≈ 4.45 × σ_eff`
  - Muzzle velocity is sampled from a normal distribution `N(v_eff, σ_v²)`.
- **Multi-pellet shotgun load:** Each pellet draws an independent 2D Gaussian angular offset with 1-axis `σ_pellet = base_pattern_moa × pattern_spread_multiplier / 2`. For an isotropic 2D Gaussian, ~95% of pellets fall within a full pattern diameter of `≈ 2.45 × base_pattern_moa × pattern_spread_multiplier`.

## 7. Simplified Game-Surface Interaction (Illustrative Poncelet-Inspired Model)

For game engines, each surface material defines `{ hardness_j_per_cm2, thickness_cm, ricochet_max_grazing_deg, ricochet_speed_retention, exit_scatter_deg, drag_j_per_cm2_mps2 }`. On impact at speed `v` and grazing angle `θ_g` (angle between velocity vector and surface tangent):
- If `θ_g ≤ ricochet_max_grazing_deg` and `ricochet_speed_retention > 0` (no hardness gate; set either to `0` to disable ricochet), deflect along the reflected vector with `clamp(ricochet_speed_retention, 0.05, 0.95)`.
- Otherwise compute simplified Poncelet-inspired perforation work:

```text
E_req = (H + k_v × v²) × A_bullet × (t_eff / 5 cm)
t_eff = t / max(0.25, sin(θ_g))
```

where `H` is static crush resistance (`hardness_j_per_cm2`) and `k_v × v²` captures velocity-squared hydrodynamic drag (`drag_j_per_cm2_mps2`, default `0` for linear materials). If kinetic energy `E_k > E_req`, the projectile exits on the far side with remaining kinetic energy `E_exit = E_k - E_req` and 2D Gaussian exit deflection using 1-axis `σ_exit = 0.5 × exit_scatter_deg`. This model is illustrative for interactive simulations and is not a ballistic armor or backstop safety rating.

## 8. What This Model Leaves Out

Down Range v0.2 is a 3-DOF point-mass external ballistics solver. The following physical effects are intentionally **not modeled**:
- **Gyroscopic spin drift & Magnus effect:** Rifles with right-hand twist drift slightly right at long range (roughly 2–8 inches at 600–1,000 yd depending on caliber and twist).
- **Coriolis & Eötvös earth-rotation effects:** Latitude- and azimuth-dependent apparent deflection over long flights.
- **Projectile yaw, nutation, aerodynamic jump, and twist stability (`S_g`):** Projectiles are treated as point masses aligned with relative airflow (`twist_rate_in` is stored as metadata only).
- **Relative humidity (virtual temperature):** Air density uses dry-air ICAO `R_air = 287.05 J/(kg·K)`. Moist air is slightly less dense (typically `< 1%` density difference at moderate temperatures).
- **Range-varying / layered wind & terrain updrafts:** `Environment.wind_mps` is a single spatially uniform 3D vector along the flight path.
- **Sight-over-bore parallax in default bore launches:** `effective_sight_height_m` is resolved onto `EffectiveShot`, but callers must apply their own optic/bore offset if modeling close-range sightlines.
