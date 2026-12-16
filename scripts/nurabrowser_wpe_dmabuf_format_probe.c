/* Private WPE buffer preference experiment. Never load into production.
 * Observe actual WPE buffer-format negotiation; opt-in 'argb' prefers the
 * AR24 format already advertised/known working on this Grate/Sway display.
 * This hook changes only WebKit's preferred-format query, not the allocated
 * buffer's reported format or bytes; therefore a mismatched allocation fails
 * honestly instead of mislabeling the DMA-BUF.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <linux/dma-buf.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define DRM_AR24 UINT32_C(0x34325241)
#define DRM_XR24 UINT32_C(0x34325258)

uint32_t wpe_buffer_formats_get_format_fourcc(void *formats,
                                               unsigned group,
                                               unsigned format)
{
    typedef uint32_t (*get_fn)(void *, unsigned, unsigned);
    static get_fn original;
    if (!original) {
        original = (get_fn)dlsym(RTLD_NEXT,
                                "wpe_buffer_formats_get_format_fourcc");
    }
    if (!original) return 0;
    uint32_t actual = original(formats, group, format);
    const char *mode = getenv("NURA_FORMAT_TEST_MODE");
    uint32_t returned = actual;
    if (mode && ((strcmp(mode, "argb") == 0 && actual == DRM_XR24) ||
                 (strcmp(mode, "argb_only") == 0 && actual != DRM_AR24))) {
        returned = DRM_AR24;
    }
    const char *path = getenv("NURA_FORMAT_TEST_LOG");
    if (path && *path) {
        struct timespec t;
        clock_gettime(CLOCK_MONOTONIC, &t);
        FILE *f = fopen(path, "a");
        if (f) {
            fprintf(f, "{\"event\":\"wpe_preferred_format\",\"pid\":%ld,\"monotonic_ns\":%lld,\"group\":%u,\"index\":%u,\"actual\":%u,\"returned\":%u,\"mode\":\"%s\"}\n",
                    (long)getpid(), (long long)t.tv_sec * 1000000000LL + t.tv_nsec,
                    group, format, actual, returned, mode ? mode : "log");
            fclose(f);
        }
    }
    return returned;
}

/* Observe the exact exported DMA-BUF before the UI process commits it to
 * Wayland. This is read-only; refuse unsafe/out-of-range CPU mappings.
 * A successful readback is stronger than a guessed EGL swap, but a failed
 * mmap/fence/sync is UNKNOWN, not evidence of black source pixels.
 */
int wpe_buffer_dma_buf_get_fd(void *buffer, unsigned plane)
{
    typedef int (*fd_fn)(void *, unsigned);
    typedef unsigned (*size_fn)(void *);
    typedef unsigned (*stride_fn)(void *, unsigned);
    typedef int (*fence_fn)(void *);
    static fd_fn original;
    static size_fn width_fn, height_fn;
    static stride_fn stride_getter;
    static fence_fn fence_getter;
    static unsigned observations;
    if (!original) original = (fd_fn)dlsym(RTLD_NEXT, "wpe_buffer_dma_buf_get_fd");
    if (!original) return -1;
    int fd = original(buffer, plane);
    int saved_errno = errno;
    const char *path = getenv("NURA_DMABUF_READBACK_LOG");
    if (fd < 0 || plane || !path || !*path ||
        __sync_fetch_and_add(&observations, 1) >= 12) {
        errno = saved_errno;
        return fd;
    }
    if (!width_fn) width_fn = (size_fn)dlsym(RTLD_NEXT, "wpe_buffer_get_width");
    if (!height_fn) height_fn = (size_fn)dlsym(RTLD_NEXT, "wpe_buffer_get_height");
    if (!stride_getter) stride_getter = (stride_fn)dlsym(RTLD_NEXT, "wpe_buffer_dma_buf_get_stride");
    if (!fence_getter) fence_getter = (fence_fn)dlsym(RTLD_NEXT, "wpe_buffer_get_rendering_fence");
    if (!width_fn || !height_fn || !stride_getter) {
        errno = saved_errno;
        return fd;
    }
    unsigned width = width_fn(buffer);
    unsigned height = height_fn(buffer);
    unsigned stride = stride_getter(buffer, plane);
    struct stat st = {0};
    int stat_rc = fstat(fd, &st);
    int fence_state = -2;
    if (fence_getter) {
        int fence = fence_getter(buffer);
        if (fence >= 0) {
            struct pollfd p = {.fd = fence, .events = POLLIN};
            fence_state = poll(&p, 1, 250);
        } else fence_state = -1;
    }
    int sync_rc = -2;
    int map_errno = 0;
    int nonblack = -1;
    int delayed_nonblack = -1;
    uint32_t delayed_hash = UINT32_C(2166136261);
    uint32_t hash = UINT32_C(2166136261);
    if (stat_rc == 0 && width >= 64 && width <= 4096 &&
        height >= 64 && height <= 4096 &&
        stride >= width * 4 && stride <= 16384 &&
        st.st_size >= 0 && (uint64_t)st.st_size >= (uint64_t)stride * height) {
        struct dma_buf_sync sync = {.flags = DMA_BUF_SYNC_START | DMA_BUF_SYNC_READ};
        sync_rc = ioctl(fd, DMA_BUF_IOCTL_SYNC, &sync);
        void *mapping = mmap(NULL, (size_t)stride * height, PROT_READ, MAP_SHARED, fd, 0);
        if (mapping != MAP_FAILED) {
            nonblack = 0;
            const unsigned char *data = mapping;
            unsigned x0 = (width - 64) / 2;
            unsigned y0 = (height - 64) / 2;
            for (unsigned y = 0; y < 64; ++y) {
                const unsigned char *row = data + (size_t)(y0 + y) * stride + x0 * 4;
                for (unsigned x = 0; x < 64; ++x) {
                    const unsigned char *pixel = row + x * 4;
                    nonblack += (pixel[0] | pixel[1] | pixel[2]) != 0;
                    for (unsigned c = 0; c < 3; ++c)
                        hash = (hash ^ pixel[c]) * UINT32_C(16777619);
                }
            }
            munmap(mapping, (size_t)stride * height);
        } else map_errno = errno;
        if (sync_rc == 0) {
            sync.flags = DMA_BUF_SYNC_END | DMA_BUF_SYNC_READ;
            ioctl(fd, DMA_BUF_IOCTL_SYNC, &sync);
        }
        /* Optional bounded delay before buffer submission. If bytes only
         * become visible later, that implicates producer synchronization.
         * Logging a delayed result never substitutes for a real fence. */
        const char *delay_mode = getenv("NURA_DMABUF_DELAY_MS");
        if (delay_mode && strcmp(delay_mode, "750") == 0 &&
            __atomic_load_n(&observations, __ATOMIC_RELAXED) <= 3) {
            struct timespec delay = {.tv_sec = 0, .tv_nsec = 750000000L};
            nanosleep(&delay, NULL);
            sync.flags = DMA_BUF_SYNC_START | DMA_BUF_SYNC_READ;
            int delayed_sync = ioctl(fd, DMA_BUF_IOCTL_SYNC, &sync);
            void *later = mmap(NULL, (size_t)stride * height, PROT_READ, MAP_SHARED, fd, 0);
            if (later != MAP_FAILED) {
                delayed_nonblack = 0;
                const unsigned char *data = later;
                unsigned x0 = (width - 64) / 2;
                unsigned y0 = (height - 64) / 2;
                for (unsigned y = 0; y < 64; ++y) {
                    const unsigned char *row = data + (size_t)(y0 + y) * stride + x0 * 4;
                    for (unsigned x = 0; x < 64; ++x) {
                        const unsigned char *pixel = row + x * 4;
                        delayed_nonblack += (pixel[0] | pixel[1] | pixel[2]) != 0;
                        for (unsigned c = 0; c < 3; ++c)
                            delayed_hash = (delayed_hash ^ pixel[c]) * UINT32_C(16777619);
                    }
                }
                munmap(later, (size_t)stride * height);
            }
            if (delayed_sync == 0) {
                sync.flags = DMA_BUF_SYNC_END | DMA_BUF_SYNC_READ;
                ioctl(fd, DMA_BUF_IOCTL_SYNC, &sync);
            }
        }
    }
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    FILE *f = fopen(path, "a");
    if (f) {
        fprintf(f, "{\"event\":\"wpe_exported_dmabuf\",\"pid\":%ld,\"monotonic_ns\":%lld,\"fd\":%d,\"st_size\":%lld,\"width\":%u,\"height\":%u,\"stride\":%u,\"fence_poll\":%d,\"sync_rc\":%d,\"map_errno\":%d,\"nonblack\":%d,\"fnv32\":\"%08x\",\"delayed_nonblack\":%d,\"delayed_fnv32\":\"%08x\"}\n",
                (long)getpid(), (long long)t.tv_sec * 1000000000LL + t.tv_nsec,
                fd, (long long)(stat_rc ? -1 : st.st_size), width, height, stride,
                fence_state, sync_rc, map_errno, nonblack, hash,
                delayed_nonblack, delayed_hash);
        fclose(f);
    }
    errno = saved_errno;
    return fd;
}
