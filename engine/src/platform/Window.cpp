// engine/src/platform/Window.cpp
#include "forge/platform/Window.hpp"
#include "forge/core/Log.hpp"

// We're Vulkan-bound: stop glfw3.h from including system OpenGL headers.
#define GLFW_INCLUDE_NONE
#include <GLFW/glfw3.h>

#include <algorithm>
#include <stdexcept>

namespace forge {

namespace {

// Refcount for GLFW's global init/terminate. Main-thread only by GLFW's own
// rules, so a plain int is fine — if this ever needs an atomic, the design
// is already broken.
int s_glfwRefCount = 0;

void glfwErrorCallback(int code, const char* description) {
    FORGE_ERROR("GLFW error {}: {}", code, description);
}

// Route a GLFW callback back to the owning Window's Input.
// The user pointer is set in the ctor; GLFW guarantees these callbacks fire
// on the main thread inside glfwPollEvents().
Input& inputOf(GLFWwindow* handle) {
    return static_cast<Window*>(glfwGetWindowUserPointer(handle))->input();
}

// The monitor holding the largest share of the window's rect (the primary
// when it overlaps none, e.g. parked off-screen).
GLFWmonitor* monitorUnder(GLFWwindow* handle) {
    int wx = 0, wy = 0, ww = 0, wh = 0;
    glfwGetWindowPos(handle, &wx, &wy);
    glfwGetWindowSize(handle, &ww, &wh);
    int count = 0;
    GLFWmonitor** monitors = glfwGetMonitors(&count);
    GLFWmonitor* best = glfwGetPrimaryMonitor();
    long long bestArea = 0;
    for (int i = 0; i < count; ++i) {
        const GLFWvidmode* mode = glfwGetVideoMode(monitors[i]);
        if (mode == nullptr) {
            continue;
        }
        int mx = 0, my = 0;
        glfwGetMonitorPos(monitors[i], &mx, &my);
        const int ox = std::min(wx + ww, mx + mode->width) - std::max(wx, mx);
        const int oy = std::min(wy + wh, my + mode->height) - std::max(wy, my);
        const long long area = ox > 0 && oy > 0 ? static_cast<long long>(ox) * oy : 0;
        if (area > bestArea) {
            bestArea = area;
            best = monitors[i];
        }
    }
    return best;
}

} // namespace

Window::Window(const WindowDesc& desc) {
    if (s_glfwRefCount == 0) {
        glfwSetErrorCallback(glfwErrorCallback);
        if (glfwInit() != GLFW_TRUE) {
            throw std::runtime_error("glfwInit failed — no display/backend available?");
        }
        FORGE_TRACE("GLFW initialized");
    }
    ++s_glfwRefCount;

    // Vulkan manages the surface itself; tell GLFW not to create a GL context.
    glfwWindowHint(GLFW_CLIENT_API, GLFW_NO_API);
    glfwWindowHint(GLFW_RESIZABLE, GLFW_TRUE);
    glfwWindowHint(GLFW_DECORATED, desc.decorated ? GLFW_TRUE : GLFW_FALSE);

    // Fullscreen at launch goes straight onto the primary monitor at its
    // native mode (no windowed flash first); the windowed rect to restore
    // later is the requested size, centred on that monitor's work area.
    m_windowedW = static_cast<int>(desc.width);
    m_windowedH = static_cast<int>(desc.height);
    GLFWmonitor* startMonitor = desc.fullscreen ? glfwGetPrimaryMonitor() : nullptr;
    const GLFWvidmode* startMode =
        startMonitor != nullptr ? glfwGetVideoMode(startMonitor) : nullptr;
    if (startMode != nullptr) {
        int ax = 0, ay = 0, aw = 0, ah = 0;
        glfwGetMonitorWorkarea(startMonitor, &ax, &ay, &aw, &ah);
        m_windowedX = ax + std::max(0, (aw - m_windowedW) / 2);
        m_windowedY = ay + std::max(0, (ah - m_windowedH) / 2);
        glfwWindowHint(GLFW_REFRESH_RATE, startMode->refreshRate);
        m_handle = glfwCreateWindow(startMode->width, startMode->height, desc.title.c_str(),
                                    startMonitor, nullptr);
    } else {
        m_handle = glfwCreateWindow(m_windowedW, m_windowedH, desc.title.c_str(), nullptr, nullptr);
        if (m_handle != nullptr && !desc.decorated) {
            glfwSetWindowPos(m_handle, 0, 0);
        }
    }
    if (m_handle == nullptr) {
        if (--s_glfwRefCount == 0) {
            glfwTerminate();
        }
        throw std::runtime_error("glfwCreateWindow failed");
    }

    // Track the real framebuffer size — on HiDPI it differs from desc size,
    // and P2's swapchain must use THIS, not the requested size.
    int fbWidth = 0, fbHeight = 0;
    glfwGetFramebufferSize(m_handle, &fbWidth, &fbHeight);
    m_width = static_cast<uint32_t>(fbWidth);
    m_height = static_cast<uint32_t>(fbHeight);

    glfwSetWindowUserPointer(m_handle, this);
    glfwSetKeyCallback(m_handle, [](GLFWwindow* w, int key, int, int action, int) {
        inputOf(w).onKey(key, action);
    });
    glfwSetMouseButtonCallback(m_handle, [](GLFWwindow* w, int button, int action, int) {
        inputOf(w).onMouseButton(button, action);
    });
    glfwSetCursorPosCallback(
        m_handle, [](GLFWwindow* w, double x, double y) { inputOf(w).onCursorPos(x, y); });
    glfwSetScrollCallback(m_handle,
                          [](GLFWwindow* w, double dx, double dy) { inputOf(w).onScroll(dx, dy); });
    // Installed BEFORE any UI backend so it chains these (ImGui does).
    m_focused = glfwGetWindowAttrib(m_handle, GLFW_FOCUSED) == GLFW_TRUE;
    glfwSetWindowFocusCallback(m_handle, [](GLFWwindow* w, int focused) {
        auto* self = static_cast<Window*>(glfwGetWindowUserPointer(w));
        self->m_focused = focused == GLFW_TRUE;
        if (focused != GLFW_TRUE) {
            self->m_focusLost = true;
        }
    });
    glfwSetFramebufferSizeCallback(m_handle, [](GLFWwindow* w, int width, int height) {
        auto* self = static_cast<Window*>(glfwGetWindowUserPointer(w));
        self->m_width = static_cast<uint32_t>(std::max(width, 0));
        self->m_height = static_cast<uint32_t>(std::max(height, 0));
    });

    FORGE_INFO("window created: \"{}\" {}x{}{} (framebuffer {}x{})", desc.title, desc.width,
               desc.height, startMode != nullptr ? " fullscreen" : "", m_width, m_height);
}

Window::~Window() {
    glfwDestroyWindow(m_handle);
    if (--s_glfwRefCount == 0) {
        glfwTerminate();
        FORGE_TRACE("GLFW terminated");
    }
}

void Window::pollEvents() {
    m_input.newFrame(); // clear latches/deltas first, THEN let events repopulate
    glfwPollEvents();
}

bool Window::shouldClose() const { return glfwWindowShouldClose(m_handle) == GLFW_TRUE; }

std::vector<const char*> Window::requiredVulkanExtensions() const {
    // No Vulkan types involved: GLFW hands back static strings owned by GLFW,
    // valid until glfwTerminate. Null means no loader/ICD on this machine.
    uint32_t count = 0;
    const char** extensions = glfwGetRequiredInstanceExtensions(&count);
    if (extensions == nullptr) {
        throw std::runtime_error("GLFW: Vulkan not supported on this machine (no loader?)");
    }
    return {extensions, extensions + count};
}

void Window::requestClose() { glfwSetWindowShouldClose(m_handle, GLFW_TRUE); }

void Window::setCursorCaptured(bool captured) {
    const int mode = captured ? GLFW_CURSOR_DISABLED : GLFW_CURSOR_NORMAL;
    if (glfwGetInputMode(m_handle, GLFW_CURSOR) != mode) {
        glfwSetInputMode(m_handle, GLFW_CURSOR, mode);
    }
    if (captured && glfwRawMouseMotionSupported() == GLFW_TRUE &&
        glfwGetInputMode(m_handle, GLFW_RAW_MOUSE_MOTION) != GLFW_TRUE) {
        glfwSetInputMode(m_handle, GLFW_RAW_MOUSE_MOTION, GLFW_TRUE); // no OS acceleration
    }
}

bool Window::isCursorCaptured() const {
    return glfwGetInputMode(m_handle, GLFW_CURSOR) == GLFW_CURSOR_DISABLED;
}

int Window::refreshRate() const {
    GLFWmonitor* monitor = monitorUnder(m_handle);
    const GLFWvidmode* mode = monitor != nullptr ? glfwGetVideoMode(monitor) : nullptr;
    return mode != nullptr ? mode->refreshRate : 0;
}

void Window::setFullscreen(bool fullscreen) {
    if (fullscreen == isFullscreen()) {
        return;
    }
    if (fullscreen) {
        GLFWmonitor* monitor = monitorUnder(m_handle);
        const GLFWvidmode* mode = monitor != nullptr ? glfwGetVideoMode(monitor) : nullptr;
        if (mode == nullptr) {
            FORGE_WARN("fullscreen: no monitor/video mode available");
            return;
        }
        glfwGetWindowPos(m_handle, &m_windowedX, &m_windowedY);
        glfwGetWindowSize(m_handle, &m_windowedW, &m_windowedH);
        glfwSetWindowMonitor(m_handle, monitor, 0, 0, mode->width, mode->height, mode->refreshRate);
        FORGE_INFO("fullscreen: {}x{} @ {} Hz on \"{}\"", mode->width, mode->height,
                   mode->refreshRate, glfwGetMonitorName(monitor));
    } else {
        // A window that was never windowed (minimised at the time) keeps a sane size.
        const int w = std::max(m_windowedW, 640);
        const int h = std::max(m_windowedH, 360);
        glfwSetWindowMonitor(m_handle, nullptr, m_windowedX, m_windowedY, w, h, 0);
        FORGE_INFO("windowed: {}x{} at ({}, {})", w, h, m_windowedX, m_windowedY);
    }
}

bool Window::isFullscreen() const { return glfwGetWindowMonitor(m_handle) != nullptr; }

bool Window::isMinimized() const {
    if (glfwGetWindowAttrib(m_handle, GLFW_ICONIFIED) == GLFW_TRUE) {
        return true;
    }
    int w = 0, h = 0;
    glfwGetFramebufferSize(m_handle, &w, &h);
    return w == 0 || h == 0;
}

void Window::waitEvents(double timeoutSeconds) { glfwWaitEventsTimeout(timeoutSeconds); }

} // namespace forge
