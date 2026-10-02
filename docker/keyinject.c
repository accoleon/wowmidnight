/*
 * keyinject - inject keystrokes into a Wayland compositor through
 * zwp_virtual_keyboard_v1, uploading the standard evdev keymap.
 *
 * Why this exists (docs/client-input-isolation.md): the client slice's "sway" mode must send
 * keys to a Wine client whose winewayland.drv derives the Windows scancode from the keycode
 * number and ignores keysyms for key events (dlls/winewayland.drv/wayland_keyboard.c,
 * keyboard_handle_key -> key2scan(key), which returns the number itself for keys <= KEY_KPDOT).
 * The only tools available were
 *   - dotool, which writes to a *kernel* uinput device: the device is kernel-global, so its
 *     keystrokes reach whatever the HOST's compositor has focused (the 2026-09-29 incident);
 *   - wtype 0.4, which uploads a synthetic, positionally renumbered keymap (`<K1> = 9, <K2> = 10,
 *     ...`) and therefore sends the wrong numbers to wine.
 * This tool is the third option: the compositor's own virtual-keyboard protocol, which stays
 * inside the compositor (no kernel device exists, so nothing can reach the host), with a keymap
 * that is a real `evdev`/`pc105` layout - so `key2scan` gets true evdev keycodes.
 *
 * Wire conventions, read from the sources rather than guessed:
 *   - wlroots types/wlr_virtual_keyboard_v1.c passes the request's `key` through unchanged into
 *     the seat keyboard event, exactly as backend/libinput/keyboard.c passes
 *     libinput_event_keyboard_get_key() through - i.e. the wire value is the **evdev keycode**,
 *     the same number dotool writes into uinput. libxkbcommon's keycodes are 8 higher, so every
 *     keycode derived from the keymap is sent as `xkb_code - 8` (which is also what wayvnc's
 *     src/keyboard.c does: `zwp_virtual_keyboard_v1_key(vk, 0, code - 8, ...)`).
 *   - the keymap must be uploaded before the first key or the compositor raises
 *     ZWP_VIRTUAL_KEYBOARD_V1_ERROR_NO_KEYMAP.
 *
 * Usage (one process per invocation; the keymap is re-uploaded each time, as wayvnc does):
 *   keyinject [-l <layout>] [-d <press-ms>] [-D <inter-key-ms>] <command>...
 * Commands (each takes exactly one argument, so one invocation can sequence a whole action group):
 *   key <spec>        tap a key: a keysym name (Return, Up, F4, a), `k:<evdev code>`, or a chord
 *                     `ctrl+alt+F4` / `k:29+k:56+k:62` (every component but the last is held down)
 *   type <text>       type literal text through the keymap (shift as the layout requires)
 *   sleep <ms>        pause between events
 * Example: keyinject key k:28 type "/wth dump" sleep 300 key k:28
 *
 * `-D` defaults to 12 ms because the game drops characters if they arrive faster than its edit box
 * processes them (measured 2026-09-30 in the client slice: an unpaced `/wth dump` reached it as
 * `/el`/`dump`, i.e. a slash command minus its command word). `-d` (press→release, default 20 ms) is
 * per key; `-D` is between keys.
 * Exits non-zero with a message if the compositor lacks the protocol, the keymap has no key for
 * a requested keysym, or the connection fails.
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
#include <sys/mman.h>

#include <wayland-client.h>
#include <xkbcommon/xkbcommon.h>

#include "virtual-keyboard-unstable-v1-client-protocol.h"

#define KEY_PRESSED 1
#define KEY_RELEASED 0

static struct wl_display *display;
static struct wl_registry *registry;
static struct zwp_virtual_keyboard_manager_v1 *vk_manager;
static struct wl_seat *seat;

static struct zwp_virtual_keyboard_v1 *vk;
static struct xkb_keymap *keymap;
static struct xkb_state *state;
static int press_ms = 20;  /* between press and release of a tap */
static int inter_key_ms = 12; /* between typed characters; the game drops faster input (see above) */

static void die(const char *fmt, ...) __attribute__((format(printf, 1, 2), noreturn));
static void die(const char *fmt, ...)
{
    va_list ap;
    fputs("keyinject: ", stderr);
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

/* ---------------------------------------------------------------- keymap */

static struct xkb_keymap *build_keymap(const char *layout)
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
    return km;
}

static void upload_keymap(void)
{
    char *text = xkb_keymap_get_as_string(keymap, XKB_KEYMAP_FORMAT_TEXT_V1);
    if (!text)
        die("cannot serialize the keymap");
    size_t len = strlen(text) + 1;

    int fd = memfd_create("keyinject-keymap", MFD_CLOEXEC);
    if (fd < 0)
        die("memfd_create: %s", strerror(errno));
    if (write(fd, text, len) != (ssize_t)len)
        die("writing the keymap to a memfd: %s", strerror(errno));
    if (lseek(fd, 0, SEEK_SET) != 0)
        die("seeking the keymap memfd: %s", strerror(errno));

    zwp_virtual_keyboard_v1_keymap(vk, WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1, fd, (uint32_t)len);
    close(fd);
    free(text);
    wl_display_roundtrip(display); /* let the compositor compile it before any key */
}

/* ------------------------------------------------------------- key events */

static void send_key(uint32_t evdev, uint32_t pressed)
{
    zwp_virtual_keyboard_v1_key(vk, now_ms(), evdev, pressed);
    wl_display_flush(display);
}

/* Keep the compositor's modifier state in step with the keys we synthesize, the way a real
 * keyboard would report it (libinput does this per event; a virtual keyboard must ask). */
static void send_modifiers(void)
{
    uint32_t depressed = xkb_state_serialize_mods(state, XKB_STATE_MODS_DEPRESSED);
    uint32_t latched = xkb_state_serialize_mods(state, XKB_STATE_MODS_LATCHED);
    uint32_t locked = xkb_state_serialize_mods(state, XKB_STATE_MODS_LOCKED);
    uint32_t group = xkb_state_serialize_layout(state, XKB_STATE_LAYOUT_EFFECTIVE);
    zwp_virtual_keyboard_v1_modifiers(vk, depressed, latched, locked, group);
    wl_display_flush(display);
}

static void tap_xkb(xkb_keycode_t code)
{
    send_key(code - 8, KEY_PRESSED);
    if (press_ms > 0)
        usleep((useconds_t)press_ms * 1000);
    send_key(code - 8, KEY_RELEASED);
}

/* The key that carries a keysym, plus the modifier mask its level needs.  `level` is the 0-based
 * libxkbcommon level; `need` is the mask xkb_keymap_key_get_mods_for_level reports. */
struct key_hit {
    xkb_keycode_t code;
    int level;
    xkb_mod_mask_t need;
};

/* The FIRST keycode (ascending) that carries the keysym wins: the main keyboard area before the
 * keypad, and level 0 of that key before level 1.  It is deliberately not "the lowest level" - the
 * keypad's paren keys (`<KPRN>`/`<KPPR>`, evdev 179/180, which no real keyboard has) carry the same
 * keysyms as Shift+`9`/Shift+`0` at level 0, so preferring the lower level resolved `(` to a key wine
 * has no scancode for and the character disappeared without a trace: `type '/run SetLFGRoles(2)'`
 * arrived as `/run SetLFGRoles2` (measured 2026-10-01, slice `xfreeinput`), while `key shift+9` - which
 * resolves `9` and holds Shift explicitly - produced `(`. */
static bool key_for_keysym(xkb_keysym_t want, struct key_hit *out)
{
    xkb_keycode_t min = xkb_keymap_min_keycode(keymap);
    xkb_keycode_t max = xkb_keymap_max_keycode(keymap);

    for (xkb_keycode_t k = min; k <= max; k++) {
        int levels = xkb_keymap_num_levels_for_key(keymap, k, 0);
        for (int level = 0; level < levels; level++) {
            const xkb_keysym_t *syms = NULL;
            int n = xkb_keymap_key_get_syms_by_level(keymap, k, 0, level, &syms);
            for (int i = 0; i < n; i++) {
                if (syms[i] != want)
                    continue;
                xkb_mod_mask_t masks[8];
                int nm = xkb_keymap_key_get_mods_for_level(keymap, k, 0, level, masks, 8);
                out->code = k;
                out->level = level;
                out->need = nm > 0 ? masks[0] : 0;
                return true;
            }
        }
    }
    return false;
}

/* Press the candidates whose individual modifier bit the level requires, verifying with the xkb
 * state that the key now produces the wanted keysym; returns how many were pressed. */
static const xkb_keysym_t mod_keysyms[] = {
    XKB_KEY_Shift_L, XKB_KEY_Control_L, XKB_KEY_Alt_L, XKB_KEY_ISO_Level3_Shift,
    XKB_KEY_Super_L,
};
static xkb_keycode_t pressed_mods[8];
static int pressed_mods_n;

static void press_mods_for(xkb_keysym_t want, xkb_mod_mask_t need, xkb_keycode_t key)
{
    for (size_t i = 0; i < sizeof(mod_keysyms) / sizeof(mod_keysyms[0]); i++) {
        struct key_hit hit;
        if (!key_for_keysym(mod_keysyms[i], &hit))
            continue;
        xkb_mod_mask_t bit = 0;
        {
            struct xkb_state *probe = xkb_state_new(keymap);
            xkb_state_update_key(probe, hit.code, XKB_KEY_DOWN);
            bit = xkb_state_serialize_mods(probe, XKB_STATE_MODS_DEPRESSED);
            xkb_state_unref(probe);
        }
        if (!bit || (need & bit) != bit)
            continue;
        /* Already down - a chord the caller built itself holds it, say.  Pressing one keycode twice
         * without a release between is a protocol violation, and the state already has its effect. */
        {
            bool held = false;
            for (int j = 0; j < pressed_mods_n; j++)
                if (pressed_mods[j] == hit.code)
                    held = true;
            if (held)
                continue;
        }
        xkb_state_update_key(state, hit.code, XKB_KEY_DOWN);
        send_key(hit.code - 8, KEY_PRESSED);
        pressed_mods[pressed_mods_n++] = hit.code;
        send_modifiers();
        /* Stop as soon as the wanted keysym actually comes out of the key. */
        if (xkb_state_key_get_one_sym(state, key) == want)
            break;
    }
}

static void release_mods(void)
{
    while (pressed_mods_n > 0) {
        xkb_keycode_t code = pressed_mods[--pressed_mods_n];
        send_key(code - 8, KEY_RELEASED);
        xkb_state_update_key(state, code, XKB_KEY_UP);
        send_modifiers();
    }
}

/* Tap a key at the level its keysym needs, pressing (and releasing) that level's modifiers around it -
 * a real keyboard's own sequence for a shifted character.  `want` is the keysym the caller asked for
 * (XKB_KEY_NoSymbol when the caller named the key by evdev code), and it drives press_mods_for's
 * verification that the modifier actually produced that character. */
static void tap_hit(struct key_hit const *hit, xkb_keysym_t want)
{
    if (hit->need)
        press_mods_for(want, hit->need, hit->code);
    tap_xkb(hit->code);
    release_mods();
}

static void type_codepoint(uint32_t cp)
{
    xkb_keysym_t want = xkb_utf32_to_keysym(cp);
    if (want == XKB_KEY_NoSymbol)
        die("cannot map U+%04X to a keysym", cp);

    struct key_hit hit;
    if (!key_for_keysym(want, &hit)) {
        char name[64];
        xkb_keysym_get_name(want, name, sizeof(name));
        die("the keymap has no key for U+%04X (keysym %s)", cp, name);
    }

    tap_hit(&hit, want);
}

/* UTF-8 decoding: the CLI is UTF-8 and so is xkb_utf32_to_keysym's input. */
static uint32_t next_codepoint(const char **s)
{
    const unsigned char *p = (const unsigned char *)*s;
    uint32_t cp;
    int extra;

    if (p[0] < 0x80) {
        *s += 1;
        return p[0];
    } else if ((p[0] & 0xE0) == 0xC0) {
        cp = p[0] & 0x1F; extra = 1;
    } else if ((p[0] & 0xF0) == 0xE0) {
        cp = p[0] & 0x0F; extra = 2;
    } else if ((p[0] & 0xF8) == 0xF0) {
        cp = p[0] & 0x07; extra = 3;
    } else {
        *s += 1;
        return 0xFFFD;
    }
    for (int i = 1; i <= extra; i++) {
        if ((p[i] & 0xC0) != 0x80) {
            *s += 1;
            return 0xFFFD;
        }
        cp = (cp << 6) | (p[i] & 0x3F);
    }
    *s += 1 + extra;
    return cp;
}

/* ------------------------------------------------------------ spec parsing */

/* A spec is `k:<evdev>`, a keysym name, or a `mod+mod+key` chord.  Resolving one yields the key *and*
 * the modifier level it needs, so a name like `parenleft` or `underscore` behaves like the real chord
 * a keyboard would send (Shift+`9`, Shift+`-`) instead of tapping an unshifted key. */
static struct key_hit hit_for_spec(const char *spec, xkb_keysym_t *want)
{
    struct key_hit hit;
    *want = XKB_KEY_NoSymbol;
    if (strncmp(spec, "k:", 2) == 0) {
        char *end = NULL;
        long code = strtol(spec + 2, &end, 10);
        if (!end || *end || code <= 0 || code > 255)
            die("bad keycode '%s' (expected k:<1-255>)", spec);
        hit.code = (xkb_keycode_t)code + 8;
        hit.level = 0;
        hit.need = 0;
        return hit;
    }
    xkb_keysym_t sym = xkb_keysym_from_name(spec, XKB_KEYSYM_CASE_INSENSITIVE);
    if (sym == XKB_KEY_NoSymbol)
        die("unknown key '%s' - name an xkb keysym (Return, Up, F4, a) or k:<evdev code>", spec);
    if (!key_for_keysym(sym, &hit)) {
        char name[64];
        xkb_keysym_get_name(sym, name, sizeof(name));
        die("the keymap has no key for '%s' (keysym %s)", spec, name);
    }
    *want = sym;
    return hit;
}

static void tap_spec(const char *spec)
{
    if (!strchr(spec, '+')) {
        xkb_keysym_t want;
        struct key_hit hit = hit_for_spec(spec, &want);
        tap_hit(&hit, want);
        return;
    }

    /* chord: every component but the last is held down while the last is tapped.  Components are
     * ordinary key specs (`ctrl+alt+F4`, or `k:29+k:56+k:62` for callers that already hold evdev
     * codes, which client.sh does). */
    char buf[128];
    if (strlen(spec) >= sizeof(buf))
        die("chord too long: %s", spec);
    strcpy(buf, spec);

    char *parts[9];
    int parts_n = 0;
    parts[parts_n++] = buf;
    for (char *p = buf; *p; p++) {
        if (*p == '+') {
            *p = '\0';
            if (parts_n >= (int)(sizeof(parts) / sizeof(parts[0])) - 1)
                die("chord has too many components: %s", spec);
            parts[parts_n++] = p + 1;
        }
    }
    if (parts_n < 2 || parts[parts_n - 1][0] == '\0')
        die("chord '%s' names no key", spec);

    xkb_keycode_t held[8];
    int held_n = 0;
    for (int i = 0; i < parts_n - 1; i++) {
        xkb_keysym_t ignored;
        struct key_hit hit = hit_for_spec(parts[i], &ignored);
        xkb_keycode_t code = hit.code;
        xkb_state_update_key(state, code, XKB_KEY_DOWN);
        send_key(code - 8, KEY_PRESSED);
        send_modifiers();
        held[held_n++] = code;
    }
    {
        xkb_keysym_t want;
        struct key_hit hit = hit_for_spec(parts[parts_n - 1], &want);
        tap_hit(&hit, want);
    }
    while (held_n > 0) {
        xkb_keycode_t code = held[--held_n];
        send_key(code - 8, KEY_RELEASED);
        xkb_state_update_key(state, code, XKB_KEY_UP);
        send_modifiers();
    }
}

/* --------------------------------------------------------------------- main */

static void usage(const char *argv0)
{
    die("usage: %s [-l layout] [-d press-ms] [-D inter-key-ms] "
        "key <spec> | type <text> | sleep <ms>", argv0);
}

int main(int argc, char **argv)
{
    const char *layout = getenv("KEYINJECT_LAYOUT") ? getenv("KEYINJECT_LAYOUT") : "us";
    int opt;

    while ((opt = getopt(argc, argv, "l:d:D:")) != -1) {
        switch (opt) {
        case 'l': layout = optarg; break;
        case 'd': press_ms = atoi(optarg); break;
        case 'D': inter_key_ms = atoi(optarg); break;
        default: usage(argv[0]);
        }
    }
    if (press_ms < 0)
        press_ms = 0;
    if (inter_key_ms < 0)
        inter_key_ms = 0;
    if (optind >= argc)
        usage(argv[0]);

    display = wl_display_connect(NULL);
    if (!display)
        die("cannot connect to the compositor (WAYLAND_DISPLAY=%s)",
            getenv("WAYLAND_DISPLAY") ? getenv("WAYLAND_DISPLAY") : "<unset>");
    registry = wl_display_get_registry(display);
    wl_registry_add_listener(registry, &registry_listener, NULL);
    wl_display_roundtrip(display);

    if (!vk_manager)
        die("the compositor does not support the virtual keyboard protocol "
            "(zwp_virtual_keyboard_manager_v1)");
    if (!seat)
        die("the compositor announced no seat");

    vk = zwp_virtual_keyboard_manager_v1_create_virtual_keyboard(vk_manager, seat);
    if (!vk)
        die("creating the virtual keyboard failed");

    keymap = build_keymap(layout);
    state = xkb_state_new(keymap);
    if (!state)
        die("cannot create an xkb state");
    upload_keymap();

    /* One invocation does a whole sequence, so a caller pays one keymap upload per action group:
     *   keyinject key k:28 type "/wth dump" sleep 300 key k:28
     * Each command takes exactly one argument (`type` therefore receives its text whole). */
    for (int i = optind; i < argc; i++) {
        if (strcmp(argv[i], "key") == 0) {
            if (++i >= argc)
                die("'key' needs a spec");
            tap_spec(argv[i]);
        } else if (strcmp(argv[i], "type") == 0) {
            if (++i >= argc)
                die("'type' needs text");
            const char *s = argv[i];
            while (*s) {
                type_codepoint(next_codepoint(&s));
                if (inter_key_ms > 0 && *s) /* pace only between characters, not after the last */
                    usleep((useconds_t)inter_key_ms * 1000);
            }
        } else if (strcmp(argv[i], "sleep") == 0) {
            if (++i >= argc)
                die("'sleep' needs milliseconds");
            usleep((useconds_t)atoi(argv[i]) * 1000);
        } else {
            die("unknown command '%s'", argv[i]);
        }
    }

    /* Sync so the compositor has processed every request before we disconnect and the virtual
     * keyboard (and its keymap) is destroyed. */
    wl_display_roundtrip(display);
    wl_display_flush(display);
    wl_display_disconnect(display);
    return 0;
}
