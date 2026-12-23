// engine/include/forge/platform/Window.hpp
//
// RAII ownership of exactly one OS window.
//   - ctor acquires (initializes GLFW on first window, refcounted)
//   - dtor releases (terminates GLFW when the last window dies)
//   - non-copyable, non-movable: the engine has one window until proven
//     otherwise, and movability buys nothing but pointer-stealing bugs today.
//
// GLFW is an IMPLEMENTATION DETAIL: only the forward declaration below leaks,
// consumers never include a GLFW header. This is the seam that would let us
// swap SDL2 without touching sandbox/editor code.
//
// THREADING: window creation and pollEvents() are main-thread only (GLFW
// requirement). The render thread must never call into this class.

#pragma once

#include "forge/platform/Input.hpp"

#include <cstdint>
#include <string>
#include <vector>

struct GLFWwindow; // opaque; defined by GLFW inside the engine only

namespace forge {

struct WindowDesc {
    std::string title = "Forge";
    uint32_t width = 1280; // the WINDOWED size (also what leaving fullscreen restores)
    uint32_t height = 720;
    bool fullscreen = false; // start fullscreen on the primary monitor (ADR-035)
    // false: no title bar or border, placed at the monitor's origin, so a
    // windowed size as large as the screen is not shrunk to fit (ADR-038).
    bool decorated = true;
};

class Window {
public:
    explicit Window(const WindowDesc& desc); // throws std::runtime_error on failure
    ~Window();

    Window(const Window&) = delete;
    Window& operator=(const Window&) = delete;
    Window(Window&&) = delete;
    Window& operator=(Window&&) = delete;

    void pollEvents(); // main thread only
    [[nodiscard]] bool shouldClose() const;
    void requestClose();

    // First-person mode (VAULT): hide + lock the cursor so mouse deltas are
    // unbounded look input. false restores the normal cursor. Idempotent and
    // cheap: safe to call every frame to re-assert the wanted mode.
    void setCursorCaptured(bool captured);
    [[nodiscard]] bool isCursorCaptured() const;

    // Fullscreen (ADR-035): on the monitor the window mostly covers, at that
    // monitor's native mode (size + refresh). false restores the windowed
    // position/size from before. The renderer follows the framebuffer size.
    void setFullscreen(bool fullscreen);
    [[nodiscard]] bool isFullscreen() const;
    // Of the monitor the window mostly covers, in Hz; 0 if unknown.
    [[nodiscard]] int refreshRate() const;

    // Focus + minimise, tracked by GLFW callbacks (main thread). A minimised
    // window has a 0x0 framebuffer: skip rendering and waitEvents() instead
    // of spinning.
    [[nodiscard]] bool isFocused() const { return m_focused; }
    // True once per focus loss, even if focus came back within the same poll
    // (the latch is set by the callback; reading clears it).
    [[nodiscard]] bool consumeFocusLost() {
        const bool lost = m_focusLost;
        m_focusLost = false;
        return lost;
    }
    [[nodiscard]] bool isMinimized() const;
    void waitEvents(double timeoutSeconds); // blocks until an event or the timeout

    // Input state for this window, valid between pollEvents() calls.
    [[nodiscard]] Input& input() { return m_input; }
    [[nodiscard]] const Input& input() const { return m_input; }

    [[nodiscard]] uint32_t width() const { return m_width; }
    [[nodiscard]] uint32_t height() const { return m_height; }

    // For the renderer (P2: vkCreateSurface needs it). Not for app code.
    [[nodiscard]] GLFWwindow* nativeHandle() const { return m_handle; }

    // Instance extensions Vulkan needs to present to THIS platform's windows
    // (surface + platform-surface). Instance method on purpose: it requires
    // GLFW to be initialized, which constructing a Window guarantees.
    // Throws std::runtime_error if the machine has no Vulkan loader at all.
    [[nodiscard]] std::vector<const char*> requiredVulkanExtensions() const;

private:
    GLFWwindow* m_handle = nullptr;
    Input m_input;
    uint32_t m_width = 0;
    uint32_t m_height = 0;
    bool m_focused = true;
    bool m_focusLost = false;
    // Windowed rect to restore when leaving fullscreen.
    int m_windowedX = 0;
    int m_windowedY = 0;
    int m_windowedW = 0;
    int m_windowedH = 0;
};

} // namespace forge
