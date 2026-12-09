# RadarGun AoA tag firmware. Derived from u-blox/c209-aoa-tag (Apache-2.0).
cmake_minimum_required(VERSION 3.20.0)

# Build variant: debug (RTT logging, -Og) or release (no logging, size).
set(TAG_VARIANT debug CACHE STRING "Firmware variant: debug or release")
set_property(CACHE TAG_VARIANT PROPERTY STRINGS debug release)
if(NOT TAG_VARIANT MATCHES "^(debug|release)$")
  message(FATAL_ERROR "TAG_VARIANT must be debug or release, got '${TAG_VARIANT}'")
endif()
list(APPEND EXTRA_CONF_FILE ${CMAKE_CURRENT_LIST_DIR}/${TAG_VARIANT}.conf)
message(STATUS "RadarGun tag variant: ${TAG_VARIANT}")

# Tag settings (name, TX power/interval, LED) from a YAML file, compiled in
# through a generated Kconfig fragment. TAG_NAME, when not empty, overrides
# the YAML name. Both are cached: build.ps1 always passes them explicitly.
set(TAG_CONFIG ${CMAKE_CURRENT_LIST_DIR}/tag.yaml CACHE FILEPATH "Tag settings YAML")
set(TAG_NAME "" CACHE STRING "Name shown on the radar (1-6 chars); empty = use the YAML name")
get_filename_component(tag_config_abs ${TAG_CONFIG} ABSOLUTE BASE_DIR ${CMAKE_CURRENT_LIST_DIR})
if(DEFINED WEST_PYTHON)
  set(tag_python ${WEST_PYTHON})
else()
  find_package(Python3 REQUIRED COMPONENTS Interpreter)
  set(tag_python ${Python3_EXECUTABLE})
endif()
set(tag_fragment ${CMAKE_BINARY_DIR}/tag_config.conf)
execute_process(
  COMMAND ${tag_python} ${CMAKE_CURRENT_LIST_DIR}/scripts/gen_tag_config.py
          --config ${tag_config_abs} --name "${TAG_NAME}" --out ${tag_fragment}
  RESULT_VARIABLE tag_rc OUTPUT_VARIABLE tag_out ERROR_VARIABLE tag_err
  OUTPUT_STRIP_TRAILING_WHITESPACE)
if(tag_rc)
  message(FATAL_ERROR "${tag_err}")
endif()
message(STATUS "${tag_out}")
list(APPEND EXTRA_CONF_FILE ${tag_fragment})
# Editing the YAML re-runs CMake (and so Kconfig) on the next build.
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
  ${tag_config_abs} ${CMAKE_CURRENT_LIST_DIR}/scripts/gen_tag_config.py)

# The radargun_tag board definition lives in this project (boards/radargun/).
list(APPEND BOARD_ROOT ${CMAKE_CURRENT_LIST_DIR})

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(radargun_tag)

target_sources(app PRIVATE
  src/main.c
  src/tag_adv.c
  src/at_host.c
  src/led.c
)
target_compile_options(app PRIVATE -Wall -Werror)
