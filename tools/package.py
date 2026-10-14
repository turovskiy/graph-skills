#!/usr/bin/env python3
"""Check the plugin and build the upload archives into dist/.

  release/skill-graph-plugin.zip   the whole plugin, committed: Claude Desktop -> plugin upload, no repo access needed
  dist/skill-graph.skill           the skill alone: claude.ai -> Settings -> Skills -> upload

Claude Code installs straight from the repository (marketplace .claude-plugin/marketplace.json -> plugins/skill-graph), no archive needed.
--check also fails when release/skill-graph-plugin.zip differs from the sources: rebuild and commit it.
Usage: python3 tools/package.py [--check]
"""
import json
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, 'plugins', 'skill-graph')
SKILL = os.path.join(PLUGIN, 'skills', 'skill-graph')
DIST = os.path.join(ROOT, 'dist')
RELEASE_ZIP = os.path.join(ROOT, 'release', 'skill-graph-plugin.zip')
SKIP = re.compile(r'(^|/)(__pycache__|\.pytest_cache|\.DS_Store)(/|$)|\.pyc$')
DOC_FILES = ['README.md', 'CHANGELOG.md']  # repo root docs, copied into the zip next to the plugin files


def load(rel):
    with open(os.path.join(ROOT, rel), encoding='utf-8') as f:
        return f.read()


def check():
    errs = []
    sys.path.insert(0, os.path.join(SKILL, 'scripts'))
    import scan_skills
    fm = scan_skills.frontmatter(load('plugins/skill-graph/skills/skill-graph/SKILL.md'))
    if fm.get('name') != 'skill-graph':
        errs.append('SKILL.md: name must be skill-graph')
    desc = fm.get('description', '')
    if not desc or len(desc) > 1024:
        errs.append('SKILL.md: description must be 1..1024 characters (now %d)' % len(desc))
    if re.search(r'[<>]', desc):
        errs.append('SKILL.md: description must not contain < or > (claude.ai upload rejects it)')
    plugin = json.loads(load('plugins/skill-graph/.claude-plugin/plugin.json'))
    market = json.loads(load('.claude-plugin/marketplace.json'))
    if not re.match(r'^\d+\.\d+\.\d+$', plugin.get('version', '')):
        errs.append('plugin.json: version must be x.y.z')
    if [p['name'] for p in market.get('plugins', [])] != [plugin['name']]:
        errs.append('marketplace.json must list exactly the plugin %s' % plugin['name'])
    if plugin['version'] not in load('CHANGELOG.md'):
        errs.append('CHANGELOG.md has no entry for %s' % plugin['version'])
    for rel in re.findall(r'\]\((references/[^)]+)\)', load('plugins/skill-graph/skills/skill-graph/SKILL.md')):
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


def plugin_entries():
    return [(os.path.join(ROOT, rel), rel) for rel in DOC_FILES] + list(files_under(PLUGIN))


def release_stale():
    if not os.path.isfile(RELEASE_ZIP):
        return 'release/skill-graph-plugin.zip is missing'
    want = {}
    for src, arc in plugin_entries():
        with open(src, 'rb') as f:
            want[arc] = f.read()
    with zipfile.ZipFile(RELEASE_ZIP) as z:
        have = {n: z.read(n) for n in z.namelist()}
    if have != want:
        return 'release/skill-graph-plugin.zip is out of date: run python3 tools/package.py and commit it'


def write_zip(path, entries):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for src, arc in entries:
            z.write(src, arc)


def main():
    errs, version = check()
    if errs:
        sys.exit('package check failed:\n  ' + '\n  '.join(errs))
    if '--check' in sys.argv:
        stale = release_stale()
        if stale:
            sys.exit('package check failed:\n  ' + stale)
        print('ok', version)
        return
    os.makedirs(DIST, exist_ok=True)
    skill_zip = os.path.join(DIST, 'skill-graph.skill')
    write_zip(skill_zip, [(p, 'skill-graph/' + rel) for p, rel in files_under(SKILL)])
    os.makedirs(os.path.dirname(RELEASE_ZIP), exist_ok=True)
    write_zip(RELEASE_ZIP, plugin_entries())
    for p in (skill_zip, RELEASE_ZIP):
        print('%s  %d KB' % (os.path.relpath(p, ROOT), os.path.getsize(p) // 1024))


if __name__ == '__main__':
    main()
