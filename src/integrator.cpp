#include "downrange/engine.hpp"
#include <algorithm>
#include <cmath>

namespace downrange {

double dot(const Vec3& a, const Vec3& b) noexcept {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

Vec3 cross(const Vec3& a, const Vec3& b) noexcept {
    return {
        a.y * b.z - a.z * b.y,
        a.z * b.x - a.x * b.z,
        a.x * b.y - a.y * b.x,
    };
}

double length(const Vec3& v) noexcept {
    return std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
}

Vec3 normalize(const Vec3& v) noexcept {
    const double len = length(v);
    if (len <= 1e-12) return {1.0, 0.0, 0.0};
    return {v.x / len, v.y / len, v.z / len};
}

namespace {

inline std::uint64_t splitmix64(std::uint64_t& x) noexcept {
    std::uint64_t z = (x += 0x9e3779b97f4a7c15ULL);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}

inline double uniform01(std::uint64_t& state) noexcept {
    return (static_cast<double>(splitmix64(state) >> 11) + 0.5) * (1.0 / 9007199254740992.0);
}

inline void box_muller(std::uint64_t& state, double& z0, double& z1) noexcept {
    const double u1 = uniform01(state);
    const double u2 = uniform01(state);
    const double r = std::sqrt(-2.0 * std::log(u1));
    const double theta = 2.0 * kPi * u2;
    z0 = r * std::cos(theta);
    z1 = r * std::sin(theta);
}

inline Vec3 accel_3d(const Vec3& pos, const Vec3& vel, const EffectiveShot& shot, const Environment& env) noexcept {
    const Atmosphere atmo = atmosphere_at(env, pos.y);
    const Vec3 v_rel = vel - env.wind_mps;
    const double speed = length(v_rel);
    if (speed <= 1e-9 || shot.bc_imperial <= 0.0) {
        return {0.0, -kGravity, 0.0};
    }
    const double mach = speed / atmo.speed_of_sound_mps;
    const double cd = drag_cd(shot.drag_model, mach);
    const double k = ((atmo.density_kg_m3 * kPi) / 8.0) * cd * (speed / (shot.bc_imperial * kBcToSi));
    return {-k * v_rel.x, -kGravity - k * v_rel.y, -k * v_rel.z};
}

inline void refresh_telemetry(ProjectileState& st, const EffectiveShot& shot, const Environment& env) noexcept {
    st.speed_mps = length(st.velocity);
    const Atmosphere atmo = atmosphere_at(env, st.position.y);
    st.mach = st.speed_mps / atmo.speed_of_sound_mps;
    st.kinetic_energy_j = 0.5 * shot.bullet_mass_kg * st.speed_mps * st.speed_mps;
    st.is_supersonic = st.mach >= 1.0;
}

} // namespace

ProjectileState init_projectile(const EffectiveShot& shot, const Vec3& muzzle_pos, const Vec3& aim_dir) noexcept {
    const Vec3 dir = normalize(aim_dir);
    ProjectileState st{};
    st.position = muzzle_pos;
    st.velocity = dir * shot.muzzle_velocity_mps;
    st.time_s = 0.0;
    st.active = true;
    Environment sea_level{};
    refresh_telemetry(st, shot, sea_level);
    return st;
}

StepResult step_rk4(
    ProjectileState& state,
    const EffectiveShot& shot,
    const Environment& env,
    double dt_s,
    double ground_y_m) noexcept {
    StepResult res{};
    res.prev_position = state.position;
    res.next_position = state.position;
    if (!state.active || dt_s <= 0.0) return res;

    const bool was_supersonic = state.is_supersonic;
    const Vec3 p1 = state.position;
    const Vec3 v1 = state.velocity;
    const Vec3 a1 = accel_3d(p1, v1, shot, env);

    const Vec3 p2 = p1 + v1 * (dt_s * 0.5);
    const Vec3 v2 = v1 + a1 * (dt_s * 0.5);
    const Vec3 a2 = accel_3d(p2, v2, shot, env);

    const Vec3 p3 = p1 + v2 * (dt_s * 0.5);
    const Vec3 v3 = v1 + a2 * (dt_s * 0.5);
    const Vec3 a3 = accel_3d(p3, v3, shot, env);

    const Vec3 p4 = p1 + v3 * dt_s;
    const Vec3 v4 = v1 + a3 * dt_s;
    const Vec3 a4 = accel_3d(p4, v4, shot, env);

    const Vec3 next_p = p1 + (v1 + v2 * 2.0 + v3 * 2.0 + v4) * (dt_s / 6.0);
    const Vec3 next_v = v1 + (a1 + a2 * 2.0 + a3 * 2.0 + a4) * (dt_s / 6.0);

    double f = 1.0;
    if (next_p.y <= ground_y_m && p1.y > ground_y_m) {
        f = (p1.y - ground_y_m) / (p1.y - next_p.y);
        state.position = p1 + (next_p - p1) * f;
        state.position.y = ground_y_m;
        state.velocity = v1 + (next_v - v1) * f;
        state.time_s += dt_s * f;
        state.active = false;
        res.landed = true;
    } else {
        state.position = next_p;
        state.velocity = next_v;
        state.time_s += dt_s;
        if (state.position.y <= ground_y_m) {
            state.position.y = ground_y_m;
            state.active = false;
            res.landed = true;
        }
    }

    refresh_telemetry(state, shot, env);
    res.next_position = state.position;
    res.crossed_transonic = was_supersonic && !state.is_supersonic;
    return res;
}

TrajectorySummary simulate_to_ground(
    const EffectiveShot& shot,
    const Environment& env,
    double elevation_deg,
    double muzzle_height_m,
    double dt_s) noexcept {
    const double rad = elevation_deg * (kPi / 180.0);
    const Vec3 dir = (elevation_deg == 90.0) ? Vec3{0.0, 1.0, 0.0} : Vec3{std::cos(rad), std::sin(rad), 0.0};
    ProjectileState st = init_projectile(shot, {0.0, muzzle_height_m, 0.0}, dir);
    refresh_telemetry(st, shot, env);

    double apex = st.position.y;
    constexpr int kMaxSteps = 200000;
    for (int i = 0; i < kMaxSteps && st.active; ++i) {
        step_rk4(st, shot, env, dt_s, 0.0);
        if (st.position.y > apex) apex = st.position.y;
    }

    TrajectorySummary sum{};
    sum.distance_m = st.position.x;
    sum.lateral_drift_m = st.position.z;
    sum.time_s = st.time_s;
    sum.apex_m = apex;
    sum.landing_speed_mps = st.speed_mps;
    sum.landing_energy_j = st.kinetic_energy_j;
    return sum;
}

ImpactResult evaluate_impact(
    const ProjectileState& state,
    const EffectiveShot& shot,
    const Vec3& surface_normal,
    const SurfaceSpec& surface,
    std::uint64_t seed) noexcept {
    ImpactResult res{};
    const double speed = length(state.velocity);
    if (speed <= 1e-6) return res;

    const Vec3 in_dir = state.velocity * (1.0 / speed);
    Vec3 n = normalize(surface_normal);
    // Ensure normal opposes incoming velocity.
    if (dot(in_dir, n) > 0.0) n = n * -1.0;

    const double cos_incidence = std::clamp(-dot(in_dir, n), 0.0, 1.0);
    const double grazing_deg = std::asin(cos_incidence) * (180.0 / kPi);
    const double impact_energy = 0.5 * shot.bullet_mass_kg * speed * speed;
    res.impact_energy_j = impact_energy;
    res.grazing_angle_deg = grazing_deg;

    // 1. Ricochet at shallow grazing angles.
    if (grazing_deg <= surface.ricochet_max_grazing_deg && surface.ricochet_speed_retention > 0.0) {
        const Vec3 refl = normalize(in_dir - n * (2.0 * dot(in_dir, n)));
        const double out_speed = speed * std::clamp(surface.ricochet_speed_retention, 0.05, 0.95);
        res.outcome = ImpactOutcome::Ricocheted;
        res.out_velocity = refl * out_speed;
        res.remaining_energy_j = 0.5 * shot.bullet_mass_kg * out_speed * out_speed;
        return res;
    }

    // 2. Parametric Poncelet-inspired energy-per-area perforation threshold (illustrative game material model).
    const double radius_cm = (shot.bullet_diameter_m * 100.0) * 0.5;
    const double area_cm2 = std::max(0.05, kPi * radius_cm * radius_cm);
    const double eff_thickness_cm = surface.thickness_cm / std::max(0.25, cos_incidence);
    const double drag_term = std::max(0.0, surface.drag_j_per_cm2_mps2) * speed * speed;
    const double required_j = (surface.hardness_j_per_cm2 + drag_term) * area_cm2 * (eff_thickness_cm / 5.0);

    if (impact_energy > required_j) {
        const double rem_j = impact_energy - required_j;
        const double out_speed = std::sqrt((2.0 * rem_j) / std::max(1e-6, shot.bullet_mass_kg));
        std::uint64_t rng = seed ^ 0x517cc1b727220a95ULL;
        double zx = 0.0, zy = 0.0;
        box_muller(rng, zx, zy);
        const double scatter_rad = surface.exit_scatter_deg * (kPi / 180.0) * 0.5;
        const Vec3 up_ref = std::abs(in_dir.y) < 0.9 ? Vec3{0.0, 1.0, 0.0} : Vec3{1.0, 0.0, 0.0};
        const Vec3 right = normalize(cross(in_dir, up_ref));
        const Vec3 up = cross(right, in_dir);
        const Vec3 exit_dir = normalize(in_dir + right * (zx * scatter_rad) + up * (zy * scatter_rad));
        res.outcome = ImpactOutcome::Penetrated;
        res.out_velocity = exit_dir * out_speed;
        res.remaining_energy_j = rem_j;
        return res;
    }

    res.outcome = ImpactOutcome::Stopped;
    res.out_velocity = {0.0, 0.0, 0.0};
    res.remaining_energy_j = 0.0;
    return res;
}

} // namespace downrange
