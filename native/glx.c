// The classic Android emulator copies pixels from GLX pbuffers. Mesa's
// radeonsi DRI3 path gives this translator a missing read buffer. Use
// unmapped X windows with the requested visual and dimensions instead.
// Loaded only in the host emulator process for the native OpenGL profile.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <GL/glx.h>

GLXFBConfig *glXGetFBConfigs(Display *d, int screen, int *count) {
    GLXFBConfig *(*get_configs)(Display *, int, int *) =
        dlsym(RTLD_NEXT, "glXGetFBConfigs");
    GLXFBConfig *configs = get_configs(d, screen, count);
    if (!configs) return NULL;
    int kept = 0;
    for (int i = 0; i < *count; i++) {
        int visual, red;
        if (!glXGetFBConfigAttrib(d, configs[i], GLX_VISUAL_ID, &visual) && visual &&
            !glXGetFBConfigAttrib(d, configs[i], GLX_RED_SIZE, &red) && red == 8)
            configs[kept++] = configs[i];
    }
    *count = kept;
    return configs;
}

GLXPbuffer glXCreatePbuffer(Display *d, GLXFBConfig config, const int *attrs) {
    int width = 1, height = 1;
    for (; attrs && *attrs; attrs += 2) {
        if (*attrs == GLX_PBUFFER_WIDTH) width = attrs[1];
        if (*attrs == GLX_PBUFFER_HEIGHT) height = attrs[1];
    }
    XVisualInfo *v = glXGetVisualFromFBConfig(d, config);
    if (!v) return None;
    Window root = RootWindow(d, v->screen);
    XSetWindowAttributes attr = {
        .colormap = XCreateColormap(d, root, v->visual, AllocNone),
    };
    Window window = XCreateWindow(d, root, 0, 0, width, height, 0, v->depth,
                                  InputOutput, v->visual, CWColormap | CWBorderPixel, &attr);
    XFreeColormap(d, attr.colormap);
    XFree(v);
    return window;
}

void glXDestroyPbuffer(Display *d, GLXPbuffer pbuffer) {
    XDestroyWindow(d, pbuffer);
}
