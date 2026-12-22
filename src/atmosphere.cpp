#include "downrange/engine.hpp"
#include <algorithm>
#include <cmath>

namespace downrange {

Atmosphere atmosphere_at(const Environment& env, double height_above_ground_m) noexcept {
    const double pressure_exp = kGravity / (kRAir * kLapseRate);
    const double t_ground = std::max(kMinStratosphereK, env.ground_temp_c + 273.15);

    double p_ground = env.pressure_pa_override;
    if (p_ground <= 0.0) {
        if (env.elevation_m == 0.0) {
            p_ground = kSeaLevelPa;
        } else {
            const double ratio = std::max(0.1, 1.0 - (kLapseRate * env.elevation_m) / kStdSeaLevelK);
            p_ground = kSeaLevelPa * std::pow(ratio, pressure_exp);
        }
    }

    const double temp = std::max(kMinStratosphereK, t_ground - kLapseRate * height_above_ground_m);
    const double pressure = p_ground * std::pow(temp / t_ground, pressure_exp);
    const double density = pressure / (kRAir * temp);
    const double sound = std::sqrt(kGammaAir * kRAir * temp);

    return Atmosphere{density, sound, pressure, temp};
}

} // namespace downrange
