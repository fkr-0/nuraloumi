/* SPDX-License-Identifier: MIT */
#define _GNU_SOURCE
#include "surface.h"
#include "shell.h"
#include "xdg-shell-client.h"
#include <wayland-client.h>
#include <xkbcommon/xkbcommon.h>
#include <xkbcommon/xkbcommon-compose.h>
#include <linux/input-event-codes.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <signal.h>
#include <pthread.h>
#include <time.h>
#include <unistd.h>

#ifndef NS_COMPOSITOR_VERSION_CAP
#define NS_COMPOSITOR_VERSION_CAP 6
#endif
#define MAX_DIM 4096
#define MAX_SLOT_BYTES (16u * 1024u * 1024u)
#define MAX_KEYMAP (4u * 1024u * 1024u)
#define MAX_CLIPBOARD (256u * 1024u)
#define TEXT_MIME "text/plain;charset=utf-8"

struct offer { struct wl_data_offer *proxy; const char *mime; int rank; };

struct slot {
    struct wl_buffer *buffer;
    void *pixels;
    size_t bytes;
    int w, h;
    bool busy;
};
struct output {
    struct wl_output *proxy;
    uint32_t name;
    int scale;
    bool entered;
};
#define MAX_OUTPUTS 32
struct ns_surface {
    struct wl_display *display;
    struct wl_registry *registry;
    struct wl_compositor *compositor;
    struct wl_shm *shm;
    struct xdg_wm_base *wm;
    struct wl_surface *surface;
    struct output outputs[MAX_OUTPUTS];
    bool preferred_scale_seen;
    struct wl_surface *cursor_surface;
    struct wl_buffer *cursor_buffer;
    struct xdg_surface *xdg;
    struct xdg_toplevel *top;
    struct wl_seat *seat;
    struct wl_pointer *pointer;
    struct wl_keyboard *keyboard;
    struct wl_touch *touch;
    struct wl_data_device_manager *data_manager;
    struct wl_data_device *data_device;
    struct wl_data_source *source;
    struct offer *pending_offer, *selection;
    char *clipboard, *incoming, *outgoing;
    size_t incoming_n, outgoing_n, outgoing_pos;
    int paste_fd, send_fd;
    uint64_t paste_deadline, send_deadline;
    bool want_write;
    struct shell *paste_page;
    uint32_t last_serial;
    struct wl_callback *frame;
    struct xkb_context *xkb;
    struct xkb_keymap *keymap;
    struct xkb_state *keys;
    struct xkb_compose_state *compose;
    struct shell *page;
    struct slot slots[2];
    int width, height, pending_w, pending_h, scale;
    float zoom;
    bool configured, dirty, closed, failed, pointer_down, touch_active, touch_drag;
    int px, py, tx, ty, touch_origin_x, touch_origin_y, touch_id;
    unsigned touch_contacts;
    double wheel;
    uint64_t commits;
    uint32_t repeat_key;
    int repeat_rate, repeat_delay;
    uint64_t repeat_at;
    bool keyboard_focused;
};

static bool geometry(int w, int h, int scale, int *pw, int *ph, size_t *bytes)
{
    if (w < 1 || h < 1 || scale < 1 || scale > 4 ||
        w > MAX_DIM / scale || h > MAX_DIM / scale)
        return false;
    *pw = w * scale; *ph = h * scale;
    *bytes = (size_t)*pw * (size_t)*ph * 4;
    return *bytes <= MAX_SLOT_BYTES;
}

static void slot_drop(struct slot *b)
{
    if (b->buffer) wl_buffer_destroy(b->buffer);
    if (b->pixels) munmap(b->pixels, b->bytes);
    memset(b, 0, sizeof(*b));
}
static void released(void *data, struct wl_buffer *buffer)
{
    (void)buffer;
    ((struct slot *)data)->busy = false;
}
static const struct wl_buffer_listener buffer_listener = {.release = released};

static bool slot_make(struct ns_surface *s, struct slot *b, int w, int h, size_t bytes)
{
    if (b->busy) return false;
    if (b->buffer && b->w == w && b->h == h) return true;
    slot_drop(b);
    int fd = memfd_create("nura-soie-page", MFD_CLOEXEC);
    if (fd < 0) return false;
    if (ftruncate(fd, (off_t)bytes) < 0) { close(fd); return false; }
    void *pixels = mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (pixels == MAP_FAILED) { close(fd); return false; }
    struct wl_shm_pool *pool = wl_shm_create_pool(s->shm, fd, (int32_t)bytes);
    close(fd);
    if (!pool) { munmap(pixels, bytes); return false; }
    b->buffer = wl_shm_pool_create_buffer(pool, 0, w, h, w * 4, WL_SHM_FORMAT_XRGB8888);
    wl_shm_pool_destroy(pool);
    if (!b->buffer) { munmap(pixels, bytes); return false; }
    b->pixels = pixels; b->bytes = bytes; b->w = w; b->h = h;
    wl_buffer_add_listener(b->buffer, &buffer_listener, b);
    return true;
}

static void frame_done(void *data, struct wl_callback *cb, uint32_t time)
{
    (void)time;
    struct ns_surface *s = data;
    wl_callback_destroy(cb);
    s->frame = NULL;
}
static const struct wl_callback_listener frame_listener = {.done = frame_done};

static void resize_page(struct ns_surface *s)
{
    if (!s->page) return;
    shell_bgra(s->page, 1);
    float z = s->zoom * s->scale;
    shell_zoom(s->page, z > 10.f ? 10.f : z);
    shell_resize(s->page, s->width * s->scale, s->height * s->scale);
}

static void present(struct ns_surface *s)
{
    if (!s->dirty || !s->configured || s->frame || s->closed || s->failed) return;
    int w, h; size_t bytes;
    if (!geometry(s->width, s->height, s->scale, &w, &h, &bytes)) {
        s->failed = true; return;
    }
    struct slot *b = !s->slots[0].busy ? &s->slots[0] :
        !s->slots[1].busy ? &s->slots[1] : NULL;
    if (!b) return;
    if (!slot_make(s, b, w, h, bytes)) { s->failed = true; return; }
    if (s->page) shell_paint(s->page, b->pixels, w * 4);
    else memset(b->pixels, 0xff, bytes);
    wl_surface_set_buffer_scale(s->surface, s->scale);
    wl_surface_attach(s->surface, b->buffer, 0, 0);
    /* Correct conservative damage: each free slot is repainted entirely.
     * Never assume its contents equal the preceding committed buffer. */
    wl_surface_damage_buffer(s->surface, 0, 0, w, h);
    s->frame = wl_surface_frame(s->surface);
    if (!s->frame) { s->failed = true; return; }
    wl_callback_add_listener(s->frame, &frame_listener, s);
    wl_surface_commit(s->surface);
    b->busy = true; s->dirty = false; s->commits++;
}

static void ping(void *data, struct xdg_wm_base *wm, uint32_t serial)
{ (void)data; xdg_wm_base_pong(wm, serial); }
static const struct xdg_wm_base_listener wm_listener = {.ping = ping};
static void top_configure(void *data, struct xdg_toplevel *top, int32_t w, int32_t h,
                          struct wl_array *states)
{
    (void)top; (void)states;
    struct ns_surface *s = data;
    s->pending_w = w > 0 ? w : s->width;
    s->pending_h = h > 0 ? h : s->height;
}
static void top_close(void *data, struct xdg_toplevel *top)
{ (void)top; ((struct ns_surface *)data)->closed = true; }
static const struct xdg_toplevel_listener top_listener = {
    .configure = top_configure, .close = top_close
};
static void configured(void *data, struct xdg_surface *xdg, uint32_t serial)
{
    struct ns_surface *s = data;
    xdg_surface_ack_configure(xdg, serial);
    int w, h; size_t bytes;
    if (!geometry(s->pending_w, s->pending_h, s->scale, &w, &h, &bytes)) {
        s->failed = true; return;
    }
    if (!s->configured || s->width != s->pending_w || s->height != s->pending_h) {
        s->width = s->pending_w; s->height = s->pending_h;
        resize_page(s); s->dirty = true;
    }
    s->configured = true;
}
static const struct xdg_surface_listener xdg_listener = {.configure = configured};

static void apply_scale(struct ns_surface *s, int scale)
{
    int w,h; size_t bytes;
    if (scale==s->scale) return;
    if (!geometry(s->width,s->height,scale,&w,&h,&bytes)) {
        s->failed=true; return;
    }
    /* Coordinates of in-flight gestures belong to the previous buffer. */
    if (s->pointer_down && s->page) shell_release(s->page,s->px,s->py,0);
    s->pointer_down=false;s->touch_active=false;s->wheel=0;
    s->px=s->px/s->scale*scale;s->py=s->py/s->scale*scale;
    s->scale=scale; resize_page(s); s->dirty=true;
}
static void legacy_scale(struct ns_surface *s)
{
    if (s->preferred_scale_seen) return;
    int scale=1;
    for (size_t i=0;i<MAX_OUTPUTS;i++)
        if (s->outputs[i].entered && s->outputs[i].scale>scale)
            scale=s->outputs[i].scale;
    apply_scale(s,scale);
}
static void output_membership(struct ns_surface *s,struct wl_output *out,bool entered)
{
    for (size_t i=0;i<MAX_OUTPUTS;i++)
        if (s->outputs[i].proxy==out) {
            s->outputs[i].entered=entered; legacy_scale(s); return;
        }
}
static void output_enter(void *data, struct wl_surface *surface, struct wl_output *out)
{ (void)surface; output_membership(data,out,true); }
static void output_leave(void *data, struct wl_surface *surface, struct wl_output *out)
{ (void)surface; output_membership(data,out,false); }
static void out_geometry(void *d,struct wl_output *o,int32_t x,int32_t y,int32_t pw,int32_t ph,int32_t sub,const char *make,const char *model,int32_t tr)
{ (void)d;(void)o;(void)x;(void)y;(void)pw;(void)ph;(void)sub;(void)make;(void)model;(void)tr; }
static void out_mode(void *d,struct wl_output *o,uint32_t flags,int32_t w,int32_t h,int32_t refresh)
{ (void)d;(void)o;(void)flags;(void)w;(void)h;(void)refresh; }
static void out_done(void *d,struct wl_output *o)
{ (void)o;legacy_scale(d); }
static void out_scale(void *d,struct wl_output *o,int32_t scale)
{
    struct ns_surface *s=d;
    for (size_t i=0;i<MAX_OUTPUTS;i++)
        if (s->outputs[i].proxy==o) s->outputs[i].scale=scale>0?scale:1;
}
static const struct wl_output_listener output_listener={
    .geometry=out_geometry,.mode=out_mode,.done=out_done,.scale=out_scale
};
#ifdef WL_SURFACE_PREFERRED_BUFFER_SCALE_SINCE_VERSION
static void preferred_scale(void *data, struct wl_surface *surface, int32_t scale)
{
    (void)surface;
    struct ns_surface *s = data;
    s->preferred_scale_seen=true;
    apply_scale(s,scale);
}
static void preferred_transform(void *data, struct wl_surface *surface, uint32_t transform)
{ (void)data; (void)surface; (void)transform; }
#endif
static const struct wl_surface_listener surface_listener = {
    .enter = output_enter, .leave = output_leave,
#ifdef WL_SURFACE_PREFERRED_BUFFER_SCALE_SINCE_VERSION
    .preferred_buffer_scale = preferred_scale, .preferred_buffer_transform = preferred_transform,
#endif
};

/* Clipboard I/O must never block the Wayland/shell event loop.  A transfer
 * is bounded and owned by this surface, and paste is tied to the current
 * page so a tab change cannot redirect it. */
static uint64_t now_ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC,&t);
    return (uint64_t)t.tv_sec*1000u+(uint64_t)t.tv_nsec/1000000u;
}
static void paste_abort(struct ns_surface *s)
{
    if (s->paste_fd>=0) close(s->paste_fd);
    s->paste_fd=-1; free(s->incoming); s->incoming=NULL;
    s->incoming_n=0; s->paste_page=NULL;
}
static void send_abort(struct ns_surface *s)
{
    if (s->send_fd>=0) close(s->send_fd);
    s->send_fd=-1; free(s->outgoing); s->outgoing=NULL;
    s->outgoing_n=s->outgoing_pos=0;
}
static void offer_drop(struct offer *o)
{
    if (!o) return;
    wl_data_offer_destroy(o->proxy); free(o);
}
static void offer_mime(void *data,struct wl_data_offer *proxy,const char *mime)
{
    (void)proxy; struct offer *o=data;
    int rank=!strcmp(mime,TEXT_MIME)?3:!strcmp(mime,"UTF8_STRING")?2:
        !strcmp(mime,"text/plain")?1:0;
    if (rank>o->rank) {
        o->rank=rank;
        o->mime=rank==3?TEXT_MIME:rank==2?"UTF8_STRING":"text/plain";
    }
}
static const struct wl_data_offer_listener offer_listener={.offer=offer_mime};
static void dd_offer(void *data,struct wl_data_device *d,struct wl_data_offer *proxy)
{
    (void)d;struct ns_surface *s=data;
    offer_drop(s->pending_offer); s->pending_offer=calloc(1,sizeof(struct offer));
    if (!s->pending_offer) {wl_data_offer_destroy(proxy);return;}
    s->pending_offer->proxy=proxy;
    wl_data_offer_add_listener(proxy,&offer_listener,s->pending_offer);
}
static void dd_enter(void *data,struct wl_data_device *d,uint32_t serial,
                     struct wl_surface *surface,wl_fixed_t x,wl_fixed_t y,
                     struct wl_data_offer *o)
{
    (void)d;(void)serial;(void)surface;(void)x;(void)y;
    struct ns_surface *s=data;
    /* Drag and drop is intentionally unsupported. */
    if (s->pending_offer && s->pending_offer->proxy==o) {
        offer_drop(s->pending_offer);s->pending_offer=NULL;
    }
}
static void dd_noop(void *data,struct wl_data_device *d) {(void)data;(void)d;}
static void dd_motion(void *data,struct wl_data_device *d,uint32_t time,wl_fixed_t x,wl_fixed_t y)
{(void)data;(void)d;(void)time;(void)x;(void)y;}
static void dd_selection(void *data,struct wl_data_device *d,struct wl_data_offer *o)
{
    (void)d;struct ns_surface *s=data;
    if (s->selection && s->selection->proxy==o) return;
    paste_abort(s);
    offer_drop(s->selection);s->selection=NULL;
    if (s->pending_offer && s->pending_offer->proxy==o) {
        s->selection=s->pending_offer;s->pending_offer=NULL;
    }
}
static const struct wl_data_device_listener dd_listener={
    .data_offer=dd_offer,.enter=dd_enter,.leave=dd_noop,.motion=dd_motion,
    .drop=dd_noop,.selection=dd_selection
};
static void source_target(void *data,struct wl_data_source *source,const char *mime)
{(void)data;(void)source;(void)mime;}
static void source_send(void *data,struct wl_data_source *source,const char *mime,int32_t fd)
{
    struct ns_surface *s=data;
    if (source!=s->source || !s->clipboard || s->send_fd>=0 ||
        (strcmp(mime,TEXT_MIME) && strcmp(mime,"text/plain") && strcmp(mime,"UTF8_STRING"))) {
        close(fd);return;
    }
    int flags=fcntl(fd,F_GETFL);
    if (flags<0 || fcntl(fd,F_SETFL,flags|O_NONBLOCK)<0) {close(fd);return;}
    s->outgoing=strdup(s->clipboard);
    if (!s->outgoing) {close(fd);return;}
    s->outgoing_n=strlen(s->outgoing);s->outgoing_pos=0;s->send_fd=fd;
    s->send_deadline=now_ms()+3000;
}
static void source_cancelled(void *data,struct wl_data_source *source)
{
    struct ns_surface *s=data;
    if (s->source==source) {s->source=NULL;free(s->clipboard);s->clipboard=NULL;send_abort(s);}
    wl_data_source_destroy(source);
}
static const struct wl_data_source_listener source_listener={
    .target=source_target,.send=source_send,.cancelled=source_cancelled
};
static bool copy_text(struct ns_surface *s,char *text)
{
    if (!text) return false;
    if (!s->data_device || !s->last_serial || strnlen(text,MAX_CLIPBOARD+1)>MAX_CLIPBOARD) {
        free(text);return false;
    }
    struct wl_data_source *source=wl_data_device_manager_create_data_source(s->data_manager);
    if (!source) {free(text);return false;}
    if (s->source) wl_data_source_destroy(s->source);
    send_abort(s);
    free(s->clipboard);s->clipboard=text;s->source=source;
    wl_data_source_add_listener(source,&source_listener,s);
    wl_data_source_offer(source,TEXT_MIME);
    wl_data_source_offer(source,"UTF8_STRING");
    wl_data_source_offer(source,"text/plain");
    wl_data_device_set_selection(s->data_device,source,s->last_serial);
    return true;
}
static void paste_text(struct ns_surface *s)
{
    if (!s->page || s->paste_fd>=0) return;
    if (s->source && s->clipboard) {shell_paste(s->page,s->clipboard);s->dirty=true;return;}
    if (!s->selection || !s->selection->mime) return;
    int p[2];
    if (pipe2(p,O_CLOEXEC)<0) return;
    int flags=fcntl(p[0],F_GETFL);
    if (flags<0 || fcntl(p[0],F_SETFL,flags|O_NONBLOCK)<0) {
        close(p[0]);close(p[1]);return;
    }
    s->incoming=malloc(MAX_CLIPBOARD+1);
    if (!s->incoming) {close(p[0]);close(p[1]);return;}
    s->paste_fd=p[0];s->paste_page=s->page;s->incoming_n=0;
    s->paste_deadline=now_ms()+3000;
    wl_data_offer_receive(s->selection->proxy,s->selection->mime,p[1]);close(p[1]);
}
static ssize_t write_pipe(int fd,const char *data,size_t size)
{
    /* A cancelled consumer must not kill the browser with SIGPIPE. */
    sigset_t set,old,pending;sigemptyset(&set);sigaddset(&set,SIGPIPE);
    if (pthread_sigmask(SIG_BLOCK,&set,&old)) {errno=EIO;return -1;}
    sigpending(&pending);bool was_pending=sigismember(&pending,SIGPIPE)==1;
    ssize_t n=write(fd,data,size);int saved=errno;
    if (n<0 && saved==EPIPE && !was_pending) {
        struct timespec zero={0,0};(void)sigtimedwait(&set,NULL,&zero);
    }
    pthread_sigmask(SIG_SETMASK,&old,NULL);errno=saved;return n;
}
static void clipboard_step(struct ns_surface *s)
{
    uint64_t now=now_ms();
    if (s->paste_fd>=0 && now>=s->paste_deadline) paste_abort(s);
    if (s->send_fd>=0 && now>=s->send_deadline) send_abort(s);
    if (s->paste_fd>=0) {
        ssize_t n=read(s->paste_fd,s->incoming+s->incoming_n,MAX_CLIPBOARD+1-s->incoming_n);
        if (n>0) {
            s->incoming_n+=(size_t)n;
            if (s->incoming_n>MAX_CLIPBOARD) paste_abort(s);
        } else if (n==0) {
            if (s->page==s->paste_page && !memchr(s->incoming,0,s->incoming_n)) {
                s->incoming[s->incoming_n]=0;shell_paste(s->page,s->incoming);s->dirty=true;
            }
            paste_abort(s);
        } else if (errno!=EAGAIN && errno!=EINTR) paste_abort(s);
    }
    if (s->send_fd>=0) {
        if (s->outgoing_pos==s->outgoing_n) send_abort(s);
        else {
            ssize_t n=write_pipe(s->send_fd,s->outgoing+s->outgoing_pos,s->outgoing_n-s->outgoing_pos);
            if (n>0) s->outgoing_pos+=(size_t)n;
            else if (n<0 && errno!=EAGAIN && errno!=EINTR) send_abort(s);
        }
    }
}

static int mods(struct ns_surface *s)
{
    if (!s->keys) return 0;
    return (xkb_state_mod_name_is_active(s->keys, XKB_MOD_NAME_SHIFT, XKB_STATE_MODS_EFFECTIVE)>0 ? SOIE_MOD_SHIFT : 0) |
           (xkb_state_mod_name_is_active(s->keys, XKB_MOD_NAME_CTRL, XKB_STATE_MODS_EFFECTIVE)>0 ? SOIE_MOD_CTRL : 0) |
           (xkb_state_mod_name_is_active(s->keys, XKB_MOD_NAME_ALT, XKB_STATE_MODS_EFFECTIVE)>0 ? SOIE_MOD_ALT : 0);
}
static const char *key_name(xkb_keysym_t sym, char name[32])
{
    switch (sym) {
    case XKB_KEY_Return: case XKB_KEY_KP_Enter: return "Enter";
    case XKB_KEY_BackSpace: return "Backspace";
    case XKB_KEY_Tab: case XKB_KEY_ISO_Left_Tab: return "Tab";
    case XKB_KEY_Escape: return "Escape";
    case XKB_KEY_Delete: return "Delete";
    case XKB_KEY_Left: return "ArrowLeft";
    case XKB_KEY_Right: return "ArrowRight";
    case XKB_KEY_Up: return "ArrowUp";
    case XKB_KEY_Down: return "ArrowDown";
    case XKB_KEY_Home: return "Home";
    case XKB_KEY_End: return "End";
    case XKB_KEY_Prior: return "PageUp";
    case XKB_KEY_Next: return "PageDown";
    case XKB_KEY_Shift_L: case XKB_KEY_Shift_R: return "Shift";
    case XKB_KEY_Control_L: case XKB_KEY_Control_R: return "Control";
    case XKB_KEY_Alt_L: case XKB_KEY_Alt_R: return "Alt";
    default:
        if (xkb_keysym_to_utf32(sym) >= 0x20 &&
            xkb_keysym_to_utf8(sym, name, 32) > 0) return name;
        return "Unidentified";
    }
}
static void kb_map(void *data, struct wl_keyboard *kb, uint32_t format, int32_t fd, uint32_t size)
{
    (void)kb;
    struct ns_surface *s = data;
    if (format != WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1 || !size || size > MAX_KEYMAP) {
        close(fd); return;
    }
    const char *map = mmap(NULL, size, PROT_READ, MAP_PRIVATE, fd, 0);
    close(fd);
    if (map == MAP_FAILED) return;
    struct xkb_keymap *keymap = xkb_keymap_new_from_buffer(s->xkb, map,
        size - (map[size-1] == '\0'), XKB_KEYMAP_FORMAT_TEXT_V1, XKB_KEYMAP_COMPILE_NO_FLAGS);
    munmap((void *)map, size);
    if (!keymap) return;
    struct xkb_state *state = xkb_state_new(keymap);
    if (!state) { xkb_keymap_unref(keymap); return; }
    s->repeat_at=0;
    xkb_state_unref(s->keys); xkb_keymap_unref(s->keymap);
    s->keymap = keymap; s->keys = state;
}
static void kb_enter(void *data, struct wl_keyboard *kb, uint32_t serial,
                     struct wl_surface *surface, struct wl_array *keys)
{ (void)kb; (void)serial; (void)keys; struct ns_surface *s=data; s->keyboard_focused=surface==s->surface; s->repeat_at=0; }
static void kb_leave(void *data, struct wl_keyboard *kb, uint32_t serial, struct wl_surface *surface)
{
    (void)kb; (void)serial; (void)surface;
    struct ns_surface *s = data;
    s->keyboard_focused=false;s->repeat_at=0;
    paste_abort(s);
    if (s->compose) xkb_compose_state_reset(s->compose);
    if (s->page) { shell_focus_out(s->page); s->dirty = true; }
}
static void kb_key(void *data, struct wl_keyboard *kb, uint32_t serial, uint32_t time,
                   uint32_t key, uint32_t state)
{
    (void)kb; (void)time;
    struct ns_surface *s = data;
    /* Synthetic repeat never supplies a new input serial. */
    if (serial) s->last_serial=serial;
    if (!s->page || !s->keys || key > UINT32_MAX-8 || !s->keyboard_focused) return;
    if (serial && state==WL_KEYBOARD_KEY_STATE_RELEASED && key==s->repeat_key)
        s->repeat_at=0;
    if (serial && state==WL_KEYBOARD_KEY_STATE_PRESSED &&
        xkb_keymap_key_repeats(s->keymap,key+8)) {
        s->repeat_at=0;
        if (s->repeat_rate>0 && !(mods(s)&(SOIE_MOD_CTRL|SOIE_MOD_ALT))) {
            s->repeat_key=key;
            s->repeat_at=now_ms()+(uint64_t)s->repeat_delay;
        }
    }
    if (!serial && (mods(s)&(SOIE_MOD_CTRL|SOIE_MOD_ALT))) {s->repeat_at=0;return;}
    xkb_keysym_t sym = xkb_state_key_get_one_sym(s->keys, key + 8);
    char text[64] = {0}, name[32] = {0};
    if (state == WL_KEYBOARD_KEY_STATE_PRESSED) {
        if (s->compose && xkb_compose_state_feed(s->compose, sym) == XKB_COMPOSE_FEED_ACCEPTED) {
            enum xkb_compose_status status = xkb_compose_state_get_status(s->compose);
            if (status == XKB_COMPOSE_COMPOSING) {s->repeat_at=0;return;}
            if (status == XKB_COMPOSE_COMPOSED) {
                s->repeat_at=0;
                xkb_compose_state_get_utf8(s->compose, text, sizeof(text));
                sym = xkb_compose_state_get_one_sym(s->compose);
                xkb_compose_state_reset(s->compose);
            } else if (status == XKB_COMPOSE_CANCELLED) {
                s->repeat_at=0;xkb_compose_state_reset(s->compose); return;
            }
        }
        if (!text[0]) xkb_state_key_get_utf8(s->keys, key+8, text, sizeof(text));
        int m=mods(s);
        if ((m&SOIE_MOD_CTRL) && !(m&SOIE_MOD_ALT)) {
            xkb_keysym_t lower=xkb_keysym_to_lower(sym);
            if (lower==XKB_KEY_c) {copy_text(s,shell_selection(s->page));return;}
            if (lower==XKB_KEY_x && s->data_device && s->last_serial) {
                /* Do not delete the selection until a bounded clipboard
                 * source has been established. */
                if (shell_field(s->page) && copy_text(s,shell_selection(s->page))) {
                    free(shell_cut(s->page));s->dirty=true;
                }
                return;
            }
            if (lower==XKB_KEY_v) {paste_text(s);return;}
            if (lower==XKB_KEY_a && !shell_field(s->page)) {
                shell_select_all(s->page);s->dirty=true;return;
            }
        }
        shell_key(s->page, key_name(sym, name), text, m);
    } else {
        shell_key_up(s->page, key_name(sym, name), mods(s));
    }
    s->dirty = true;
}
static void kb_mod(void *data, struct wl_keyboard *kb, uint32_t serial, uint32_t dep,
                   uint32_t lat, uint32_t lock, uint32_t group)
{
    (void)kb; (void)serial;
    struct ns_surface *s = data;
    if (s->keys) xkb_state_update_mask(s->keys, dep, lat, lock, 0, 0, group);
    if (mods(s)&(SOIE_MOD_CTRL|SOIE_MOD_ALT)) s->repeat_at=0;
}
static void kb_repeat(void *data, struct wl_keyboard *kb, int32_t rate, int32_t delay)
{
    (void)kb;struct ns_surface *s=data;
    s->repeat_at=0;
    s->repeat_rate=rate>0?(rate>100?100:rate):0;
    s->repeat_delay=delay>0?delay:0;
}
static void repeat_step(struct ns_surface *s)
{
    uint64_t now=now_ms();
    if (!s->repeat_at || now<s->repeat_at) return;
    if (!s->page || !s->keyboard_focused || !s->repeat_rate) {s->repeat_at=0;return;}
    /* Skip missed intervals instead of flooding after a stalled event loop. */
    s->repeat_at=now+1000u/(unsigned)s->repeat_rate;
    kb_key(s,s->keyboard,0,0,s->repeat_key,WL_KEYBOARD_KEY_STATE_PRESSED);
}
static const struct wl_keyboard_listener kb_listener = {
    .keymap=kb_map,.enter=kb_enter,.leave=kb_leave,.key=kb_key,.modifiers=kb_mod,.repeat_info=kb_repeat
};

static int coord(wl_fixed_t v, int scale) { return (int)(wl_fixed_to_double(v)*scale); }
static void ptr_motion(void *data, struct wl_pointer *p, uint32_t time, wl_fixed_t x, wl_fixed_t y)
{
    (void)p; (void)time; struct ns_surface *s=data;
    s->px=coord(x,s->scale); s->py=coord(y,s->scale);
    if (!s->page) return;
    if (s->pointer_down) shell_select_to(s->page,s->px,s->py);
    else { char link[1]; shell_hover(s->page,s->px,s->py,link,sizeof(link)); }
    s->dirty=true;
}
/* Immutable ARGB arrow, independent of cursor themes and extra libraries.
 * One tiny buffer is shared by successive cursor commits; never rewritten. */
static bool cursor_make(struct ns_surface *s)
{
    if (s->cursor_surface && s->cursor_buffer) return true;
    enum { N=24, BYTES=N*N*4 };
    int fd=memfd_create("nura-soie-cursor",MFD_CLOEXEC);
    if (fd<0) return false;
    if (ftruncate(fd,BYTES)<0) {close(fd);return false;}
    uint32_t *pixels=mmap(NULL,BYTES,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    if (pixels==MAP_FAILED) {close(fd);return false;}
    memset(pixels,0,BYTES);
    for (int y=0;y<18;y++) {
        int edge=y<13?y:24-y;
        for (int x=0;x<=edge;x++)
            pixels[y*N+x]=(x==0 || x==edge || y==17)?0xff000000u:0xffffffffu;
    }
    munmap(pixels,BYTES);
    struct wl_shm_pool *pool=wl_shm_create_pool(s->shm,fd,BYTES);
    close(fd);
    if (!pool) return false;
    struct wl_buffer *buffer=wl_shm_pool_create_buffer(pool,0,N,N,N*4,WL_SHM_FORMAT_ARGB8888);
    wl_shm_pool_destroy(pool);
    if (!buffer) return false;
    struct wl_surface *surface=wl_compositor_create_surface(s->compositor);
    if (!surface) {wl_buffer_destroy(buffer);return false;}
    s->cursor_buffer=buffer;s->cursor_surface=surface;
    return true;
}
static void ptr_enter(void *data, struct wl_pointer *p, uint32_t serial, struct wl_surface *surface,
                      wl_fixed_t x, wl_fixed_t y)
{
    struct ns_surface *s=data;
    if (surface!=s->surface) return;
    if (cursor_make(s)) {
        wl_pointer_set_cursor(p,serial,s->cursor_surface,0,0);
        wl_surface_attach(s->cursor_surface,s->cursor_buffer,0,0);
        wl_surface_damage(s->cursor_surface,0,0,24,24);
        wl_surface_commit(s->cursor_surface);
    }
    ptr_motion(data,p,0,x,y);
}
static void ptr_leave(void *data, struct wl_pointer *p, uint32_t serial, struct wl_surface *surface)
{
    (void)p; (void)serial; (void)surface; struct ns_surface *s=data;
    if (s->pointer_down && s->page) shell_release(s->page,s->px,s->py,mods(s));
    s->pointer_down=false;
}
static void ptr_button(void *data, struct wl_pointer *p, uint32_t serial, uint32_t time,
                       uint32_t button, uint32_t state)
{
    (void)p; (void)time; struct ns_surface *s=data;
    s->last_serial=serial;
    if (!s->page || button!=BTN_LEFT) return;
    if (state==WL_POINTER_BUTTON_STATE_PRESSED) {
        s->pointer_down=true;
        shell_click(s->page,s->px,s->py,mods(s));
        shell_select_start(s->page,s->px,s->py,SOIE_SELECT_CHAR);
    } else if (s->pointer_down) {
        s->pointer_down=false; shell_release(s->page,s->px,s->py,mods(s));
    }
    s->dirty=true;
}
static void ptr_axis(void *data, struct wl_pointer *p, uint32_t time, uint32_t axis, wl_fixed_t value)
{
    (void)p; (void)time; struct ns_surface *s=data;
    if (!s->page || axis!=WL_POINTER_AXIS_VERTICAL_SCROLL) return;
    s->wheel += wl_fixed_to_double(value)*4*s->scale;
    int dy=(int)s->wheel; s->wheel-=dy;
    if (dy) { shell_scroll(s->page,dy); s->dirty=true; }
}
/* Bind seat at most v4: no pointer frame/axis-source events; continuous axis works. */
static const struct wl_pointer_listener ptr_listener = {
    .enter=ptr_enter,.leave=ptr_leave,.motion=ptr_motion,.button=ptr_button,.axis=ptr_axis
};
static void touch_down(void *data, struct wl_touch *t, uint32_t serial, uint32_t time,
                       struct wl_surface *surface, int32_t id, wl_fixed_t x, wl_fixed_t y)
{
    (void)t;(void)time; struct ns_surface *s=data;
    if (surface!=s->surface) return;
    if (s->touch_contacts<UINT32_MAX) s->touch_contacts++;
    /* Multi-touch is deliberately not a click gesture. Suppress every
     * contact until the entire sequence has ended. */
    if (s->touch_contacts!=1 || !s->page) {s->touch_active=false;return;}
    s->last_serial=serial;
    s->touch_active=true;s->touch_drag=false;s->touch_id=id;
    s->tx=coord(x,s->scale);s->ty=coord(y,s->scale);
    s->touch_origin_x=s->tx;s->touch_origin_y=s->ty;
}
static void touch_motion(void *data, struct wl_touch *t, uint32_t time, int32_t id, wl_fixed_t x, wl_fixed_t y)
{
    (void)t;(void)time;struct ns_surface *s=data;
    if (!s->touch_active || id!=s->touch_id || !s->page) return;
    int nx=coord(x,s->scale),ny=coord(y,s->scale);
    int dy=s->ty-ny;
    if (!s->touch_drag &&
        (abs(ny-s->touch_origin_y)>8*s->scale ||
         abs(nx-s->touch_origin_x)>8*s->scale)) {
        s->touch_drag=true;dy=s->touch_origin_y-ny;
    }
    if (s->touch_drag && dy) {shell_scroll(s->page,dy);s->dirty=true;}
    s->tx=nx;s->ty=ny;
}
static void touch_up(void *data, struct wl_touch *t, uint32_t serial, uint32_t time, int32_t id)
{
    (void)t;(void)time;struct ns_surface *s=data;
    if (s->touch_contacts) s->touch_contacts--;
    if (!s->touch_active || id!=s->touch_id) return;
    s->last_serial=serial;
    if (!s->touch_drag && s->page) {
        shell_click(s->page,s->tx,s->ty,mods(s));
        shell_release(s->page,s->tx,s->ty,mods(s));s->dirty=true;
    }
    s->touch_active=false;
}
static void touch_frame(void *data,struct wl_touch *t) { (void)data;(void)t; }
static void touch_cancel(void *data,struct wl_touch *t)
{ (void)t;struct ns_surface *s=data;s->touch_active=false;s->touch_contacts=0; }
static const struct wl_touch_listener touch_listener={
    .down=touch_down,.up=touch_up,.motion=touch_motion,.frame=touch_frame,.cancel=touch_cancel
};
static void seat_caps(void *data,struct wl_seat *seat,uint32_t caps)
{
    struct ns_surface *s=data;
    if ((caps&WL_SEAT_CAPABILITY_POINTER) && !s->pointer) {
        s->pointer=wl_seat_get_pointer(seat);wl_pointer_add_listener(s->pointer,&ptr_listener,s);
    } else if (!(caps&WL_SEAT_CAPABILITY_POINTER) && s->pointer) {
        ptr_leave(s,s->pointer,0,s->surface);
        wl_pointer_release(s->pointer);s->pointer=NULL;
    }
    if ((caps&WL_SEAT_CAPABILITY_KEYBOARD) && !s->keyboard) {
        s->keyboard=wl_seat_get_keyboard(seat);wl_keyboard_add_listener(s->keyboard,&kb_listener,s);
    } else if (!(caps&WL_SEAT_CAPABILITY_KEYBOARD) && s->keyboard) {
        kb_leave(s,s->keyboard,0,s->surface);
        wl_keyboard_release(s->keyboard);s->keyboard=NULL;
    }
    if ((caps&WL_SEAT_CAPABILITY_TOUCH) && !s->touch) {
        s->touch=wl_seat_get_touch(seat);wl_touch_add_listener(s->touch,&touch_listener,s);
    } else if (!(caps&WL_SEAT_CAPABILITY_TOUCH) && s->touch) {
        touch_cancel(s,s->touch);
        wl_touch_release(s->touch);s->touch=NULL;
    }
}
static void seat_name(void *data,struct wl_seat *seat,const char *name)
{ (void)data;(void)seat;(void)name; }
static const struct wl_seat_listener seat_listener={.capabilities=seat_caps,.name=seat_name};
static void global(void *data,struct wl_registry *r,uint32_t name,const char *iface,uint32_t version)
{
    struct ns_surface *s=data;
    if (!strcmp(iface,wl_compositor_interface.name) && version>=4 && !s->compositor) {
        uint32_t v=version<(uint32_t)wl_compositor_interface.version?version:(uint32_t)wl_compositor_interface.version;
        if (v>NS_COMPOSITOR_VERSION_CAP) v=NS_COMPOSITOR_VERSION_CAP;
        s->compositor=wl_registry_bind(r,name,&wl_compositor_interface,v);
    }
    else if (!strcmp(iface,wl_shm_interface.name) && !s->shm)
        s->shm=wl_registry_bind(r,name,&wl_shm_interface,1);
    else if (!strcmp(iface,xdg_wm_base_interface.name) && !s->wm) {
        s->wm=wl_registry_bind(r,name,&xdg_wm_base_interface,1);
        xdg_wm_base_add_listener(s->wm,&wm_listener,s);
    } else if (!strcmp(iface,wl_data_device_manager_interface.name) && !s->data_manager) {
        s->data_manager=wl_registry_bind(r,name,&wl_data_device_manager_interface,1);
    } else if (!strcmp(iface,wl_output_interface.name)) {
        for (size_t i=0;i<MAX_OUTPUTS;i++) if (!s->outputs[i].proxy) {
            struct output *o=&s->outputs[i];
            o->proxy=wl_registry_bind(r,name,&wl_output_interface,version>=2?2:1);
            o->name=name;o->scale=1;o->entered=false;
            wl_output_add_listener(o->proxy,&output_listener,s);break;
        }
    } else if (!strcmp(iface,wl_seat_interface.name) && version>=3 && !s->seat) {
        s->seat=wl_registry_bind(r,name,&wl_seat_interface,version>=4?4:3);
        wl_seat_add_listener(s->seat,&seat_listener,s);
    }
}
static void global_remove(void *data,struct wl_registry *r,uint32_t name)
{
    (void)r;struct ns_surface *s=data;
    for (size_t i=0;i<MAX_OUTPUTS;i++) if (s->outputs[i].proxy && s->outputs[i].name==name) {
        wl_output_destroy(s->outputs[i].proxy);
        memset(&s->outputs[i],0,sizeof(s->outputs[i]));
        legacy_scale(s);break;
    }
}
static const struct wl_registry_listener registry_listener={.global=global,.global_remove=global_remove};

struct ns_surface *ns_surface_open(int width,int height)
{
    int w,h;size_t bytes;
    if (!geometry(width,height,1,&w,&h,&bytes)) return NULL;
    struct ns_surface *s=calloc(1,sizeof(*s));
    if (!s) return NULL;
    s->paste_fd=s->send_fd=-1;
    s->width=s->pending_w=width;s->height=s->pending_h=height;s->scale=1;s->zoom=1.f;s->dirty=true;
    s->xkb=xkb_context_new(XKB_CONTEXT_NO_FLAGS);
    if (!s->xkb) goto fail;
    const char *locale=getenv("LC_ALL");
    if (!locale || !*locale) locale=getenv("LC_CTYPE");
    if (!locale || !*locale) locale=getenv("LANG");
    struct xkb_compose_table *table=xkb_compose_table_new_from_locale(s->xkb,
        locale && *locale ? locale : "C",XKB_COMPOSE_COMPILE_NO_FLAGS);
    if (table) {s->compose=xkb_compose_state_new(table,XKB_COMPOSE_STATE_NO_FLAGS);xkb_compose_table_unref(table);}
    s->display=wl_display_connect(NULL);
    if (!s->display) goto fail;
    s->registry=wl_display_get_registry(s->display);
    wl_registry_add_listener(s->registry,&registry_listener,s);
    if (wl_display_roundtrip(s->display)<0 || !s->compositor || !s->shm || !s->wm) goto fail;
    if (s->data_manager && s->seat) {
        s->data_device=wl_data_device_manager_get_data_device(s->data_manager,s->seat);
        wl_data_device_add_listener(s->data_device,&dd_listener,s);
    }
    s->surface=wl_compositor_create_surface(s->compositor);
    wl_surface_add_listener(s->surface,&surface_listener,s);
    s->xdg=xdg_wm_base_get_xdg_surface(s->wm,s->surface);
    xdg_surface_add_listener(s->xdg,&xdg_listener,s);
    s->top=xdg_surface_get_toplevel(s->xdg);
    xdg_toplevel_add_listener(s->top,&top_listener,s);
    xdg_toplevel_set_app_id(s->top,"nuraloumi-browser");
    xdg_toplevel_set_title(s->top,"NuraBrowser");
    wl_surface_commit(s->surface);
    int flushed=wl_display_flush(s->display);
    if (flushed<0 && errno!=EAGAIN) goto fail;
    s->want_write=flushed<0;
    return s;
fail:
    ns_surface_close(s);return NULL;
}

void ns_surface_close(struct ns_surface *s)
{
    if (!s) return;
    if (s->frame) wl_callback_destroy(s->frame);
    if (s->top) xdg_toplevel_destroy(s->top);
    if (s->xdg) xdg_surface_destroy(s->xdg);
    if (s->cursor_surface) wl_surface_destroy(s->cursor_surface);
    if (s->cursor_buffer) wl_buffer_destroy(s->cursor_buffer);
    if (s->surface) wl_surface_destroy(s->surface);
    if (s->pointer) wl_pointer_release(s->pointer);
    if (s->keyboard) wl_keyboard_release(s->keyboard);
    if (s->touch) wl_touch_release(s->touch);
    paste_abort(s);send_abort(s);
    if (s->source) wl_data_source_destroy(s->source);
    free(s->clipboard);offer_drop(s->pending_offer);offer_drop(s->selection);
    if (s->data_device) wl_data_device_destroy(s->data_device);
    if (s->data_manager) wl_data_device_manager_destroy(s->data_manager);
    if (s->seat) wl_seat_destroy(s->seat);
    if (s->wm) xdg_wm_base_destroy(s->wm);
    if (s->shm) wl_shm_destroy(s->shm);
    if (s->compositor) wl_compositor_destroy(s->compositor);
    for (size_t i=0;i<MAX_OUTPUTS;i++) if (s->outputs[i].proxy) wl_output_destroy(s->outputs[i].proxy);
    if (s->registry) wl_registry_destroy(s->registry);
    /* Closing the connection ends compositor ownership, even of busy slots. */
    for (int i=0;i<2;i++) slot_drop(&s->slots[i]);
    if (s->display) wl_display_disconnect(s->display);
    xkb_compose_state_unref(s->compose);xkb_state_unref(s->keys);
    xkb_keymap_unref(s->keymap);xkb_context_unref(s->xkb);free(s);
}
int ns_surface_fd(const struct ns_surface *s) { return wl_display_get_fd(s->display); }
void ns_surface_set_shell(struct ns_surface *s,struct shell *page,float zoom)
{
    if (s->page && s->page!=page) {
        if (s->pointer_down) shell_release(s->page,s->px,s->py,mods(s));
        shell_focus_out(s->page);paste_abort(s);
    }
    if (s->page!=page) {
        s->repeat_at=0;
        if (s->compose) xkb_compose_state_reset(s->compose);
    }
    s->page=page;s->zoom=zoom>=0.1f && zoom<=10.f ? zoom : 1.f;
    s->pointer_down=false;s->touch_active=false;s->wheel=0;
    resize_page(s);s->dirty=true;
}
void ns_surface_title(struct ns_surface *s,const char *title)
{ xdg_toplevel_set_title(s->top,title?title:"NuraBrowser"); }
void ns_surface_invalidate(struct ns_surface *s) { s->dirty=true; }
uint64_t ns_surface_commits(const struct ns_surface *s) { return s->commits; }
int ns_surface_timeout_ms(const struct ns_surface *s)
{
    int timeout=s->paste_fd>=0 || s->send_fd>=0 || s->want_write ? 20 : -1;
    if (s->repeat_at) {
        uint64_t now=now_ms(),left=s->repeat_at>now?s->repeat_at-now:0;
        if (timeout<0 || left<(uint64_t)timeout)
            timeout=left>INT32_MAX?INT32_MAX:(int)left;
    }
    return timeout;
}
void ns_surface_size(const struct ns_surface *s,int *w,int *h,int *scale)
{ *w=s->width;*h=s->height;*scale=s->scale; }
size_t ns_surface_buffer_bytes(const struct ns_surface *s)
{ return s->slots[0].bytes+s->slots[1].bytes; }
int ns_surface_dispatch(struct ns_surface *s)
{
    while (wl_display_prepare_read(s->display)!=0)
        if (wl_display_dispatch_pending(s->display)<0) return -1;
    int flushed=wl_display_flush(s->display);
    if (flushed<0 && errno!=EAGAIN) {wl_display_cancel_read(s->display);return -1;}
    struct pollfd p={.fd=ns_surface_fd(s),.events=POLLIN|(flushed<0?POLLOUT:0)};
    int n=poll(&p,1,0);
    if (n>0 && (p.revents&POLLIN)) {
        if (wl_display_read_events(s->display)<0) return -1;
    } else wl_display_cancel_read(s->display);
    if (n<0 && errno!=EINTR) return -1;
    if (p.revents&(POLLERR|POLLHUP|POLLNVAL)) return -1;
    if (wl_display_dispatch_pending(s->display)<0) return -1;
    clipboard_step(s);
    repeat_step(s);
    present(s);
    int flush=wl_display_flush(s->display);
    if (flush<0 && errno!=EAGAIN) return -1;
    s->want_write=flush<0;
    return s->failed?-1:s->closed?1:0;
}
