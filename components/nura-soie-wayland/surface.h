/* SPDX-License-Identifier: MIT */
#ifndef NURA_SOIE_SURFACE_H
#define NURA_SOIE_SURFACE_H
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
struct shell;
struct ns_surface;

/* The control adapter owns all shell objects, shell_init/route/tick, navigation
 * and IPC. The surface owns the Wayland connection and page-only presentation.
 * All calls must be on the shell thread. No browser toolbar is drawn here. */
struct ns_surface *ns_surface_open(int width, int height);
void ns_surface_close(struct ns_surface *s);
int ns_surface_fd(const struct ns_surface *s);
/* Bound the caller's poll timeout by this value (unless -1) to service
 * asynchronous clipboard pipes and held-key repeat; dispatch even after a timeout. */
int ns_surface_timeout_ms(const struct ns_surface *s);
/* Nonblocking read/dispatch; call on fd readiness and after other events.
 * Returns -1 on disconnect/error, 1 on compositor close, 0 otherwise. */
int ns_surface_dispatch(struct ns_surface *s);
/* Caller retains shell ownership; detach before freeing it. logical_zoom is
 * CSS zoom independent of Wayland output scale. NULL detaches the view. */
void ns_surface_set_shell(struct ns_surface *s, struct shell *page, float logical_zoom);
void ns_surface_title(struct ns_surface *s, const char *title);
/* Coalesced redraw; call when shell_tick reports repaint. */
void ns_surface_invalidate(struct ns_surface *s);
uint64_t ns_surface_commits(const struct ns_surface *s);
void ns_surface_size(const struct ns_surface *s,int *w,int *h,int *scale);
size_t ns_surface_buffer_bytes(const struct ns_surface *s);
#endif
