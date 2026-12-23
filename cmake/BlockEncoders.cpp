// cmake/BlockEncoders.cpp - the vendored block encoders, compiled once (see
// Dependencies.cmake). MSVC cannot add /O2 to a Debug build (it clashes with
// /RTC1), so optimization is switched on from inside.
#if defined(_MSC_VER)
#pragma runtime_checks("", off)
#pragma optimize("gt", on)
#endif

#include <bc7enc.cpp>

#define STB_DXT_IMPLEMENTATION
#include <stb_dxt.h>
