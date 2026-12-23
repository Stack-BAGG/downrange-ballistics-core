# Down Range Physics Specification (v0.1)

This document defines the exact equations implemented by `downrange-ballistics-core` (C++17) and mirrored by `downrange-ballistics-unity` (C#). Any port passing `vectors/golden-trajectories.json` within `0.1%` is compliant.

## 1. Constants & Units

| Constant | Value | Description |
|---|---|---|
| $g$ | `9.80665 m/s²` | Standard gravity (acts along `-Y`) |
| $R_{\text{air}}$ | `287.05 J/(kg·K)` | Specific gas constant for dry air |
| $\gamma$ | `1.4` | Ratio of specific heats for air |
| $L$ | `0.0065 K/m` | ICAO tropospheric lapse rate |
| $P_0$ | `101325 Pa` | Standard sea-level pressure |
| $T_0$ | `288.15 K` | Standard sea-level temperature (`15 °C`) |
| `BC_TO_SI` | `703.0696 kg/m²` | Converts imperial BC ($\text{lb}/\text{in}^2$) to SI |
| `GRAIN_TO_KG` | `0.00006479891 kg` | Exact troy/avoirdupois grain |
| `MOA_TO_RAD` | `0.0002908882086657 rad` | $1/60^\circ$ in radians ($\pi / 10800$) |

## 2. Atmosphere Model (ICAO Barometric + Local Ground Temperature)

Given local ground elevation $E$ (m), ground temperature $T_g$ (K), optional barometric pressure override $P_g$ (Pa, defaulting to ICAO pressure at $E$), and projectile height above ground $y$ (m):

$$P_g = P_0 \left(1 - \frac{L E}{T_0}\right)^{g / (R_{\text{air}} L)}$$

$$T(y) = \max(216.65,\; T_g - L y), \qquad P(y) = P_g \left(\frac{T(y)}{T_g}\right)^{g / (R_{\text{air}} L)}$$

$$\rho(y) = \frac{P(y)}{R_{\text{air}} T(y)}, \qquad c(y) = \sqrt{\gamma R_{\text{air}} T(y)}$$

## 3. External Ballistics (3D Point-Mass RK4)

With projectile velocity $\mathbf{v}$, ambient 3D wind vector $\mathbf{w}$, relative air velocity $\mathbf{v}_{\text{rel}} = \mathbf{v} - \mathbf{w}$, airspeed $v_{\text{rel}} = \|\mathbf{v}_{\text{rel}}\|$, and Mach number $M = v_{\text{rel}} / c(y)$:

$$k = \frac{\rho(y)\, \pi}{8} \cdot \frac{C_D(M)}{\text{BC}_{\text{imp}} \cdot 703.0696} \cdot v_{\text{rel}}$$

$$\mathbf{a}(y, \mathbf{v}) = (0, -g, 0) - k\, \mathbf{v}_{\text{rel}}$$

Drag coefficient $C_D(M)$ is linearly interpolated from the selected standard table (`G1`, `G7`, or `GS`) and clamped to the endpoints outside the table range. Integration advances $(\mathbf{p}, \mathbf{v})$ with classical 4th-order Runge-Kutta (`RK4`, default $\Delta t = 0.01\text{ s}$ for long-range curves or per-frame game ticks).

## 4. Barrel-Length Velocity Scaling & Stackable Modifications

Given an ammo's published velocity $v_{\text{ref}}$ from `test_barrel_in`, local slope `velocity_per_inch_fps`, effective firearm barrel length $L_{\text{eff}}$ (after barrel-swap modifiers), and suppressor boost $\Delta v_{\text{sup}}$:

$$v_{\text{eff}} = \max\!\left(100\text{ fps},\; v_{\text{ref}} + (L_{\text{eff}} - L_{\text{ref}})\cdot s_{\text{barrel}} + \Delta v_{\text{sup}}\right)$$

If a `measured_range_test` pairing matches `(firearm, mods, ammo)`, its measured `mean_mv_fps` and `mv_sd_fps` override the nominal calculation directly.

## 5. Free Recoil Impulse, Velocity & Energy

Using standard SAAMI/NRA free-recoil mechanics with projectile mass $m_b$, muzzle velocity $v_0$, propellant charge mass $m_p$, effective gas-exit velocity $v_g$ (default `1220 m/s` pistol/shotgun, `1430 m/s` rifle), total firearm mass $M_g$ (including optic/suppressor/mod deltas), and brake/suppressor gas-recoil multiplier $\eta_{\text{gas}} \in [0.2, 1.0]$:

$$J = m_b v_0 + \eta_{\text{gas}}\, m_p v_g \quad [\text{N}\cdot\text{s}]$$

$$v_{\text{recoil}} = \frac{J}{M_g} \quad [\text{m/s}], \qquad E_{\text{recoil}} = \frac{1}{2} M_g v_{\text{recoil}}^2 = \frac{J^2}{2 M_g} \quad [\text{J}]$$

## 6. Mechanical Dispersion & Shotgun Patterning

- **Single projectile:** `base_dispersion_moa` (firearm) and `ammo_dispersion_moa` (ammunition) are defined as **sample-size-invariant 1-axis angular standard deviations ($\sigma$ in MOA)**. Sample two independent standard normals $(z_x, z_y)$ via deterministic seeded Box-Muller PRNG (`splitmix64`), scale by effective angular standard deviations $(\sigma_x, \sigma_y)$ in radians (combining firearm base $\sigma$ and ammo $\sigma$ in quadrature: $\sigma_{\text{eff}} = m_{\text{mod}} \sqrt{\sigma_{\text{gun}}^2 + \sigma_{\text{ammo}}^2}$, or using measured $\sigma_x, \sigma_y$ directly), and perturb the bore direction vector. For an isotropic 2D normal group, expected Mean Radius is $\approx 1.253\,\sigma_{\text{eff}}$, expected 5-shot Extreme Spread is $\approx 3.06\,\sigma_{\text{eff}}$, and expected 10-shot Extreme Spread is $\approx 3.74\,\sigma_{\text{eff}}$. Sample muzzle velocity from $\mathcal{N}(v_{\text{eff}}, \sigma_v^2)$.
- **Multi-pellet shotgun load:** Sample each pellet's angular offset from a 2D Gaussian cone scaled by `choke_spread_multiplier` so ~95% of pellets fall within the expected 40-yard pattern diameter.

## 7. Simplified Game-Surface Interaction (Illustrative Poncelet Model)

For game engines, each surface material defines `{ hardness_j_per_cm2, thickness_cm, ricochet_max_grazing_deg, ricochet_speed_retention, exit_scatter_deg, drag_j_per_cm2_mps2 }`. On impact at speed $v$ and grazing angle $\theta_g$ (angle between velocity vector and surface tangent):
- If $\theta_g \le \theta_{\text{ricochet}}$ and surface is rigid (e.g., steel/concrete/water), deflect along reflected vector with speed retention factor.
- Otherwise compute Poncelet perforation work $E_{\text{req}} = (H + k_v v^2)\, A_{\text{bullet}}\, (t_{\text{eff}} / 5\text{ cm})$, where $H$ is static crush resistance (`hardness_j_per_cm2`) and $k_v v^2$ captures velocity-squared hydrodynamic drag (`drag_j_per_cm2_mps2`, default `0` for linear materials). If $E_k > E_{\text{req}}$, exit on the far side with remaining kinetic energy $E_{\text{exit}} = E_k - E_{\text{req}}$ and minor exit deflection. This model is illustrative for interactive simulations and is not a ballistic armor or backstop safety rating.
