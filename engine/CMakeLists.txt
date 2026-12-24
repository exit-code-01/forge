# engine/CMakeLists.txt

# Checked-in SPIR-V -> generated header (ADR-011). Building needs NO Vulkan
# SDK; the .spv artifacts are the committed source of truth for CI.
include(${CMAKE_SOURCE_DIR}/cmake/EmbedShaders.cmake)
set(FORGE_SHADER_DIR ${CMAKE_CURRENT_SOURCE_DIR}/shaders)
# Every shader, once: its name in C++ (forge::shaders::<name>) and its source.
set(FORGE_SHADERS
    kMeshVert mesh.vert
    kMeshFrag mesh.frag
    kShadowVert shadow.vert
    kMeshSkinnedVert mesh_skinned.vert
    kShadowSkinnedVert shadow_skinned.vert
    kShadowCutoutVert shadow_cutout.vert
    kShadowCutoutSkinnedVert shadow_cutout_skinned.vert
    kCutoutFrag cutout.frag
    kFullscreenVert fullscreen.vert
    kBloomDownFrag bloom_down.frag
    kBloomUpFrag bloom_up.frag
    kCompositeFrag composite.frag
    kSkyFrag sky.frag
    kDepthMipsComp depth_mips.comp
    kGtaoComp gtao.comp
    kGtaoBlurComp gtao_blur.comp
    kGtaoUpsampleComp gtao_upsample.comp
    kMotionVert motion.vert
    kMotionSkinnedVert motion_skinned.vert
    kMotionFrag motion.frag
    kTaaComp taa.comp
    kFxaaFrag fxaa.frag
    kHdrScaleFrag hdr_scale.frag
)
set(FORGE_SHADER_SOURCES ${FORGE_SHADERS})
list(FILTER FORGE_SHADER_SOURCES INCLUDE REGEX "\\.")
list(TRANSFORM FORGE_SHADERS REPLACE "^(.*\\..*)$" "${FORGE_SHADER_DIR}/\\1.spv"
     OUTPUT_VARIABLE FORGE_SHADER_EMBEDS)
forge_embed_spirv(${CMAKE_CURRENT_BINARY_DIR}/generated/forge_gen/MeshShaders.hpp
    ${FORGE_SHADER_EMBEDS}
)

find_package(Threads REQUIRED)

add_library(forge_engine STATIC
    src/core/Log.cpp
    src/platform/Window.cpp
    src/platform/DisplayHdr.cpp
    src/platform/Input.cpp
    src/physics/PhysicsWorld.cpp
    src/world/Ground.cpp
    src/world/Scatter.cpp
    src/assets/MeshLoader.cpp
    src/assets/ImageLoader.cpp
    src/assets/ImageWriter.cpp
    src/assets/GltfLoader.cpp
    src/assets/ModelImport.cpp
    src/assets/TextureCook.cpp
    src/scripting/ScriptEngine.cpp
    src/ui/EditorUi.cpp
    src/audio/Audio.cpp
    src/renderer/VulkanContext.cpp
    src/renderer/VulkanDevice.cpp
    src/renderer/DxgiPresent.cpp
    src/renderer/VulkanSwapchain.cpp
    src/renderer/VulkanBuffer.cpp
    src/renderer/VulkanTexture.cpp
    src/renderer/AmbientOcclusion.cpp
    src/renderer/LampShadows.cpp
    src/renderer/TemporalAa.cpp
    src/renderer/Renderer.cpp
    src/renderer/Model.cpp
    src/anim/Animator.cpp
    src/nav/NavGrid.cpp
)
add_library(forge::engine ALIAS forge_engine)  # consumers use the namespaced name

target_include_directories(forge_engine
    # Consumers (sandbox, editor) see only include/ — the public API.
    PUBLIC
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    # Engine internals can include their own private headers from src/,
    # plus the generated (embedded-shader) headers.
    PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/src
        ${CMAKE_CURRENT_BINARY_DIR}/generated
)

# sol2's template-heavy bindings overflow MSVC's default object-file section
# limit (C1128) — raise it for the one TU that includes sol2.
if(MSVC)
    set_source_files_properties(src/scripting/ScriptEngine.cpp
        PROPERTIES COMPILE_OPTIONS /bigobj)
endif()

target_link_libraries(forge_engine
    PRIVATE
        forge_warnings
        glfw            # implementation detail: never appears in public headers
        volk            # Vulkan meta-loader; also implementation-only
        Jolt            # physics backend; confined to src/physics (ADR-015)
        assimp          # mesh import; confined to src/assets (ADR-016)
        stb             # image import; confined to src/assets (ADR-016)
        block_encoders  # BC7/BC5 for the texture cache (ADR-038)
        Threads::Threads # texture cooking workers
        cgltf           # glTF/GLB import; confined to src/assets (ADR-030)
        lua_static      # scripting VM; confined to src/scripting (ADR-018)
        sol2            # C++ <-> Lua binding layer; same TU
        imgui_static    # UI lifecycle/backends; confined to src/ui (ADR-019)
        miniaudio       # audio backend; confined to src/audio (ADR-020)
    PUBLIC
        glm::glm        # math types will appear in the public API
)
if(WIN32)
    target_link_libraries(forge_engine PRIVATE dxgi d3d11) # HDR screens (ADR-040, ADR-043)
endif()

# Dev convenience, NOT in ALL: recompiles GLSL -> .spv in the SOURCE tree
# (the .spv is the committed artifact). Only exists when the SDK is around.
find_program(FORGE_GLSLC glslc HINTS $ENV{VULKAN_SDK}/Bin $ENV{VULKAN_SDK}/bin)
if(FORGE_GLSLC)
    set(FORGE_SHADER_COMMANDS "")
    foreach(source IN LISTS FORGE_SHADER_SOURCES)
        list(APPEND FORGE_SHADER_COMMANDS
            COMMAND ${FORGE_GLSLC} -O -I ${FORGE_SHADER_DIR} ${FORGE_SHADER_DIR}/${source}
                    -o ${FORGE_SHADER_DIR}/${source}.spv)
    endforeach()
    add_custom_target(forge_shaders
        ${FORGE_SHADER_COMMANDS}
        COMMENT "Recompiling GLSL -> SPIR-V into the source tree (commit the result)"
    )
endif()
