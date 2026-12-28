cmake_minimum_required(VERSION 3.20)

# ============================================================================
# Auto Modellista - Static Recompilation
#
# Copy this template to your game project root and customize:
#   1. Change the project name below
#   2. Set XBOXRECOMP_DIR to where you cloned xboxrecomp
#   3. Adjust source file lists as you add game-specific code
#   4. Add any game-specific compile definitions or link libraries
# ============================================================================

project(automodellista_recomp C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)

# Common definitions
add_compile_definitions(
    WIN32_LEAN_AND_MEAN
    NOMINMAX
)

# ── xboxrecomp toolkit ──────────────────────────────────────────
#
# Option A: xboxrecomp as a subdirectory (simplest)
#   Place xboxrecomp/ next to your game project and use a relative path.
#
# Option B: find_package (if you install xboxrecomp system-wide)
#   find_package(xboxrecomp REQUIRED)
#
# Adjust this path to point to your xboxrecomp clone:
set(XBOXRECOMP_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../xboxrecomp" CACHE PATH
    "Path to the xboxrecomp toolkit root directory")

# Off Windows, xbox_kernel links OpenSSL::Crypto PUBLIC but finds it inside its
# own subdirectory, where the imported target stays invisible to this
# executable ("target not found" for OpenSSL::Crypto). Finding it here first
# puts it in scope for both.
if(NOT WIN32 AND NOT IOS AND NOT ANDROID)
    find_package(OpenSSL REQUIRED)
endif()

# iOS and iPadOS (the ios-port change): `automodellista setup --ios` builds
# the pinned SDL3 static into external/sdl3-ios/<sdk>, one per SDK, so the
# SDK is chosen when configuring (-DCMAKE_OSX_SYSROOT=iphoneos or
# iphonesimulator), and the toolkit's find_package(SDL3) finds that build.
if(IOS)
    if(CMAKE_OSX_SYSROOT MATCHES "simulator")
        set(_ios_sdk iphonesimulator)
    else()
        set(_ios_sdk iphoneos)
    endif()
    set(_sdl3_ios ${CMAKE_CURRENT_SOURCE_DIR}/external/sdl3-ios/${_ios_sdk})
    if(NOT EXISTS ${_sdl3_ios}/lib/cmake/SDL3/SDL3Config.cmake)
        message(FATAL_ERROR "no SDL3 for ${_ios_sdk} in ${_sdl3_ios}: run './automodellista setup --ios'")
    endif()
    list(PREPEND CMAKE_PREFIX_PATH ${_sdl3_ios})
    # The SDK's root is searched first otherwise, and holds no SDL3.
    set(SDL3_DIR ${_sdl3_ios}/lib/cmake/SDL3 CACHE PATH "SDL3 for ${_ios_sdk}" FORCE)
endif()

# Android (openspec change am-android, as BLiNX 1's android-port):
# `automodellista setup --android` builds the pinned SDL3 shared for
# arm64-v8a into external/sdl3-android/arm64-v8a, and `automodellista build
# android` configures with the NDK's toolchain and names it
# (XBOXRECOMP_ANDROID_SDL3); the toolkit's find_package(SDL3) finds it here.
if(ANDROID)
    set(XBOXRECOMP_ANDROID_SDL3 ${CMAKE_CURRENT_SOURCE_DIR}/external/sdl3-android/${ANDROID_ABI}
        CACHE PATH "SDL3 built for Android (its install prefix)")
    if(NOT EXISTS ${XBOXRECOMP_ANDROID_SDL3}/lib/cmake/SDL3/SDL3Config.cmake)
        message(FATAL_ERROR "no SDL3 for Android in ${XBOXRECOMP_ANDROID_SDL3}: "
            "run './automodellista setup --android'")
    endif()
    # The NDK's toolchain searches its sysroot only, which holds no SDL3.
    set(SDL3_DIR ${XBOXRECOMP_ANDROID_SDL3}/lib/cmake/SDL3 CACHE PATH "SDL3 for Android" FORCE)
endif()

# Add xboxrecomp as a subdirectory -- this builds all 6 runtime libraries
# and provides the 'xboxrecomp' umbrella target to link against.
# The toolkit's enhancements layer (render scale, present filter,
# fullscreen, pacing, the in-game menu; config/config.toml over
# config.default.toml beside the executable). ON for this title, every key
# stock by default; not FORCE, so -DXBOXRECOMP_ENHANCE=OFF builds a
# layer-free binary for A/B.
set(XBOXRECOMP_ENHANCE ON CACHE BOOL
    "Build the enhancements layer (config.toml, RECOMP_RENDER_SCALE, ...)")

add_subdirectory(${XBOXRECOMP_DIR} ${CMAKE_BINARY_DIR}/xboxrecomp)

# This game's own environment rows (src/env/recomp_env_game.h), added to the
# toolkit's table: recomp_env.h includes the header when the target defines
# RECOMP_ENV_HAVE_GAME_KEYS, and every target that reads the table sees them.
target_compile_definitions(recomp_env PUBLIC RECOMP_ENV_HAVE_GAME_KEYS)
target_include_directories(recomp_env PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/src/env)

# ── Recompiled game executable ──────────────────────────────────

# Collect generated recompiled code.
# The recomp pipeline outputs files into src/recomp/gen/.
# With --split 1000, you get gen_0000.c, gen_0001.c, etc.
# CONFIGURE_DEPENDS so re-running the recompiler picks up added/removed files
# without a manual re-configure. A plain GLOB is evaluated once at configure
# time, so a newly generated file (an extra chunk, recomp_stubs_unresolved.c)
# is silently left out of the build and shows up as unresolved externals.
file(GLOB RECOMP_GEN_SOURCES CONFIGURE_DEPENDS "src/recomp/gen/*.c")

# Core game sources
set(GAME_SOURCES
    src/main.c
    src/recomp_manual.c
    src/hud_mod.c
    src/triggers_mod.c
    src/pedals_mod.c
    src/wheel_steer_mod.c
    src/wheel_ffb_mod.c
    src/wheel_ffb_model.c
    src/wheel_tel.c
    src/tilt_race_mod.c
    src/jp_handling/jp_mod.c
    src/jp_handling/jp_friction.c
    src/jp_handling/jp_moment.c
    src/jp_handling/jp_drive.c
    src/jp_handling/jp_brake.c
    src/jp_handling/jp_engine.c
    src/jp_handling/jp_resist.c
    src/jp_handling/jp_steer.c
    src/jp_handling/jp_weight.c
    src/jp_handling/jp_tables.c
    src/jp_handling/jp_brand.c
    src/jp_handling/jp_records_file.c
    src/jp_handling/jp_bundle.c
    src/jp_handling/jp_sha256.c
    # Add game-specific sources here, e.g.:
    # src/asset_loader.c
    # src/custom_renderer.c
)

# The jp_handling ports match the JP MIPS bit for bit (scripts/
# test_jp_dynamics.py): no fused multiply-adds, which the R5900 has none of.
set_source_files_properties(
    src/jp_handling/jp_friction.c src/jp_handling/jp_moment.c
    src/jp_handling/jp_drive.c src/jp_handling/jp_brake.c
    src/jp_handling/jp_engine.c src/jp_handling/jp_resist.c
    src/jp_handling/jp_steer.c src/jp_handling/jp_weight.c src/jp_handling/jp_mod.c
    PROPERTIES COMPILE_OPTIONS "-ffp-contract=off")

# The recomp pipeline also generates a dispatch header and function declarations.
# These are included by the generated .c files:
#   src/recomp/gen/recomp_funcs.h    - extern declarations for all recompiled functions
#   src/recomp/recomp_dispatch.h     - binary search dispatch table
#   src/recomp/recomp_types.h        - register model, ICALL macros, MEM helpers

# WIN32 selects the GUI subsystem on Windows and is ignored elsewhere, so the
# macOS build is a plain console executable.
#
# Android: SDL's Java side loads the title as libmain.so and calls its
# SDL_main, so there the same sources make a shared library
# (xboxrecomp_android_app names it and builds the APK below). A target
# cannot change kind once made, hence the two calls.
if(ANDROID)
    add_library(${PROJECT_NAME} SHARED
        ${GAME_SOURCES}
        ${RECOMP_GEN_SOURCES}
    )
else()
    add_executable(${PROJECT_NAME} WIN32
        ${GAME_SOURCES}
        ${RECOMP_GEN_SOURCES}
    )
endif()

# Link against the xboxrecomp umbrella target (all 6 runtime libraries)
target_link_libraries(${PROJECT_NAME} PRIVATE xboxrecomp)

# iOS and iPadOS: the app bundle and the toolkit's entry
# (cmake/ios_app.cmake), which calls main.c's recomp_title_main. Self-built
# only: the bundle id is a placeholder to override with your own, and the
# signing team is given on the configure line
# (-DCMAKE_XCODE_ATTRIBUTE_DEVELOPMENT_TEAM=...). IOS_EVA signs with
# Extended Virtual Addressing (paid teams only).
if(IOS)
    set(IOS_BUNDLE_ID "com.example.automodellista" CACHE STRING "the iOS app's bundle id")
    option(IOS_EVA "sign with the Extended Virtual Addressing entitlement (paid team)" OFF)
    set(_ios_eva)
    if(IOS_EVA)
        set(_ios_eva EVA)
    endif()
    xboxrecomp_ios_app(${PROJECT_NAME}
        NAME "AutoModellista"
        BUNDLE_ID ${IOS_BUNDLE_ID}
        LAUNCH_ENV ${CMAKE_CURRENT_SOURCE_DIR}/packaging/ios/launch.env.default.ios
        CONFIG_DEFAULT ${CMAKE_CURRENT_SOURCE_DIR}/packaging/config.default.toml
        ${_ios_eva})
endif()

# Android: the APK (the toolkit's cmake/android_app.cmake): libmain.so, SDL3,
# the toolkit's entry, the launcher icon from `automodellista setup
# --android` (build-android-icon/res, game art, never committed) and the
# defaults. Self-built only: the package id is game.toml's [android]
# package, a placeholder by default; `automodellista build android` passes
# it and the label.
if(ANDROID)
    set(XBOXRECOMP_ANDROID_PACKAGE "com.example.automodellista" CACHE STRING "the Android package id")
    set(XBOXRECOMP_ANDROID_LABEL "AutoModellista" CACHE STRING "the Android launcher label")
    xboxrecomp_android_app(${PROJECT_NAME}
        NAME "${XBOXRECOMP_ANDROID_LABEL}"
        PACKAGE ${XBOXRECOMP_ANDROID_PACKAGE}
        LAUNCH_ENV ${CMAKE_CURRENT_SOURCE_DIR}/packaging/android/launch.env.default.android
        CONFIG_DEFAULT ${CMAKE_CURRENT_SOURCE_DIR}/packaging/config.default.toml
        ICON_DIR ${CMAKE_CURRENT_SOURCE_DIR}/build-android-icon/res)
endif()

# The toolkit's opt-in enhancements layer (render scale, present filter,
# fullscreen; config/config.toml over config.default.toml beside the
# executable), built while XBOXRECOMP_ENHANCE is on (above); main.c's
# host_enhance_init then loads it, and without it main.c builds as before.
if(TARGET xbox_enhance)
    target_link_libraries(${PROJECT_NAME} PRIVATE xbox_enhance)
endif()

# The option defaults the layer reads beside the executable, once the game
# has a packaging/config.default.toml (the template ships none). Copied at
# build time, as a file that depends on packaging/config.default.toml, so a
# developer build has the defaults layer and an edit of the file refreshes
# it; a bundle stages the file itself (xbr package).
if(EXISTS ${CMAKE_SOURCE_DIR}/packaging/config.default.toml)
    add_custom_command(
        OUTPUT ${CMAKE_CURRENT_BINARY_DIR}/config.default.toml
        COMMAND ${CMAKE_COMMAND} -E copy
                ${CMAKE_SOURCE_DIR}/packaging/config.default.toml
                ${CMAKE_CURRENT_BINARY_DIR}/config.default.toml
        DEPENDS ${CMAKE_SOURCE_DIR}/packaging/config.default.toml
        COMMENT "config.default.toml beside ${PROJECT_NAME}")
    add_custom_target(${PROJECT_NAME}_config_default ALL
        DEPENDS ${CMAKE_CURRENT_BINARY_DIR}/config.default.toml)
    add_dependencies(${PROJECT_NAME} ${PROJECT_NAME}_config_default)
endif()

# The hud mod (src/hud_mod.c) embeds its HUD table: config/hud.toml as a
# byte array in the build tree, so the exe carries the table it was tested
# with and a player's install has no file to lose or mismatch. The header is
# rewritten only when the bytes change, and an edit to the table reruns this.
# It sits in its own generated/ directory, so only it joins the include path.
set(HUD_TABLE_SRC ${CMAKE_CURRENT_SOURCE_DIR}/config/hud.toml)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${HUD_TABLE_SRC})
file(READ ${HUD_TABLE_SRC} HUD_TABLE_HEX HEX)
string(REGEX REPLACE "(..)" "0x\\1," HUD_TABLE_BYTES "${HUD_TABLE_HEX}")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/generated/hud_table.h.tmp
    "/* Generated by CMakeLists.txt from config/hud.toml; do not edit. */\n"
    "static const unsigned char k_hud_table[] = { ${HUD_TABLE_BYTES} };\n")
configure_file(${CMAKE_CURRENT_BINARY_DIR}/generated/hud_table.h.tmp
    ${CMAKE_CURRENT_BINARY_DIR}/generated/hud_table.h COPYONLY)

# Include paths for generated recomp headers
target_include_directories(${PROJECT_NAME} PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/src
    ${CMAKE_CURRENT_BINARY_DIR}/generated
    ${CMAKE_CURRENT_SOURCE_DIR}/src/recomp
    ${XBOXRECOMP_DIR}/include
)

# Windows SDK libraries needed at link time. Other hosts get graphics (SDL3,
# Metal), input and crypto through the xboxrecomp targets and need nothing
# extra here.
#
# The executable stays unstripped on every host: the fault handler names the
# generated function a crash happened in from the symbol table (dbghelp on
# Windows, dladdr elsewhere). macOS needs no -export_dynamic for that, only no
# strip -x / -Wl,-x.
if(WIN32)
    target_link_libraries(${PROJECT_NAME} PRIVATE
        d3d11
        dxgi
        dxguid
        $<IF:$<BOOL:${MINGW}>,xinput1_4,xinput>
        winmm
        # Lets the fault handler resolve the host RIP back to the generated
        # function's symbol, i.e. to the guest function that faulted.
        dbghelp
    )
endif()

# MSVC-specific: large address aware, increase section limit for big generated files
if(MSVC)
    target_link_options(${PROJECT_NAME} PRIVATE
        /LARGEADDRESSAWARE
    )
    # The generated code files can be very large. Increase object file section limit.
    target_compile_options(${PROJECT_NAME} PRIVATE /bigobj)
endif()

# The lifter writes compares as `if ((a == b))`, which Clang (Apple clang and
# llvm-mingw alike) flags as -Wparentheses-equality once per site: tens of
# thousands of warnings a full build, burying the real ones. Generated code
# only.
if(CMAKE_C_COMPILER_ID MATCHES "Clang")
    set_property(SOURCE ${RECOMP_GEN_SOURCES} APPEND PROPERTY
        COMPILE_OPTIONS -Wno-parentheses-equality)
endif()

# ── Game-specific additions ─────────────────────────────────────
#
# Add any game-specific libraries, loaders, or custom renderers below.
# Examples:
#
# # Custom texture loader for your game's format
# target_sources(${PROJECT_NAME} PRIVATE src/texture_loader.c)
#
# # If your game uses RenderWare, you may need a RW bridge layer
# target_sources(${PROJECT_NAME} PRIVATE src/rw_bridge.c)
#
# # Additional compile definitions for debugging
# target_compile_definitions(${PROJECT_NAME} PRIVATE
#     ENABLE_ICALL_TRACE=1
#     VERBOSE_KERNEL_LOG=1
# )
