// One capture thread owns the private X connection and reuses the JPEG buffer.
// XDamage wakes it on presentation instead of sampling on a fixed timer.
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/extensions/Xdamage.h>
#include <libyuv/scale_argb.h>
#include <poll.h>
#include <stdint.h>
#include <string.h>
#include <turbojpeg.h>

enum { WIDTH = 720, HEIGHT = 1280, OUT_W = 450, OUT_H = 800 };
static Display *display;
static Window root, window;
static Damage damage;
static int x, y;
static tjhandle encoder;
static unsigned char pixels[2][HEIGHT * WIDTH * 4], *jpeg;
static int current, valid, previous_full;

// The emulator can close a window between XQueryTree and XGetWindowAttributes.
static int window_error(Display *d, XErrorEvent *event) {
    return 0;
}

static int locate(void) {
    Window parent, top, *children = NULL, found = None;
    unsigned int count;
    if (!XQueryTree(display, root, &top, &parent, &children, &count)) return 0;
    for (unsigned int i = 0; i < count; ++i) {
        XWindowAttributes a;
        if (!XGetWindowAttributes(display, children[i], &a) || a.map_state != IsViewable ||
            a.width != WIDTH || a.height != HEIGHT) continue;
        // The GLX adapter's offscreen windows have the same size but are unmapped.
        found = children[i];
        x = a.x;
        y = a.y;
        XRaiseWindow(display, found);
        break;
    }
    if (children) XFree(children);
    if (window != found) valid = 0;
    window = found;
    return found != None;
}

static void wait_damage(void) {
    if (!damage) {
        poll(NULL, 0, 8);
        return;
    }
    struct pollfd fd = { .fd = ConnectionNumber(display), .events = POLLIN };
    if (!XPending(display)) poll(&fd, 1, 200);
    while (XPending(display)) {
        XEvent event;
        XNextEvent(display, &event);
    }
    XDamageSubtract(display, damage, None, None);
}

// Returns -1 if the window isn't ready, 0 for an unchanged image, or JPEG size.
// The returned pointer is borrowed until the next call.
long capture_frame(int check_window, unsigned char **out, int full) {
    const int w = full ? WIDTH : OUT_W, h = full ? HEIGHT : OUT_H;
    const int sampling = full ? TJSAMP_444 : TJSAMP_420;
    const size_t bytes = (size_t)w * h * 4;
    if (!display) {
        display = XOpenDisplay(NULL);
        if (!display) return -1;
        XSetErrorHandler(window_error);
        root = DefaultRootWindow(display);
        int event, error;
        if (XDamageQueryExtension(display, &event, &error))
            damage = XDamageCreate(display, root, XDamageReportNonEmpty);
        encoder = tjInitCompress();
        jpeg = tjAlloc(tjBufSize(WIDTH, HEIGHT, TJSAMP_444));
    }
    // A mode change needs a fresh frame even when Android is completely idle.
    if (check_window == 2 || full != previous_full) valid = 0;
    previous_full = full;
    if (!encoder || !jpeg || ((!window || check_window) && !locate())) return -1;
    if (valid) wait_damage();
    XImage *img = XGetImage(display, root, x, y, WIDTH, HEIGHT, AllPlanes, ZPixmap);
    if (!img) {
        window = None;
        return -1;
    }
    int failed = img->bits_per_pixel != 32 || img->red_mask != 0xff0000;
    if (!failed) {
        if (full && img->bytes_per_line == WIDTH * 4)
            memcpy(pixels[current], img->data, bytes);
        else
            failed = ARGBScale((const uint8_t *)img->data, img->bytes_per_line, WIDTH, HEIGHT,
                               pixels[current], w * 4, w, h, kFilterBilinear);
    }
    XDestroyImage(img);
    if (failed) return -1;
    if (valid && !memcmp(pixels[0], pixels[1], bytes)) return 0;
    unsigned long size = tjBufSize(w, h, sampling);
    if (tjCompress2(encoder, pixels[current], w, 0, h, TJPF_BGRX,
                    &jpeg, &size, sampling, full ? 95 : 88, TJFLAG_FASTDCT | TJFLAG_NOREALLOC)) return -1;
    *out = jpeg;
    valid = 1;
    current ^= 1;
    return (long)size;
}
