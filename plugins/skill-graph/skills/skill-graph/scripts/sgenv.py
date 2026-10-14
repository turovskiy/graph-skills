"""Runtime helpers shared by the skill-graph scripts: where we run (WSL, Windows, sandbox), path translation
between WSL and Windows, the persistent work folder and UTF-8 console output.

Standard library only, Python 3.8+.
"""
import json
import os
import re
import shutil
import subprocess
import sys

IS_WINDOWS = os.name == 'nt'


def utf8_stdio():
    """Windows consoles default to cp1252/cp866; the summaries carry Ukrainian text and skill descriptions."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, ValueError):
            pass


def is_wsl():
    if IS_WINDOWS:
        return False
    if os.environ.get('WSL_DISTRO_NAME') or os.environ.get('WSL_INTEROP'):
        return True
    try:
        with open('/proc/version', encoding='utf-8', errors='ignore') as f:
            return 'microsoft' in f.read().lower()
    except OSError:
        return False


SANDBOX = os.environ.get('SKILL_GRAPH_SANDBOX') or '/mnt/skills'  # override for tests


def is_sandbox():
    """claude.ai / Claude Desktop chat sandbox: installed skills are mounted under /mnt/skills."""
    return not IS_WINDOWS and os.path.isdir(SANDBOX)


def environment():
    if IS_WINDOWS:
        return 'windows'
    if is_sandbox():
        return 'sandbox'
    if is_wsl():
        return 'wsl'
    return 'macos' if sys.platform == 'darwin' else 'linux'


def default_work_dir():
    """A folder that survives between runs, so overrides.json (the verdicts) is reused on the next scan.

    /tmp and session scratchpads are wiped (WSL restarts clear /tmp), so the default lives in the user cache.
    """
    env = os.environ.get('SKILL_GRAPH_WORK')
    if env:
        return os.path.abspath(os.path.expanduser(env))
    if IS_WINDOWS:
        base = os.environ.get('LOCALAPPDATA') or os.path.expanduser(r'~\AppData\Local')
        return os.path.join(base, 'skill-graph')
    base = os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache')
    return os.path.join(base, 'skill-graph')


def posix(p):
    return p.replace('\\', '/')


_WIN_DRIVE = re.compile(r'^([A-Za-z]):[\\/](.*)$')
_WSL_UNC = re.compile(r'^(?:\\\\|//)(?:wsl\.localhost|wsl\$)[\\/][^\\/]+[\\/]?(.*)$', re.I)


def to_local_path(p):
    """Translate a path written by the other side of WSL into one this process can open.

    installed_plugins.json on Windows stores C:\\Users\\..., and a Windows Claude Code session started in a
    WSL folder stores \\\\wsl.localhost\\Ubuntu\\home\\...  Inside WSL both become /mnt/c/... and /home/...;
    on Windows a /mnt/c/... path becomes C:\\....
    """
    if not p:
        return p
    if IS_WINDOWS:
        m = re.match(r'^/mnt/([a-z])/(.*)$', p)
        if m:
            return m.group(1).upper() + ':\\' + m.group(2).replace('/', '\\')
        return p
    m = _WSL_UNC.match(p)
    if m:
        return '/' + posix(m.group(1))
    m = _WIN_DRIVE.match(p)
    if m and is_wsl():
        return '/mnt/' + m.group(1).lower() + '/' + posix(m.group(2))
    return p


def to_windows_path(p):
    """Path a Windows program (browser, explorer) can open for a file inside WSL."""
    if IS_WINDOWS or not is_wsl():
        return p
    if shutil.which('wslpath'):
        try:
            out = subprocess.run(['wslpath', '-w', os.path.abspath(p)], capture_output=True, text=True, timeout=10)
            if out.returncode == 0 and out.stdout.strip():
                return out.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    ap = os.path.abspath(p)
    m = re.match(r'^/mnt/([a-z])/(.*)$', ap)
    if m:
        return m.group(1).upper() + ':\\' + m.group(2).replace('/', '\\')
    distro = os.environ.get('WSL_DISTRO_NAME', 'Ubuntu')
    return '\\\\wsl.localhost\\' + distro + ap.replace('/', '\\')


def windows_home():
    """The Windows user profile folder as a path this process can open (None when there is no Windows side)."""
    env = os.environ.get('SKILL_GRAPH_WIN_HOME')
    if env:
        return to_local_path(env)
    if IS_WINDOWS:
        return os.path.expanduser('~')
    if not is_wsl():
        return None
    if shutil.which('cmd.exe'):
        try:
            # cwd on a Windows drive: cmd.exe refuses UNC working directories and prints a warning
            cwd = '/mnt/c' if os.path.isdir('/mnt/c') else None
            out = subprocess.run(['cmd.exe', '/d', '/c', 'echo %USERPROFILE%'], capture_output=True, text=True,
                                 timeout=15, cwd=cwd)
            val = out.stdout.strip().splitlines()[-1].strip() if out.stdout.strip() else ''
            if val and '%' not in val:
                local = to_local_path(val)
                if os.path.isdir(local):
                    return local
        except (OSError, subprocess.SubprocessError, IndexError):
            pass
    # interop disabled: pick the only profile that has Claude data
    users = '/mnt/c/Users'
    if os.path.isdir(users):
        hits = [os.path.join(users, u) for u in sorted(os.listdir(users))
                if os.path.isdir(os.path.join(users, u, '.claude')) or os.path.isdir(os.path.join(users, u, 'AppData', 'Roaming', 'Claude'))]
        if len(hits) == 1:
            return hits[0]
    return None


def windows_appdata(home):
    """%APPDATA% for a Windows profile folder given as a local path."""
    if IS_WINDOWS and os.environ.get('APPDATA'):
        return os.environ['APPDATA']
    return os.path.join(home, 'AppData', 'Roaming') if home else None


def read_json(path, default=None):
    try:
        with open(path, encoding='utf-8-sig') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default
