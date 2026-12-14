/* SPDX-License-Identifier: MIT */
/* Test-only: fixed evdev/XKB chords for an isolated headless compositor.
 * wtype's compact custom keymap can assign T to evdev code 1 (Escape);
 * this fixture deliberately uses a normal keyboard mapping instead. */
#define _POSIX_C_SOURCE 200809L
#include <linux/input-event-codes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <wayland-client.h>
#include <xkbcommon/xkbcommon.h>
#include "virtual-keyboard-client.h"

static struct wl_seat *seat;
static struct zwp_virtual_keyboard_manager_v1 *manager;
static void global(void *data, struct wl_registry *registry, uint32_t name,
                   const char *interface, uint32_t version)
{
    (void)data; (void)version;
    if (!seat && !strcmp(interface, wl_seat_interface.name))
        seat = wl_registry_bind(registry, name, &wl_seat_interface, 1);
    if (!strcmp(interface, zwp_virtual_keyboard_manager_v1_interface.name))
        manager = wl_registry_bind(registry, name,
            &zwp_virtual_keyboard_manager_v1_interface, 1);
}
static void removed(void *data, struct wl_registry *registry, uint32_t name)
{
    (void)data; (void)registry; (void)name;
}
static const struct wl_registry_listener listener = {
    .global = global, .global_remove = removed
};
static void settle(void)
{
    struct timespec delay = {.tv_nsec = 400000000};
    nanosleep(&delay, NULL);
}
int main(int argc, char **argv)
{
    /* The harness creates its own compositor in a disposable container. */
    if (access("/.dockerenv", F_OK) || argc != 2) return 2;
    int ctrl = strcmp(argv[1], "plain-t") != 0;
    uint32_t key = KEY_T;
    if (!strcmp(argv[1], "ctrl-w")) key = KEY_W;
    else if (strcmp(argv[1], "ctrl-t") && strcmp(argv[1], "plain-t")) return 2;

    struct wl_display *display = wl_display_connect(NULL);
    if (!display) return 3;
    struct wl_registry *registry = wl_display_get_registry(display);
    wl_registry_add_listener(registry, &listener, NULL);
    if (wl_display_roundtrip(display) < 0 || !seat || !manager) return 4;
    struct xkb_context *context = xkb_context_new(XKB_CONTEXT_NO_FLAGS);
    if (!context) return 5;
    const struct xkb_rule_names rules = {
        .rules = "evdev", .model = "pc105", .layout = "us"
    };
    struct xkb_keymap *map = xkb_keymap_new_from_names(
        context, &rules, XKB_KEYMAP_COMPILE_NO_FLAGS);
    if (!map) return 5;
    xkb_mod_index_t index = xkb_keymap_mod_get_index(map, XKB_MOD_NAME_CTRL);
    if (index >= 32) return 5;
    char *text = xkb_keymap_get_as_string(map, XKB_KEYMAP_FORMAT_TEXT_V1);
    if (!text) return 5;
    size_t size = strlen(text) + 1;
    FILE *file = tmpfile();
    if (!file || size > UINT32_MAX || fwrite(text, 1, size, file) != size ||
        fflush(file) || fseek(file, 0, SEEK_SET)) return 5;

    struct zwp_virtual_keyboard_v1 *keyboard =
        zwp_virtual_keyboard_manager_v1_create_virtual_keyboard(manager, seat);
    zwp_virtual_keyboard_v1_keymap(keyboard, WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1,
                                  fileno(file), (uint32_t)size);
    if (wl_display_roundtrip(display) < 0) return 6;
    settle();
    if (ctrl) zwp_virtual_keyboard_v1_modifiers(keyboard, 1u << index, 0, 0, 0);
    zwp_virtual_keyboard_v1_key(keyboard, 1, key, WL_KEYBOARD_KEY_STATE_PRESSED);
    zwp_virtual_keyboard_v1_key(keyboard, 2, key, WL_KEYBOARD_KEY_STATE_RELEASED);
    if (ctrl) zwp_virtual_keyboard_v1_modifiers(keyboard, 0, 0, 0, 0);
    if (wl_display_roundtrip(display) < 0) return 6;
    settle();
    zwp_virtual_keyboard_v1_destroy(keyboard);
    if (wl_display_roundtrip(display) < 0) return 6;
    fclose(file);
    free(text);
    xkb_keymap_unref(map);
    xkb_context_unref(context);
    wl_seat_destroy(seat);
    wl_registry_destroy(registry);
    wl_display_disconnect(display);
    printf("fixture_chord=%s evdev=%u ctrl=%d\n", argv[1], key, ctrl);
    return 0;
}
