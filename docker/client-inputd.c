/*
 * client-inputd - holds the client seat's input capabilities for a whole session, and injects
 * pointer events over them (roadmap item 58 follow-on; the X-free client slice).
 *
 * Why a resident daemon is needed at all: winewayland.drv binds its wl_keyboard/wl_pointer from the
 * wl_seat **capability bit** alone and, when a capability disappears, tears the object down for good
 * (dlls/winewayland.drv/wayland.c, wl_seat_handle_capabilities -> process_seat_capabilities). A
 * per-invocation injector therefore cannot bring input back: by the time its device exists, wine has
 * already dropped its object and never re-binds. The capability has to be *held*.
 *
 * Measured 2026-10-01 (slices `virtseat` and `clickseat`; docs/client-input-isolation.md), with the
 * client compositor started `WLR_BACKENDS=headless` only - no libinput backend, nothing holding an
 * /dev/input node (`swaymsg -t get_inputs` -> [], `fuser -v /dev/input/event*` -> empty),
 * `get_seats` capabilities 0 before this daemon starts:
 *   - a persistent zwp_virtual_keyboard_v1 makes the seat capability KEYBOARD, and `keyinject`'s keys
 *     then reach the game (Return entered the world, characters.online 1);
 *   - a persistent zwlr_virtual_pointer_v1 makes it POINTER: with both alive the seat reports
 *     capabilities 3 and wl_pointer motion/button reach wine - a held button plus a motion from the
 *     same pointer rotates the camera (12.49%/15.40% of pixels changed against a 0.43-0.61% ambient
 *     floor), and the same motions with no button held change 0.82%: the rotation is the button.
 *     That state is behaviourally identical to the libinput-present one (12.47% there).
 *   - `wlrctl` does neither: it creates and destroys a device per request - exactly the churn wine
 *     does not survive.
 * Keys stay on `keyinject`, which is per-invocation by design (it re-uploads the real evdev/pc105
 * keymap each run) and only needs the capability this daemon holds. The daemon's own keyboard object
 * exists to hold that capability; it uploads the same keymap so wine's key handling is configured
 * from the start.
 *
 * Usage: client-inputd <fifo> [<x-extent> <y-extent>]
 *   <fifo> is created if absent, and then handed to the owner of the directory it lives in (the
 *   fifo is on the host's bind mount of the slice's client-state dir, and the *host* is what writes
 *   it - see the mkfifo call). The extents are the compositor's output size, what the
 *   motion_absolute's coordinates are measured against (default 1280x720). The daemon logs one
 *   `ready` line on stdout once both devices exist, so a caller can wait for it.
 * Commands, one per line on the fifo (blank lines and `#` comments are ignored):
 *   move_abs <x> <y>       absolute pointer position within the extent
 *   move <dx> <dy>         relative motion, fixed point (e.g. 12 or -3.5)
 *   button <btn> <state>   evdev button code (272 left, 273 right), state 1 press / 0 release
 *   frame                  end the current pointer event sequence
 *   sync                   wait for the compositor to have processed everything sent so far
 *   sleep <ms>             pause here (between a press and its release, say)
 *   quit                   exit, dropping both devices (the seat loses the capabilities again)
 * Every command is flushed and synced as it is read, so a caller that writes one line and then
 * observes the screen sees that line's effect.
 */

#define _GNU_SOURCE
#include <errno.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>

#include <wayland-client.h>
#include <xkbcommon/xkbcommon.h>

#include "virtual-keyboard-unstable-v1-client-protocol.h"
#include "wlr-virtual-pointer-unstable-v1-client-protocol.h"

#define KEY_PRESSED 1
#define KEY_RELEASED 0

#define LINE_MAX 512

static struct wl_display *display;
static struct wl_registry *registry;
static struct wl_seat *seat;
static struct zwp_virtual_keyboard_manager_v1 *vk_manager;
static struct zwlr_virtual_pointer_manager_v1 *vp_manager;
static struct zwp_virtual_keyboard_v1 *vk;
static struct zwlr_virtual_pointer_v1 *vp;

static uint32_t extent_x = 1280, extent_y = 720;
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

static uint32_t now_ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint32_t)(ts.tv_sec * 1000 + ts.tv_nsec / 1000000);
}

/* ---------------------------------------------------------------- Wayland */

static void registry_global(void *data, struct wl_registry *reg, uint32_t name,
                            const char *interface, uint32_t version)
{
    (void)data;
    (void)version;
    if (strcmp(interface, zwp_virtual_keyboard_manager_v1_interface.name) == 0) {
        if (!vk_manager)
            vk_manager = wl_registry_bind(reg, name, &zwp_virtual_keyboard_manager_v1_interface, 1);
    } else if (strcmp(interface, zwlr_virtual_pointer_manager_v1_interface.name) == 0) {
        if (!vp_manager)
            vp_manager = wl_registry_bind(reg, name, &zwlr_virtual_pointer_manager_v1_interface, 1);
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

/* ----------------------------------------------------------------- keymap */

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

/* ----------------------------------------------------------------- devices */

static void open_devices(void)
{
    display = wl_display_connect(NULL);
    if (!display)
        die("cannot connect to the compositor (WAYLAND_DISPLAY=%s)",
            getenv("WAYLAND_DISPLAY") ? getenv("WAYLAND_DISPLAY") : "(unset)");

    registry = wl_display_get_registry(display);
    wl_registry_add_listener(registry, &registry_listener, NULL);
    wl_display_roundtrip(display);

    if (!vk_manager)
        die("the compositor has no zwp_virtual_keyboard_manager_v1 (is it wlroots/sway?)");
    if (!vp_manager)
        die("the compositor has no zwlr_virtual_pointer_manager_v1 (is it wlroots/sway?)");

    /* The seat is a *suggestion* to the compositor; sway has seat0 even with no devices at all. */
    vk = zwp_virtual_keyboard_manager_v1_create_virtual_keyboard(vk_manager, seat);
    upload_keymap();
    vp = zwlr_virtual_pointer_manager_v1_create_virtual_pointer(vp_manager, seat);
    wl_display_roundtrip(display);
}

/* ---------------------------------------------------------------- commands */

static void sync_display(void)
{
    wl_display_flush(display);
    wl_display_roundtrip(display);
}

static void exec_line(char *line)
{
    char *save = NULL;
    char *cmd = strtok_r(line, " \t\r\n", &save);
    if (!cmd || cmd[0] == '#')
        return;

    if (strcmp(cmd, "move_abs") == 0) {
        char *xs = strtok_r(NULL, " \t\r\n", &save);
        char *ys = strtok_r(NULL, " \t\r\n", &save);
        if (!xs || !ys)
            die("move_abs needs <x> <y>");
        long x = strtol(xs, NULL, 10), y = strtol(ys, NULL, 10);
        if (x < 0 || y < 0 || (uint32_t)x > extent_x || (uint32_t)y > extent_y)
            die("move_abs %ld %ld is outside the %ux%u extent", x, y, extent_x, extent_y);
        zwlr_virtual_pointer_v1_motion_absolute(vp, now_ms(), (uint32_t)x, (uint32_t)y,
                                                extent_x, extent_y);
    } else if (strcmp(cmd, "move") == 0) {
        char *dxs = strtok_r(NULL, " \t\r\n", &save);
        char *dys = strtok_r(NULL, " \t\r\n", &save);
        if (!dxs || !dys)
            die("move needs <dx> <dy>");
        zwlr_virtual_pointer_v1_motion(vp, now_ms(), wl_fixed_from_double(strtod(dxs, NULL)),
                                       wl_fixed_from_double(strtod(dys, NULL)));
    } else if (strcmp(cmd, "button") == 0) {
        char *bs = strtok_r(NULL, " \t\r\n", &save);
        char *ss = strtok_r(NULL, " \t\r\n", &save);
        if (!bs || !ss)
            die("button needs <btn> <state>");
        uint32_t btn = (uint32_t)strtoul(bs, NULL, 0), state = (uint32_t)strtoul(ss, NULL, 0);
        if (state != KEY_PRESSED && state != KEY_RELEASED)
            die("button state must be 1 (press) or 0 (release)");
        zwlr_virtual_pointer_v1_button(vp, now_ms(), btn, state);
    } else if (strcmp(cmd, "frame") == 0) {
        zwlr_virtual_pointer_v1_frame(vp);
    } else if (strcmp(cmd, "sleep") == 0) {
        char *ms = strtok_r(NULL, " \t\r\n", &save);
        if (!ms)
            die("sleep needs <ms>");
        long ms_v = strtol(ms, NULL, 10);
        if (ms_v > 0)
            usleep((useconds_t)ms_v * 1000);
        return; /* nothing to flush */
    } else if (strcmp(cmd, "sync") == 0) {
        sync_display();
        return;
    } else if (strcmp(cmd, "key") == 0) {
        /* Not used by client.sh (keys go through `keyinject`), kept for scratch paths that want one
         * holder-owned device for both. */
        char *ks = strtok_r(NULL, " \t\r\n", &save);
        char *ss = strtok_r(NULL, " \t\r\n", &save);
        if (!ks || !ss)
            die("key needs <evdev> <state>");
        zwp_virtual_keyboard_v1_key(vk, now_ms(), (uint32_t)strtoul(ks, NULL, 0),
                                    (uint32_t)strtoul(ss, NULL, 0));
    } else {
        die("unknown command '%s'", cmd);
    }
    sync_display();
}

/* --------------------------------------------------------------------- main */

static void usage(const char *argv0)
{
    fprintf(stderr, "usage: %s <fifo> [<x-extent> <y-extent>]\n", argv0);
    exit(2);
}

int main(int argc, char **argv)
{
    if (argc != 2 && argc != 4)
        usage(argv[0]);
    const char *fifo = argv[1];
    if (argc == 4) {
        extent_x = (uint32_t)strtoul(argv[2], NULL, 10);
        extent_y = (uint32_t)strtoul(argv[3], NULL, 10);
        if (!extent_x || !extent_y)
            usage(argv[0]);
    }

    open_devices();

    /* O_RDWR, not O_RDONLY: a read-only open of a fifo with no writer blocks, and this process must
     * also survive every writer closing (each `echo > fifo` is one). Holding both ends means read()
     * simply waits for the next line. */
    if (mkfifo(fifo, 0600) != 0 && errno != EEXIST)
        die("mkfifo %s: %s", fifo, strerror(errno));
    /* This daemon runs as root inside a `user: "0:0"` container, but the fifo is the *host's* channel
     * into it: `client.sh` (uid 1000) writes it directly, with no `docker exec`. A bare mkfifo
     * therefore leaves a root:root node on the bind mount that the host cannot open at all -
     * `enter-world` and `queue-shot` both died with EACCES on the first slice that ran this way. Hand
     * the node to whoever owns the directory it sits in, which is exactly who runs `client.sh`, and
     * keep the mode at 0600; the daemon holds the read end as root, so this only decides who may
     * *write*. */
    {
        char *dir = strdup(fifo);
        char *slash = dir ? strrchr(dir, '/') : NULL;
        struct stat st;
        if (slash) {
            *slash = '\0';
            if (stat(*dir ? dir : "/", &st) == 0 && st.st_uid != 0) {
                if (chown(fifo, st.st_uid, st.st_gid) != 0)
                    fprintf(stderr, "%s: chown %s to %u:%u: %s\n", argv[0], fifo,
                            (unsigned)st.st_uid, (unsigned)st.st_gid, strerror(errno));
            } else if (chmod(fifo, 0666) != 0) {
                fprintf(stderr, "%s: chmod %s: %s\n", argv[0], fifo, strerror(errno));
            }
        }
        free(dir);
    }
    int fd = open(fifo, O_RDWR);
    if (fd < 0)
        die("open %s: %s", fifo, strerror(errno));

    /* The caller waits for this line: until it is out, the seat's capabilities are not yet held. */
    printf("ready\n");
    fflush(stdout);

    char buf[LINE_MAX];
    size_t used = 0;
    for (;;) {
        ssize_t n = read(fd, buf + used, sizeof(buf) - used - 1);
        if (n < 0) {
            if (errno == EINTR)
                continue;
            die("read %s: %s", fifo, strerror(errno));
        }
        if (n == 0)
            continue; /* cannot happen with our own writer end, but never spin on it either */
        used += (size_t)n;
        buf[used] = '\0';

        char *line = buf;
        char *nl;
        while ((nl = strchr(line, '\n')) != NULL) {
            *nl = '\0';
            if (strncmp(line, "quit", 4) == 0 && (line[4] == '\0' || line[4] == ' '))
                return 0;
            exec_line(line);
            line = nl + 1;
        }
        /* Keep the unterminated tail; a line longer than the buffer is a caller bug. */
        used = strlen(line);
        if (used == sizeof(buf) - 1)
            die("command line over %d bytes without a newline", LINE_MAX);
        memmove(buf, line, used);
    }
}
