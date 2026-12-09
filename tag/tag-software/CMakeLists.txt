# RadarGun AoA tag firmware. Derived from u-blox/c209-aoa-tag (Apache-2.0).
cmake_minimum_required(VERSION 3.20.0)

# Build variant: debug (RTT logging, -Og) or release (no logging, size/speed).
#   west build -b radargun_tag --no-sysbuild                         -> debug
#   west build -b radargun_tag --no-sysbuild -- -DTAG_VARIANT=release
set(TAG_VARIANT debug CACHE STRING "Firmware variant: debug or release")
set_property(CACHE TAG_VARIANT PROPERTY STRINGS debug release)
if(NOT TAG_VARIANT MATCHES "^(debug|release)$")
  message(FATAL_ERROR "TAG_VARIANT must be debug or release, got '${TAG_VARIANT}'")
endif()
list(APPEND EXTRA_CONF_FILE ${CMAKE_CURRENT_LIST_DIR}/${TAG_VARIANT}.conf)
message(STATUS "RadarGun tag variant: ${TAG_VARIANT}")

# The radargun_tag board definition lives in this project (boards/radargun/).
list(APPEND BOARD_ROOT ${CMAKE_CURRENT_LIST_DIR})

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(radargun_tag)

target_sources(app PRIVATE
  src/main.c
  src/tag_adv.c
  src/at_host.c
  src/storage.c
  src/led.c
)
target_compile_options(app PRIVATE -Wall -Werror)
