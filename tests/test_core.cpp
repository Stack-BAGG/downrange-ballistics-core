#include "downrange/engine.hpp"
#include <cassert>
#include <cmath>
#include <iostream>
#include <vector>

using namespace downrange;

namespace {

bool near(double actual, double expected, double rel_tol) {
    return std::abs(actual / expected - 1.0) <= rel_tol;
}

void test_atmosphere_and_drag() {
    Environment sea{};
    const Atmosphere a0 = atmosphere_at(sea, 0.0);
    assert(near(a0.density_kg_m3, 1.225, 0.001));
    assert(near(a0.speed_of_sound_mps, 340.3, 0.001));

    Environment denver{5000.0 * kMetersPerFoot, 30.0, 0.0, {0.0, 0.0, 0.0}};
    const Atmosphere ad = atmosphere_at(denver, 0.0);
    assert(ad.density_kg_m3 < a0.density_kg_m3 * 0.80);

    // G1, G7, GS table endpoints & monotonicity sanity.
    assert(near(drag_cd(DragModel::G1, 0.0), 0.2629, 1e-6));
    assert(near(drag_cd(DragModel::G1, 1.0), 0.4805, 1e-6));
    assert(near(drag_cd(DragModel::G1, 99.0), 0.4988, 1e-6));
    assert(drag_cd(DragModel::G7, 2.0) < drag_cd(DragModel::G1, 2.0));
    assert(near(drag_cd(DragModel::GS, 1.0), 0.814, 1e-6));
}

void test_9mm_and_rifle_trajectories() {
    Environment sea{};
    EffectiveShot s9{};
    s9.drag_model = DragModel::G1;
    s9.bc_imperial = 0.12;
    s9.bullet_mass_kg = 115.0 * kKgPerGrain;
    s9.muzzle_velocity_mps = 1180.0 * kMetersPerFoot;

    const TrajectorySummary r33 = simulate_to_ground(s9, sea, 33.0);
    const double yd = r33.distance_m / kMetersPerYard;
    assert(near(yd, 1644.4, 0.002));
    assert(near(r33.apex_m / kMetersPerFoot, 1441.0, 0.005));

    // Denver 5,000 ft / 30 C stretches 9mm-115 from ~1,644 yd to ~1,965 yd.
    Environment denver{5000.0 * kMetersPerFoot, 30.0, 0.0, {0.0, 0.0, 0.0}};
    const TrajectorySummary r_denver = simulate_to_ground(s9, denver, 33.0);
    assert(near(r_denver.distance_m / kMetersPerYard, 1965.1, 0.002));

    // 15 mph crosswind (+Z) produces realistic lateral drift (~97 yd at 33 deg).
    Environment windy{0.0, 15.0, 0.0, {0.0, 0.0, 6.7056}};
    const TrajectorySummary r_wind = simulate_to_ground(s9, windy, 33.0);
    assert(r_wind.lateral_drift_m / kMetersPerYard > 90.0 && r_wind.lateral_drift_m / kMetersPerYard < 105.0);

    // Straight up lands at 0 m horizontal and climbs > 3,600 ft.
    const TrajectorySummary r90 = simulate_to_ground(s9, sea, 90.0);
    assert(std::abs(r90.distance_m) < 1e-9);
    assert(r90.apex_m / kMetersPerFoot > 3600.0);
}

void test_resolver_mods_recoil_and_measured_override() {
    FirearmSpec carbine{16.0, 7.0, 3.1, 2.6, 0.48};
    AmmoSpec rem223{};
    rem223.drag_model = DragModel::G1;
    rem223.bc_imperial = 0.269;
    rem223.bullet_weight_gr = 55.0;
    rem223.bullet_diameter_in = 0.224;
    rem223.muzzle_velocity_fps = 3240.0;
    rem223.mv_sd_fps = 26.0;
    rem223.test_barrel_in = 24.0;
    rem223.velocity_per_inch_fps = 35.0;
    rem223.powder_charge_gr = 25.0;
    rem223.gas_velocity_mps = 1430.0;
    rem223.pellet_count = 1;
    rem223.ammo_dispersion_moa = 0.42;

    // 16" vs 24" test barrel reduces MV by 8 * 35 = 280 fps -> 2,960 fps (matches BBTI ~2,961 fps!).
    // 1-axis sigma combines in quadrature: hypot(0.48, 0.42) = 0.6378 MOA (~1.95 MOA expected 5-shot ES).
    const EffectiveShot base = resolve_shot(carbine, rem223);
    assert(near(base.muzzle_velocity_mps / kMetersPerFoot, 2960.0, 0.001));
    assert(near(base.horizontal_sigma_moa, std::hypot(0.48, 0.42), 1e-6));
    assert(base.recoil.impulse_ns > 3.5 && base.recoil.energy_j > 2.5);
    assert(base.provenance == Provenance::Nominal);

    // Adding a suppressor adds mass, gives +20 fps boost, cuts gas recoil, and flags Suppressed audio.
    ModSpec suppressor{};
    suppressor.delta_mass_kg = 0.42;
    suppressor.muzzle_velocity_delta_fps = 20.0;
    suppressor.gas_recoil_multiplier = 0.72;
    suppressor.audio_tag = AudioTag::Suppressed;
    const EffectiveShot sup = resolve_shot(carbine, rem223, {suppressor});
    assert(sup.muzzle_velocity_mps > base.muzzle_velocity_mps);
    assert(sup.recoil.energy_j < base.recoil.energy_j);
    assert(sup.audio_tag == AudioTag::Suppressed);

    // Measured override: full override replaces nominal MV, SD, and dispersion cleanly.
    MeasuredOverride meas{true, 2961.0, 14.5, 0.85, 0.92};
    const EffectiveShot over = resolve_shot(carbine, rem223, {}, &meas);
    assert(over.provenance == Provenance::Measured);
    assert(near(over.muzzle_velocity_mps / kMetersPerFoot, 2961.0, 1e-6));
    assert(near(over.mv_sd_mps / kMetersPerFoot, 14.5, 1e-6));
    assert(near(over.horizontal_sigma_moa, 0.85, 1e-6));
    assert(near(over.vertical_sigma_moa, 0.92, 1e-6));

    // Partial MeasuredOverride (speed-only): keeps nominal dispersion instead of zeroing spread.
    MeasuredOverride speed_only{true, 2961.0, 14.5, 0.0, 0.0};
    const EffectiveShot over_mv = resolve_shot(carbine, rem223, {}, &speed_only);
    assert(over_mv.provenance == Provenance::Measured);
    assert(near(over_mv.muzzle_velocity_mps / kMetersPerFoot, 2961.0, 1e-6));
    assert(near(over_mv.horizontal_sigma_moa, base.horizontal_sigma_moa, 1e-6));
    assert(near(over_mv.vertical_sigma_moa, base.vertical_sigma_moa, 1e-6));

    // Partial MeasuredOverride (dispersion-only): applies without requiring mean_mv_fps > 0.
    MeasuredOverride disp_only{true, 0.0, 0.0, 0.55, 0.62};
    const EffectiveShot over_disp = resolve_shot(carbine, rem223, {}, &disp_only);
    assert(over_disp.provenance == Provenance::Measured);
    assert(near(over_disp.muzzle_velocity_mps, base.muzzle_velocity_mps, 1e-6));
    assert(near(over_disp.mv_sd_mps, base.mv_sd_mps, 1e-6));
    assert(near(over_disp.horizontal_sigma_moa, 0.55, 1e-6));
    assert(near(over_disp.vertical_sigma_moa, 0.62, 1e-6));

    // Enabled override with all zeroes leaves nominal values and Nominal provenance untouched.
    MeasuredOverride empty_meas{true, 0.0, 0.0, 0.0, 0.0};
    const EffectiveShot over_empty = resolve_shot(carbine, rem223, {}, &empty_meas);
    assert(over_empty.provenance == Provenance::Nominal);
    assert(near(over_empty.muzzle_velocity_mps, base.muzzle_velocity_mps, 1e-6));
    assert(near(over_empty.horizontal_sigma_moa, base.horizontal_sigma_moa, 1e-6));
}

void test_level_shots_25_to_500yd_vs_js_ballistics() {
    // Independent level-bore (0 deg) reference vectors cross-checked against js-ballistics@3.1.0 (RK4, ICAO sea level, 10 mph full crosswind).
    struct LevelCase {
        double bc;
        double weight_gr;
        double mv_fps;
        double dist_yd;
        double exp_drop_in;
        double exp_wind_in;
        double exp_vel_fps;
        double exp_tof_s;
    };

    const LevelCase cases[] = {
        {0.120, 115.0, 1180.0,  25.0,  0.817,  0.391, 1104.10, 0.06578},
        {0.120, 115.0, 1180.0, 100.0, 14.775,  5.609,  956.64, 0.28611},
        {0.269,  55.0, 2960.0,  25.0,  0.127,  0.070, 2869.87, 0.02573},
        {0.269,  55.0, 2960.0, 100.0,  2.158,  1.161, 2610.19, 0.10795},
        {0.269,  55.0, 2960.0, 300.0, 23.442, 11.884, 1985.88, 0.37158},
        {0.269,  55.0, 2960.0, 500.0, 81.167, 38.214, 1467.41, 0.72388},
        {0.408, 150.0, 2820.0, 100.0,  2.311,  0.802, 2593.40, 0.11094},
        {0.408, 150.0, 2820.0, 300.0, 23.461,  7.849, 2172.66, 0.36375},
        {0.408, 150.0, 2820.0, 500.0, 74.467, 23.912, 1793.92, 0.66778},
        {0.578, 140.0, 2675.0, 100.0,  2.528,  0.603, 2518.95, 0.11557},
        {0.578, 140.0, 2675.0, 300.0, 24.758,  5.759, 2222.66, 0.36917},
        {0.578, 140.0, 2675.0, 500.0, 75.315, 17.053, 1946.88, 0.65764},
    };

    Environment env{};
    env.wind_mps = {0.0, 0.0, 10.0 * 0.44704}; // 10 mph full crosswind along +Z

    for (const LevelCase& c : cases) {
        EffectiveShot s{};
        s.drag_model = DragModel::G1;
        s.bc_imperial = c.bc;
        s.bullet_mass_kg = c.weight_gr * kKgPerGrain;
        s.muzzle_velocity_mps = c.mv_fps * kMetersPerFoot;

        ProjectileState st = init_projectile(s, {0.0, 0.0, 0.0}, {1.0, 0.0, 0.0});
        const double target_x = c.dist_yd * kMetersPerYard;
        const double dt = 0.001;
        ProjectileState prev = st;
        while (st.position.x < target_x && st.time_s < 5.0) {
            prev = st;
            step_rk4(st, s, env, dt, -1000.0);
        }
        const double frac = (target_x - prev.position.x) / (st.position.x - prev.position.x);
        const double y_m = prev.position.y + (st.position.y - prev.position.y) * frac;
        const double z_m = prev.position.z + (st.position.z - prev.position.z) * frac;
        const double v_mps = prev.speed_mps + (st.speed_mps - prev.speed_mps) * frac;
        const double t_s = prev.time_s + (st.time_s - prev.time_s) * frac;

        const double drop_in = -y_m / kMetersPerInch;
        const double wind_in = z_m / kMetersPerInch;
        const double vel_fps = v_mps / kMetersPerFoot;

        assert(std::abs(drop_in - c.exp_drop_in) <= std::max(0.02, c.exp_drop_in * 0.003));
        assert(std::abs(wind_in - c.exp_wind_in) <= std::max(0.02, c.exp_wind_in * 0.005));
        assert(near(vel_fps, c.exp_vel_fps, 0.002));
        assert(near(t_s, c.exp_tof_s, 0.002));
    }
}

void test_dispersion_shotgun_and_surfaces() {
    FirearmSpec sg{20.0, 0.0, 3.29, 0.75, 2.5};
    AmmoSpec buck{};
    buck.drag_model = DragModel::GS;
    buck.bc_imperial = 0.0717401286;
    buck.bullet_weight_gr = 54.7;
    buck.bullet_diameter_in = 0.33;
    buck.muzzle_velocity_fps = 1325.0;
    buck.mv_sd_fps = 25.0;
    buck.test_barrel_in = 28.0;
    buck.velocity_per_inch_fps = 10.0;
    buck.powder_charge_gr = 28.0;
    buck.pellet_count = 8;
    buck.base_pattern_moa = 30.0;

    const EffectiveShot resolved = resolve_shot(sg, buck);
    const ProjectileState p0 = sample_shot(resolved, {0, 1.5, 0}, {1, 0, 0}, 42, 0);
    const ProjectileState p0_repeat = sample_shot(resolved, {0, 1.5, 0}, {1, 0, 0}, 42, 0);
    const ProjectileState p1 = sample_shot(resolved, {0, 1.5, 0}, {1, 0, 0}, 42, 1);
    assert(p0.velocity.y == p0_repeat.velocity.y && p0.velocity.z == p0_repeat.velocity.z);
    assert(p0.velocity.y != p1.velocity.y || p0.velocity.z != p1.velocity.z);

    // Surface model: drywall penetrated by 9mm; AR500 steel stops perpendicular 9mm; shallow grazing ricochets.
    EffectiveShot s9{};
    s9.bullet_mass_kg = 115.0 * kKgPerGrain;
    s9.bullet_diameter_m = 0.355 * kMetersPerInch;
    s9.muzzle_velocity_mps = 359.664;
    const ProjectileState st = init_projectile(s9, {0, 1.5, 0}, {1, 0, 0});

    SurfaceSpec drywall{40.0, 1.27, 0.0, 0.0, 1.5};
    const ImpactResult hit_drywall = evaluate_impact(st, s9, {-1, 0, 0}, drywall, 99);
    assert(hit_drywall.outcome == ImpactOutcome::Penetrated);
    assert(hit_drywall.remaining_energy_j > 0.0 && hit_drywall.remaining_energy_j < hit_drywall.impact_energy_j);

    SurfaceSpec ar500{6000.0, 1.0, 15.0, 0.6, 2.0};
    const ImpactResult hit_steel = evaluate_impact(st, s9, {-1, 0, 0}, ar500, 99);
    assert(hit_steel.outcome == ImpactOutcome::Stopped);

    // Shallow 5-degree grazing impact ricochets cleanly.
    const Vec3 grazing_normal{-0.0871557, 0.9961947, 0.0};
    const ImpactResult hit_ricochet = evaluate_impact(st, s9, grazing_normal, ar500, 99);
    assert(hit_ricochet.outcome == ImpactOutcome::Ricocheted);
    assert(hit_ricochet.out_velocity.y > 0.0);

    // Poncelet-inspired 4" Pine Wood (10 cm, H=85, kv=0.0019): stops .22 LR @ 25yd, lets 9mm pierce, and strips >50% energy from .223 Rem.
    SurfaceSpec pine4in{85.0, 10.0, 0.0, 0.0, 2.6, 0.0019};
    EffectiveShot s22lr{};
    s22lr.bullet_mass_kg = 40.0 * kKgPerGrain;
    s22lr.bullet_diameter_m = 0.223 * kMetersPerInch;
    s22lr.muzzle_velocity_mps = 1140.0 * kMetersPerFoot;
    const ProjectileState st22 = init_projectile(s22lr, {0, 1.5, 0}, {1, 0, 0});
    assert(evaluate_impact(st22, s22lr, {-1, 0, 0}, pine4in, 99).outcome == ImpactOutcome::Stopped);

    EffectiveShot s9_25yd = s9;
    s9_25yd.muzzle_velocity_mps = 1110.0 * kMetersPerFoot;
    const ProjectileState st9_25 = init_projectile(s9_25yd, {0, 1.5, 0}, {1, 0, 0});
    assert(evaluate_impact(st9_25, s9_25yd, {-1, 0, 0}, pine4in, 99).outcome == ImpactOutcome::Penetrated);

    EffectiveShot s223{};
    s223.bullet_mass_kg = 55.0 * kKgPerGrain;
    s223.bullet_diameter_m = 0.224 * kMetersPerInch;
    s223.muzzle_velocity_mps = 2630.0 * kMetersPerFoot; // ~100 yd impact velocity
    const ProjectileState st223 = init_projectile(s223, {0, 1.5, 0}, {1, 0, 0});
    const ImpactResult hit_pine_223 = evaluate_impact(st223, s223, {-1, 0, 0}, pine4in, 99);
    assert(hit_pine_223.outcome == ImpactOutcome::Penetrated);
    assert(hit_pine_223.remaining_energy_j < hit_pine_223.impact_energy_j * 0.50);
}

} // namespace

int main() {
    test_atmosphere_and_drag();
    test_9mm_and_rifle_trajectories();
    test_resolver_mods_recoil_and_measured_override();
    test_level_shots_25_to_500yd_vs_js_ballistics();
    test_dispersion_shotgun_and_surfaces();
    std::cout << "All downrange-ballistics-core C++17 tests passed!\n";
    return 0;
}
