#ifndef DOWNRANGE_ENGINE_HPP
#define DOWNRANGE_ENGINE_HPP

#include <cstddef>
#include <cstdint>
#include <vector>

namespace downrange {

inline constexpr double kGravity = 9.80665;
inline constexpr double kRAir = 287.05;
inline constexpr double kGammaAir = 1.4;
inline constexpr double kLapseRate = 0.0065;
inline constexpr double kSeaLevelPa = 101325.0;
inline constexpr double kStdSeaLevelK = 288.15;
inline constexpr double kMinStratosphereK = 216.65;
inline constexpr double kBcToSi = 703.0696;
inline constexpr double kMetersPerFoot = 0.3048;
inline constexpr double kMetersPerYard = 0.9144;
inline constexpr double kMetersPerInch = 0.0254;
inline constexpr double kKgPerGrain = 0.00006479891;
inline constexpr double kMoaToRad = 0.0002908882086657216;
inline constexpr double kPi = 3.14159265358979323846;

struct Vec3 {
    double x = 0.0;
    double y = 0.0;
    double z = 0.0;

    Vec3 operator+(const Vec3& o) const noexcept { return {x + o.x, y + o.y, z + o.z}; }
    Vec3 operator-(const Vec3& o) const noexcept { return {x - o.x, y - o.y, z - o.z}; }
    Vec3 operator*(double s) const noexcept { return {x * s, y * s, z * s}; }
};

double dot(const Vec3& a, const Vec3& b) noexcept;
Vec3 cross(const Vec3& a, const Vec3& b) noexcept;
double length(const Vec3& v) noexcept;
Vec3 normalize(const Vec3& v) noexcept;

enum class DragModel { G1 = 0, G7 = 1, GS = 2 };
enum class Provenance { Nominal = 0, Measured = 1 };
enum class AudioTag { Standard = 0, Suppressed = 1, Braked = 2 };
enum class ImpactOutcome { Stopped = 0, Penetrated = 1, Ricocheted = 2 };

struct Atmosphere {
    double density_kg_m3 = 1.225;
    double speed_of_sound_mps = 340.294;
    double pressure_pa = kSeaLevelPa;
    double temperature_k = kStdSeaLevelK;
};

struct Environment {
    double elevation_m = 0.0;
    double ground_temp_c = 15.0;
    double pressure_pa_override = 0.0;
    Vec3 wind_mps{0.0, 0.0, 0.0};
};

struct AmmoSpec {
    DragModel drag_model = DragModel::G1;
    double bc_imperial = 0.12;
    double bullet_weight_gr = 115.0;
    double bullet_diameter_in = 0.355;
    double muzzle_velocity_fps = 1180.0;
    double mv_sd_fps = 18.0;
    double test_barrel_in = 4.0;
    double velocity_per_inch_fps = 35.0;
    double powder_charge_gr = 4.5;
    double gas_velocity_mps = 1220.0;
    int pellet_count = 1;
    // 1-axis angular standard deviation (sigma) in MOA. Expected 5-shot Extreme Spread ~ 3.06 * hypot(base_dispersion_moa, ammo_dispersion_moa).
    double ammo_dispersion_moa = 0.65;
    double base_pattern_moa = 0.0;
};

struct FirearmSpec {
    double barrel_length_in = 4.0;
    double twist_rate_in = 10.0;
    double mass_kg = 0.7;
    double sight_height_in = 0.65;
    // 1-axis angular standard deviation (sigma) in MOA. Combined in quadrature with ammo_dispersion_moa.
    double base_dispersion_moa = 0.85;
};

struct ModSpec {
    double delta_mass_kg = 0.0;
    double override_barrel_length_in = 0.0;
    double override_twist_rate_in = -1.0;
    double override_sight_height_in = -1.0;
    double muzzle_velocity_delta_fps = 0.0;
    double gas_recoil_multiplier = 1.0;
    double dispersion_multiplier = 1.0;
    double pattern_spread_multiplier = 1.0;
    AudioTag audio_tag = AudioTag::Standard;
};

struct MeasuredOverride {
    bool enabled = false;
    double mean_mv_fps = 0.0;
    double mv_sd_fps = 0.0;
    double horizontal_sigma_moa = 0.0;
    double vertical_sigma_moa = 0.0;
};

struct RecoilResult {
    double impulse_ns = 0.0;
    double velocity_mps = 0.0;
    double energy_j = 0.0;
};

struct EffectiveShot {
    DragModel drag_model = DragModel::G1;
    double bc_imperial = 0.12;
    double bullet_mass_kg = 115.0 * kKgPerGrain;
    double bullet_diameter_m = 0.355 * kMetersPerInch;
    double muzzle_velocity_mps = 1180.0 * kMetersPerFoot;
    double mv_sd_mps = 0.0;
    double effective_barrel_in = 4.0;
    double effective_sight_height_m = 0.65 * kMetersPerInch;
    double total_firearm_mass_kg = 0.7;
    double horizontal_sigma_moa = 0.0;
    double vertical_sigma_moa = 0.0;
    double pattern_sigma_moa = 0.0;
    int pellet_count = 1;
    RecoilResult recoil{};
    AudioTag audio_tag = AudioTag::Standard;
    Provenance provenance = Provenance::Nominal;
};

struct ProjectileState {
    Vec3 position{0.0, 0.0, 0.0};
    Vec3 velocity{0.0, 0.0, 0.0};
    double time_s = 0.0;
    double speed_mps = 0.0;
    double mach = 0.0;
    double kinetic_energy_j = 0.0;
    bool is_supersonic = false;
    bool active = true;
};

struct StepResult {
    Vec3 prev_position{0.0, 0.0, 0.0};
    Vec3 next_position{0.0, 0.0, 0.0};
    bool crossed_transonic = false;
    bool landed = false;
};

struct SurfaceSpec {
    double hardness_j_per_cm2 = 250.0;
    double thickness_cm = 5.0;
    double ricochet_max_grazing_deg = 12.0;
    double ricochet_speed_retention = 0.65;
    double exit_scatter_deg = 2.0;
    // Optional Poncelet-inspired velocity-squared drag term (J / (cm^2 * (m/s)^2), per 5 cm reference thickness). Default 0 preserves linear model.
    double drag_j_per_cm2_mps2 = 0.0;
};

struct ImpactResult {
    ImpactOutcome outcome = ImpactOutcome::Stopped;
    Vec3 out_velocity{0.0, 0.0, 0.0};
    double impact_energy_j = 0.0;
    double remaining_energy_j = 0.0;
    double grazing_angle_deg = 0.0;
};

struct TrajectorySummary {
    double distance_m = 0.0;
    double lateral_drift_m = 0.0;
    double time_s = 0.0;
    double apex_m = 0.0;
    double landing_speed_mps = 0.0;
    double landing_energy_j = 0.0;
};

double drag_cd(DragModel model, double mach) noexcept;
Atmosphere atmosphere_at(const Environment& env, double height_above_ground_m) noexcept;

EffectiveShot resolve_shot(
    const FirearmSpec& firearm,
    const AmmoSpec& ammo,
    const std::vector<ModSpec>& mods = {},
    const MeasuredOverride* measured = nullptr) noexcept;

ProjectileState init_projectile(const EffectiveShot& shot, const Vec3& muzzle_pos, const Vec3& aim_dir) noexcept;
ProjectileState sample_shot(
    const EffectiveShot& shot,
    const Vec3& muzzle_pos,
    const Vec3& aim_dir,
    std::uint64_t seed,
    int pellet_index = 0) noexcept;

StepResult step_rk4(
    ProjectileState& state,
    const EffectiveShot& shot,
    const Environment& env,
    double dt_s,
    double ground_y_m = 0.0) noexcept;

TrajectorySummary simulate_to_ground(
    const EffectiveShot& shot,
    const Environment& env,
    double elevation_deg,
    double muzzle_height_m = 5.0 * kMetersPerFoot,
    double dt_s = 0.01) noexcept;

ImpactResult evaluate_impact(
    const ProjectileState& state,
    const EffectiveShot& shot,
    const Vec3& surface_normal,
    const SurfaceSpec& surface,
    std::uint64_t seed) noexcept;

} // namespace downrange

#endif // DOWNRANGE_ENGINE_HPP
