// engine/src/renderer/DxgiPresent.cpp
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
// (after windows.h: the Win32 structures of the external memory and semaphore extensions)
#include "DxgiPresent.hpp"

#include <vulkan/vulkan_win32.h>

#include <d3d11_4.h>
#include <dxgi1_6.h>
#include <wrl/client.h>

#define GLFW_EXPOSE_NATIVE_WIN32
#define GLFW_INCLUDE_NONE
#include <GLFW/glfw3.h>
#include <GLFW/glfw3native.h>
#else
#include "DxgiPresent.hpp"
#endif

#include "VulkanDevice.hpp"
#include "forge/core/Log.hpp"

#include <array>
#include <cstring>
#include <stdexcept>
#include <string>

namespace forge {

#ifdef _WIN32

using Microsoft::WRL::ComPtr;

namespace {

void check(HRESULT result, const char* what) {
    if (FAILED(result)) {
        char code[16];
        std::snprintf(code, sizeof(code), "0x%08lX", static_cast<unsigned long>(result));
        throw std::runtime_error(std::string(what) + " failed (" + code + ")");
    }
}

void check(VkResult result, const char* what) {
    if (result != VK_SUCCESS) {
        throw std::runtime_error(std::string(what) + " failed (" +
                                 std::to_string(static_cast<int>(result)) + ")");
    }
}

struct Handle { // an NT handle that closes itself
    HANDLE value = nullptr;
    Handle() = default;
    Handle(const Handle&) = delete;
    Handle& operator=(const Handle&) = delete;
    ~Handle() {
        if (value != nullptr) {
            CloseHandle(value);
        }
    }
};

ComPtr<IDXGIAdapter1> adapterOf(IDXGIFactory4* factory, VkPhysicalDevice gpu) {
    VkPhysicalDeviceIDProperties id{};
    id.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ID_PROPERTIES;
    VkPhysicalDeviceProperties2 props{};
    props.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2;
    props.pNext = &id;
    vkGetPhysicalDeviceProperties2(gpu, &props);
    if (id.deviceLUIDValid != VK_TRUE) {
        throw std::runtime_error("the GPU has no LUID");
    }
    LUID luid{};
    std::memcpy(&luid, id.deviceLUID, sizeof(luid));
    ComPtr<IDXGIAdapter1> adapter;
    check(factory->EnumAdapterByLuid(luid, IID_PPV_ARGS(&adapter)), "EnumAdapterByLuid");
    return adapter;
}

} // namespace

struct DxgiPresent::Impl {
    VkDevice device = VK_NULL_HANDLE; // borrowed
    bool vsync = true;

    ComPtr<ID3D11Device5> d3d;
    ComPtr<ID3D11DeviceContext4> context;
    ComPtr<IDXGISwapChain4> swapchain;
    ComPtr<ID3D11Fence> fence;
    HANDLE ready = nullptr; // signalled while the window has room for another picture
    struct Picture {
        ComPtr<ID3D11Texture2D> texture;
        VkImage image = VK_NULL_HANDLE;
        VkDeviceMemory memory = VK_NULL_HANDLE;
        uint64_t freeAt = 0;
    };
    std::array<Picture, kImages> pictures;
    VkSemaphore semaphore = VK_NULL_HANDLE; // the fence, seen from Vulkan (a timeline)
    uint64_t value = 0;
    uint32_t next = 0;

    ~Impl() {
        for (Picture& p : pictures) {
            vkDestroyImage(device, p.image, nullptr);
            vkFreeMemory(device, p.memory, nullptr);
        }
        vkDestroySemaphore(device, semaphore, nullptr);
        if (ready != nullptr) {
            CloseHandle(ready);
        }
        swapchain.Reset();
        if (context) { // the window is only free for another swapchain once this one is really gone
            context->ClearState();
            context->Flush();
        }
    }

    void openWindow(const VulkanDevice& vulkan, HWND window, VkExtent2D extent) {
        ComPtr<IDXGIFactory4> factory;
        check(CreateDXGIFactory2(0, IID_PPV_ARGS(&factory)), "CreateDXGIFactory2");
        const ComPtr<IDXGIAdapter1> adapter = adapterOf(factory.Get(), vulkan.physical());

        ComPtr<ID3D11Device> device0;
        ComPtr<ID3D11DeviceContext> context0;
        const D3D_FEATURE_LEVEL wanted[] = {D3D_FEATURE_LEVEL_11_1, D3D_FEATURE_LEVEL_11_0};
        check(D3D11CreateDevice(adapter.Get(), D3D_DRIVER_TYPE_UNKNOWN, nullptr, 0, wanted, 2,
                                D3D11_SDK_VERSION, &device0, nullptr, &context0),
              "D3D11CreateDevice");
        check(device0.As(&d3d), "ID3D11Device5");
        check(context0.As(&context), "ID3D11DeviceContext4");

        DXGI_SWAP_CHAIN_DESC1 desc{};
        desc.Width = extent.width;
        desc.Height = extent.height;
        desc.Format = DXGI_FORMAT_R16G16B16A16_FLOAT;
        desc.SampleDesc.Count = 1;
        desc.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
        desc.BufferCount = 3;
        desc.Scaling = DXGI_SCALING_NONE;
        desc.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;
        desc.AlphaMode = DXGI_ALPHA_MODE_IGNORE;
        desc.Flags = DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT;
        ComPtr<IDXGISwapChain1> swapchain1;
        check(factory->CreateSwapChainForHwnd(d3d.Get(), window, &desc, nullptr, nullptr,
                                              &swapchain1),
              "CreateSwapChainForHwnd");
        check(swapchain1.As(&swapchain), "IDXGISwapChain4");
        factory->MakeWindowAssociation(window, DXGI_MWA_NO_WINDOW_CHANGES | DXGI_MWA_NO_ALT_ENTER);
        constexpr DXGI_COLOR_SPACE_TYPE kLinear = DXGI_COLOR_SPACE_RGB_FULL_G10_NONE_P709;
        UINT support = 0;
        check(swapchain->CheckColorSpaceSupport(kLinear, &support), "CheckColorSpaceSupport");
        if ((support & DXGI_SWAP_CHAIN_COLOR_SPACE_SUPPORT_FLAG_PRESENT) == 0) {
            throw std::runtime_error("the window takes no scRGB picture");
        }
        check(swapchain->SetColorSpace1(kLinear), "SetColorSpace1");
        check(swapchain->SetMaximumFrameLatency(2), "SetMaximumFrameLatency");
        ready = swapchain->GetFrameLatencyWaitableObject();
    }

    void shareFence() {
        check(d3d->CreateFence(0, D3D11_FENCE_FLAG_SHARED, IID_PPV_ARGS(&fence)), "CreateFence");
        Handle shared;
        check(fence->CreateSharedHandle(nullptr, GENERIC_ALL, nullptr, &shared.value),
              "sharing the fence");

        VkSemaphoreTypeCreateInfo type{};
        type.sType = VK_STRUCTURE_TYPE_SEMAPHORE_TYPE_CREATE_INFO;
        type.semaphoreType = VK_SEMAPHORE_TYPE_TIMELINE;
        VkSemaphoreCreateInfo info{};
        info.sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO;
        info.pNext = &type;
        check(vkCreateSemaphore(device, &info, nullptr, &semaphore), "vkCreateSemaphore (shared)");
        const auto import = reinterpret_cast<PFN_vkImportSemaphoreWin32HandleKHR>(
            vkGetDeviceProcAddr(device, "vkImportSemaphoreWin32HandleKHR"));
        VkImportSemaphoreWin32HandleInfoKHR from{};
        from.sType = VK_STRUCTURE_TYPE_IMPORT_SEMAPHORE_WIN32_HANDLE_INFO_KHR;
        from.semaphore = semaphore;
        from.handleType = VK_EXTERNAL_SEMAPHORE_HANDLE_TYPE_D3D12_FENCE_BIT; // (or a D3D11 one)
        from.handle = shared.value;
        check(import != nullptr ? import(device, &from) : VK_ERROR_EXTENSION_NOT_PRESENT,
              "vkImportSemaphoreWin32HandleKHR");
    }

    void sharePicture(const VulkanDevice& vulkan, Picture& p, VkExtent2D extent) {
        D3D11_TEXTURE2D_DESC desc{};
        desc.Width = extent.width;
        desc.Height = extent.height;
        desc.MipLevels = desc.ArraySize = 1;
        desc.Format = DXGI_FORMAT_R16G16B16A16_FLOAT;
        desc.SampleDesc.Count = 1;
        desc.BindFlags = D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE;
        desc.MiscFlags = D3D11_RESOURCE_MISC_SHARED | D3D11_RESOURCE_MISC_SHARED_NTHANDLE;
        check(d3d->CreateTexture2D(&desc, nullptr, &p.texture), "CreateTexture2D (shared)");
        ComPtr<IDXGIResource1> resource;
        check(p.texture.As(&resource), "IDXGIResource1");
        Handle shared;
        check(resource->CreateSharedHandle(
                  nullptr, DXGI_SHARED_RESOURCE_READ | DXGI_SHARED_RESOURCE_WRITE, nullptr,
                  &shared.value),
              "sharing a picture");

        constexpr VkExternalMemoryHandleTypeFlagBits kType =
            VK_EXTERNAL_MEMORY_HANDLE_TYPE_D3D11_TEXTURE_BIT;
        VkExternalMemoryImageCreateInfo external{};
        external.sType = VK_STRUCTURE_TYPE_EXTERNAL_MEMORY_IMAGE_CREATE_INFO;
        external.handleTypes = kType;
        VkImageCreateInfo info{};
        info.sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO;
        info.pNext = &external;
        info.imageType = VK_IMAGE_TYPE_2D;
        info.format = kFormat;
        info.extent = {extent.width, extent.height, 1};
        info.mipLevels = info.arrayLayers = 1;
        info.samples = VK_SAMPLE_COUNT_1_BIT;
        info.tiling = VK_IMAGE_TILING_OPTIMAL;
        info.usage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT;
        check(vkCreateImage(device, &info, nullptr, &p.image), "vkCreateImage (shared)");

        VkMemoryRequirements needs{};
        vkGetImageMemoryRequirements(device, p.image, &needs);
        const auto propertiesOf = reinterpret_cast<PFN_vkGetMemoryWin32HandlePropertiesKHR>(
            vkGetDeviceProcAddr(device, "vkGetMemoryWin32HandlePropertiesKHR"));
        VkMemoryWin32HandlePropertiesKHR handle{};
        handle.sType = VK_STRUCTURE_TYPE_MEMORY_WIN32_HANDLE_PROPERTIES_KHR;
        check(propertiesOf != nullptr ? propertiesOf(device, kType, shared.value, &handle)
                                      : VK_ERROR_EXTENSION_NOT_PRESENT,
              "vkGetMemoryWin32HandlePropertiesKHR");
        VkPhysicalDeviceMemoryProperties memory{};
        vkGetPhysicalDeviceMemoryProperties(vulkan.physical(), &memory);
        uint32_t index = 0;
        while (index < memory.memoryTypeCount &&
               (needs.memoryTypeBits & handle.memoryTypeBits & (1u << index)) == 0) {
            ++index;
        }
        if (index == memory.memoryTypeCount) {
            throw std::runtime_error("no memory type for a shared picture");
        }
        VkMemoryDedicatedAllocateInfo dedicated{};
        dedicated.sType = VK_STRUCTURE_TYPE_MEMORY_DEDICATED_ALLOCATE_INFO;
        dedicated.image = p.image;
        VkImportMemoryWin32HandleInfoKHR from{};
        from.sType = VK_STRUCTURE_TYPE_IMPORT_MEMORY_WIN32_HANDLE_INFO_KHR;
        from.pNext = &dedicated;
        from.handleType = kType;
        from.handle = shared.value;
        VkMemoryAllocateInfo allocate{};
        allocate.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO;
        allocate.pNext = &from;
        allocate.allocationSize = needs.size;
        allocate.memoryTypeIndex = index;
        check(vkAllocateMemory(device, &allocate, nullptr, &p.memory), "importing a picture");
        check(vkBindImageMemory(device, p.image, p.memory, 0), "vkBindImageMemory (shared)");
    }
};

DxgiPresent::DxgiPresent(std::unique_ptr<Impl> impl) : m_impl(std::move(impl)) {}
DxgiPresent::~DxgiPresent() = default;

std::unique_ptr<DxgiPresent> DxgiPresent::create(const VulkanDevice& device, GLFWwindow* window,
                                                 VkExtent2D extent, bool vsync) {
    if (!device.caps().sharesWithDirect3d) {
        return nullptr;
    }
    auto impl = std::make_unique<Impl>();
    impl->device = device.device();
    impl->vsync = vsync;
    try {
        impl->openWindow(device, glfwGetWin32Window(window), extent);
        impl->shareFence();
        for (Impl::Picture& p : impl->pictures) {
            impl->sharePicture(device, p, extent);
        }
    } catch (const std::exception& e) {
        FORGE_WARN("no picture through DXGI: {}", e.what());
        return nullptr;
    }
    return std::unique_ptr<DxgiPresent>(new DxgiPresent(std::move(impl)));
}

VkImage DxgiPresent::image(uint32_t i) const { return m_impl->pictures[i].image; }
VkSemaphore DxgiPresent::fence() const { return m_impl->semaphore; }
uint64_t DxgiPresent::freeAt(uint32_t i) const { return m_impl->pictures[i].freeAt; }
uint64_t DxgiPresent::drawnAt() { return ++m_impl->value; }

uint32_t DxgiPresent::acquire() {
    if (m_impl->ready != nullptr) { // (a second: a window nobody sees must not stop the game)
        WaitForSingleObjectEx(m_impl->ready, 1000, TRUE);
    }
    const uint32_t i = m_impl->next;
    m_impl->next = (i + 1) % kImages;
    return i;
}

bool DxgiPresent::present(uint32_t i) {
    Impl& m = *m_impl;
    ComPtr<ID3D11Texture2D> window;
    if (FAILED(m.swapchain->GetBuffer(0, IID_PPV_ARGS(&window)))) {
        return false;
    }
    m.context->Wait(m.fence.Get(), m.value); // Vulkan has drawn it
    m.context->CopyResource(window.Get(), m.pictures[i].texture.Get());
    m.context->Signal(m.fence.Get(), ++m.value);
    m.pictures[i].freeAt = m.value;
    // Without vsync the newest picture replaces one that waits: no tearing, as MAILBOX.
    return SUCCEEDED(m.swapchain->Present(m.vsync ? 1 : 0, 0));
}

#else

struct DxgiPresent::Impl {};
DxgiPresent::DxgiPresent(std::unique_ptr<Impl> impl) : m_impl(std::move(impl)) {}
DxgiPresent::~DxgiPresent() = default;
std::unique_ptr<DxgiPresent> DxgiPresent::create(const VulkanDevice&, GLFWwindow*, VkExtent2D,
                                                 bool) {
    return nullptr;
}
VkImage DxgiPresent::image(uint32_t) const { return VK_NULL_HANDLE; }
uint32_t DxgiPresent::acquire() { return 0; }
VkSemaphore DxgiPresent::fence() const { return VK_NULL_HANDLE; }
uint64_t DxgiPresent::freeAt(uint32_t) const { return 0; }
uint64_t DxgiPresent::drawnAt() { return 0; }
bool DxgiPresent::present(uint32_t) { return false; }

#endif

} // namespace forge
