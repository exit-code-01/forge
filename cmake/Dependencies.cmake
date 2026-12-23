# cmake/Dependencies.cmake
#
# All third-party deps live here, pinned to exact tags. Rule (ADR-003):
# a dependency is added in the same commit as its first consumer, never before.

include(FetchContent)

# ---- GLFW 3.4 (windowing + input) — consumed by: engine/src/platform/Window.cpp
set(GLFW_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(GLFW_BUILD_TESTS    OFF CACHE BOOL "" FORCE)
set(GLFW_BUILD_DOCS     OFF CACHE BOOL "" FORCE)
set(GLFW_INSTALL        OFF CACHE BOOL "" FORCE)
FetchContent_Declare(glfw
    GIT_REPOSITORY https://github.com/glfw/glfw.git
    GIT_TAG        3.4
    GIT_SHALLOW    TRUE
)

# ---- GLM 1.0.1 (math) — header-only; consumed by: engine public API (P1+)
FetchContent_Declare(glm
    GIT_REPOSITORY https://github.com/g-truc/glm.git
    GIT_TAG        1.0.1
    GIT_SHALLOW    TRUE
)

FetchContent_MakeAvailable(glfw glm)
# Our -Wall/-Wconversion arsenal audits OUR code, not vendored headers:
# mark glm's include dirs as SYSTEM for all consumers.
set_target_properties(glm PROPERTIES
    INTERFACE_SYSTEM_INCLUDE_DIRECTORIES
    "$<TARGET_PROPERTY:glm,INTERFACE_INCLUDE_DIRECTORIES>"
)
# GLM defaults to OpenGL's -1..1 clip-space depth; Vulkan uses 0..1. Set on
# the TARGET (not per-file) so every TU in every consumer agrees — a partial
# define here is an ODR bug that renders as "shadows/depth subtly wrong."
target_compile_definitions(glm INTERFACE GLM_FORCE_DEPTH_ZERO_TO_ONE)

# ---- Vulkan-Headers + volk (P2.0) — consumed by: engine/src/renderer
# volk dlopens the Vulkan loader at RUNTIME, so building the repo never
# requires the LunarG SDK; machines without Vulkan fail gracefully at startup.
FetchContent_Declare(vulkan_headers
    GIT_REPOSITORY https://github.com/KhronosGroup/Vulkan-Headers.git
    GIT_TAG        v1.3.290
    GIT_SHALLOW    TRUE
)
set(VOLK_PULL_IN_VULKAN ON)
FetchContent_Declare(volk
    GIT_REPOSITORY https://github.com/zeux/volk.git
    GIT_TAG        vulkan-sdk-1.3.290.0
    GIT_SHALLOW    TRUE
)
FetchContent_MakeAvailable(vulkan_headers volk)
# volk's auto-detection of the headers target is version-sensitive; wire it
# explicitly so a volk/headers version bump can't silently break the build.
if(TARGET volk AND TARGET Vulkan::Headers)
    target_link_libraries(volk PUBLIC Vulkan::Headers)
endif()

# ---- Jolt Physics v5.2.0 (P4) — consumed by: engine/src/physics
# The CMake project lives in Build/, hence SOURCE_SUBDIR. Static lib target
# is `Jolt`. Version bumps: change the tag AND re-read Build/CMakeLists.txt
# option defaults — they have changed between releases before.
set(TARGET_UNIT_TESTS      OFF CACHE BOOL "" FORCE)
set(TARGET_HELLO_WORLD     OFF CACHE BOOL "" FORCE)
set(TARGET_PERFORMANCE_TEST OFF CACHE BOOL "" FORCE)
set(TARGET_SAMPLES         OFF CACHE BOOL "" FORCE)
set(TARGET_VIEWER          OFF CACHE BOOL "" FORCE)
set(ENABLE_ALL_WARNINGS    OFF CACHE BOOL "" FORCE)
# LTO makes dev links crawl; revisit for release packaging (P10).
set(INTERPROCEDURAL_OPTIMIZATION OFF CACHE BOOL "" FORCE)
# Jolt defaults to the STATIC MSVC runtime; the rest of our world is /MD.
# Mixed CRTs are a link-time bomb — force dynamic to match.
set(USE_STATIC_MSVC_RUNTIME_LIBRARY OFF CACHE BOOL "" FORCE)
FetchContent_Declare(joltphysics
    GIT_REPOSITORY https://github.com/jrouwe/JoltPhysics.git
    GIT_TAG        v5.2.0
    GIT_SHALLOW    TRUE
    SOURCE_SUBDIR  Build
)
FetchContent_MakeAvailable(joltphysics)
# Same treatment as glm: Jolt's headers are not ours to warn about.
if(TARGET Jolt)
    set_target_properties(Jolt PROPERTIES
        INTERFACE_SYSTEM_INCLUDE_DIRECTORIES
        "$<TARGET_PROPERTY:Jolt,INTERFACE_INCLUDE_DIRECTORIES>"
    )
endif()

# ---- stb_image (P5) — consumed by: engine/src/assets/ImageLoader.cpp
# stb has NO release tags, so we pin the exact master commit resolved on
# 2026-07-02 (stb_image v2.30 era). Header-only: no CMakeLists in the repo,
# MakeAvailable just populates and we wrap it in an INTERFACE target.
FetchContent_Declare(stb
    GIT_REPOSITORY https://github.com/nothings/stb.git
    GIT_TAG        31c1ad37456438565541f4919958214b6e762fb4
)
FetchContent_MakeAvailable(stb)
add_library(stb INTERFACE)
target_include_directories(stb SYSTEM INTERFACE ${stb_SOURCE_DIR})

# ---- cgltf v1.15 (ADR-030) — consumed by: engine/src/assets/GltfLoader.cpp
# glTF/GLB import (meshes, materials, skins, animation clips). Single-header,
# no CMakeLists upstream: populate and wrap in an INTERFACE target, like stb.
# Chosen over Assimp's glTF importer because skinning needs the spec's exact
# semantics — joints by node index, STEP interpolation, normalized accessors.
FetchContent_Declare(cgltf
    GIT_REPOSITORY https://github.com/jkuhlmann/cgltf.git
    GIT_TAG        v1.15
    GIT_SHALLOW    TRUE
)
FetchContent_MakeAvailable(cgltf)
add_library(cgltf INTERFACE)
target_include_directories(cgltf SYSTEM INTERFACE ${cgltf_SOURCE_DIR})

# ---- Assimp v5.4.3 (P5) — consumed by: engine/src/assets/MeshLoader.cpp
# Importers are opt-IN: the all-formats build is enormous and we read
# exactly one format here (OBJ; glTF goes through cgltf above since
# ADR-030). Add importers here when the game actually ships
# assets in them — not speculatively (ADR-003 spirit, ADR-016 letter).
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(ASSIMP_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(ASSIMP_BUILD_ASSIMP_TOOLS OFF CACHE BOOL "" FORCE)
set(ASSIMP_NO_EXPORT ON CACHE BOOL "" FORCE)
set(ASSIMP_INSTALL OFF CACHE BOOL "" FORCE)
set(ASSIMP_BUILD_ALL_IMPORTERS_BY_DEFAULT OFF CACHE BOOL "" FORCE)
set(ASSIMP_BUILD_OBJ_IMPORTER ON CACHE BOOL "" FORCE)
# glTF moved to cgltf (ADR-030): Assimp now reads OBJ (+ MTL) only.
set(ASSIMP_BUILD_GLTF_IMPORTER OFF CACHE BOOL "" FORCE)
set(ASSIMP_WARNINGS_AS_ERRORS OFF CACHE BOOL "" FORCE)
# Assimp CACHE-injects CMAKE_DEBUG_POSTFIX "d" GLOBALLY, renaming OUR libs
# (forge_engine -> forge_engined). Its build, its postfix — not ours.
set(ASSIMP_INJECT_DEBUG_POSTFIX OFF CACHE BOOL "" FORCE)
FetchContent_Declare(assimp
    GIT_REPOSITORY https://github.com/assimp/assimp.git
    GIT_TAG        v5.4.3
    GIT_SHALLOW    TRUE
)
FetchContent_MakeAvailable(assimp)
if(TARGET assimp)
    set_target_properties(assimp PROPERTIES
        INTERFACE_SYSTEM_INCLUDE_DIRECTORIES
        "$<TARGET_PROPERTY:assimp,INTERFACE_INCLUDE_DIRECTORIES>"
    )
endif()

# ---- Lua 5.4.8 (P6) — consumed by: engine/src/scripting/ScriptEngine.cpp
# The official repo ships a Makefile, not CMake, so we define the static-lib
# target ourselves from the pinned sources — 8 lines we control beats a
# third-party CMake fork we'd have to audit. lua.c (the standalone
# interpreter), onelua.c (amalgamation), and ltests.c (test instrumentation)
# are not part of the library.
enable_language(C)
FetchContent_Declare(lua
    GIT_REPOSITORY https://github.com/lua/lua.git
    GIT_TAG        v5.4.8
    GIT_SHALLOW    TRUE
)
FetchContent_MakeAvailable(lua)
file(GLOB FORGE_LUA_SOURCES ${lua_SOURCE_DIR}/*.c)
list(REMOVE_ITEM FORGE_LUA_SOURCES
    ${lua_SOURCE_DIR}/lua.c
    ${lua_SOURCE_DIR}/onelua.c
    ${lua_SOURCE_DIR}/ltests.c
)
add_library(lua_static STATIC ${FORGE_LUA_SOURCES})
target_include_directories(lua_static SYSTEM PUBLIC ${lua_SOURCE_DIR})

# ---- sol2 v3.5.0 (P6) — header-only C++ <-> Lua binding layer
FetchContent_Declare(sol2
    GIT_REPOSITORY https://github.com/ThePhD/sol2.git
    GIT_TAG        v3.5.0
    GIT_SHALLOW    TRUE
)
FetchContent_MakeAvailable(sol2)
if(TARGET sol2)
    set_target_properties(sol2 PROPERTIES
        INTERFACE_SYSTEM_INCLUDE_DIRECTORIES
        "$<TARGET_PROPERTY:sol2,INTERFACE_INCLUDE_DIRECTORIES>"
    )
endif()

# ---- Dear ImGui v1.92.8 (P7) — consumed by: engine/src/ui/EditorUi.cpp
# No CMake project upstream; we build the target: core + the GLFW and
# Vulkan backends. IMGUI_IMPL_VULKAN_USE_VOLK routes the backend's Vulkan
# calls through the same volk loader the renderer uses (one dispatch table,
# no duplicate linkage).
FetchContent_Declare(imgui
    GIT_REPOSITORY https://github.com/ocornut/imgui.git
    GIT_TAG        v1.92.8
    GIT_SHALLOW    TRUE
)
FetchContent_MakeAvailable(imgui)
add_library(imgui_static STATIC
    ${imgui_SOURCE_DIR}/imgui.cpp
    ${imgui_SOURCE_DIR}/imgui_draw.cpp
    ${imgui_SOURCE_DIR}/imgui_tables.cpp
    ${imgui_SOURCE_DIR}/imgui_widgets.cpp
    ${imgui_SOURCE_DIR}/imgui_demo.cpp
    ${imgui_SOURCE_DIR}/backends/imgui_impl_glfw.cpp
    ${imgui_SOURCE_DIR}/backends/imgui_impl_vulkan.cpp
)
target_include_directories(imgui_static SYSTEM PUBLIC
    ${imgui_SOURCE_DIR}
    ${imgui_SOURCE_DIR}/backends
)
target_compile_definitions(imgui_static
    PUBLIC IMGUI_IMPL_VULKAN_USE_VOLK # consumers' imgui_impl_vulkan.h must agree
    PRIVATE GLFW_INCLUDE_NONE         # our TUs define this themselves
)
target_link_libraries(imgui_static PUBLIC glfw volk)

# ---- ImGuizmo (P7) — 3D transform gizmos on top of ImGui's draw list.
# No release tag since 1.83 (2021, incompatible with modern ImGui), so we
# pin the exact master commit resolved on 2026-07-03 — same policy as stb.
# SOURCE_SUBDIR points at a non-existent dir ON PURPOSE: upstream's
# CMakeLists builds its whole widget zoo (GraphEditor, ImSequencer, ...)
# without even wiring imgui includes. We only want ImGuizmo.cpp, and we
# define that target ourselves below.
FetchContent_Declare(imguizmo
    GIT_REPOSITORY https://github.com/CedricGuillemet/ImGuizmo.git
    GIT_TAG        87fb88b13a4f6bb04cd6ecd4e9d1625929935ff1
    SOURCE_SUBDIR  cmake-subdir-intentionally-unused
)
FetchContent_MakeAvailable(imguizmo)
# Current master keeps sources under src/ (the 1.83-era root layout is gone).
add_library(imguizmo_static STATIC ${imguizmo_SOURCE_DIR}/src/ImGuizmo.cpp)
target_include_directories(imguizmo_static SYSTEM PUBLIC ${imguizmo_SOURCE_DIR}/src)
target_link_libraries(imguizmo_static PUBLIC imgui_static)

# ---- miniaudio 0.11.25 (P8) — consumed by: engine/src/audio/Audio.cpp
# Single header; backends are dlopen'd at runtime, so no extra link libs and
# no audio device required to BUILD (CI-safe, same philosophy as volk).
FetchContent_Declare(miniaudio
    GIT_REPOSITORY https://github.com/mackron/miniaudio.git
    GIT_TAG        0.11.25
    GIT_SHALLOW    TRUE
    SOURCE_SUBDIR  cmake-subdir-intentionally-unused
)
FetchContent_MakeAvailable(miniaudio)
add_library(miniaudio INTERFACE)
target_include_directories(miniaudio SYSTEM INTERFACE ${miniaudio_SOURCE_DIR})

# ---- bc7enc (ADR-038, R4) — consumed by: engine/src/assets/TextureCook.cpp
# The BC7 block encoder from bc7enc_rdo (MIT or public domain, see the end of
# bc7enc.cpp; only that file and its header are compiled: the repo's ISPC and
# LodePNG parts carry other licences and are not used). No release tags: pinned
# to the master commit resolved on 2026-12-23. BC5 comes from stb_dxt.h.
FetchContent_Declare(bc7enc
    GIT_REPOSITORY https://github.com/richgel999/bc7enc_rdo.git
    GIT_TAG        b9438627eef73a1157e84201b6fa6eb2ffd6d9f0
    SOURCE_SUBDIR  cmake-subdir-intentionally-unused
)
FetchContent_MakeAvailable(bc7enc)
# One TU of our own around both encoders: warnings off for them alone, and
# optimized in Debug builds too (encoding every texture unoptimized takes
# minutes).
add_library(block_encoders STATIC ${CMAKE_CURRENT_LIST_DIR}/BlockEncoders.cpp)
target_include_directories(block_encoders SYSTEM PUBLIC ${bc7enc_SOURCE_DIR} ${stb_SOURCE_DIR})
if(MSVC)
    target_compile_options(block_encoders PRIVATE /w)
else()
    target_compile_options(block_encoders PRIVATE -w -O2)
endif()
