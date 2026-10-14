#!/usr/bin/env python3
"""Check the plugin and build the upload archives into dist/.

  dist/skill-graph.skill               the skill alone: claude.ai / Claude Desktop -> Settings -> Skills -> upload
  dist/skill-graph-plugin-<ver>.zip    the whole plugin: Claude Desktop -> plugin upload

Claude Code installs straight from the repository (marketplace .claude-plugin/marketplace.json), no archive needed.
Usage: python3 tools/package.py [--check]
"""
import json
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, 'skills', 'skill-graph')
DIST = os.path.join(ROOT, 'dist')
SKIP = re.compile(r'(^|/)(__pycache__|\.pytest_cache|\.DS_Store)(/|$)|\.pyc$')
PLUGIN_FILES = ['.claude-plugin/plugin.json', '.claude-plugin/marketplace.json', 'README.md', 'CHANGELOG.md', 'LICENSE']


def load(rel):
    with open(os.path.join(ROOT, rel), encoding='utf-8') as f:
        return f.read()


def check():
    errs = []
    sys.path.insert(0, os.path.join(SKILL, 'scripts'))
    import scan_skills
    fm = scan_skills.frontmatter(load('skills/skill-graph/SKILL.md'))
    if fm.get('name') != 'skill-graph':
        errs.append('SKILL.md: name must be skill-graph')
    desc = fm.get('description', '')
    if not desc or len(desc) > 1024:
        errs.append('SKILL.md: description must be 1..1024 characters (now %d)' % len(desc))
    if re.search(r'[<>]', desc):
        errs.append('SKILL.md: description must not contain < or > (claude.ai upload rejects it)')
    plugin = json.loads(load('.claude-plugin/plugin.json'))
    market = json.loads(load('.claude-plugin/marketplace.json'))
    if not re.match(r'^\d+\.\d+\.\d+$', plugin.get('version', '')):
        errs.append('plugin.json: version must be x.y.z')
    if [p['name'] for p in market.get('plugins', [])] != [plugin['name']]:
        errs.append('marketplace.json must list exactly the plugin %s' % plugin['name'])
    if plugin['version'] not in load('CHANGELOG.md'):
        errs.append('CHANGELOG.md has no entry for %s' % plugin['version'])
    for rel in re.findall(r'\]\((references/[^)]+)\)', load('skills/skill-graph/SKILL.md')):
        if not os.path.isfile(os.path.join(SKILL, rel)):
            errs.append('SKILL.md links a missing file: ' + rel)
    return errs, plugin['version']


def files_under(base):
    for dp, dns, fns in os.walk(base):
        dns[:] = sorted(d for d in dns if not SKIP.search(d + '/'))
        for f in sorted(fns):
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, base).replace(os.sep, '/')
            if not SKIP.search(rel):
                yield p, rel


def write_zip(path, entries):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for src, arc in entries:
            z.write(src, arc)


def main():
    errs, version = check()
    if errs:
        sys.exit('package check failed:\n  ' + '\n  '.join(errs))
    if '--check' in sys.argv:
        print('ok', version)
        return
    os.makedirs(DIST, exist_ok=True)
    skill_zip = os.path.join(DIST, 'skill-graph.skill')
    write_zip(skill_zip, [(p, 'skill-graph/' + rel) for p, rel in files_under(SKILL)])
    plugin_zip = os.path.join(DIST, 'skill-graph-plugin-%s.zip' % version)
    entries = [(os.path.join(ROOT, rel), rel) for rel in PLUGIN_FILES]
    entries += [(p, 'skills/skill-graph/' + rel) for p, rel in files_under(SKILL)]
    write_zip(plugin_zip, entries)
    for p in (skill_zip, plugin_zip):
        print('%s  %d KB' % (os.path.relpath(p, ROOT), os.path.getsize(p) // 1024))


if __name__ == '__main__':
    main()
