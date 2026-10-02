/*
 * client-inputd - holds the client seat's *keyboard* capability for a whole session.
 *
 * Why a resident daemon is needed at all: winewayland.drv binds its wl_keyboard from the wl_seat
 * **capability bit** alone and, when the capability disappears, tears the object down for good
 * (dlls/winewayland.drv/wayland.c, wl_seat_handle_capabilities -> process_seat_capabilities).  A
 * per-invocation injector therefore cannot bring input back: by the time its device exists, wine has
 * already dropped its object and never re-binds.  The capability has to be *held*.
 *
 * So this daemon creates one persistent zwp_virtual_keyboard_v1 for the whole session and keeps the
 * connection alive; the seat then reports the KEYBOARD capability, and `keyinject` - one process per
 * invocation, re-uploading the real evdev/pc105 keymap each time - sends the actual keys over it.
 * Measured 2026-10-01 (slices `virtseat`/`clickseat`, docs/client-input-isolation.md): with the
 * daemon up, `keyinject`'s Return entered the world (characters.online 1).
 *
 * There is deliberately no pointer object and no kernel device of any kind: `/dev/uinput`, any
 * `dotool`-style device and any /dev/input grant are out of bounds, and the pointer path as a whole
 * was removed (an absolute click never landed on this compositor - roadmap item 326).  Input is
 * keyboard-only, through the compositor's own virtual-keyboard protocol.
 *
 * Usage: client-inputd            (no arguments; WAYLAND_DISPLAY names the container-local compositor)
 * It prints one `ready` line on stdout once the virtual keyboard exists, then dispatches events until
 * the compositor goes away.  The capability is held for as long as this process lives.
 */

#define _GNU_SOURCE
#include <errno.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/mman.h>

#include <wayland-client.h>
#include <xkbcommon/xkbcommon.h>

#include "virtual-keyboard-unstable-v1-client-protocol.h"

static struct wl_display *display;
static struct wl_registry *registry;
static struct wl_seat *seat;
static struct zwp_virtual_keyboard_manager_v1 *vk_manager;
static struct zwp_virtual_keyboard_v1 *vk;

static const char *layout = "us";

static void die(const char *fmt, ...) __attribute__((format(printf, 1, 2), noreturn));
static void die(const char *fmt, ...)
{
    va_list ap;
    fputs("client-inputd: ", stderr);
    va_start(ap, fmt);
    vfprintf(stderr, fmt, ap);
    va_end(ap);
    fputc('\n', stderr);
    exit(1);
}

static void registry_global(void *data, struct wl_registry *reg, uint32_t name,
                            const char *interface, uint32_t version)
{
    (void)data;
    (void)version;
    if (strcmp(interface, zwp_virtual_keyboard_manager_v1_interface.name) == 0) {
        if (!vk_manager)
            vk_manager = wl_registry_bind(reg, name, &zwp_virtual_keyboard_manager_v1_interface, 1);
    } else if (strcmp(interface, wl_seat_interface.name) == 0) {
        if (!seat)
            seat = wl_registry_bind(reg, name, &wl_seat_interface, 1);
    }
}

static void registry_global_remove(void *data, struct wl_registry *reg, uint32_t name)
{
    (void)data; (void)reg; (void)name;
}

static const struct wl_registry_listener registry_listener = {
    .global = registry_global,
    .global_remove = registry_global_remove,
};

/* The same keymap `keyinject` uploads: the protocols pass the request's `key` through unchanged
 * into the seat keyboard event, so the wire value is the evdev keycode a real keyboard would send. */
static void upload_keymap(void)
{
    struct xkb_context *ctx = xkb_context_new(XKB_CONTEXT_NO_FLAGS);
    if (!ctx)
        die("cannot create an xkb context");
    struct xkb_rule_names names = {
        .rules = "evdev",
        .model = "pc105",
        .layout = layout,
        .variant = NULL,
        .options = NULL,
    };
    struct xkb_keymap *km = xkb_keymap_new_from_names(ctx, &names, XKB_KEYMAP_COMPILE_NO_FLAGS);
    xkb_context_unref(ctx);
    if (!km)
        die("cannot compile an evdev/pc105/%s keymap", layout);

    char *text = xkb_keymap_get_as_string(km, XKB_KEYMAP_FORMAT_TEXT_V1);
    xkb_keymap_unref(km);
    if (!text)
        die("cannot serialize the keymap");
    size_t len = strlen(text) + 1;

    int fd = memfd_create("client-inputd-keymap", MFD_CLOEXEC);
    if (fd < 0)
        die("memfd_create: %s", strerror(errno));
    if (write(fd, text, len) != (ssize_t)len)
        die("writing the keymap to a memfd: %s", strerror(errno));
    if (lseek(fd, 0, SEEK_SET) != 0)
        die("seeking the keymap memfd: %s", strerror(errno));

    zwp_virtual_keyboard_v1_keymap(vk, WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1, fd, (uint32_t)len);
    close(fd);
    free(text);
}

int main(int argc, char **argv)
{
    (void)argc;
    (void)argv;

    display = wl_display_connect(NULL);
    if (!display)
        die("cannot connect to the compositor (WAYLAND_DISPLAY=%s)",
            getenv("WAYLAND_DISPLAY") ? getenv("WAYLAND_DISPLAY") : "(unset)");

    registry = wl_display_get_registry(display);
    wl_registry_add_listener(registry, &registry_listener, NULL);
    wl_display_roundtrip(display);

    if (!vk_manager)
        die("the compositor has no zwp_virtual_keyboard_manager_v1 (is it wlroots/sway?)");

    /* The seat is a *suggestion* to the compositor; sway has seat0 even with no devices at all. */
    vk = zwp_virtual_keyboard_manager_v1_create_virtual_keyboard(vk_manager, seat);
    upload_keymap();
    wl_display_roundtrip(display);

    /* The caller waits for this line: until it is out, the seat's keyboard capability is not held. */
    printf("ready\n");
    fflush(stdout);

    /* Hold the capability: the virtual keyboard lives as long as this connection does.  Nothing else
     * is ever sent - `keyinject` owns the actual keys - so this only dispatches until the compositor
     * goes away. */
    while (wl_display_dispatch(display) != -1) {
        /* events only */
    }
    return 0;
}
