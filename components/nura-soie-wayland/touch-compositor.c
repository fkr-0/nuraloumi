/* SPDX-License-Identifier: MIT */
/* Test-only one-surface wlroots compositor. No input devices or output
 * backend: events originate in the compositor's own synthetic touch seat. */
#define _POSIX_C_SOURCE 200809L
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
#include <wayland-server-core.h>
#include <wayland-server-protocol.h>
#include <wlr/render/pixman.h>
#include <wlr/render/wlr_renderer.h>
#include <wlr/types/wlr_compositor.h>
#include <wlr/types/wlr_seat.h>
#include <wlr/types/wlr_xdg_shell.h>

static struct wl_display *display;
static struct wlr_seat *seat;
static struct wlr_xdg_toplevel *top;
static struct wl_event_source *timer;
static struct wl_listener new_top, commit, destroyed;
static int stage, failed;
static const char *runtime;

static void stop_failure(void)
{
    failed = 1;
    wl_display_terminate(display);
}
static void on_destroy(struct wl_listener *listener, void *data)
{
    (void)listener; (void)data;
    wl_list_remove(&commit.link);
    wl_list_remove(&destroyed.link);
    top = NULL;
    if (stage != 4) failed = 1;
    wl_display_terminate(display);
}
static void on_commit(struct wl_listener *listener, void *data)
{
    (void)listener; (void)data;
    if (top->base->initial_commit)
        wlr_xdg_toplevel_set_size(top, 640, 480);
}
static void on_new_top(struct wl_listener *listener, void *data)
{
    (void)listener;
    if (top) { stop_failure(); return; }
    top = data;
    commit.notify = on_commit;
    wl_signal_add(&top->base->surface->events.commit, &commit);
    destroyed.notify = on_destroy;
    wl_signal_add(&top->events.destroy, &destroyed);
}
static int marker(char *path, size_t size, const char *name, int n)
{
    int len = snprintf(path, size, "%s/%s-%d", runtime, name, n);
    return len >= 0 && (size_t)len < size;
}
static uint32_t timestamp(struct timespec *ts)
{
    clock_gettime(CLOCK_MONOTONIC, ts);
    return (uint32_t)((uint64_t)ts->tv_sec * 1000 + ts->tv_nsec / 1000000);
}
static int tick(void *data)
{
    (void)data;
    struct timespec ts;
    uint32_t now = timestamp(&ts);
    if (!top || !top->base->surface->mapped) goto again;
    struct wlr_surface *surface = top->base->surface;
    wlr_surface_send_frame_done(surface, &ts);
    if (stage >= 4) goto again;
    char path[4096];
    if (!marker(path, sizeof(path), "request", stage + 1)) goto fail;
    if (access(path, F_OK)) goto again;

    struct wlr_seat_client *client = wlr_seat_client_for_wl_client(
        seat, wl_resource_get_client(surface->resource));
    if (!client) goto fail;
    int n = stage + 1;
    int y = n <= 2 ? 110 : 300;
    if (!wlr_seat_touch_notify_down(seat, surface, now, n, 80, y)) goto fail;
    wlr_seat_touch_notify_frame(seat);
    if (n >= 3) {
        wlr_seat_touch_notify_motion(seat, now + 1, n, 80, 296);
        wlr_seat_touch_notify_frame(seat);
        wlr_seat_touch_notify_motion(seat, now + 2, n, 80, 220);
        wlr_seat_touch_notify_frame(seat);
    }
    if (n == 1 || n == 4) {
        wlr_seat_touch_notify_cancel(seat, client);
    } else {
        wlr_seat_touch_notify_up(seat, now + 3, n);
        wlr_seat_touch_notify_frame(seat);
    }
    if (wlr_seat_touch_num_points(seat)) goto fail;
    wl_display_flush_clients(display);
    if (!marker(path, sizeof(path), "sent", n)) goto fail;
    int fd = open(path, O_WRONLY | O_CREAT | O_EXCL, 0600);
    if (fd < 0) goto fail;
    close(fd);
    stage = n;
    printf("compositor_touch_stage=%d dispatched=%s\n", n,
           n == 1 ? "cancel" : n == 2 ? "tap" : n == 3 ? "drag" : "drag-cancel");
    fflush(stdout);
again:
    wl_event_source_timer_update(timer, 20);
    return 0;
fail:
    stop_failure();
    return 0;
}
int main(void)
{
    if (access("/.dockerenv", F_OK)) return 2;
    runtime = getenv("XDG_RUNTIME_DIR");
    if (!runtime) return 2;
    display = wl_display_create();
    if (!display) return 3;
    struct wlr_renderer *renderer = wlr_pixman_renderer_create();
    if (!renderer || !wlr_renderer_init_wl_shm(renderer, display) ||
        !wlr_compositor_create(display, 6, renderer)) return 3;
    struct wlr_xdg_shell *shell = wlr_xdg_shell_create(display, 6);
    seat = wlr_seat_create(display, "touch-fixture");
    if (!shell || !seat) return 3;
    wlr_seat_set_capabilities(seat, WL_SEAT_CAPABILITY_TOUCH);
    new_top.notify = on_new_top;
    wl_signal_add(&shell->events.new_toplevel, &new_top);
    if (wl_display_add_socket(display, "wayland-touch-smoke")) return 4;
    timer = wl_event_loop_add_timer(wl_display_get_event_loop(display), tick, NULL);
    if (!timer) return 4;
    wl_event_source_timer_update(timer, 20);
    wl_display_run(display);
    wl_event_source_remove(timer);
    wl_display_destroy_clients(display);
    wl_list_remove(&new_top.link);
    wl_display_destroy(display);
    wlr_renderer_destroy(renderer);
    return failed || stage != 4;
}
