#!/usr/bin/env python3
"""Scan installed Claude skills, commands and agents into a graph dataset.

Usage:
  python3 scan_skills.py [--profile auto|code|windows|desktop|sandbox|none] [--root DIR ...]
                         [--work DIR] [--out data.json] [--overrides overrides.json]
                         [--project DIR] [--include-examples] [--snapshot YYYY-MM-DD]

Profiles (where the inventory comes from, see references/environments.md):
  auto     sandbox when /mnt/skills exists, otherwise code
  code     Claude Code on this OS: ~/.claude/{skills,commands,agents}, installed plugins, the project's .claude/
  windows  Claude Code of the Windows user, read from WSL (or the same as code on Windows itself)
  desktop  skills of the Claude account as Claude Desktop syncs them (%APPDATA%/Claude/.../skills-plugin)
  sandbox  claude.ai / Claude Desktop chat: /mnt/skills/public + ~/.claude like code; /mnt/skills/{user,private,
           organization} only without ~/.claude/skills/synced; identical copies count once
  none     only the --root folders
--root adds folders on top of the profile.

Writes into the work folder (default: sgenv.default_work_dir(), survives restarts):
  data.json   skills, links (skill -> skill / agent / missing skill / script), see references/data-schema.md
  review.md   heuristic decisions that still need a verdict, with evidence lines
overrides.json from the work folder is applied automatically when it exists.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sgenv  # noqa: E402

SCRIPT_EXT = 'sh|py|js|mjs|cjs|ts|ps1|php|rb'
SCRIPT_RX = re.compile(r'\.(' + SCRIPT_EXT + r')$')
SKIP_DIR_NAMES = {'node_modules', '.git', '.trash', '__pycache__', '.venv', 'venv'}
BUNDLE_SKIP = re.compile(r'(^|/)(node_modules|examples?|kit|assets|eval-viewer|tests?|__pycache__|fixtures)/')
BUILTIN_ROOT_NAMES = {'public', 'examples'}
MAX_DEPTH = 8
MAX_TEXT = 2 * 1024 * 1024

CALL = re.compile(r'invoke|\bcalls?\b|виклик|викли|запуст|skill tool|\bload\b|завантаж|прочитай|делег|delegate|spawn|run the|прожени|via the|запуска|використай скіл|go read|read the `|run `', re.I)
REC = re.compile(r'instead|замість|->|→|pairs with|use |використ|\bбери\b|\bsee\b|\bдив\.?\b|краще|рекоменд|prefer|go to|веде|that.s `|для цього є|тоді|там діє', re.I)
# a possibly-missing skill must sit right next to one of these words (window check), not just share a line with them
STRONG_CUE = re.compile(r"skill|скіл|навичк|subagent|\bagents?\b|агент|spawn|delegate|that.s|\buse\b|використ|для цього є|pairs with|instead|замість|run\s+`?/|запусти\s+`?/|викли\w*\s+`?/|команд\w*\s+`?/|command\s+`?/|hand (?:it )?off|веде|відповідає|handled by|owned by", re.I)
RANK = {'call': 3, 'recommend': 2, 'mention': 1}
# shipped with Claude Code itself: referencing them is not a broken link
BUILTIN_AGENTS = {'general-purpose', 'claude-code-guide', 'statusline-setup', 'output-style-setup', 'Explore', 'Plan'}
BUILTIN_COMMANDS = {'security-review', 'pr-comments', 'release-notes', 'skill-doctor', 'reload-skills', 'add-dir',
                    'install-github-app', 'terminal-setup', 'output-style', 'privacy-settings', 'code-review', 'extra-usage'}
# skills bundled into Claude Code (no files on disk); only real in the Claude Code profiles
CLAUDE_CODE_SKILLS = {'claude-api', 'update-config', 'keybindings-help', 'fewer-permission-prompts', 'plugin-authoring',
                      'artifact-design', 'artifact-diagramming', 'artifact-capabilities', 'workflow-authoring'}
CHUNK = re.compile(r'[\w.-]+')
NS_REF = re.compile(r'(?<![\w/.-])/?([\w.-]+):([\w.-]+)')
TOK_MISSING = re.compile(r'`/?([a-z][a-z0-9]+(?:-[a-z0-9]+)+)`|(?<![\w/.`-])/([a-z][a-z0-9]+(?:-[a-z0-9]+)+)(?![\w/.-])')
# CSS properties and values, HTML attributes, autocomplete tokens: hyphenated words that never name a skill
NOT_A_SKILL = re.compile(r'(data|aria|ease|min|max|seo|geo|aeo|margin|padding|border|font|line|text|letter|word|white|background|'
                         r'grid|flex|align|justify|place|row|column|inline|block|inset|mask|clip|scroll|scrollbar|overflow|'
                         r'transform|transition|animation|box|mix|accent|color|container|anchor|position|prefers|aspect|'
                         r'contain|content|will|stroke|fill|object|pointer|touch|user-select|backdrop|filter|list-style|'
                         r'outline|counter|page-break|break|hyphens|tab-size|vertical|writing|cc|address|same|isolate|allow)-')
EXEC_CUE = re.compile(r'(?:\b(?:bash|sh|zsh|python3?|py|node|npx|tsx|ts-node|deno|bun|pwsh|powershell|php|ruby|uv run|wp eval-file|source)\s+(?:-\S+\s+)*[\w./$~{}<>-]*$)|(?:\./|-File\s+|&\s*)[\w./-]*$|(?:запусти|запускай|виконай|прожени|run|execute)\s+`?[\w./<>-]*$', re.I)
SCRIPT_TOK = re.compile(r'(?<![\w@.-])((?:[\w.<>${}-]+/)*[\w-]+(?:\.[\w-]+)*\.(?:' + SCRIPT_EXT + r'))(?![\w.-])')  # hitl-loop.template.sh
VERSION_DIR = re.compile(r'^(v?\d+(\.\d+)*([-+.][\w.]+)?|[0-9a-f]{7,40})$')
# priority for owning a bare name when several items share it (Claude Code: personal beats project; plugins are namespaced)
ORIGIN_RANK = {'personal': 0, 'project': 1, 'custom': 2, 'synced': 3, 'account': 3, 'sandbox': 3, 'plugin': 5}


# ---------------------------------------------------------------- files
# Every stat and open on /mnt/c (the Windows side seen from WSL) costs ~10-15 ms, so files are listed with
# scandir (no per-file stat), each file is read once, and reads/sizes are fetched in parallel.
_TEXT = {}
_LISTING = {}
POOL = 32


def read(path):
    if path in _TEXT:
        return _TEXT[path]
    try:
        with open(path, encoding='utf-8', errors='ignore') as f:
            txt = f.read(MAX_TEXT + 1)
        txt = '' if len(txt) > MAX_TEXT else txt
    except OSError:
        txt = ''
    _TEXT[path] = txt
    return txt


def prefetch(paths):
    todo = [p for p in dict.fromkeys(paths) if p not in _TEXT]
    if len(todo) > 8:
        with ThreadPoolExecutor(POOL) as ex:
            list(ex.map(read, todo))
    else:
        for p in todo:
            read(p)


def file_size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def sizes(paths):
    with ThreadPoolExecutor(POOL) as ex:
        return dict(zip(paths, ex.map(file_size, paths)))


def listing(root):
    """Every file under root as (abs_path, posix_rel), pruning dependency/VCS folders; cached per root."""
    root = os.path.normpath(root)
    if root in _LISTING:
        return _LISTING[root]
    out, seen = [], set()

    def walk(d, rel, depth):
        try:
            entries = sorted(os.scandir(d), key=lambda e: e.name)
        except OSError:
            return
        for e in entries:
            try:
                if e.is_dir():
                    if e.name in SKIP_DIR_NAMES or depth >= MAX_DEPTH:
                        continue
                    if e.is_symlink():  # realpath only where a loop is possible
                        real = os.path.realpath(e.path)
                        if real in seen:
                            continue
                        seen.add(real)
                    walk(e.path, rel + e.name + '/', depth + 1)
                elif e.is_file():
                    out.append((e.path, rel + e.name))
            except OSError:
                continue

    walk(root, '', 0)
    _LISTING[root] = out
    return out


def frontmatter(text):
    """Minimal YAML frontmatter reader: scalars, quoted scalars, folded/literal blocks. Tolerates BOM and CRLF."""
    text = text.lstrip('﻿')
    lines = text.splitlines()
    if not lines or lines[0].strip() != '---':
        return {}
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == '---'), None)
    if end is None:
        return {}
    fm, out, i = lines[1:end], {}, 0
    while i < len(fm):
        m = re.match(r'^([A-Za-z0-9_-]+):\s*(.*)$', fm[i])
        if not m:
            i += 1
            continue
        key, val = m.group(1), m.group(2).strip()
        if val in ('>', '>-', '>+', '|', '|-', '|+', ''):
            buf = []
            i += 1
            while i < len(fm) and (fm[i].startswith((' ', '\t')) or not fm[i].strip()):
                buf.append(fm[i].strip())
                i += 1
            out[key] = ' '.join(b for b in buf if b).strip()
            continue
        if len(val) >= 2 and val[0] == val[-1] == '"':
            try:
                val = json.loads(val)
            except ValueError:
                val = val[1:-1]
        elif len(val) >= 2 and val[0] == val[-1] == "'":
            val = val[1:-1].replace("''", "'")
        out[key] = val
        i += 1
    return out


# ---------------------------------------------------------------- inventory
class Inventory:
    def __init__(self, include_examples=False):
        self.items = []          # skills and commands (dicts), ids assigned later
        self.agents = {}         # name -> {name, package, main}
        self.inactive = {}       # name -> reason (installed somewhere, but not active in this profile)
        self.roots = []          # human-readable list of what was scanned
        self.notes = []          # warnings for the summary
        self.plugins_seen = set()
        self.dirs_seen = set()
        self.include_examples = include_examples
        self.mirrors = None      # sandbox only: (name, SKILL.md hash) -> first copy; later identical copies are skipped
        self.mirror_skips = 0

    # -- items
    def add_item(self, name, kind, d, main, source, origin, package='', plugin_dir='', fm=None):
        self.items.append(dict(name=name, kind=kind, dir=d, main=main, source=source, origin=origin,
                               package=package, plugin_dir=plugin_dir, fm=fm or {}))

    def add_inactive(self, name, reason):
        self.inactive.setdefault(name, reason)

    # -- folders of skills
    def skill_tree(self, root, source, origin, package='', plugin_dir='', manifest=None, active=True, reason=''):
        """Register every folder with SKILL.md under root; nested SKILL.md files inside a skill are its own examples."""
        if not os.path.isdir(root):
            return 0
        n = 0
        base_depth = root.count(os.sep)
        for dp, dns, fns in os.walk(root, followlinks=True):
            dns[:] = sorted(d for d in dns if d not in SKIP_DIR_NAMES)
            if dp.count(os.sep) - base_depth > MAX_DEPTH:
                dns[:] = []
                continue
            if 'SKILL.md' not in fns:
                continue
            dns[:] = []
            real = os.path.realpath(dp) if os.path.islink(dp) else os.path.normcase(os.path.abspath(dp))
            if real in self.dirs_seen:
                continue
            self.dirs_seen.add(real)
            main = os.path.join(dp, 'SKILL.md')
            fm = frontmatter(read(main))
            name = fm.get('name') or os.path.basename(dp)
            src, ok, why = source, active, reason
            entry = (manifest or {}).get(name) or (manifest or {}).get(os.path.basename(dp))
            if entry:
                if entry.get('creatorType') == 'anthropic' or str(entry.get('source', '')).startswith('anthropic'):
                    src = 'builtin'
                if entry.get('enabled') is False:
                    ok, why = False, 'disabled in Claude account settings'
            if ok and self.mirrors is not None and not package:
                key = (name, digest(main))
                if key in self.mirrors:
                    self.mirror_skips += 1
                    continue
                self.mirrors[key] = main
            if ok:
                self.add_item(name, 'skill', dp, main, src, origin, package, plugin_dir, fm)
                n += 1
            else:
                self.add_inactive(name, why)
        return n

    def commands_dir(self, root, source, origin, package='', plugin_dir='', active=True, reason=''):
        if not os.path.isdir(root):
            return 0
        n = 0
        for p, rel in listing(root):
            if not rel.endswith('.md') or rel.lower() == 'readme.md':
                continue
            name = os.path.basename(rel)[:-3]
            if active:
                self.add_item(name, 'command', '', p, source, origin, package, plugin_dir, frontmatter(read(p)))
                n += 1
            else:
                self.add_inactive(name, reason)
        return n

    def agents_dir(self, root, package=''):
        if not os.path.isdir(root):
            return
        for p, rel in listing(root):
            if rel.endswith('.md') and rel.lower() != 'readme.md':
                name = frontmatter(read(p)).get('name') or os.path.basename(rel)[:-3]
                self.agents.setdefault(name, dict(name=name, package=package, main=p))

    # -- plugins
    def plugin(self, d, origin='plugin', active=True, reason='', name=None):
        name = name or plugin_name(d)
        if name in self.plugins_seen:
            return
        if active:  # an inactive copy (other project, disabled) must not hide an active one scanned later
            self.plugins_seen.add(name)
        pj = sgenv.read_json(os.path.join(d, '.claude-plugin', 'plugin.json')) or sgenv.read_json(os.path.join(d, 'plugin.json')) or {}

        def paths(key, default):
            v = pj.get(key)
            extra = [v] if isinstance(v, str) else [x for x in v if isinstance(x, str)] if isinstance(v, list) else []
            return [os.path.normpath(os.path.join(d, x)) for x in [default] + extra]

        why = reason or 'plugin ' + name + ' is installed but not active here'
        for sd in paths('skills', 'skills'):
            self.skill_tree(sd, 'plugin', origin, name, d, active=active, reason=why)
        for cd in paths('commands', 'commands'):
            self.commands_dir(cd, 'plugin', origin, name, d, active=active, reason=why)
        if active:
            for ad in paths('agents', 'agents'):
                self.agents_dir(ad, name)

    # -- generic folder (--root, sandbox mounts)
    def generic(self, root, origin):
        if not os.path.isdir(root):
            self.notes.append('root not found: ' + root)
            return
        rname = os.path.basename(os.path.normpath(root))
        if rname == 'examples' and not self.include_examples:
            return
        self.roots.append(origin + ': ' + root)
        if is_plugin_dir(root, strict=True):
            self.plugin(root, origin='plugin')
            return
        if rname in ('plugins', 'plugin-files'):  # sandbox mounts: every child folder is one plugin
            for entry in sorted(os.listdir(root)):
                d = os.path.join(root, entry)
                if os.path.isdir(d) and entry not in SKIP_DIR_NAMES:
                    self.plugin(d, origin='plugin')
            return
        source = 'builtin' if rname in BUILTIN_ROOT_NAMES else 'own'
        manifest = manifest_map(root)
        base_depth = root.count(os.sep)
        for dp, dns, fns in os.walk(root, followlinks=True):
            dns[:] = sorted(d for d in dns if d not in SKIP_DIR_NAMES)
            if dp.count(os.sep) - base_depth > MAX_DEPTH:
                dns[:] = []
                continue
            if dp != root and is_plugin_dir(dp):
                dns[:] = []
                self.plugin(dp, origin='plugin')
                continue
            if 'SKILL.md' in fns:
                dns[:] = []
                self.skill_tree(dp, source, origin, manifest=manifest)


def is_plugin_dir(d, strict=False):
    if os.path.isfile(os.path.join(d, '.claude-plugin', 'plugin.json')) or os.path.isfile(d.rstrip('/\\') + '.meta.json'):
        return True
    if os.path.isfile(os.path.join(d, 'SKILL.md')):
        return False
    if os.path.isfile(os.path.join(d, 'plugin.json')):
        return True
    if strict or os.path.basename(d) in ('.claude', 'skills'):
        return False
    # unpacked plugins without a manifest (/mnt/skills/plugins/<name>/): skills next to commands or agents
    return os.path.isdir(os.path.join(d, 'skills')) and (os.path.isdir(os.path.join(d, 'commands')) or os.path.isdir(os.path.join(d, 'agents')))


def plugin_name(d):
    pj = sgenv.read_json(os.path.join(d, '.claude-plugin', 'plugin.json')) or sgenv.read_json(os.path.join(d, 'plugin.json')) or {}
    if isinstance(pj, dict) and isinstance(pj.get('name'), str) and pj['name']:
        return pj['name']
    base = os.path.basename(os.path.normpath(d))
    if VERSION_DIR.match(base):  # cache/<marketplace>/<plugin>/<version>
        base = os.path.basename(os.path.dirname(os.path.normpath(d)))
    return re.sub(r'~.*$', '', base)  # synced copies: name~g3


def manifest_map(root):
    """manifest.json next to synced skills: {name: entry}; entries carry creatorType/source and enabled."""
    data = sgenv.read_json(os.path.join(root, 'manifest.json')) or {}
    out = {}
    for s in data.get('skills', []) if isinstance(data, dict) else []:
        if isinstance(s, dict) and s.get('name'):
            out[s['name']] = s
    return out


def same_or_inside(path, parent):
    if not path or not parent:
        return False
    a = os.path.normcase(os.path.realpath(path))
    b = os.path.normcase(os.path.realpath(parent))
    return a == b or a.startswith(b.rstrip(os.sep) + os.sep)


def find_project(start, home):
    d = os.path.abspath(start)
    while True:
        if os.path.normcase(d) == os.path.normcase(os.path.abspath(home)):
            return None  # ~/.claude is the personal level, not a project
        if os.path.isdir(os.path.join(d, '.git')) or os.path.isdir(os.path.join(d, '.claude')):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


# ---------------------------------------------------------------- profiles
def profile_code(inv, home, project, label):
    claude = os.path.join(home, '.claude')
    if not os.path.isdir(claude):
        inv.notes.append('no Claude Code folder: ' + claude)
        return
    inv.roots.append(label + ': ' + claude)
    sk = os.path.join(claude, 'skills')
    if os.path.isdir(sk):
        for entry in sorted(os.listdir(sk)):
            p = os.path.join(sk, entry)
            if not os.path.isdir(p):
                continue
            if entry == 'synced':  # claude.ai account skills synced into Claude Code: skills/synced/<bucket>/<skill>
                for bucket in sorted(os.listdir(p)):
                    bp = os.path.join(p, bucket)
                    if os.path.isdir(bp):
                        inv.skill_tree(bp, 'own', 'synced', manifest=manifest_map(bp))
            else:
                inv.skill_tree(p, 'own', 'personal')
    inv.commands_dir(os.path.join(claude, 'commands'), 'own', 'personal')
    inv.agents_dir(os.path.join(claude, 'agents'))
    if project:
        inv.roots.append('project: ' + project)
        pc = os.path.join(project, '.claude')
        inv.skill_tree(os.path.join(pc, 'skills'), 'own', 'project')
        inv.commands_dir(os.path.join(pc, 'commands'), 'own', 'project')
        inv.agents_dir(os.path.join(pc, 'agents'))
    plugin_registry(inv, claude, project)


def enabled_plugins(claude, project):
    out = {}
    files = [os.path.join(claude, 'settings.json')]
    if project:
        files += [os.path.join(project, '.claude', 'settings.json'), os.path.join(project, '.claude', 'settings.local.json')]
    for f in files:
        d = sgenv.read_json(f) or {}
        ep = d.get('enabledPlugins') if isinstance(d, dict) else None
        if isinstance(ep, dict):
            out.update(ep)
    return out


def plugin_registry(inv, claude, project):
    """Installed plugins come from installed_plugins.json, not from walking plugins/: that folder also holds
    marketplace catalogs (not installed) and every cached version of each plugin."""
    pdir = os.path.join(claude, 'plugins')
    reg = sgenv.read_json(os.path.join(pdir, 'installed_plugins.json')) or {}
    plugins = reg.get('plugins', {}) if isinstance(reg, dict) else {}
    enabled = enabled_plugins(claude, project)
    for key in sorted(plugins):
        entries = plugins[key]
        entries = entries if isinstance(entries, list) else [entries]
        entries = [e for e in entries if isinstance(e, dict) and e.get('installPath')]
        if not entries:
            continue
        name = key.split('@')[0]
        here = [e for e in entries if e.get('scope', 'user') == 'user'
                or same_or_inside(project, sgenv.to_local_path(e.get('projectPath', '')))]
        chosen = (here or entries)[0]
        path = sgenv.to_local_path(chosen['installPath'])
        if not os.path.isdir(path):
            inv.notes.append('plugin %s: install path missing (%s)' % (key, path))
            continue
        if not here:
            where = sgenv.to_local_path(entries[0].get('projectPath', '')) or '?'
            inv.plugin(path, active=False, reason='plugin %s is enabled only in project %s' % (key, where), name=name)
        elif enabled.get(key) is False:
            inv.plugin(path, active=False, reason='plugin %s is installed but disabled' % key, name=name)
        else:
            inv.plugin(path, name=plugin_name(path) or name)
    synced = os.path.join(pdir, 'synced')  # claude.ai / Cowork plugins synced into Claude Code
    if os.path.isdir(synced):
        for bucket in sorted(os.listdir(synced)):
            bp = os.path.join(synced, bucket)
            if not os.path.isdir(bp):
                continue
            for entry in sorted(os.listdir(bp)):
                d = os.path.join(bp, entry)
                if os.path.isdir(d) and os.path.isfile(d + '.meta.json'):
                    inv.plugin(d, origin='synced')


def desktop_base(appdata):
    if sgenv.IS_WINDOWS or sgenv.is_wsl():
        return os.path.join(appdata, 'Claude', 'local-agent-mode-sessions', 'skills-plugin') if appdata else None
    if sys.platform == 'darwin':
        return os.path.expanduser('~/Library/Application Support/Claude/local-agent-mode-sessions/skills-plugin')
    return os.path.expanduser('~/.config/Claude/local-agent-mode-sessions/skills-plugin')


def profile_desktop(inv, appdata):
    base = desktop_base(appdata)
    if not base or not os.path.isdir(base):
        inv.notes.append('no Claude Desktop skills folder: %s' % base)
        return
    found = []
    for org in sorted(os.listdir(base)):
        for acc in sorted(os.listdir(os.path.join(base, org))) if os.path.isdir(os.path.join(base, org)) else []:
            d = os.path.join(base, org, acc)
            m = sgenv.read_json(os.path.join(d, 'manifest.json'))
            if isinstance(m, dict) and os.path.isdir(os.path.join(d, 'skills')):
                found.append((m.get('lastUpdated') or 0, d))
    if not found:
        inv.notes.append('no synced account in ' + base)
        return
    found.sort(reverse=True)
    d = found[0][1]
    for _, other in found[1:]:
        inv.notes.append('another Claude account is synced here too; scan it with --profile none --root "%s"' % os.path.join(other, 'skills'))
    inv.roots.append('desktop: ' + d)
    inv.skill_tree(os.path.join(d, 'skills'), 'own', 'account', manifest=manifest_map(d))


def digest(path):
    try:
        with open(path, 'rb') as f:
            return hashlib.sha1(f.read()).hexdigest()
    except OSError:
        return path


def profile_sandbox(inv, home, project):
    """Claude Desktop chat: builtins in /mnt/skills/public, account skills synced into ~/.claude/skills/synced and
    mirrored into /mnt/skills/{user,private,organization}, plugins in ~/.claude/plugins/synced. claude.ai in a browser
    has only /mnt/skills. Identical copies of one skill are platform mirrors and count once; plugin skills never do."""
    inv.mirrors = {}

    def mount(n):
        p = os.path.join(sgenv.SANDBOX, n)
        if os.path.isdir(p):
            inv.generic(p, 'sandbox')

    mount('public')
    mount('examples')
    synced = os.path.isdir(os.path.join(home, '.claude', 'skills', 'synced'))
    if os.path.isdir(os.path.join(home, '.claude')):
        profile_code(inv, home, project, 'sandbox')
    if synced:
        inv.notes.append('account skills read from ~/.claude/skills/synced; their mirrors in %s/{user,private,organization} are skipped' % sgenv.SANDBOX)
    for n in (('plugins', 'plugin-files') if synced else ('user', 'organization', 'private', 'plugins', 'plugin-files')):
        mount(n)
    if inv.mirror_skips:
        inv.notes.append('%d identical copies of skills counted once (platform mirrors)' % inv.mirror_skips)


def self_siblings(inv):
    """When this skill sits in a skills folder no profile covered (Cowork VM, a custom mount), scan that folder too."""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    parent = os.path.dirname(here)
    if os.path.normcase(here) in inv.dirs_seen or os.path.realpath(here) in inv.dirs_seen or not os.path.isdir(parent):
        return
    others = [d for d in os.listdir(parent) if d != os.path.basename(here) and os.path.isfile(os.path.join(parent, d, 'SKILL.md'))]
    if others:
        inv.notes.append('added the folder this skill is installed in: ' + parent)
        inv.generic(parent, 'custom')


def install_info(arg, notes):
    """Where this plugin is installed (--plugin-root, filled from ${CLAUDE_PLUGIN_ROOT} in SKILL.md) and what sits around it."""
    if not arg:
        return None
    if arg.startswith('$'):
        notes.append('--plugin-root was not substituted: ' + arg)
        return None
    root = os.path.abspath(sgenv.to_local_path(arg))
    if not os.path.isdir(root):
        notes.append('--plugin-root not found: ' + root)
        return None
    around, d = {}, root
    for _ in range(3):  # the plugin folder, the folder of installed plugins, one level above
        try:
            around[d] = sorted(os.listdir(d))[:60]
        except OSError as e:
            around[d] = 'unreadable: %s' % e.strerror
        if os.path.dirname(d) == d:
            break
        d = os.path.dirname(d)
    return dict(plugin_root=os.path.realpath(root), around=around)


def duplicates(inv):
    """Names found more than once, with every copy's file: the evidence for name@origin#n ids."""
    by = {}
    for it in inv.items:
        by.setdefault(it['name'], []).append(it['main'])
    return {n: sorted(ps) for n, ps in sorted(by.items()) if len(ps) > 1}


def discover(args):
    inv = Inventory(args.include_examples)
    home = os.path.expanduser('~')
    project = None if args.project == '' else (os.path.abspath(args.project) if args.project else find_project(os.getcwd(), home))
    profile = args.profile
    if profile == 'auto':
        profile = 'sandbox' if sgenv.is_sandbox() else 'code'
    if profile == 'code':
        profile_code(inv, home, project, 'code')
    elif profile == 'windows':
        wh = sgenv.windows_home()
        if not wh:
            sys.exit('Windows user folder not found. Set SKILL_GRAPH_WIN_HOME=/mnt/c/Users/<name> and rerun.')
        wproject = project if (project and (sgenv.IS_WINDOWS or project.startswith('/mnt/'))) else None
        profile_code(inv, wh, wproject, 'windows')
    elif profile == 'desktop':
        wh = sgenv.windows_home() if (sgenv.IS_WINDOWS or sgenv.is_wsl()) else home
        profile_desktop(inv, sgenv.windows_appdata(wh))
    elif profile == 'sandbox':
        profile_sandbox(inv, home, project)
    for r in args.root or []:
        inv.generic(os.path.abspath(os.path.expanduser(sgenv.to_local_path(r))), 'custom')
    if profile in ('sandbox', 'code') and not args.root:
        self_siblings(inv)
    active = {it['name'] for it in inv.items} | set(inv.agents)
    inv.inactive = {k: v for k, v in inv.inactive.items() if k not in active}
    return inv, profile, project


# ---------------------------------------------------------------- ids and aliases
def assign_ids(inv):
    """Bare names stay ids; when two items share a name, the higher-priority one keeps it and the rest get
    plugin:name (how Claude Code itself shows plugin skills) or name@origin."""
    groups = {}
    for it in inv.items:
        groups.setdefault(it['name'], []).append(it)
    used, clashes = set(), []
    for name in sorted(groups):
        g = sorted(groups[name], key=lambda x: (ORIGIN_RANK.get(x['origin'], 4), 0 if x['source'] != 'plugin' else 1, x['kind'] != 'skill', x['main']))
        g[0]['id'] = name
        used.add(name)
        for it in g[1:]:
            base = it['package'] + ':' + name if it['package'] else name + '@' + it['origin']
            cand, k = base, 2
            while cand in used:
                cand, k = '%s#%d' % (base, k), k + 1
            it['id'] = cand
            used.add(cand)
            if it['source'] != 'plugin' and g[0]['source'] != 'plugin':
                clashes.append((name, g[0]['main'], it['main']))
    return clashes


def generic_rx(n):
    e = re.escape(n)
    return re.compile(r'`/?' + e + r'`|(?<![\w-])' + e + r'(?![\w-])\s+(?:skill|скіл|навичк)|(?:skill|скіл|скіла|скілом|навичк\w*)\s+`?' + e + r'(?![\w-])', re.I)


class Matcher:
    """Finds references to known skills/commands/agents in a line in one pass over its tokens."""

    def __init__(self, inv):
        self.target = {}  # alias -> (id, kind)
        for a in inv.agents:
            self.target[a] = (a, 'agent')
        for it in inv.items:
            if it['id'] == it['name']:
                self.target[it['name']] = (it['id'], 'skill')
        self.ns = {}
        for it in inv.items:
            if it['package']:
                self.ns[it['package'] + ':' + it['name']] = it['id']
        self.hy = {a for a in self.target if '-' in a}
        self.gen = {a.lower(): a for a in self.target if '-' not in a}
        self.gen_rx = {low: generic_rx(a) for low, a in self.gen.items()}

    def find(self, ln):
        """Yield (target_id, kind, start, generic)."""
        taken = []
        for m in NS_REF.finditer(ln):
            tid = self.ns.get(m.group(1) + ':' + m.group(2))
            if tid:
                taken.append((m.start(), m.end()))
                yield tid, 'skill', m.start(), False
        generic = set()
        for m in CHUNK.finditer(ln):
            s = m.start()
            if any(a <= s < b for a, b in taken):
                continue
            tok = m.group(0).rstrip('.')  # "see forge-run." ends a sentence, "forge-run.md" is a file
            if not tok:
                continue
            if m.group(0) != tok and m.end() < len(ln) and re.match(r'\w', ln[m.end()]):
                continue
            if tok in self.hy:
                # a path segment (dir/name) is not a reference; a slash command (/name) is
                if s > 0 and ln[s - 1] == '/' and s > 1 and re.match(r'[\w/.-]', ln[s - 2]):
                    continue
                tid, kind = self.target[tok]
                yield tid, kind, s, False
            elif '-' not in tok and tok.lower() in self.gen:
                generic.add(tok.lower())
        for low in generic:
            m = self.gen_rx[low].search(ln)
            if m:
                tid, kind = self.target[self.gen[low]]
                yield tid, kind, m.start(), True


# ---------------------------------------------------------------- per-skill facts
def clip(line, start, width=130):
    ev = re.sub(r'\s+', ' ', line.strip())
    i = max(0, min(start, len(ev)) - 90)
    return ('…' if i > 0 else '') + ev[i:i + 90 + width] + ('…' if len(ev) > i + 90 + width else '')


def classify(line):
    return 'call' if CALL.search(line) else ('recommend' if REC.search(line) else 'mention')


def bundled_scripts(s):
    out = {}
    roots = ([('in-skill', s['dir'])] if s['dir'] else []) + ([('in-plugin', s['plugin_dir'])] if s['plugin_dir'] else [])
    skill_real = os.path.realpath(s['dir']) if s['dir'] else None
    for loc, r in roots:
        for p, rel in listing(r):
            if BUNDLE_SKIP.search(rel) or not SCRIPT_RX.search(rel) or re.search(r'\.(test|spec)\.|\.d\.ts$', rel):
                continue
            if loc == 'in-plugin' and skill_real and sgenv.posix(os.path.realpath(p)).startswith(sgenv.posix(skill_real) + '/'):
                continue
            out.setdefault(os.path.basename(rel), (loc, rel, p))
    return out


def imported_elsewhere(base, path, files):
    """A helper module imported by another file of the skill is not an unmentioned script."""
    stem = re.escape(os.path.splitext(base)[0])
    rx = re.compile(re.escape(base) + r'|(?:^|\W)(?:import|from)\s+[\w.]*\b' + stem + r'\b|require\(\s*[\'"][^\'"]*\b' + stem
                    + r'\b|(?:^|\s)(?:source|\.)\s+\S*\b' + stem + r'\b|\$PSScriptRoot\S*\b' + stem + r'\b')
    as_module = re.compile(r'(?:-m\s+|\.)' + stem + r'\b')  # python -m scripts.aggregate_benchmark
    prefetch(p for p, rel in files if p != path and re.search(r'\.(md|' + SCRIPT_EXT + r'|json|html|toml|ya?ml|cfg)$', rel))
    for p, rel in files:
        if p != path and rel.endswith('.md') and as_module.search(read(p)):
            return True
        if p == path or rel.endswith('.md') or not re.search(r'\.(' + SCRIPT_EXT + r'|json|html|toml|ya?ml|cfg)$', rel):
            continue
        if rx.search(read(p)):
            return True
    return False


# ---------------------------------------------------------------- main scan
def scan(inv, overrides, claude_code=False):
    clashes = assign_ids(inv)
    mt = Matcher(inv)
    ids = {it['id'] for it in inv.items}
    extra_agents = set(overrides.get('extra_agents', []))
    drop = {tuple(x) for x in overrides.get('drop', [])}
    keep = {tuple(x) for x in overrides.get('keep', [])}
    retype = overrides.get('retype', {})
    keep_missing = set(overrides.get('missing_keep', []))
    drop_missing = set(overrides.get('missing_drop', []))
    decided_missing = keep_missing | drop_missing | extra_agents
    for a in extra_agents:
        inv.agents.setdefault(a, dict(name=a, package='', main=''))
    builtin_agents = {a.lower() for a in BUILTIN_AGENTS}

    links = {}
    review = {k: [] for k in ('missing', 'generic', 'outside', 'idle', 'inactive', 'retyped')}
    decided = {k: 0 for k in ('missing', 'generic', 'outside')}

    def add(frm, to, typ, target_kind, rel, ev, location='', line=None, src='', note=''):
        k = (frm, to)
        if k in drop:
            return
        cur = links.get(k)
        if cur is None or RANK.get(typ, 0) > RANK.get(cur['type'], 0):
            links[k] = dict(id=frm + '>' + to, **{'from': frm}, to=to, type=typ, target_kind=target_kind, location=location,
                            file=rel, src=src if line else '', line=line, evidence=ev, count=(cur['count'] if cur else 0) + 1)
            if note:
                links[k]['note'] = note
        else:
            cur['count'] += 1

    prefetch(p for s in inv.items for p, _ in (listing(s['dir']) if s['dir'] else [(s['main'], '')]) if p.endswith('.md'))
    for s in inv.items:
        frm = s['id']
        root = os.path.dirname(s['dir']) if s['dir'] else os.path.dirname(s['main'])
        files = listing(s['dir']) if s['dir'] else [(s['main'], os.path.basename(s['main']))]
        bundled = bundled_scripts(s)
        present = {}
        for r in [s['dir'], s['plugin_dir']]:
            if r:
                for p, rel in listing(r):
                    present.setdefault(os.path.basename(rel), rel)
        mentioned = set()
        for p, _ in files:
            if not p.endswith('.md'):
                continue
            rel = sgenv.posix(os.path.relpath(p, root))
            for lno, ln in enumerate(read(p).splitlines(), 1):
                st = ln.strip()
                if not st or st.startswith('name:'):
                    continue
                hit_any = set()
                if not ('http' in ln and '`' not in ln):
                    for tid, kind, start, generic in mt.find(ln):
                        if tid == frm or tid in hit_any:
                            continue
                        hit_any.add(tid)
                        typ = classify(ln)
                        if kind == 'agent' and typ == 'recommend':
                            typ = 'call'
                        add(frm, tid, typ, kind, rel, clip(ln, start), line=lno, src=p)
                        if generic:
                            row = (frm, tid, rel, clip(ln, start))
                            if (frm, tid) in keep or (frm, tid) in drop or frm + '>' + tid in retype:
                                decided['generic'] += 1
                            else:
                                review['generic'].append(row)
                # possibly-missing skills
                if STRONG_CUE.search(ln):
                    for m in TOK_MISSING.finditer(ln):
                        t = (m.group(1) or m.group(2)).lower()
                        if t in mt.target or t == s['name'] or t in ids or '.' in t:
                            continue
                        # the cue must be a neighbour: `ready-for-agent` or `skill-test` do not cue themselves
                        window = ln[max(0, m.start() - 32):m.start()] + ' ' + ln[m.end():m.end() + 14]
                        if not STRONG_CUE.search(window) or NOT_A_SKILL.match(t):
                            continue
                        ev = clip(ln, m.start())
                        if t in extra_agents or t in builtin_agents:
                            inv.agents.setdefault(t, dict(name=t, package='claude-code' if t in builtin_agents else '', main=''))
                            add(frm, t, 'call', 'agent', rel, ev, line=lno, src=p)
                            continue
                        if t in BUILTIN_COMMANDS or (claude_code and t in CLAUDE_CODE_SKILLS):
                            continue
                        if t in drop_missing or (frm, t) in drop:
                            decided['missing'] += 1
                            continue
                        if t in inv.inactive:  # a real name, just not active here: no verdict needed
                            add(frm, t, classify(ln), 'missing', rel, ev, line=lno, src=p, note=inv.inactive[t])
                            review['inactive'].append((frm, t, rel, inv.inactive[t]))
                            continue
                        add(frm, t, classify(ln), 'missing', rel, ev, line=lno, src=p)
                        if t in decided_missing:
                            decided['missing'] += 1
                        else:
                            review['missing'].append((frm, t, rel, ev))
                # scripts
                for m in SCRIPT_TOK.finditer(ln):
                    sp = m.group(1)
                    base = os.path.basename(sp)
                    if re.match(r'^[A-Z][A-Za-z]*\.js$', base):  # Next.js, Node.js, Vue.js...
                        continue
                    execd = EXEC_CUE.search(ln[:m.start()])
                    if base in bundled:
                        loc, brel, _ = bundled[base]
                        mentioned.add(base)
                        add(frm, base, 'runs', 'script', brel, clip(ln, m.start()), location=loc, line=lno, src=p)
                    elif execd and base in present:
                        mentioned.add(base)
                        add(frm, base, 'runs', 'script', present[base], clip(ln, m.start()), location='in-skill', line=lno, src=p)
                    elif execd and (frm, base) not in drop:
                        add(frm, base, 'runs', 'script', sp, clip(ln, m.start()), location='outside', line=lno, src=p)
                        if (frm, base) in keep:
                            decided['outside'] += 1
                        else:
                            review['outside'].append((frm, base, rel, clip(ln, m.start())))
        for base, (loc, brel, bp) in sorted(bundled.items()):
            if s['source'] == 'builtin':  # Anthropic's skill: not the user's to fix
                break
            if base in mentioned or base == '__init__.py' or loc != 'in-skill' or brel.count('/') > 1 or (frm, base) in drop:
                continue
            if imported_elsewhere(base, bp, files):
                continue
            add(frm, base, 'idle', 'script', brel, '', location=loc)
            review['idle'].append((frm, base, brel, ''))

    for a in overrides.get('add', []):
        add(a['from'], a['to'], a.get('type', 'mention'), a.get('target_kind', 'skill'), a.get('file', ''), a.get('evidence', ''), a.get('location', ''))
    for k in review:
        review[k] = dedupe(review[k])
    out_links = []
    for l in links.values():
        if l['id'] in retype:
            review['retyped'].append((l['from'], l['to'], l['type'], retype[l['id']]))
            l['type'] = retype[l['id']]
        out_links.append(l)

    cats = overrides.get('category', {})
    size_of = sizes([p for s in inv.items for p, _ in (listing(s['dir']) if s['dir'] else [(s['main'], '')])])
    out_skills = []
    for s in sorted(inv.items, key=lambda x: x['id']):
        files = listing(s['dir']) if s['dir'] else [(s['main'], '')]
        fm = s['fm']
        inv_mode = 'manual' if str(fm.get('disable-model-invocation', '')).lower() == 'true' else 'auto'
        size = sum(size_of.get(p, 0) for p, _ in files)
        out_skills.append(dict(
            name=s['id'], kind=s['kind'], source=s['source'], origin=s['origin'], package=s['package'],
            path=s['dir'] or s['main'], main=s['main'],
            category=cats.get(s['id']) or s['package'] or '', invocation=inv_mode,
            desc=str(fm.get('description', '')), files=len(files), kb=round(size / 1024),
        ))
    keyed = {(l['from'], l['to']) for l in out_links if l['target_kind'] in ('skill', 'agent', 'missing')}
    unchecked = [l for l in out_links if l['target_kind'] in ('skill', 'agent', 'missing')
                 and (l['from'], l['to']) not in keep and l['id'] not in retype]
    return dict(skills=out_skills, links=sorted(out_links, key=lambda l: (l['from'], l['to'])), review=review, decided=decided,
                clashes=clashes, unchecked=sorted(unchecked, key=lambda l: (l['from'], l['to'])), checked=len(keyed) - len(unchecked))


def dedupe(rows):
    seen, out = set(), []
    for r in rows:
        if (r[0], r[1]) in seen:
            continue
        seen.add((r[0], r[1]))
        out.append(r)
    return out


def write_review(path, res, inv):
    rv = res['review']
    L = ['# Review before building the graph', '',
         'Only rows without a verdict are listed. Record a verdict for every row of the first three sections in',
         'overrides.json (see references/classification.md), then rerun scan_skills.py.', '']

    def sec(title, rows, fmt, done=None):
        L.append('## %s (%d)' % (title, len(rows)) + (' - %d already decided' % done if done else ''))
        L.append('')
        if not rows:
            L.append('_none_')
        for r in rows:
            L.append('- ' + fmt(r))
        L.append('')

    sec('Possibly missing skills - keep only real skill/command/agent names', rv['missing'],
        lambda r: '`%s` -> `%s` in %s: %s' % r, res['decided']['missing'])
    sec('Generic-name matches - drop if the word is not the skill', rv['generic'],
        lambda r: '`%s` -> `%s` in %s: %s' % r, res['decided']['generic'])
    sec('Scripts run from outside the skill folder - drop project/example files', rv['outside'],
        lambda r: '`%s` runs `%s` (%s): %s' % r, res['decided']['outside'])
    sec('Skill-level links not yet confirmed - check the type (call / recommend / mention)', res['unchecked'],
        lambda l: '`%s` --%s--> `%s` (%s) %s: %s' % (l['from'], l['type'], l['to'], l['target_kind'], l['file'], l['evidence']),
        res['checked'])
    sec('References to installed but inactive items - real names, no verdict needed', rv['inactive'],
        lambda r: '`%s` -> `%s` in %s: %s' % r)
    sec('Name clashes - two own skills with one name; the first wins', res['clashes'],
        lambda r: '`%s`: %s wins over %s' % r)
    sec('Bundled scripts never mentioned - usually fine to keep as findings', rv['idle'],
        lambda r: '`%s` / `%s`' % (r[0], r[2]))
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(L))


def main():
    sgenv.utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--profile', default='auto', choices=['auto', 'code', 'windows', 'desktop', 'sandbox', 'none'])
    ap.add_argument('--root', action='append', help='extra folder with skills (repeatable)')
    ap.add_argument('--work', help='work folder (default: %s)' % sgenv.default_work_dir())
    ap.add_argument('--out', help='data.json path (default: <work>/data.json)')
    ap.add_argument('--overrides', help='verdicts (default: <work>/overrides.json when it exists)')
    ap.add_argument('--project', help='project folder whose .claude/ is scanned (default: git root of cwd; "" to skip)')
    ap.add_argument('--include-examples', action='store_true')
    ap.add_argument('--plugin-root', help='this plugin\'s folder, as ${CLAUDE_PLUGIN_ROOT}; reported in the summary as install')
    ap.add_argument('--snapshot', default=datetime.date.today().isoformat())
    a = ap.parse_args()
    t0 = time.time()

    work = os.path.abspath(a.work or (os.path.dirname(os.path.abspath(a.out)) if a.out else sgenv.default_work_dir()))
    out = os.path.abspath(a.out) if a.out else os.path.join(work, 'data.json')
    ov_path = a.overrides or os.path.join(work, 'overrides.json')
    if a.overrides and not os.path.isfile(a.overrides):
        sys.exit('overrides file not found: ' + a.overrides)
    ov = sgenv.read_json(ov_path, {}) if os.path.isfile(ov_path) else {}
    if os.path.isfile(ov_path) and not isinstance(ov, dict):
        sys.exit('overrides file is not a JSON object: ' + ov_path)

    inv, profile, project = discover(a)
    install = install_info(a.plugin_root, inv.notes)
    if not inv.items:
        sys.exit('No skills found (profile %s). Notes: %s\nPass --root <dir> (a folder that contains skill folders with SKILL.md).'
                 % (profile, '; '.join(inv.notes) or '-'))
    res = scan(inv, ov, claude_code=profile in ('code', 'windows'))
    data = dict(snapshot=a.snapshot, profile=profile, env=sgenv.environment(), project=project or '',
                roots=inv.roots, skills=res['skills'], agents=sorted(inv.agents), links=res['links'],
                inactive=[dict(name=k, reason=v) for k, v in sorted(inv.inactive.items())])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    rv = os.path.join(os.path.dirname(out), 'review.md')
    write_review(rv, res, inv)
    by = {}
    for l in res['links']:
        by[l['type']] = by.get(l['type'], 0) + 1
    by_origin = {}
    for s in res['skills']:
        by_origin[s['origin']] = by_origin.get(s['origin'], 0) + 1
    print(json.dumps(dict(
        profile=profile, env=data['env'], roots=inv.roots, skills=len(res['skills']),
        commands=sum(1 for s in res['skills'] if s['kind'] == 'command'), by_origin=by_origin,
        agents=len(inv.agents), inactive=len(inv.inactive), links=len(res['links']), by_type=by,
        needs_verdict=dict(missing=len(res['review']['missing']), generic=len(res['review']['generic']),
                           outside=len(res['review']['outside']), link_types=len(res['unchecked'])),
        duplicates=duplicates(inv), install=install,
        overrides=ov_path if os.path.isfile(ov_path) else None, notes=inv.notes,
        data=out, review_file=rv, seconds=round(time.time() - t0, 1)), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
