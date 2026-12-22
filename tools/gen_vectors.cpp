// Generates vectors/golden-trajectories.json directly from the C++17 core engine.
#include "downrange/engine.hpp"
#include <iomanip>
#include <iostream>
#include <string>
#include <vector>

using namespace downrange;

struct LoadCase {
    const char* id;
    DragModel model;
    double bc;
    double weight_gr;
    double mv_fps;
    double angle_deg;
};

int main() {
    const std::vector<LoadCase> loads = {
        {"9mm-115-fmj", DragModel::G1, 0.12, 115.0, 1180.0, 33.0},
        {"9mm-124-fmj", DragModel::G1, 0.15, 124.0, 1150.0, 33.0},
        {"45-acp-230-fmj", DragModel::G1, 0.19, 230.0, 890.0, 35.0},
        {"357-mag-158-jsp", DragModel::G1, 0.20, 158.0, 1240.0, 33.0},
        {"38-spl-130-fmj", DragModel::G1, 0.17, 130.0, 890.0, 35.0},
        {"223-rem-55-fmj", DragModel::G1, 0.269, 55.0, 3240.0, 35.0},
        {"22-lr-40-rn", DragModel::G1, 0.13, 40.0, 1235.0, 32.0},
        {"308-win-150-fmj", DragModel::G1, 0.408, 150.0, 2820.0, 36.0},
        {"65-cm-140-match", DragModel::G1, 0.578, 140.0, 2675.0, 37.0},
        {"762x39-124-fmj", DragModel::G1, 0.298, 124.0, 2350.0, 34.0},
        {"12ga-00-buck", DragModel::GS, 0.0717401286, 54.7, 1325.0, 28.0},
        {"12ga-1oz-slug", DragModel::G1, 0.11, 437.5, 1610.0, 31.0},
        {"12ga-75-birdshot", DragModel::GS, 0.0197863079, 1.25, 1145.0, 26.0},
    };

    struct EnvCase {
        const char* id;
        Environment env;
    };
    const std::vector<EnvCase> envs = {
        {"icao-sea-level", {0.0, 15.0, 0.0, {0.0, 0.0, 0.0}}},
        {"denver-summer", {5000.0 * kMetersPerFoot, 30.0, 0.0, {0.0, 0.0, 0.0}}},
        {"sea-level-crosswind-15mph", {0.0, 15.0, 0.0, {0.0, 0.0, 6.7056}}},
    };

    std::cout << std::fixed << std::setprecision(4);
    std::cout << "{\n";
    std::cout << "  \"schema_version\": \"0.1.0\",\n";
    std::cout << "  \"generator\": \"downrange-ballistics-core C++17 RK4 (dt=0.01s, muzzle_height=5ft)\",\n";
    std::cout << "  \"vectors\": [\n";

    bool first = true;
    for (const auto& l : loads) {
        EffectiveShot shot{};
        shot.drag_model = l.model;
        shot.bc_imperial = l.bc;
        shot.bullet_mass_kg = l.weight_gr * kKgPerGrain;
        shot.muzzle_velocity_mps = l.mv_fps * kMetersPerFoot;

        for (const auto& e : envs) {
            const TrajectorySummary r = simulate_to_ground(shot, e.env, l.angle_deg, 5.0 * kMetersPerFoot, 0.01);
            if (!first) std::cout << ",\n";
            first = false;
            const char* drag_str = l.model == DragModel::GS ? "GS" : (l.model == DragModel::G7 ? "G7" : "G1");
            std::cout << "    {"
                      << "\"ammo_id\": \"" << l.id << "\", "
                      << "\"environment_id\": \"" << e.id << "\", "
                      << "\"drag_model\": \"" << drag_str << "\", "
                      << "\"bc_imperial\": " << std::setprecision(10) << l.bc << std::setprecision(4) << ", "
                      << "\"muzzle_fps\": " << l.mv_fps << ", "
                      << "\"angle_deg\": " << l.angle_deg << ", "
                      << "\"distance_yd\": " << (r.distance_m / kMetersPerYard) << ", "
                      << "\"lateral_drift_yd\": " << (r.lateral_drift_m / kMetersPerYard) << ", "
                      << "\"time_s\": " << r.time_s << ", "
                      << "\"apex_ft\": " << (r.apex_m / kMetersPerFoot) << ", "
                      << "\"landing_fps\": " << (r.landing_speed_mps / kMetersPerFoot)
                      << "}";
        }
    }
    std::cout << "\n  ]\n}\n";
    return 0;
}
