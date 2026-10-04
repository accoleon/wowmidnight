/*
 * no-relptr.so - an LD_PRELOAD shim that hides `zwp_relative_pointer_manager_v1` (and, when asked,
 * `zwp_pointer_constraints_v1`) from the process it is loaded into, so wine's winewayland.drv never
 * enters relative-pointer mode and keeps adopting absolute `wl_pointer.motion`.
 *
 * Why this is needed - wine 11.0, dlls/winewayland.drv/wayland_pointer.c:
 *   * `pointer_handle_motion()` begins `if (pointer->zwp_relative_pointer_v1) return;` - while a
 *     relative pointer object exists, every absolute motion is discarded, so a compositor-side
 *     absolute warp (`swaymsg 'seat - cursor set X Y'`) moves the cursor but nothing reaches the
 *     game.  That is item 326's defect.
 *   * The object is created in `wayland_pointer_update_constraint()` only when all three hold: the
 *     app has hidden the cursor (`!is_visible`), a pointer constraint is active on the focused
 *     window (`needs_lock`/`needs_confine`), and `process_wayland.zwp_relative_pointer_manager_v1`
 *     is non-NULL.  WoW hides the cursor and clips/locks the pointer, so all three do.
 *   * With the manager global absent the same function logs "zwp_relative_pointer_manager_v1 isn't
 *     supported, skipping relative motion", returns, and leaves
 *     `pointer->zwp_relative_pointer_v1 == NULL`; `WAYLAND_SetCursorPos()` also stops refusing (it
 *     bails out while a relative pointer exists).  So hiding the global is exactly the switch.
 *
 * Mechanism: hide the global from the registry *event dispatch*.
 *   * Wine binds globals in its `wl_registry` listener's `global` handler, which is the generated
 *     inline `wl_registry_add_listener()` -> the exported `wl_proxy_add_listener()`.
 *   * This shim interposes `wl_proxy_add_listener`.  For a `wl_registry` proxy it swaps in a
 *     2-entry wrapper (`global`, `global_remove`) that drops the `global` events whose interface
 *     name is hidden and forwards every other event (and every non-registry listener) to wine's own
 *     listener and data.
 *
 * Why NOT interpose `wl_registry_bind` and return a substitute proxy (the shape first tried): there
 * is no harmless substitute to return.
 *   * libwayland's `wl_proxy_marshal_array_flags()` aborts when an opcode is outside the interface's
 *     method table, so a proxy for a method-less dummy interface aborts wine at its first
 *     `get_relative_pointer`;
 *   * a proxy for the *real* interface re-creates the defect;
 *   * a proxy for a different interface is a server-side protocol error (the bind's interface name
 *     no longer matches the global);
 *   * returning NULL reaches wine's `zwp_relative_pointer_v1_add_listener(NULL, ...)`, a NULL deref.
 * Filtering the advertisement is the only shape that leaves wine a consistent world: it never
 * learns the protocol exists, exactly as if the compositor did not implement it.
 *
 * Activation (default OFF; built into trinitycore/wowclient:local and loaded only by an env switch):
 *   CLIENT_NO_RELPTR=1              - client.sh sets LD_PRELOAD to this file for the wine launch;
 *                                     `zwp_relative_pointer_manager_v1` is hidden.
 *   CLIENT_NO_RELPTR_CONSTRAINTS=1  - additionally hide `zwp_pointer_constraints_v1`, so wine never
 *                                     locks or confines the seat pointer and the absolute warp
 *                                     lands everywhere.  (Without it, wine may still lock the
 *                                     pointer while the cursor is hidden, which can keep the
 *                                     compositor from delivering the warp as absolute motion.)
 */

#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include <wayland-client.h>

typedef int (*wl_proxy_add_listener_t)(struct wl_proxy *proxy, void (**implementation)(void), void *data);

static wl_proxy_add_listener_t real_add_listener;

#define MAX_FILTERED 8

struct reg_entry
{
    struct wl_proxy *proxy;
    void (**orig)(void);
    void *orig_data;
    unsigned int nfiltered;
    uint32_t filtered[MAX_FILTERED];
};

static struct reg_entry *entries;
static unsigned int nentries, capentries;

static int hide_interface(const char *name)
{
    if (!name) return 0;
    if (strcmp(name, "zwp_relative_pointer_manager_v1") == 0) return 1;
    if (getenv("CLIENT_NO_RELPTR_CONSTRAINTS") &&
        strcmp(name, "zwp_pointer_constraints_v1") == 0) return 1;
    return 0;
}

static struct reg_entry *entry_for(struct wl_proxy *proxy)
{
    unsigned int i, cap;
    struct reg_entry *e, *grown;

    for (i = 0; i < nentries; i++)
        if (entries[i].proxy == proxy) return &entries[i];

    if (nentries == capentries)
    {
        cap = capentries ? capentries * 2 : 4;
        grown = realloc(entries, (size_t)cap * sizeof(*grown));
        if (!grown) return NULL;
        entries = grown;
        capentries = cap;
    }
    e = &entries[nentries++];
    memset(e, 0, sizeof(*e));
    e->proxy = proxy;
    return e;
}

/* the replacement wl_registry listener's two ops (the array layout libwayland dispatches through) */
static void filter_global(void *data, struct wl_registry *registry, uint32_t name,
                          const char *interface, uint32_t version)
{
    struct reg_entry *e = data;

    if (hide_interface(interface))
    {
        if (e->nfiltered < MAX_FILTERED) e->filtered[e->nfiltered++] = name;
        return;
    }
    if (e->orig && e->orig[0])
        ((void (*)(void *, struct wl_registry *, uint32_t, const char *, uint32_t))
             e->orig[0])(e->orig_data, registry, name, interface, version);
}

static void filter_global_remove(void *data, struct wl_registry *registry, uint32_t name)
{
    struct reg_entry *e = data;
    unsigned int i;

    for (i = 0; i < e->nfiltered; i++)
        if (e->filtered[i] == name) return; /* a global we never let through */
    if (e->orig && e->orig[1])
        ((void (*)(void *, struct wl_registry *, uint32_t))
             e->orig[1])(e->orig_data, registry, name);
}

int wl_proxy_add_listener(struct wl_proxy *proxy, void (**implementation)(void), void *data)
{
    static void (*wrapped[2])(void);
    const char *cls;
    struct reg_entry *e;

    if (!real_add_listener)
        real_add_listener = (wl_proxy_add_listener_t)dlsym(RTLD_NEXT, "wl_proxy_add_listener");
    if (!real_add_listener) return -1;

    cls = proxy ? wl_proxy_get_class(proxy) : NULL;
    if (cls && strcmp(cls, "wl_registry") == 0)
    {
        e = entry_for(proxy);
        if (e)
        {
            e->orig = implementation;
            e->orig_data = data;
            wrapped[0] = (void (*)(void))filter_global;
            wrapped[1] = (void (*)(void))filter_global_remove;
            return real_add_listener(proxy, wrapped, e);
        }
        /* allocation failed: fall through and behave normally rather than break the client */
    }
    return real_add_listener(proxy, implementation, data);
}
