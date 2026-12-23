// engine/src/platform/DisplayHdr.cpp
#include "forge/platform/DisplayHdr.hpp"
#include "forge/core/Log.hpp"

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>

#include <dxgi1_6.h>

#define GLFW_EXPOSE_NATIVE_WIN32
#define GLFW_INCLUDE_NONE
#include <GLFW/glfw3.h>
#include <GLFW/glfw3native.h>

#include <algorithm>
#include <cwchar>
#include <vector>
#endif

namespace forge {

#ifdef _WIN32
namespace {
// The active path that shows this GDI device ("\\\\.\\DISPLAY1").
bool findPath(const wchar_t* gdiName, DISPLAYCONFIG_PATH_INFO& found) {
    UINT32 pathCount = 0;
    UINT32 modeCount = 0;
    if (GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, &pathCount, &modeCount) !=
        ERROR_SUCCESS) {
        return false;
    }
    std::vector<DISPLAYCONFIG_PATH_INFO> paths(pathCount);
    std::vector<DISPLAYCONFIG_MODE_INFO> modes(modeCount);
    if (QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS, &pathCount, paths.data(), &modeCount,
                           modes.data(), nullptr) != ERROR_SUCCESS) {
        return false;
    }
    for (UINT32 i = 0; i < pathCount; ++i) {
        DISPLAYCONFIG_SOURCE_DEVICE_NAME source{};
        source.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME;
        source.header.size = sizeof(source);
        source.header.adapterId = paths[i].sourceInfo.adapterId;
        source.header.id = paths[i].sourceInfo.id;
        if (DisplayConfigGetDeviceInfo(&source.header) == ERROR_SUCCESS &&
            std::wcscmp(source.viewGdiDeviceName, gdiName) == 0) {
            found = paths[i];
            return true;
        }
    }
    return false;
}

bool findPath(GLFWwindow* window, DISPLAYCONFIG_PATH_INFO& found) {
    MONITORINFOEXW info{};
    info.cbSize = sizeof(info);
    return GetMonitorInfoW(MonitorFromWindow(glfwGetWin32Window(window), MONITOR_DEFAULTTOPRIMARY),
                           &info) != 0 &&
           findPath(info.szDevice, found);
}

template <typename Packet>
Packet targetPacket(const DISPLAYCONFIG_PATH_INFO& path, DISPLAYCONFIG_DEVICE_INFO_TYPE type) {
    Packet packet{};
    packet.header.type = type;
    packet.header.size = sizeof(packet);
    packet.header.adapterId = path.targetInfo.adapterId;
    packet.header.id = path.targetInfo.id;
    return packet;
}
} // namespace

DisplayHdr queryDisplayHdr(GLFWwindow* window) {
    DisplayHdr result;
    DISPLAYCONFIG_PATH_INFO path{};
    if (findPath(window, path)) {
        auto color = targetPacket<DISPLAYCONFIG_GET_ADVANCED_COLOR_INFO>(
            path, DISPLAYCONFIG_DEVICE_INFO_GET_ADVANCED_COLOR_INFO);
        if (DisplayConfigGetDeviceInfo(&color.header) == ERROR_SUCCESS) {
            result.able =
                color.advancedColorSupported != 0 && color.advancedColorForceDisabled == 0;
        }
        // How bright Windows shows SDR white here (the slider in its HDR settings).
        auto white = targetPacket<DISPLAYCONFIG_SDR_WHITE_LEVEL>(
            path, DISPLAYCONFIG_DEVICE_INFO_GET_SDR_WHITE_LEVEL);
        if (DisplayConfigGetDeviceInfo(&white.header) == ERROR_SUCCESS) {
            result.white = std::clamp(static_cast<float>(white.SDRWhiteLevel) * 80.0f / 1000.0f,
                                      80.0f, 500.0f);
        }
    }
    IDXGIFactory1* factory = nullptr;
    if (FAILED(CreateDXGIFactory1(__uuidof(IDXGIFactory1), reinterpret_cast<void**>(&factory)))) {
        return result;
    }
    const HMONITOR monitor =
        MonitorFromWindow(glfwGetWin32Window(window), MONITOR_DEFAULTTOPRIMARY);
    IDXGIAdapter1* adapter = nullptr;
    for (UINT a = 0; factory->EnumAdapters1(a, &adapter) != DXGI_ERROR_NOT_FOUND; ++a) {
        IDXGIOutput* output = nullptr;
        for (UINT o = 0; adapter->EnumOutputs(o, &output) != DXGI_ERROR_NOT_FOUND; ++o) {
            IDXGIOutput6* output6 = nullptr;
            if (SUCCEEDED(output->QueryInterface(__uuidof(IDXGIOutput6),
                                                 reinterpret_cast<void**>(&output6)))) {
                DXGI_OUTPUT_DESC1 desc{};
                if (SUCCEEDED(output6->GetDesc1(&desc)) && desc.Monitor == monitor) {
                    result.on = desc.ColorSpace == DXGI_COLOR_SPACE_RGB_FULL_G2084_NONE_P2020;
                    result.peak = std::clamp(desc.MaxLuminance, 250.0f, 4000.0f);
                    FORGE_TRACE("screen: reports {:.0f} nits at most, {:.0f} over the whole screen, {:.4f} at least, {} bits",
                               desc.MaxLuminance, desc.MaxFullFrameLuminance, desc.MinLuminance,
                               desc.BitsPerColor);
                }
                output6->Release();
            }
            output->Release();
        }
        adapter->Release();
    }
    factory->Release();
    return result;
}

bool setDisplayHdr(GLFWwindow* window, bool on) {
    DISPLAYCONFIG_PATH_INFO path{};
    if (!findPath(window, path)) {
        return false;
    }
    auto state = targetPacket<DISPLAYCONFIG_SET_ADVANCED_COLOR_STATE>(
        path, DISPLAYCONFIG_DEVICE_INFO_SET_ADVANCED_COLOR_STATE);
    state.enableAdvancedColor = on ? 1 : 0;
    if (DisplayConfigSetDeviceInfo(&state.header) != ERROR_SUCCESS) {
        return false;
    }
    for (int i = 0; i < 30; ++i) {
        if (queryDisplayHdr(window).on == on) {
            return true;
        }
        Sleep(100);
    }
    return false;
}

bool hdrCameOnSinceStart() {
    FILETIME born{};
    FILETIME unused{};
    if (GetProcessTimes(GetCurrentProcess(), &born, &unused, &unused, &unused) == 0) {
        return false;
    }
    // One key per screen; Windows writes to it whenever that screen's HDR is switched.
    HKEY store = nullptr;
    if (RegOpenKeyExW(HKEY_LOCAL_MACHINE,
                      L"SYSTEM\\CurrentControlSet\\Control\\GraphicsDrivers\\MonitorDataStore", 0,
                      KEY_READ, &store) != ERROR_SUCCESS) {
        return false;
    }
    bool found = false;
    wchar_t name[256];
    for (DWORD i = 0; !found; ++i) {
        DWORD length = 256;
        FILETIME written{};
        if (RegEnumKeyExW(store, i, name, &length, nullptr, nullptr, nullptr, &written) !=
            ERROR_SUCCESS) {
            break;
        }
        DWORD on = 0;
        DWORD size = sizeof(on);
        found = RegGetValueW(store, name, L"HDREnabled", RRF_RT_REG_DWORD, nullptr, &on, &size) ==
                    ERROR_SUCCESS &&
                on == 1 && CompareFileTime(&written, &born) > 0;
    }
    RegCloseKey(store);
    return found;
}
#else
bool hdrCameOnSinceStart() { return false; }
DisplayHdr queryDisplayHdr(GLFWwindow*) { return {}; }
bool setDisplayHdr(GLFWwindow*, bool) { return false; }
#endif

} // namespace forge
