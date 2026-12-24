# sandbox/CMakeLists.txt
add_executable(forge_sandbox
    src/main.cpp
    src/FramePacer.cpp
    src/Body.cpp
    src/BootScreen.cpp
    src/ChaseCamera.cpp
    src/GameUi.cpp
    src/Mobs.cpp
    src/Book.cpp
    src/BookMap.cpp
    src/MaterialLibrary.cpp
    src/PlayLog.cpp
)

target_link_libraries(forge_sandbox
    PRIVATE
        forge::engine
        forge_warnings
        imgui_static    # the app BUILDS panels; the widget API is the product
        imguizmo_static # transform gizmos on the ImGui draw list
)
