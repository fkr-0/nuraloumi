/* SPDX-License-Identifier: MIT */
/* Actual Wayland wire test. Private surface fields are read for assertions;
 * no listener callbacks are invoked directly. */
#include "surface.c"
#include <assert.h>

static int marker(const char *name, int stage, bool create)
{
    char path[4096];
    const char *runtime = getenv("XDG_RUNTIME_DIR");
    assert(runtime);
    int len = snprintf(path, sizeof(path), "%s/%s-%d", runtime, name, stage);
    assert(len >= 0 && (size_t)len < sizeof(path));
    if (!create) return access(path, F_OK) == 0;
    int fd = open(path, O_WRONLY | O_CREAT | O_EXCL, 0600);
    assert(fd >= 0);
    close(fd);
    return 1;
}
static int scroll_y(struct shell *page)
{
    int y, h, v;
    shell_view(page, &y, &h, &v);
    return y;
}
int main(void)
{
    assert(access("/.dockerenv", F_OK) == 0);
    assert(shell_init() >= 0);
    struct shell *page = shell_new(NULL, NULL, 0);
    assert(page);
    shell_load_html(page, "<html><body><h1>SOIE REAL PAGE</h1><input value='initial' style='width:250px;height:60px'><div style='height:1400px'>Scroll</div></body></html>", "about:blank");
    struct ns_surface *s = ns_surface_open(640, 480);
    assert(s);
    ns_surface_set_shell(s, page, 1);
    uint64_t deadline = now_ms() + 10000;
    int requested = 0, finished = 0;
    while (now_ms() < deadline && finished < 4) {
        int repaint = 0;
        shell_tick(page, &repaint);
        if (repaint) ns_surface_invalidate(s);
        assert(ns_surface_dispatch(s) == 0);
        if (requested == finished && s->touch && ns_surface_commits(s)) {
            if (finished == 3) {
                shell_scroll_to(page, 0);
                assert(scroll_y(page) == 0);
            }
            marker("request", ++requested, true);
        }
        if (requested > finished && marker("sent", requested, false)) {
            /* The compositor flushes all events before publishing the marker.
             * The sync roundtrip dispatches them through the production listeners. */
            assert(wl_display_roundtrip(s->display) >= 0);
            assert(!s->touch_active && s->touch_contacts == 0);
            if (requested == 1) {
                assert(!shell_field(page) && scroll_y(page) == 0);
                puts("wire_touch_cancel_no_focus=PASS");
            } else if (requested == 2) {
                assert(shell_field(page) && !strcmp(shell_field(page), "initial"));
                puts("wire_touch_tap_focus=PASS");
            } else {
                assert(scroll_y(page) == 80);
                puts(requested == 3 ? "wire_touch_drag_scroll=PASS" :
                     "wire_touch_drag_cancel=PASS");
            }
            fflush(stdout);
            finished = requested;
        }
        struct pollfd p = {.fd = ns_surface_fd(s), .events = POLLIN};
        poll(&p, 1, 20);
    }
    assert(finished == 4);
    ns_surface_set_shell(s, NULL, 1);
    ns_surface_close(s);
    shell_free(page);
    return 0;
}
