#!/usr/bin/env python3
"""Open the built page in the user's browser, wherever Claude runs.

Usage:
  python3 open_page.py [PATH] [--work DIR] [--copy-to-windows] [--print-only]

  WSL      the Windows default browser opens the file through \\\\wsl.localhost\\<distro>\\...;
           --copy-to-windows first copies it to %LOCALAPPDATA%\\skill-graph (for browsers or policies that refuse
           network-drive files)
  Windows  os.startfile (default browser)
  macOS    open;  Linux desktop  xdg-open
  no GUI   (sandbox, SSH, CI) prints the path only

Prints JSON: {opened, method, path, browser_path}.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sgenv  # noqa: E402


def run(cmd, cwd=None):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=20)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def open_wsl(path, copy):
    target = path
    if copy:
        wh = sgenv.windows_home()
        if not wh:
            return False, 'no-windows-home', path, None
        dest_dir = os.path.join(wh, 'AppData', 'Local', 'skill-graph')
        os.makedirs(dest_dir, exist_ok=True)
        target = os.path.join(dest_dir, os.path.basename(path))
        shutil.copyfile(path, target)
    win = sgenv.to_windows_path(target)
    if shutil.which('wslview') and run(['wslview', target]):
        return True, 'wslview', target, win
    # Windows tools refuse a UNC working directory, so run them from a Windows drive. cmd.exe "start" is avoided:
    # WSL interop re-quotes its empty "" title argument and the call breaks.
    cwd = '/mnt/c' if os.path.isdir('/mnt/c') else None
    if shutil.which('explorer.exe'):
        run(['explorer.exe', win], cwd=cwd)  # explorer.exe exits with 1 even on success
        return True, 'explorer.exe', target, win
    if shutil.which('powershell.exe'):
        lit = "'" + win.replace("'", "''") + "'"
        if run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', 'Start-Process -FilePath ' + lit], cwd=cwd):
            return True, 'powershell Start-Process', target, win
    return False, 'no-interop', target, win


def main():
    sgenv.utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('path', nargs='?')
    ap.add_argument('--work', help='work folder (default: %s)' % sgenv.default_work_dir())
    ap.add_argument('--copy-to-windows', action='store_true')
    ap.add_argument('--print-only', action='store_true')
    a = ap.parse_args()
    path = os.path.abspath(a.path or os.path.join(a.work or sgenv.default_work_dir(), 'skill-graph.html'))
    if not os.path.isfile(path):
        sys.exit('page not found: %s (run build_graph.py first)' % path)

    env = sgenv.environment()
    opened, method, target, bpath = False, 'print-only', path, sgenv.to_windows_path(path) if env == 'wsl' else path
    if not a.print_only:
        if env == 'wsl':
            opened, method, target, bpath = open_wsl(path, a.copy_to_windows)
        elif env == 'windows':
            try:
                os.startfile(path)  # noqa: only on Windows
                opened, method = True, 'startfile'
            except OSError:
                pass
        elif env == 'macos':
            opened, method = run(['open', path]), 'open'
        elif env == 'linux' and (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')) and shutil.which('xdg-open'):
            opened, method = run(['xdg-open', path]), 'xdg-open'
        else:
            method = 'no-gui'
    print(json.dumps(dict(opened=opened, method=method, env=env, path=target, browser_path=bpath), ensure_ascii=False))


if __name__ == '__main__':
    main()
