#ifndef DOWNRANGE_H
#define DOWNRANGE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct dr_vec3 {
    double x;
    double y;
    double z;
} dr_vec3;

typedef enum dr_drag_model {
    DR_DRAG_G1 = 0,
    DR_DRAG_G7 = 1,
    DR_DRAG_GS = 2
} dr_drag_model;

typedef enum dr_provenance {
    DR_PROVENANCE_NOMINAL = 0,
    DR_PROVENANCE_MEASURED = 1
} dr_provenance;

typedef enum dr_audio_tag {
    DR_AUDIO_STANDARD = 0,
    DR_AUDIO_SUPPRESSED = 1,
    DR_AUDIO_BRAKED = 2
} dr_audio_tag;

typedef enum dr_impact_outcome {
    DR_IMPACT_STOPPED = 0,
    DR_IMPACT_PENETRATED = 1,
    DR_IMPACT_RICOCHETED = 2
} dr_impact_outcome;

typedef struct dr_atmosphere {
    double density_kg_m3;
    double speed_of_sound_mps;
    double pressure_pa;
    double temperature_k;
} dr_atmosphere;

typedef struct dr_environment {
    double elevation_m;
    double ground_temp_c;
    double pressure_pa_override; /* <= 0 uses ICAO standard pressure at elevation_m */
    dr_vec3 wind_mps;
} dr_environment;

typedef struct dr_ammo_spec {
    dr_drag_model drag_model;
    double bc_imperial;
    double bullet_weight_gr;
    double bullet_diameter_in;
    double muzzle_velocity_fps;
    double mv_sd_fps;
    double test_barrel_in;
    double velocity_per_inch_fps;
    double powder_charge_gr;
    double gas_velocity_mps;
    int pellet_count;
    double ammo_dispersion_moa; /* 1-axis angular sigma (MOA); avg 5-shot ES ~ 3.06 * sigma_eff */
    double base_pattern_moa;
} dr_ammo_spec;

typedef struct dr_firearm_spec {
    double barrel_length_in;
    double twist_rate_in;
    double mass_kg;
    double sight_height_in;
    double base_dispersion_moa; /* 1-axis angular sigma (MOA); combined in quadrature with ammo_dispersion_moa */
} dr_firearm_spec;

typedef struct dr_mod_spec {
    double delta_mass_kg;
    double override_barrel_length_in; /* <= 0 means no override */
    double override_twist_rate_in;    /* < 0 means no override */
    double override_sight_height_in;  /* < 0 means no override */
    double muzzle_velocity_delta_fps;
    double gas_recoil_multiplier;     /* <= 0 treated as 1.0 */
    double dispersion_multiplier;     /* <= 0 treated as 1.0 */
    double pattern_spread_multiplier; /* <= 0 treated as 1.0 */
    dr_audio_tag audio_tag;
} dr_mod_spec;

typedef struct dr_measured_override {
    int enabled;
    double mean_mv_fps;
    double mv_sd_fps;
    double horizontal_sigma_moa;
    double vertical_sigma_moa;
} dr_measured_override;

typedef struct dr_recoil_result {
    double impulse_ns;
    double velocity_mps;
    double energy_j;
} dr_recoil_result;

typedef struct dr_effective_shot {
    dr_drag_model drag_model;
    double bc_imperial;
    double bullet_mass_kg;
    double bullet_diameter_m;
    double muzzle_velocity_mps;
    double mv_sd_mps;
    double effective_barrel_in;
    double effective_sight_height_m;
    double total_firearm_mass_kg;
    double horizontal_sigma_moa;
    double vertical_sigma_moa;
    double pattern_sigma_moa;
    int pellet_count;
    dr_recoil_result recoil;
    dr_audio_tag audio_tag;
    dr_provenance provenance;
} dr_effective_shot;

typedef struct dr_projectile_state {
    dr_vec3 position;
    dr_vec3 velocity;
    double time_s;
    double speed_mps;
    double mach;
    double kinetic_energy_j;
    int is_supersonic;
    int active;
} dr_projectile_state;

typedef struct dr_step_result {
    dr_vec3 prev_position;
    dr_vec3 next_position;
    int crossed_transonic;
    int landed;
} dr_step_result;

typedef struct dr_surface_spec {
    double hardness_j_per_cm2;
    double thickness_cm;
    double ricochet_max_grazing_deg;
    double ricochet_speed_retention;
    double exit_scatter_deg;
    double drag_j_per_cm2_mps2; /* Poncelet v^2 drag term; 0.0 uses static hardness only */
} dr_surface_spec;

typedef struct dr_impact_result {
    dr_impact_outcome outcome;
    dr_vec3 out_velocity;
    double impact_energy_j;
    double remaining_energy_j;
    double grazing_angle_deg;
} dr_impact_result;

/* Defaults */
dr_environment dr_default_environment(void);
dr_mod_spec dr_default_mod_spec(void);
dr_effective_shot dr_default_effective_shot(void);

/* Physics lookups & composition */
double dr_drag_cd(dr_drag_model model, double mach);
dr_atmosphere dr_atmosphere_at(const dr_environment* env, double height_above_ground_m);
dr_effective_shot dr_resolve_shot(
    const dr_firearm_spec* firearm,
    const dr_ammo_spec* ammo,
    const dr_mod_spec* mods,
    size_t mod_count,
    const dr_measured_override* measured_or_null);

/* Trajectory initialization, dispersion sampling & 3D RK4 integration */
dr_projectile_state dr_init_projectile(const dr_effective_shot* shot, dr_vec3 muzzle_pos, dr_vec3 aim_dir);
dr_projectile_state dr_sample_shot(
    const dr_effective_shot* shot,
    dr_vec3 muzzle_pos,
    dr_vec3 aim_dir,
    uint64_t seed,
    int pellet_index);
dr_step_result dr_step_rk4(
    dr_projectile_state* state,
    const dr_effective_shot* shot,
    const dr_environment* env,
    double dt_s);
dr_step_result dr_step_rk4_ground(
    dr_projectile_state* state,
    const dr_effective_shot* shot,
    const dr_environment* env,
    double dt_s,
    double ground_y_m);

/* Simplified game-surface penetration & ricochet model */
dr_impact_result dr_evaluate_impact(
    const dr_projectile_state* state,
    const dr_effective_shot* shot,
    dr_vec3 surface_normal,
    const dr_surface_spec* surface,
    uint64_t seed);

#ifdef __cplusplus
}
#endif

#endif /* DOWNRANGE_H */
