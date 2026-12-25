#include "downrange.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>

int main(void) {
    dr_environment env = dr_default_environment();
    dr_atmosphere a0 = dr_atmosphere_at(&env, 0.0);
    assert(fabs(a0.density_kg_m3 - 1.225) < 0.005);
    assert(fabs(dr_drag_cd(DR_DRAG_G1, 1.0) - 0.4805) < 1e-6);

    dr_firearm_spec fw = {4.0, 9.84, 0.67, 0.65, 2.1};
    dr_ammo_spec am = {DR_DRAG_G1, 0.12, 115.0, 0.355, 1180.0, 18.0, 4.0, 35.0, 4.5, 1220.0, 1, 1.6, 0.0};
    dr_mod_spec sup = dr_default_mod_spec();
    sup.delta_mass_kg = 0.28;
    sup.muzzle_velocity_delta_fps = 15.0;
    sup.gas_recoil_multiplier = 0.75;
    sup.audio_tag = DR_AUDIO_SUPPRESSED;

    dr_effective_shot shot = dr_resolve_shot(&fw, &am, &sup, 1, NULL);
    assert(shot.audio_tag == DR_AUDIO_SUPPRESSED);
    assert(shot.muzzle_velocity_mps > 360.0);
    assert(shot.recoil.impulse_ns > 0.0);

    // Partial measured override (speed-only) preserves nominal dispersion in C ABI too.
    dr_measured_override mv_only = {1, 1195.0, 12.0, 0.0, 0.0};
    dr_effective_shot shot_mv = dr_resolve_shot(&fw, &am, &sup, 1, &mv_only);
    assert(shot_mv.provenance == DR_PROVENANCE_MEASURED);
    assert(fabs(shot_mv.muzzle_velocity_mps / 0.3048 - 1195.0) < 1e-6);
    assert(fabs(shot_mv.horizontal_sigma_moa - shot.horizontal_sigma_moa) < 1e-6);

    dr_vec3 pos = {0.0, 1.524, 0.0};
    dr_vec3 dir = {0.8386705679, 0.5446390350, 0.0};
    dr_projectile_state state = dr_init_projectile(&shot, pos, dir);
    int steps = 0;
    while (state.active && steps < 20000) {
        dr_step_rk4(&state, &shot, &env, 0.01);
        steps++;
    }
    assert(!state.active);
    assert(state.position.y == 0.0);
    assert(state.position.x / 0.9144 > 1600.0);

    dr_surface_spec pine4 = {85.0, 10.0, 0.0, 0.0, 2.6, 0.0019};
    dr_projectile_state s9_muzzle = dr_init_projectile(&shot, pos, (dr_vec3){1.0, 0.0, 0.0});
    dr_impact_result imp = dr_evaluate_impact(&s9_muzzle, &shot, (dr_vec3){-1.0, 0.0, 0.0}, &pine4, 77);
    assert(imp.outcome == DR_IMPACT_PENETRATED);
    assert(imp.remaining_energy_j > 0.0 && imp.remaining_energy_j < imp.impact_energy_j * 0.35);

    printf("C11 ABI test passed (impact %.1f yd in %.2f s).\n", state.position.x / 0.9144, state.time_s);
    return 0;
}
