#include <gst/gst.h>
#include <cstdint>
#include <cstdio>
#include <cstdlib>

#ifdef NURA_REQUIRE_ARMV7
#if !defined(__arm__) || defined(__aarch64__)
#error Expected 32-bit ARM target
#endif
static_assert(sizeof(void*) == 4 && sizeof(gint) == 4);
#endif

#include "helper.inc"

static void require(bool condition)
{
    if (!condition)
        std::abort();
}

static void check(uint64_t width, uint64_t height, bool accepted, bool present)
{
    GstCaps* caps = gst_caps_new_empty_simple("video/x-h264");
    require(setVideoDecoderDimensions(caps, width, height) == accepted);
    const GstStructure* structure = gst_caps_get_structure(caps, 0);
    if (present) {
        gint actualWidth = 0, actualHeight = 0;
        require(gst_structure_get_int(structure, "width", &actualWidth));
        require(gst_structure_get_int(structure, "height", &actualHeight));
        require(actualWidth == static_cast<gint>(width) && actualHeight == static_cast<gint>(height));
    } else {
        require(!gst_structure_has_field(structure, "width"));
        require(!gst_structure_has_field(structure, "height"));
    }
    gst_caps_unref(caps);
}

int main()
{
    gst_init(nullptr, nullptr);
    check(1280, 720, true, true);
    check(1920, 1080, true, true);
    check(G_MAXINT, G_MAXINT, true, true);
    check(0, 0, true, false);
    check(0, 720, true, false);
    check(static_cast<uint64_t>(G_MAXINT) + 1, 720, false, false);
    check(1280, static_cast<uint64_t>(G_MAXINT) + 1, false, false);
    std::printf("WEBCODECS_TYPED_CAPS_PASS pointer_bits=%zu\n", sizeof(void*) * 8);
}
