#include "downrange.h"
#include "downrange/engine.hpp"
#include <vector>

namespace {

inline downrange::Vec3 to_cpp(dr_vec3 v) noexcept { return {v.x, v.y, v.z}; }
inline dr_vec3 to_c(downrange::Vec3 v) noexcept { return {v.x, v.y, v.z}; }

inline downrange::Environment to_cpp(const dr_environment* e) noexcept {
    if (!e) return downrange::Environment{};
    return {e->elevation_m, e->ground_temp_c, e->pressure_pa_override, to_cpp(e->wind_mps)};
}

inline downrange::EffectiveShot to_cpp(const dr_effective_shot* s) noexcept {
    if (!s) return downrange::EffectiveShot{};
    downrange::EffectiveShot out{};
    out.drag_model = static_cast<downrange::DragModel>(s->drag_model);
    out.bc_imperial = s->bc_imperial;
    out.bullet_mass_kg = s->bullet_mass_kg;
    out.bullet_diameter_m = s->bullet_diameter_m;
    out.muzzle_velocity_mps = s->muzzle_velocity_mps;
    out.mv_sd_mps = s->mv_sd_mps;
    out.effective_barrel_in = s->effective_barrel_in;
    out.effective_sight_height_m = s->effective_sight_height_m;
    out.total_firearm_mass_kg = s->total_firearm_mass_kg;
    out.horizontal_sigma_moa = s->horizontal_sigma_moa;
    out.vertical_sigma_moa = s->vertical_sigma_moa;
    out.pattern_sigma_moa = s->pattern_sigma_moa;
    out.pellet_count = s->pellet_count;
    out.recoil = {s->recoil.impulse_ns, s->recoil.velocity_mps, s->recoil.energy_j};
    out.audio_tag = static_cast<downrange::AudioTag>(s->audio_tag);
    out.provenance = static_cast<downrange::Provenance>(s->provenance);
    return out;
}

inline dr_effective_shot to_c(const downrange::EffectiveShot& s) noexcept {
    dr_effective_shot out{};
    out.drag_model = static_cast<dr_drag_model>(s.drag_model);
    out.bc_imperial = s.bc_imperial;
    out.bullet_mass_kg = s.bullet_mass_kg;
    out.bullet_diameter_m = s.bullet_diameter_m;
    out.muzzle_velocity_mps = s.muzzle_velocity_mps;
    out.mv_sd_mps = s.mv_sd_mps;
    out.effective_barrel_in = s.effective_barrel_in;
    out.effective_sight_height_m = s.effective_sight_height_m;
    out.total_firearm_mass_kg = s.total_firearm_mass_kg;
    out.horizontal_sigma_moa = s.horizontal_sigma_moa;
    out.vertical_sigma_moa = s.vertical_sigma_moa;
    out.pattern_sigma_moa = s.pattern_sigma_moa;
    out.pellet_count = s.pellet_count;
    out.recoil = {s.recoil.impulse_ns, s.recoil.velocity_mps, s.recoil.energy_j};
    out.audio_tag = static_cast<dr_audio_tag>(s.audio_tag);
    out.provenance = static_cast<dr_provenance>(s.provenance);
    return out;
}

inline downrange::ProjectileState to_cpp(const dr_projectile_state* p) noexcept {
    if (!p) return downrange::ProjectileState{};
    downrange::ProjectileState out{};
    out.position = to_cpp(p->position);
    out.velocity = to_cpp(p->velocity);
    out.time_s = p->time_s;
    out.speed_mps = p->speed_mps;
    out.mach = p->mach;
    out.kinetic_energy_j = p->kinetic_energy_j;
    out.is_supersonic = p->is_supersonic != 0;
    out.active = p->active != 0;
    return out;
}

inline dr_projectile_state to_c(const downrange::ProjectileState& p) noexcept {
    dr_projectile_state out{};
    out.position = to_c(p.position);
    out.velocity = to_c(p.velocity);
    out.time_s = p.time_s;
    out.speed_mps = p.speed_mps;
    out.mach = p.mach;
    out.kinetic_energy_j = p.kinetic_energy_j;
    out.is_supersonic = p.is_supersonic ? 1 : 0;
    out.active = p.active ? 1 : 0;
    return out;
}

} // namespace

extern "C" {

dr_environment dr_default_environment(void) {
    dr_environment env{};
    env.elevation_m = 0.0;
    env.ground_temp_c = 15.0;
    env.pressure_pa_override = 0.0;
    env.wind_mps = {0.0, 0.0, 0.0};
    return env;
}

dr_mod_spec dr_default_mod_spec(void) {
    dr_mod_spec mod{};
    mod.delta_mass_kg = 0.0;
    mod.override_barrel_length_in = 0.0;
    mod.override_twist_rate_in = -1.0;
    mod.override_sight_height_in = -1.0;
    mod.muzzle_velocity_delta_fps = 0.0;
    mod.gas_recoil_multiplier = 1.0;
    mod.dispersion_multiplier = 1.0;
    mod.pattern_spread_multiplier = 1.0;
    mod.audio_tag = DR_AUDIO_STANDARD;
    return mod;
}

dr_effective_shot dr_default_effective_shot(void) {
    return to_c(downrange::EffectiveShot{});
}

double dr_drag_cd(dr_drag_model model, double mach) {
    return downrange::drag_cd(static_cast<downrange::DragModel>(model), mach);
}

dr_atmosphere dr_atmosphere_at(const dr_environment* env, double height_above_ground_m) {
    const downrange::Atmosphere a = downrange::atmosphere_at(to_cpp(env), height_above_ground_m);
    return {a.density_kg_m3, a.speed_of_sound_mps, a.pressure_pa, a.temperature_k};
}

dr_effective_shot dr_resolve_shot(
    const dr_firearm_spec* firearm,
    const dr_ammo_spec* ammo,
    const dr_mod_spec* mods,
    size_t mod_count,
    const dr_measured_override* measured_or_null) {
    downrange::FirearmSpec fw{};
    if (firearm) {
        fw = {firearm->barrel_length_in, firearm->twist_rate_in, firearm->mass_kg, firearm->sight_height_in, firearm->base_dispersion_moa};
    }
    downrange::AmmoSpec am{};
    if (ammo) {
        am.drag_model = static_cast<downrange::DragModel>(ammo->drag_model);
        am.bc_imperial = ammo->bc_imperial;
        am.bullet_weight_gr = ammo->bullet_weight_gr;
        am.bullet_diameter_in = ammo->bullet_diameter_in;
        am.muzzle_velocity_fps = ammo->muzzle_velocity_fps;
        am.mv_sd_fps = ammo->mv_sd_fps;
        am.test_barrel_in = ammo->test_barrel_in;
        am.velocity_per_inch_fps = ammo->velocity_per_inch_fps;
        am.powder_charge_gr = ammo->powder_charge_gr;
        am.gas_velocity_mps = ammo->gas_velocity_mps;
        am.pellet_count = ammo->pellet_count;
        am.ammo_dispersion_moa = ammo->ammo_dispersion_moa;
        am.base_pattern_moa = ammo->base_pattern_moa;
    }
    std::vector<downrange::ModSpec> cpp_mods;
    if (mods && mod_count > 0) {
        cpp_mods.reserve(mod_count);
        for (size_t i = 0; i < mod_count; ++i) {
            downrange::ModSpec m{};
            m.delta_mass_kg = mods[i].delta_mass_kg;
            m.override_barrel_length_in = mods[i].override_barrel_length_in;
            m.override_twist_rate_in = mods[i].override_twist_rate_in;
            m.override_sight_height_in = mods[i].override_sight_height_in;
            m.muzzle_velocity_delta_fps = mods[i].muzzle_velocity_delta_fps;
            m.gas_recoil_multiplier = mods[i].gas_recoil_multiplier > 0.0 ? mods[i].gas_recoil_multiplier : 1.0;
            m.dispersion_multiplier = mods[i].dispersion_multiplier > 0.0 ? mods[i].dispersion_multiplier : 1.0;
            m.pattern_spread_multiplier = mods[i].pattern_spread_multiplier > 0.0 ? mods[i].pattern_spread_multiplier : 1.0;
            m.audio_tag = static_cast<downrange::AudioTag>(mods[i].audio_tag);
            cpp_mods.push_back(m);
        }
    }
    downrange::MeasuredOverride meas{};
    const downrange::MeasuredOverride* meas_ptr = nullptr;
    if (measured_or_null && measured_or_null->enabled) {
        meas.enabled = true;
        meas.mean_mv_fps = measured_or_null->mean_mv_fps;
        meas.mv_sd_fps = measured_or_null->mv_sd_fps;
        meas.horizontal_sigma_moa = measured_or_null->horizontal_sigma_moa;
        meas.vertical_sigma_moa = measured_or_null->vertical_sigma_moa;
        meas_ptr = &meas;
    }
    return to_c(downrange::resolve_shot(fw, am, cpp_mods, meas_ptr));
}

dr_projectile_state dr_init_projectile(const dr_effective_shot* shot, dr_vec3 muzzle_pos, dr_vec3 aim_dir) {
    return to_c(downrange::init_projectile(to_cpp(shot), to_cpp(muzzle_pos), to_cpp(aim_dir)));
}

dr_projectile_state dr_sample_shot(
    const dr_effective_shot* shot,
    dr_vec3 muzzle_pos,
    dr_vec3 aim_dir,
    uint64_t seed,
    int pellet_index) {
    return to_c(downrange::sample_shot(to_cpp(shot), to_cpp(muzzle_pos), to_cpp(aim_dir), seed, pellet_index));
}

dr_step_result dr_step_rk4(
    dr_projectile_state* state,
    const dr_effective_shot* shot,
    const dr_environment* env,
    double dt_s) {
    return dr_step_rk4_ground(state, shot, env, dt_s, 0.0);
}

dr_step_result dr_step_rk4_ground(
    dr_projectile_state* state,
    const dr_effective_shot* shot,
    const dr_environment* env,
    double dt_s,
    double ground_y_m) {
    dr_step_result out{};
    if (!state) return out;
    downrange::ProjectileState st = to_cpp(state);
    const downrange::StepResult r = downrange::step_rk4(st, to_cpp(shot), to_cpp(env), dt_s, ground_y_m);
    *state = to_c(st);
    out.prev_position = to_c(r.prev_position);
    out.next_position = to_c(r.next_position);
    out.crossed_transonic = r.crossed_transonic ? 1 : 0;
    out.landed = r.landed ? 1 : 0;
    return out;
}

dr_impact_result dr_evaluate_impact(
    const dr_projectile_state* state,
    const dr_effective_shot* shot,
    dr_vec3 surface_normal,
    const dr_surface_spec* surface,
    uint64_t seed) {
    downrange::SurfaceSpec surf{};
    if (surface) {
        surf = {
            surface->hardness_j_per_cm2,
            surface->thickness_cm,
            surface->ricochet_max_grazing_deg,
            surface->ricochet_speed_retention,
            surface->exit_scatter_deg,
            surface->drag_j_per_cm2_mps2,
        };
    }
    const downrange::ImpactResult r = downrange::evaluate_impact(to_cpp(state), to_cpp(shot), to_cpp(surface_normal), surf, seed);
    dr_impact_result out{};
    out.outcome = static_cast<dr_impact_outcome>(r.outcome);
    out.out_velocity = to_c(r.out_velocity);
    out.impact_energy_j = r.impact_energy_j;
    out.remaining_energy_j = r.remaining_energy_j;
    out.grazing_angle_deg = r.grazing_angle_deg;
    return out;
}

} // extern "C"
