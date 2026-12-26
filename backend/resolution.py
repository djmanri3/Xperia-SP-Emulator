"""Logical Android display inside Goldfish's fixed 720 x 1280 framebuffer."""

def fit(width, height):
    if any(type(n) is not int or not 1 <= n <= 32768 for n in (width, height)):
        raise ValueError('Tamaño de ventana no válido')
    # Preserve usable controls at 320 dpi and bound the guest's graphics memory.
    # WindowManager limits each axis to twice the physical dimension.
    ratio = max(1/2.5, min(2.5, width / height))
    scale = max(height, 640, 640 / ratio)
    scale = min(scale, 1920, 1440 / ratio)
    return round(scale * ratio), round(scale)


def apply(adb, legacy, directory, size):
    marker = directory / '.window-size'
    if size:
        marker.touch()
    elif not marker.exists():
        return
    # Jelly Bean moved display-size from am to wm in API 18.
    command = ('am', 'display-size') if legacy else ('wm', 'size')
    result = adb('shell', *command, '%dx%d' % size if size else 'reset', timeout=12)
    if result:
        raise RuntimeError(result[:200])
    if not size:
        marker.unlink(missing_ok=True)
