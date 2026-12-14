/* SPDX-License-Identifier: MIT */
#ifndef NURABROWSER_NAV_STARTUP_H
#define NURABROWSER_NAV_STARTUP_H
#include <nurabrowser/contract.h>

/* Engine-only entry: exactly one initial load (explicit URL, restored
 * committed URL, then blank). NULL means no explicit URL. */
void nurabrowser_nav_attach_initial(NuraBrowserContext *ctx, const char *explicit_url);
gboolean nurabrowser_nav_active_load_succeeded(NuraBrowserContext *ctx);
gboolean nurabrowser_nav_initial_load_succeeded(NuraBrowserContext *ctx);
void nurabrowser_nav_view_terminated(NuraBrowserContext *ctx, WebKitWebView *view);
#endif
