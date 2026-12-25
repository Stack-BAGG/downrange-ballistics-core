#include "downrange/engine.hpp"
#include <algorithm>
#include <cmath>

namespace downrange {

EffectiveShot resolve_shot(
    const FirearmSpec& firearm,
    const AmmoSpec& ammo,
    const std::vector<ModSpec>& mods,
    const MeasuredOverride* measured) noexcept {
    double barrel_in = firearm.barrel_length_in > 0.0 ? firearm.barrel_length_in : ammo.test_barrel_in;
    double sight_height_in = firearm.sight_height_in >= 0.0 ? firearm.sight_height_in : 0.0;
    double total_mass_kg = firearm.mass_kg > 0.0 ? firearm.mass_kg : 1.0;
    double mv_delta_fps = 0.0;
    double gas_recoil_mult = 1.0;
    double disp_mult = 1.0;
    double pattern_mult = 1.0;
    AudioTag audio = AudioTag::Standard;

    for (const ModSpec& m : mods) {
        total_mass_kg += m.delta_mass_kg;
        if (m.override_barrel_length_in > 0.0) barrel_in = m.override_barrel_length_in;
        if (m.override_sight_height_in >= 0.0) sight_height_in = m.override_sight_height_in;
        mv_delta_fps += m.muzzle_velocity_delta_fps;
        if (m.gas_recoil_multiplier > 0.0) gas_recoil_mult *= m.gas_recoil_multiplier;
        if (m.dispersion_multiplier > 0.0) disp_mult *= m.dispersion_multiplier;
        if (m.pattern_spread_multiplier > 0.0) pattern_mult *= m.pattern_spread_multiplier;
        if (m.audio_tag != AudioTag::Standard) audio = m.audio_tag;
    }

    total_mass_kg = std::max(0.15, total_mass_kg);
    gas_recoil_mult = std::clamp(gas_recoil_mult, 0.1, 1.5);

    double eff_mv_fps =
        ammo.muzzle_velocity_fps + (barrel_in - ammo.test_barrel_in) * ammo.velocity_per_inch_fps + mv_delta_fps;
    eff_mv_fps = std::max(100.0, eff_mv_fps);

    double eff_sd_fps = std::max(0.0, ammo.mv_sd_fps);
    const double base_sigma = std::hypot(std::max(0.0, firearm.base_dispersion_moa), std::max(0.0, ammo.ammo_dispersion_moa));
    double h_sigma_moa = base_sigma * disp_mult;
    double v_sigma_moa = base_sigma * disp_mult;
    Provenance prov = Provenance::Nominal;

    if (measured != nullptr && measured->enabled) {
        bool applied = false;
        if (measured->mean_mv_fps > 0.0) {
            eff_mv_fps = measured->mean_mv_fps;
            applied = true;
        }
        if (measured->mv_sd_fps > 0.0) {
            eff_sd_fps = measured->mv_sd_fps;
            applied = true;
        }
        if (measured->horizontal_sigma_moa > 0.0) {
            h_sigma_moa = measured->horizontal_sigma_moa;
            applied = true;
        }
        if (measured->vertical_sigma_moa > 0.0) {
            v_sigma_moa = measured->vertical_sigma_moa;
            applied = true;
        }
        if (applied) {
            prov = Provenance::Measured;
        }
    }

    const int pellets = std::max(1, ammo.pellet_count);
    const double mv_mps = eff_mv_fps * kMetersPerFoot;
    const double bullet_mass_kg = std::max(1e-6, ammo.bullet_weight_gr * kKgPerGrain);
    const double total_ejecta_mass_kg = bullet_mass_kg * static_cast<double>(pellets);
    const double powder_mass_kg = std::max(0.0, ammo.powder_charge_gr * kKgPerGrain);
    const double gas_vel_mps = ammo.gas_velocity_mps > 0.0 ? ammo.gas_velocity_mps : 1220.0;

    // Free recoil: J = m_ejecta * v_0 + eta_gas * m_powder * v_gas
    const double impulse_ns = total_ejecta_mass_kg * mv_mps + gas_recoil_mult * powder_mass_kg * gas_vel_mps;
    const double recoil_vel_mps = impulse_ns / total_mass_kg;
    const double recoil_energy_j = 0.5 * total_mass_kg * recoil_vel_mps * recoil_vel_mps;

    EffectiveShot out{};
    out.drag_model = ammo.drag_model;
    out.bc_imperial = ammo.bc_imperial > 0.0 ? ammo.bc_imperial : 0.1;
    out.bullet_mass_kg = bullet_mass_kg;
    out.bullet_diameter_m = std::max(0.001, ammo.bullet_diameter_in * kMetersPerInch);
    out.muzzle_velocity_mps = mv_mps;
    out.mv_sd_mps = eff_sd_fps * kMetersPerFoot;
    out.effective_barrel_in = barrel_in;
    out.effective_sight_height_m = sight_height_in * kMetersPerInch;
    out.total_firearm_mass_kg = total_mass_kg;
    out.horizontal_sigma_moa = h_sigma_moa;
    out.vertical_sigma_moa = v_sigma_moa;
    out.pattern_sigma_moa = std::max(0.0, ammo.base_pattern_moa) * pattern_mult;
    out.pellet_count = pellets;
    out.recoil = RecoilResult{impulse_ns, recoil_vel_mps, recoil_energy_j};
    out.audio_tag = audio;
    out.provenance = prov;
    return out;
}

} // namespace downrange
