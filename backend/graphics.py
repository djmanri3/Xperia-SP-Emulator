"""Private X display and per-emulator Mesa selection."""
import os
from pathlib import Path
import secrets
import subprocess as sp
import time


def emulator_env(mode):
    if mode == 'opengl':
        return {'LD_PRELOAD': '/app/glx.so'}
    if mode == 'vulkan':
        return {'MESA_LOADER_DRIVER_OVERRIDE': 'zink'}
    if mode == 'software':
        return {'LIBGL_ALWAYS_SOFTWARE': '1'}
    raise ValueError(f'Unsupported XPERIA_GPU mode: {mode}')


def modes():
    return [*os.getenv('XPERIA_GPU_MODES', '').split(), 'software']


def preference(directory):
    try:
        mode = (directory / 'graphics.conf').read_text().strip()
    except FileNotFoundError:
        mode = os.getenv('XPERIA_GPU', 'software')
    return mode if mode in modes() else 'auto'


def selected(directory):
    mode = preference(directory)
    return modes()[0] if mode == 'auto' else mode


def save_preference(directory, mode):
    if mode not in ['auto', *modes()]:
        raise ValueError('Motor gráfico no disponible')
    tmp = directory / 'graphics.tmp'
    tmp.write_text(mode + '\n')
    tmp.replace(directory / 'graphics.conf')


def probe(mode):
    # The GLX workaround is for Goldfish only. Keep the compositor on native GL.
    env = os.environ.copy()
    if mode == 'vulkan':
        env.update(emulator_env(mode))
    info = sp.run(['glxinfo', '-B'], env=env, capture_output=True, text=True, timeout=5)
    renderer = next((s for s in info.stdout.splitlines() if s.startswith('OpenGL renderer string:')), '')
    if (info.returncode or 'Accelerated: yes' not in info.stdout or not renderer
            or ('zink' in renderer.lower()) != (mode == 'vulkan')):
        raise RuntimeError(f'{mode} hardware unavailable: {renderer or info.stderr[:300]}')
    print(renderer, flush=True)


def wait_socket(path, process):
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError(f'{process.args[0]} exited during startup')
        if path.is_socket():
            return
        time.sleep(.05)
    raise RuntimeError(f'Timeout waiting for {path}')


def start(mode):
    if mode not in ('auto', 'software', 'opengl', 'vulkan'):
        raise ValueError(f'Unsupported XPERIA_GPU mode: {mode}')
    os.environ['DISPLAY'] = ':9'
    os.environ.pop('XPERIA_GPU_MODES', None)
    children = []
    if mode != 'software':
        try:
            if not os.access('/dev/dri/renderD128', os.R_OK | os.W_OK):
                raise RuntimeError('No accessible DRM render node')
            runtime = Path('/tmp/weston')
            runtime.mkdir(mode=0o700, exist_ok=True)
            os.environ.update(XDG_RUNTIME_DIR=str(runtime), WAYLAND_DISPLAY='wayland-sp',
                              XAUTHORITY=str(runtime / 'Xauthority'))
            sp.run(['xauth', 'add', ':9', '.', secrets.token_hex(16)], check=True)
            children.append(sp.Popen(['weston', '--backend=headless', '--renderer=gl',
                                      '--width=1100', '--height=1600', '--socket=wayland-sp',
                                      '--shell=kiosk-shell.so', '--idle-time=0', '--no-config']))
            wait_socket(runtime / 'wayland-sp', children[-1])
            children.append(sp.Popen(['Xwayland', ':9', '-geometry', '1100x1600', '-nolisten',
                                      'tcp', '-noreset', '-auth', os.environ['XAUTHORITY']]))
            wait_socket(Path('/tmp/.X11-unix/X9'), children[-1])
            available = []
            for candidate in ('vulkan', 'opengl'):
                try:
                    probe(candidate)
                    available.append(candidate)
                except (RuntimeError, sp.TimeoutExpired) as exc:
                    print(exc, flush=True)
            if not available or (mode != 'auto' and mode not in available):
                raise RuntimeError(f'No suitable accelerated renderer for {mode}')
            os.environ['XPERIA_GPU_MODES'] = ' '.join(available)
            return available[0] if mode == 'auto' else mode
        except (OSError, RuntimeError, sp.SubprocessError) as exc:
            for child in reversed(children):
                child.terminate()
                child.wait()
            if mode != 'auto':
                raise
            print(f'Falling back to software: {exc}', flush=True)
            for key in ('XAUTHORITY', 'WAYLAND_DISPLAY', 'XDG_RUNTIME_DIR'):
                os.environ.pop(key, None)
    display = sp.Popen(['Xvfb', ':9', '-screen', '0', '1100x1600x24', '-nolisten', 'tcp'])
    wait_socket(Path('/tmp/.X11-unix/X9'), display)
    return 'software'


if __name__ == '__main__':
    default = start(os.getenv('XPERIA_GPU', 'software'))
    print('Default graphics mode:', default, flush=True)
    os.execl('/bin/sh', 'sh', 'start-engine.sh', 'display-ready')
