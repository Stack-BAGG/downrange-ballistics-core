#include "downrange/engine.hpp"
#include <algorithm>
#include <cmath>

namespace downrange {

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

} // namespace

ProjectileState sample_shot(
    const EffectiveShot& shot,
    const Vec3& muzzle_pos,
    const Vec3& aim_dir,
    std::uint64_t seed,
    int pellet_index) noexcept {
    const Vec3 forward = normalize(aim_dir);
    const Vec3 up_ref = std::abs(forward.y) < 0.9 ? Vec3{0.0, 1.0, 0.0} : Vec3{1.0, 0.0, 0.0};
    const Vec3 right = normalize(cross(forward, up_ref));
    const Vec3 up = cross(right, forward);

    // Deterministic per-shot + per-pellet RNG stream (identical formula in Unity C#).
    std::uint64_t shot_rng = seed ^ 0xa0761d6478bd642fULL;
    double zv = 0.0, z_unused = 0.0;
    box_muller(shot_rng, zv, z_unused);
    const double mv_mps = std::max(30.0, shot.muzzle_velocity_mps + zv * shot.mv_sd_mps);

    double z_gun_x = 0.0, z_gun_y = 0.0;
    box_muller(shot_rng, z_gun_x, z_gun_y);
    double ang_x = z_gun_x * shot.horizontal_sigma_moa * kMoaToRad;
    double ang_y = z_gun_y * shot.vertical_sigma_moa * kMoaToRad;

    // Multi-pellet shotgun cone spread around the shot axis.
    if (shot.pellet_count > 1 && shot.pattern_sigma_moa > 0.0) {
        std::uint64_t pellet_rng = seed ^ (static_cast<std::uint64_t>(pellet_index + 1) * 0x9e3779b97f4a7c15ULL);
        double zp_x = 0.0, zp_y = 0.0;
        box_muller(pellet_rng, zp_x, zp_y);
        // pattern_sigma_moa is ~1-sigma half-angle; ~95% of pellets fall within 2.45 * sigma radius.
        const double p_rad = shot.pattern_sigma_moa * 0.5 * kMoaToRad;
        ang_x += zp_x * p_rad;
        ang_y += zp_y * p_rad;
    }

    const Vec3 dir = normalize(forward + right * std::tan(ang_x) + up * std::tan(ang_y));
    EffectiveShot sampled = shot;
    sampled.muzzle_velocity_mps = mv_mps;
    return init_projectile(sampled, muzzle_pos, dir);
}

} // namespace downrange
