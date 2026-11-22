/* A Vulkan layer that gives every graphics card one made-up name (owner, 2026-11-22: "can we not also sandbox ... graphics name";
 * linux/sandbox_hardware.py compiles it for an account, linux/sandbox.sh turns it on inside with VK_INSTANCE_LAYERS).
 *
 * Wine's display devices (EnumDisplayDevices, WMI's Win32_VideoController, and so the anti-cheat's gpu line, the game's report and the
 * analytics' mid2) take the graphics card's name from the Vulkan driver's deviceName, which Mesa spells the Linux way ("Intel(R)
 * Graphics (RPL-S)"). DXVK's own override (dxgi.customDeviceDesc) doesn't reach them. This layer wraps vkGetPhysicalDeviceProperties,
 * ...2 and ...2KHR and writes the first line of the file /etc/opt/vklayer/name (inside the sandbox) over deviceName; nothing else is touched.
 * No Vulkan headers: only the pieces of the loader/layer interface it needs, as in vk_layer.h.
 */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef void (*Fn)(void);
typedef Fn (*GetProc)(void *, const char *);
typedef struct { int32_t sType; const void *pNext; } Header;
typedef struct { int32_t sType; void *pNext; uint32_t version; GetProc gipa; GetProc gdpa; GetProc gpdpa; } Negotiate;
typedef struct Link { struct Link *pNext; GetProc next_gipa; GetProc next_gpdpa; } Link;
typedef struct { int32_t sType; const void *pNext; int32_t function; Link *link; } LayerCreateInfo;
typedef int (*CreateInstance)(const void *, const void *, void **);
typedef void (*GetProps)(void *, void *);

enum { LOADER_INSTANCE_CREATE_INFO = 47, LAYER_LINK_INFO = 0, DEVICE_NAME_AT = 20, DEVICE_NAME_LEN = 256, PROPS2_AT = 16 };

static GetProc next_gipa, next_gpdpa;
static GetProps real_props, real_props2, real_props2khr;

static char name[DEVICE_NAME_LEN];
static int loaded;

static void rename_device(void *props, int at)
{
    if (!loaded) {
        FILE *f = fopen("/etc/opt/vklayer/name", "r");
        if (f) {
            if (fgets(name, sizeof name, f)) name[strcspn(name, "\n")] = 0;
            fclose(f);
        }
        loaded = 1;
    }
    if (props && name[0]) {
        char *dst = (char *)props + at + DEVICE_NAME_AT;
        memcpy(dst, name, DEVICE_NAME_LEN);
    }
}

static void props(void *pd, void *p) { real_props(pd, p); rename_device(p, 0); }
static void props2(void *pd, void *p) { real_props2(pd, p); rename_device(p, PROPS2_AT); }
static void props2khr(void *pd, void *p) { real_props2khr(pd, p); rename_device(p, PROPS2_AT); }

static int create_instance(const void *info, const void *alloc, void **instance)
{
    for (const Header *h = info; h; h = h->pNext) {
        const LayerCreateInfo *l = (const LayerCreateInfo *)h;
        if (h->sType == LOADER_INSTANCE_CREATE_INFO && l->function == LAYER_LINK_INFO && l->link) {
            next_gipa = l->link->next_gipa;
            next_gpdpa = l->link->next_gpdpa;
            ((LayerCreateInfo *)l)->link = l->link->pNext;   /* the next layer's turn */
            break;
        }
    }
    CreateInstance next = next_gipa ? (CreateInstance)next_gipa(NULL, "vkCreateInstance") : NULL;
    return next ? next(info, alloc, instance) : -3;   /* VK_ERROR_INITIALIZATION_FAILED */
}

static Fn wrap(void *instance, const char *name, int physical_only)
{
    if (!strcmp(name, "vkGetPhysicalDeviceProperties") && next_gipa) {
        if (!real_props) real_props = (GetProps)next_gipa(instance, name);
        return real_props ? (Fn)props : NULL;
    }
    if (!strcmp(name, "vkGetPhysicalDeviceProperties2") && next_gipa) {
        if (!real_props2) real_props2 = (GetProps)next_gipa(instance, name);
        return real_props2 ? (Fn)props2 : NULL;
    }
    if (!strcmp(name, "vkGetPhysicalDeviceProperties2KHR") && next_gipa) {
        if (!real_props2khr) real_props2khr = (GetProps)next_gipa(instance, name);
        return real_props2khr ? (Fn)props2khr : NULL;
    }
    if (physical_only) return next_gpdpa ? next_gpdpa(instance, name) : NULL;
    if (!strcmp(name, "vkCreateInstance")) return (Fn)create_instance;
    return next_gipa ? next_gipa(instance, name) : NULL;
}

static Fn get_instance_proc(void *instance, const char *name) { return wrap(instance, name, 0); }
static Fn get_physical_proc(void *instance, const char *name) { return wrap(instance, name, 1); }

__attribute__((visibility("default"))) int vkNegotiateLoaderLayerInterfaceVersion(Negotiate *n)
{
    if (n->version > 2) n->version = 2;
    n->gipa = get_instance_proc;
    n->gdpa = NULL;   /* no device-level function is wrapped */
    n->gpdpa = get_physical_proc;
    return 0;
}
