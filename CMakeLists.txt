cmake_minimum_required(VERSION 3.20)
project(ps2recomp_ace C CXX)

set(CMAKE_C_STANDARD 23)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

set(GEN_OPT "-O1")
set(CMAKE_C_FLAGS_RELEASE "-O2")
set(CMAKE_CXX_FLAGS_RELEASE "-O2")

option(PS2_DIAG "developer build: diagnostic tools and switches" OFF)

# The runtime builds Ace Combat Zero only (runtime/include/ps2_game.h); the
# program is named after it.  -DPS2_GAME=aczero is still accepted.
set(PS2_GAME "aczero" CACHE STRING "game to build: aczero")
if(NOT PS2_GAME STREQUAL "aczero")
  message(FATAL_ERROR "this runtime builds Ace Combat Zero only (PS2_GAME=aczero), not '${PS2_GAME}'")
endif()

find_package(Threads REQUIRED)

find_package(Vulkan REQUIRED)
find_package(PkgConfig REQUIRED)
pkg_check_modules(SDL3 REQUIRED sdl3)

set(PS2_GENERATED_DIR "generated-zero" CACHE STRING
    "recompiler output directory, absolute or relative to the source tree")
get_filename_component(GEN_DIR "${PS2_GENERATED_DIR}" ABSOLUTE
                       BASE_DIR "${CMAKE_SOURCE_DIR}")

file(GLOB GENERATED_SOURCES CONFIGURE_DEPENDS "${GEN_DIR}/ps2_code_*.c")
list(APPEND GENERATED_SOURCES
     "${GEN_DIR}/ps2_func_table.c"
     "${GEN_DIR}/ps2_image.c"
     "${GEN_DIR}/ps2_symbols.c")

if(NOT GENERATED_SOURCES)
  message(FATAL_ERROR
    "No generated sources in ${GEN_DIR}. Run Setup-ACZero.bat, or\n"
    "  powershell -File scripts\\build_zero.ps1 -Elf C:\\path\\to\\SLUS_213.46")
endif()

set(RUNTIME_SOURCES
    runtime/src/ps2_core.c
    runtime/src/ps2_hostprof.c
    runtime/src/ps2_hw.c
    runtime/src/ps2_aspect.c
    runtime/src/ps2_aspect_rule.c
    runtime/src/ps2_sound_rule.c
    runtime/src/ps2_jetfix.c
    runtime/src/ps2_psm.c
    runtime/src/ps2_psm_hook.c
    runtime/src/ps2_fov.c
    runtime/src/ps2_mission.c
    runtime/src/ps2_gfxq.c
    runtime/src/ps2_gs.c
    runtime/src/ps2_gs_texskip.c
    runtime/src/ps2_vu.c
    runtime/src/ps2_ipu.c
    runtime/src/ps2_kernel.c
    runtime/src/ps2_spu2.c
    runtime/src/ps2_nustream.c
    runtime/src/ps2_memcard.c
    runtime/src/ps2_audio.c
    runtime/src/ps2_upmix.c
    runtime/src/ps2_sif.c
    runtime/src/ps2_vfs.c
    runtime/src/ps2_hle_test.c
    runtime/src/ps2_hle_sif.c
    runtime/src/ps2_hle_cdvd.c
    runtime/src/ps2_hle_pad.c
    runtime/src/ps2_hle_iop.c
    runtime/src/ps2_video.c
    runtime/src/ps2_vk_texstore.c
    runtime/src/ps2_vk_texhd.c
    runtime/src/ps2_vk_movie.c
    runtime/src/ps2_vk_ao.c
    runtime/src/ps2_state.c
    runtime/src/ps2_capture.c
    runtime/src/ps2_statecap.c
    runtime/src/ps2_settings.c
    runtime/src/ps2_mod.c
    runtime/src/ps2_hook.c
    runtime/src/ps2_aspect.c
    runtime/src/ps2_modapi.c
    runtime/src/ps2_patch.c
    runtime/src/ps2_params.c
    runtime/src/ps2_lua.c
    runtime/src/ps2_texdump.c
    runtime/src/ps2_screenshot.c
    runtime/src/ps2_texrep.c
    runtime/src/ps2_texseen.c
    runtime/src/ps2_texhd.c
    runtime/src/ps2_wic.c
    runtime/src/ps2_mfvideo.c
    runtime/src/ps2_movie.c
    runtime/src/ps2_update.c
    runtime/src/ps2_movie_hook.c
    runtime/src/ps2_ui.cpp
    runtime/src/rn/rn_census.c
    runtime/src/rn/rn_dump.c
    runtime/src/rn/rn_vp.c
    runtime/src/ps2_main.c)

# Developer tools.
if(PS2_DIAG)
  list(APPEND RUNTIME_SOURCES
       runtime/diag/ps2_diag_capture.c
       runtime/diag/ps2_diag_shots.c
       runtime/diag/ps2_diag_pace.c
       runtime/diag/ps2_diag_gs.c
       runtime/diag/ps2_diag_cycles.c
       runtime/diag/ps2_diag_keys.c)
endif()

set(LUA_DIR "${CMAKE_SOURCE_DIR}/third_party/lua")
file(GLOB LUA_SOURCES CONFIGURE_DEPENDS "${LUA_DIR}/*.c")
add_library(lua54 STATIC ${LUA_SOURCES})
target_include_directories(lua54 PUBLIC "${LUA_DIR}")
set_source_files_properties(${LUA_SOURCES} PROPERTIES COMPILE_OPTIONS "-w")
target_compile_options(lua54 PRIVATE -O2)

set(IMGUI_DIR "${CMAKE_SOURCE_DIR}/third_party/imgui")
set(IMGUI_SOURCES
    ${IMGUI_DIR}/imgui.cpp
    ${IMGUI_DIR}/imgui_draw.cpp
    ${IMGUI_DIR}/imgui_tables.cpp
    ${IMGUI_DIR}/imgui_widgets.cpp
    ${IMGUI_DIR}/backends/imgui_impl_sdl3.cpp
    ${IMGUI_DIR}/backends/imgui_impl_vulkan.cpp)
set_source_files_properties(${IMGUI_SOURCES} PROPERTIES COMPILE_OPTIONS "-w")
list(APPEND RUNTIME_SOURCES ${IMGUI_SOURCES})

add_executable(${PS2_GAME} ${RUNTIME_SOURCES} ${GENERATED_SOURCES})
target_include_directories(${PS2_GAME} PRIVATE runtime/include "${GEN_DIR}"
                                       ${IMGUI_DIR} ${IMGUI_DIR}/backends
                                       ${SDL3_INCLUDE_DIRS} ${Vulkan_INCLUDE_DIRS})
target_link_directories(${PS2_GAME} PRIVATE ${SDL3_LIBRARY_DIRS})
# zlib for texture dumps, linked statically so no extra DLL has to be copied.
get_filename_component(PS2_CC_BIN "${CMAKE_C_COMPILER}" DIRECTORY)
find_library(PS2_ZLIB NAMES libz.a z HINTS "${PS2_CC_BIN}/../lib" REQUIRED)
# xxHash (BSD-2-Clause), used to name textures the way PCSX2 does.
set_source_files_properties(runtime/src/ps2_texrep.c PROPERTIES
    INCLUDE_DIRECTORIES "${CMAKE_SOURCE_DIR}/third_party/xxhash")
target_link_libraries(${PS2_GAME} PRIVATE Threads::Threads m ${CMAKE_DL_LIBS}
                                  ${SDL3_LIBRARIES} Vulkan::Vulkan lua54 ${PS2_ZLIB})
target_link_options(${PS2_GAME} PRIVATE -static-libstdc++ -static-libgcc)
if(WIN32)
  # Windows' imaging component, for JPEG replacement textures; the identifiers
  # of Media Foundation, for replacement movies (its functions are looked up
  # while running); and WinHTTP, for the update check.
  target_link_libraries(${PS2_GAME} PRIVATE windowscodecs ole32 uuid
                                    mfuuid winhttp)
endif()

option(PS2_HOOK_ENTRIES "patchable entry sleds in generated code, for mod hooks" ON)
set(GEN_COMPILE_OPTIONS "${GEN_OPT}" "-DPS2_GENERATED_CODE=1")
if(PS2_HOOK_ENTRIES)
  list(APPEND GEN_COMPILE_OPTIONS "-fpatchable-function-entry=8")
endif()
set_source_files_properties(${GENERATED_SOURCES} PROPERTIES
                            COMPILE_OPTIONS "${GEN_COMPILE_OPTIONS}")

set(HOT_SOURCES runtime/src/ps2_vu.c runtime/src/ps2_gs.c
                runtime/src/ps2_gs_texskip.c runtime/src/ps2_hw.c)
set_source_files_properties(${HOT_SOURCES} PROPERTIES COMPILE_OPTIONS "-O3")

if(PS2_DIAG)
  target_compile_definitions(${PS2_GAME} PRIVATE PS2_DIAG=1)
endif()

target_compile_options(${PS2_GAME} PRIVATE
    -fno-strict-aliasing
    -fwrapv
    -Wall -Wextra
    -Wno-unused-parameter -Wno-unused-variable -Wno-unused-but-set-variable
    $<$<COMPILE_LANGUAGE:CXX>:-fno-exceptions -fno-rtti>)

set(REPLAY_SOURCES ${RUNTIME_SOURCES})
list(REMOVE_ITEM REPLAY_SOURCES runtime/src/ps2_main.c
                                runtime/src/ps2_lua.c
                                runtime/src/ps2_modapi.c
                                runtime/src/ps2_mod.c
                                runtime/src/ps2_hook.c
                                runtime/src/ps2_aspect.c
                                runtime/src/ps2_jetfix.c
                                runtime/src/ps2_psm.c
                                runtime/src/ps2_psm_hook.c
                                runtime/src/ps2_fov.c
                                runtime/src/ps2_movie_hook.c
                                runtime/src/ps2_patch.c
                                runtime/src/ps2_params.c)
list(APPEND REPLAY_SOURCES runtime/src/ps2_replay.c)

add_executable(gsreplay ${REPLAY_SOURCES})
target_include_directories(gsreplay PRIVATE runtime/include "${GEN_DIR}"
                                            "${LUA_DIR}"
                                            ${IMGUI_DIR} ${IMGUI_DIR}/backends
                                            ${SDL3_INCLUDE_DIRS}
                                            ${Vulkan_INCLUDE_DIRS})
target_link_directories(gsreplay PRIVATE ${SDL3_LIBRARY_DIRS})
target_link_libraries(gsreplay PRIVATE Threads::Threads m
                                       ${SDL3_LIBRARIES} Vulkan::Vulkan ${PS2_ZLIB})
target_link_options(gsreplay PRIVATE -static-libstdc++ -static-libgcc)
if(WIN32)
  target_link_libraries(gsreplay PRIVATE windowscodecs ole32 uuid mfuuid winhttp)
endif()
if(PS2_DIAG)
  target_compile_definitions(gsreplay PRIVATE PS2_DIAG=1)
endif()

target_compile_options(gsreplay PRIVATE
    -fno-strict-aliasing -fwrapv
    -Wall -Wextra
    -Wno-unused-parameter -Wno-unused-variable -Wno-unused-but-set-variable
    $<$<COMPILE_LANGUAGE:CXX>:-fno-exceptions -fno-rtti>)

# Shaders: compiled with glslc when it is installed (the Vulkan SDK or the
# MSYS2 shaderc package), otherwise the compiled copies in runtime/shaders/spv
# are used. glslc gives the same bytes on every machine; check_shaders.py
# fails when the copies no longer match the sources.
find_program(GLSLC glslc HINTS "$ENV{VULKAN_SDK}/Bin")
if(GLSLC)
  message(STATUS "Shaders: compiled with ${GLSLC}")
else()
  message(STATUS "Shaders: glslc not found, using runtime/shaders/spv")
endif()

set(SHADER_OUT "${CMAKE_BINARY_DIR}/shaders")
file(MAKE_DIRECTORY "${SHADER_OUT}")
set(SPV_FILES)
foreach(SH gs.vert gs.frag gs_zcopy.frag colclip.frag present.vert present.frag
           rn_vis.frag rn_sun.vert rn_sun.frag mesh.vert mesh.frag ao.frag)
  if(GLSLC)
    add_custom_command(
      OUTPUT "${SHADER_OUT}/${SH}.spv"
      COMMAND "${GLSLC}" -O "${CMAKE_SOURCE_DIR}/runtime/shaders/${SH}"
              -o "${SHADER_OUT}/${SH}.spv"
      DEPENDS "${CMAKE_SOURCE_DIR}/runtime/shaders/${SH}"
      COMMENT "glslc ${SH}")
  else()
    add_custom_command(
      OUTPUT "${SHADER_OUT}/${SH}.spv"
      COMMAND "${CMAKE_COMMAND}" -E copy_if_different
              "${CMAKE_SOURCE_DIR}/runtime/shaders/spv/${SH}.spv" "${SHADER_OUT}/${SH}.spv"
      DEPENDS "${CMAKE_SOURCE_DIR}/runtime/shaders/spv/${SH}.spv"
      COMMENT "prebuilt ${SH}.spv")
  endif()
  list(APPEND SPV_FILES "${SHADER_OUT}/${SH}.spv")
endforeach()
add_custom_target(shaders ALL DEPENDS ${SPV_FILES})
add_dependencies(${PS2_GAME} shaders)
add_dependencies(gsreplay shaders)

include(CheckCSourceCompiles)
set(CMAKE_REQUIRED_FLAGS "-std=c23")
check_c_source_compiles("
void g(void){}
void f(void){ [[gnu::musttail]] return g(); }
int main(void){ f(); return 0; }" HAVE_MUSTTAIL)
if(NOT HAVE_MUSTTAIL)
  message(WARNING
    "This compiler has no musttail attribute. Cross-function guest loops will "
    "consume stack. GCC 15+ or Clang 13+ is required for a correct build.")
endif()
