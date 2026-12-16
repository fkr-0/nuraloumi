/* SPDX-License-Identifier: MIT */
/* Test-only: run solely in the disposable headless compositor. */
#define _POSIX_C_SOURCE 200809L
#include <wayland-client.h>
#include "wlr-pointer-client.h"
#include <linux/input-event-codes.h>
#include <string.h>
#include <time.h>
static struct zwlr_virtual_pointer_manager_v1 *manager;
static void global(void *data,struct wl_registry *r,uint32_t name,const char *iface,uint32_t version)
{
    (void)data;(void)version;
    if (!strcmp(iface,zwlr_virtual_pointer_manager_v1_interface.name))
        manager=wl_registry_bind(r,name,&zwlr_virtual_pointer_manager_v1_interface,1);
}
static void removed(void *data,struct wl_registry *r,uint32_t name)
{(void)data;(void)r;(void)name;}
static const struct wl_registry_listener listener={.global=global,.global_remove=removed};
static void settle(void) { struct timespec t={.tv_nsec=350000000};nanosleep(&t,NULL); }
int main(int argc,char **argv)
{
    struct wl_display *d=wl_display_connect(NULL);
    if(!d)return 1;
    struct wl_registry *r=wl_display_get_registry(d);
    wl_registry_add_listener(r,&listener,NULL);
    if(wl_display_roundtrip(d)<0 || !manager)return 2;
    struct zwlr_virtual_pointer_v1 *p=zwlr_virtual_pointer_manager_v1_create_virtual_pointer(manager,NULL);
    if(wl_display_roundtrip(d)<0)return 3;
    /* Allow the page client to observe the new seat capability and bind
       wl_pointer before delivering motion and button events. */
    settle();
    zwlr_virtual_pointer_v1_motion_absolute(p,1,130,160,800,600);
    zwlr_virtual_pointer_v1_frame(p);
    if(wl_display_roundtrip(d)<0)return 4;
    settle();
    if (argc>1 && !strcmp(argv[1],"cursor")) {
        struct timespec hold={.tv_sec=3};nanosleep(&hold,NULL);
        goto done;
    }
    if (argc>1 && !strcmp(argv[1],"scroll")) {
        zwlr_virtual_pointer_v1_axis(p,2,WL_POINTER_AXIS_VERTICAL_SCROLL,wl_fixed_from_int(80));
        zwlr_virtual_pointer_v1_frame(p);
        if(wl_display_roundtrip(d)<0)return 5;
        settle();
        goto done;
    }
    zwlr_virtual_pointer_v1_button(p,2,BTN_LEFT,WL_POINTER_BUTTON_STATE_PRESSED);
    zwlr_virtual_pointer_v1_frame(p);
    zwlr_virtual_pointer_v1_button(p,3,BTN_LEFT,WL_POINTER_BUTTON_STATE_RELEASED);
    zwlr_virtual_pointer_v1_frame(p);
    if(wl_display_roundtrip(d)<0)return 5;
    settle();
done:
    zwlr_virtual_pointer_v1_destroy(p);
    zwlr_virtual_pointer_manager_v1_destroy(manager);
    wl_registry_destroy(r);wl_display_disconnect(d);
    return 0;
}
