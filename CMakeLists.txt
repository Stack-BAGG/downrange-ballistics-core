cmake_minimum_required(VERSION 3.16)
project(downrange_ballistics_core VERSION 0.1.0 LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)

option(DOWNRANGE_BUILD_TESTS "Build C++ and C11 ABI unit tests" ON)
option(DOWNRANGE_BUILD_TOOLS "Build golden vector generator CLI" ON)

add_library(downrange_core STATIC
    src/drag_tables.cpp
    src/atmosphere.cpp
    src/resolver.cpp
    src/integrator.cpp
    src/dispersion.cpp
    src/c_api.cpp
)

target_include_directories(downrange_core
    PUBLIC
        $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
        $<INSTALL_INTERFACE:include>
)

if(MSVC)
    target_compile_options(downrange_core PRIVATE /W4)
else()
    target_compile_options(downrange_core PRIVATE -Wall -Wextra -Wpedantic)
endif()

if(DOWNRANGE_BUILD_TOOLS)
    add_executable(downrange_gen_vectors tools/gen_vectors.cpp)
    target_link_libraries(downrange_gen_vectors PRIVATE downrange_core)
endif()

if(DOWNRANGE_BUILD_TESTS)
    enable_testing()

    add_executable(test_core tests/test_core.cpp)
    target_link_libraries(test_core PRIVATE downrange_core)
    add_test(NAME core_cpp_tests COMMAND test_core)

    add_executable(test_c_api tests/test_c_api.c)
    target_link_libraries(test_c_api PRIVATE downrange_core)
    if(NOT MSVC)
        target_link_libraries(test_c_api PRIVATE m)
    endif()
    add_test(NAME core_c11_abi_tests COMMAND test_c_api)
endif()
