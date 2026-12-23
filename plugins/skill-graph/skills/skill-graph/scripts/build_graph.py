#!/usr/bin/env python3
"""Build the self-contained skill graph page from data.json.

Usage:
  python3 build_graph.py [--work DIR] [--data data.json] [--out skill-graph.html]
                         [--lang uk|en] [--title NAME] [--dashboard-url URL] [--cdn]
  python3 build_graph.py --data-only OUT.json   cleaned data for a copy of the public artifact
  python3 build_graph.py --public-dir DIR       the public template itself, with the sample data

By default React 18.3.1, @xyflow/react 12.10.0 and dagre 0.8.5 are inlined from assets/vendor, so the page
opens offline, from \\\\wsl.localhost, inside Claude Desktop and as an artifact. --cdn loads them from
cdnjs / jsDelivr with pinned versions and SRI hashes instead (smaller file, needs the network).
Prints a short summary and fails loudly when the data does not match references/data-schema.md.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sgenv  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, '..', 'assets')
VENDOR = os.path.join(ASSETS, 'vendor')
TYPES = {'call', 'recommend', 'mention', 'runs', 'idle'}
KINDS = {'skill', 'agent', 'missing', 'script'}
LOCS = {'', 'in-skill', 'in-plugin', 'outside'}
SOURCES = {'own', 'plugin', 'builtin'}
SKILL_KINDS = {'skill', 'command'}

# file, CDN url, SRI (sha384 of the exact bytes in assets/vendor)
LIBS = {
    'react': ('react-18.3.1.production.min.js',
              'https://cdnjs.cloudflare.com/ajax/libs/react/18.3.1/umd/react.production.min.js',
              'sha384-DGyLxAyjq0f9SPpVevD6IgztCFlnMF6oW/XQGmfe+IsZ8TqEiDrcHkMLKI6fiB/Z'),
    'react-dom': ('react-dom-18.3.1.production.min.js',
                  'https://cdnjs.cloudflare.com/ajax/libs/react-dom/18.3.1/umd/react-dom.production.min.js',
                  'sha384-gTGxhz21lVGYNMcdJOyq01Edg0jhn/c22nsx0kyqP0TxaV5WVdsSH1fSDUf5YJj1'),
    'xyflow': ('xyflow-react-12.10.0.umd.js',
               'https://cdn.jsdelivr.net/npm/@xyflow/react@12.10.0/dist/umd/index.js',
               'sha384-VoJAWKEireDl8cjyhpBwjhG3VHDgX4fgy/QPPVBaSXiBzy85bUkQ/KAJ04J5SqQV'),
    'dagre': ('dagre-0.8.5.min.js',
              'https://cdnjs.cloudflare.com/ajax/libs/dagre/0.8.5/dagre.min.js',
              'sha384-2IH3T69EIKYC4c+RXZifZRvaH5SRUdacJW7j6HtE5rQbvLhKKdawxq6vpIzJ7j9M'),
}
RF_CSS = 'xyflow-react-12.10.0.css'
LT = chr(92) + 'u003c'  # JSON escape for "<": keeps </script> and <!-- out of the data block


def validate(d):
    errs = []
    if not isinstance(d.get('skills'), list) or not isinstance(d.get('links'), list):
        return ['data.json needs "skills" and "links" arrays']
    names, agents = set(), set(d.get('agents') or [])
    for s in d['skills']:
        nm = s.get('name')
        if not nm or not isinstance(nm, str):
            errs.append('skill without a name: %r' % s)
            continue
        if nm in names:
            errs.append('duplicate skill name %s' % nm)
        names.add(nm)
        if s.get('kind', 'skill') not in SKILL_KINDS:
            errs.append('skill %s: kind %r' % (nm, s.get('kind')))
        if s.get('source') not in SOURCES:
            errs.append('skill %s: source %r' % (nm, s.get('source')))
        if s.get('invocation') not in ('auto', 'manual'):
            errs.append('skill %s: invocation %r' % (nm, s.get('invocation')))
    ids = set()
    for l in d['links']:
        lid = l.get('id')
        if l.get('type') not in TYPES:
            errs.append('link %s: type %r' % (lid, l.get('type')))
        if l.get('target_kind') not in KINDS:
            errs.append('link %s: target_kind %r' % (lid, l.get('target_kind')))
        if l.get('location', '') not in LOCS:
            errs.append('link %s: location %r' % (lid, l.get('location')))
        if l.get('from') not in names:
            errs.append('link %s: from %r is not a skill in the data' % (lid, l.get('from')))
        if l.get('target_kind') == 'skill' and l.get('to') not in names:
            errs.append('link %s: to %r is not a skill in the data (use target_kind "missing")' % (lid, l.get('to')))
        if l.get('target_kind') == 'agent' and l.get('to') not in agents:
            errs.append('link %s: to %r is not in "agents"' % (lid, l.get('to')))
        if l.get('target_kind') == 'missing' and l.get('to') in names:
            errs.append('link %s: %r is installed, target_kind must be "skill"' % (lid, l.get('to')))
        if (l.get('type') in ('runs', 'idle')) != (l.get('target_kind') == 'script'):
            errs.append('link %s: type %r does not fit target_kind %r' % (lid, l.get('type'), l.get('target_kind')))
        if lid != '%s>%s' % (l.get('from'), l.get('to')):
            errs.append('link %s: id must be "from>to"' % lid)
        if lid in ids:
            errs.append('duplicate link id %s' % lid)
        ids.add(lid)
    return errs


UUID = r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
CLEAN = [
    (re.compile(UUID + '_' + UUID + r'[/\\]?'), ''),                       # account folder of synced skills
    (re.compile(UUID), lambda m: m.group(0)[:8]),
    (re.compile(r'\\\\wsl(?:\.localhost|\$)\\[^\\\s]+\\home\\[^\\\s"\'`]+', re.I), '~'),
    (re.compile(r'(?:/mnt/[a-z]|\b[A-Za-z]:)[/\\]+Users[/\\]+[^/\\\s"\'`]+'), '~'),
    (re.compile(r'(?<![\w.~-])/(?:home|Users)/[^/\s"\'`]+'), '~'),
    (re.compile(r'(?<![\w.~/-])/root(?=/|$)'), '~'),
    (re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}'), '<email>'),
]


def clean(v):
    """Drop what identifies the machine or account: home folders, account ids, e-mail addresses.
    Skill names, descriptions and evidence quotes stay: they are the content of the page."""
    if isinstance(v, str):
        for rx, to in CLEAN:
            v = rx.sub(to, v)
        return v
    if isinstance(v, list):
        return [clean(x) for x in v]
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items()}
    return v


def write_json(path, d):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(d, f, ensure_ascii=False, separators=(',', ':'))


def vendor_text(fname):
    path = os.path.join(VENDOR, fname)
    with open(path, encoding='utf-8') as f:
        txt = f.read()
    if re.search(r'</script', txt, re.I):
        sys.exit('vendor file %s contains "</script" and cannot be inlined; rebuild with --cdn' % fname)
    return txt


def script_tags(keys, cdn):
    out = []
    for k in keys:
        fname, url, sri = LIBS[k]
        if cdn:
            out.append('<script src="%s" integrity="%s" crossorigin="anonymous"></script>' % (url, sri))
        else:
            out.append('<script>/* %s */\n%s\n</script>' % (fname, vendor_text(fname)))
    return '\n'.join(out)


def artifact_body(html):
    """The Artifact tool wraps the page in its own doctype/head/body with charset and viewport metas; a second
    document skeleton inside it would nest. Keep everything else (title first, styles, scripts) in order."""
    drop = re.compile(r'^\s*(<!doctype html>|<html[^>]*>|</html>|<head>|</head>|<body>|</body>|<meta charset="utf-8">|'
                      r'<meta name="viewport"[^>]*>)\s*$', re.I)
    lines = [ln for ln in html.split('\n') if not drop.match(ln)]
    title = next(i for i, ln in enumerate(lines) if ln.startswith('<title>'))
    return '\n'.join([lines[title]] + lines[:title] + lines[title + 1:])


def fill(tpl, placeholder, value):
    if tpl.count(placeholder) != 1:
        sys.exit('template placeholder %s found %d times, expected 1' % (placeholder, tpl.count(placeholder)))
    head, tail = tpl.split(placeholder)
    return head + value + tail


def main():
    sgenv.utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--work', help='work folder (default: %s)' % sgenv.default_work_dir())
    ap.add_argument('--data', help='default: <work>/data.json')
    ap.add_argument('--out', help='default: <work>/skill-graph.html')
    ap.add_argument('--lang', default='uk', choices=['uk', 'en'])
    ap.add_argument('--title', default='skillgraph')
    ap.add_argument('--dashboard-url', default='')
    ap.add_argument('--cdn', action='store_true', help='load the libraries from pinned CDNs with SRI instead of inlining them')
    ap.add_argument('--artifact', action='store_true',
                    help='page body for the Artifact tool, which wraps it in its own document (default out: skill-graph-artifact.html)')
    ap.add_argument('--data-only', metavar='OUT', help='write only the cleaned data.json for a copy of the public artifact')
    ap.add_argument('--public-dir', metavar='DIR', help='write the public template: index.html, data.json (sample), setup.js, theme.css')
    a = ap.parse_args()
    if a.public_dir:
        a.cdn, a.data = True, os.path.join(ASSETS, 'public', 'demo.json')
        a.out = os.path.join(a.public_dir, 'index.html')

    work = os.path.abspath(a.work or sgenv.default_work_dir())
    data_path = os.path.abspath(a.data or os.path.join(work, 'data.json'))
    out = os.path.abspath(a.out or os.path.join(os.path.dirname(data_path), 'skill-graph-artifact.html' if a.artifact else 'skill-graph.html'))
    if a.dashboard_url and not re.match(r'^https?://', a.dashboard_url):
        sys.exit('--dashboard-url must start with http:// or https://')
    try:
        with open(data_path, encoding='utf-8') as f:
            d = json.load(f)
    except (OSError, ValueError) as e:
        sys.exit('cannot read %s: %s' % (data_path, e))
    errs = validate(d)
    if errs:
        sys.exit('data.json does not match the schema:\n  ' + '\n  '.join(errs[:30]) + ('\n  ...' if len(errs) > 30 else ''))
    d['config'] = {'lang': a.lang, 'title': a.title, 'dashboardUrl': a.dashboard_url}
    if a.data_only or a.public_dir:
        d = clean(d)
        errs = validate(d)
        if errs:
            sys.exit('cleaned data does not match the schema:\n  ' + '\n  '.join(errs[:30]))
        d['config']['demo'] = bool(a.public_dir)
        d['config']['built'] = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    if a.data_only:
        write_json(a.data_only, d)
        print(json.dumps({'out': os.path.abspath(a.data_only), 'skills': len(d['skills']), 'links': len(d['links']),
                          'broken': sum(1 for l in d['links'] if l['target_kind'] == 'missing' and l['type'] != 'mention')}))
        return
    payload = '' if a.public_dir else json.dumps(d, ensure_ascii=False, separators=(',', ':')).replace('<', LT)

    with open(os.path.join(ASSETS, 'graph-template.html'), encoding='utf-8') as f:
        tpl = f.read()
    with open(os.path.join(VENDOR, RF_CSS), encoding='utf-8') as f:
        rfcss = f.read()
    page_title = 'Граф skills' if a.lang == 'uk' else 'Skill graph'
    html = fill(tpl, '/*TITLE*/', page_title)
    html = html.replace('<html lang="uk">', '<html lang="%s">' % a.lang, 1)
    html = fill(html, '/*RFCSS*/', rfcss)
    html = fill(html, '<!--SG:VENDOR-REACT-->', script_tags(['react', 'react-dom'], a.cdn))
    html = fill(html, '<!--SG:VENDOR-FLOW-->', script_tags(['xyflow', 'dagre'], a.cdn))
    if a.artifact:
        html = artifact_body(html)
    if a.public_dir:
        html = fill(html, '<script id="sg-data" type="application/json">', '<script id="sg-data" type="application/json" data-src="data.json">')
        with open(os.path.join(ASSETS, 'public', 'head.html'), encoding='utf-8') as f:
            html = fill(html, '<title>%s</title>' % page_title, '<title>%s</title>\n%s' % (page_title, f.read().strip()))
        write_json(os.path.join(a.public_dir, 'data.json'), d)
        for fn in ('setup.js', 'theme.css'):
            shutil.copyfile(os.path.join(ASSETS, 'public', fn), os.path.join(a.public_dir, fn))
    html = fill(html, '/*DATA*/', payload)  # last: the data must not be scanned for placeholders
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(html)

    links = d['links']
    print(json.dumps({
        'out': out, 'bytes': len(html.encode('utf-8')), 'libraries': 'cdn' if a.cdn else 'inline', 'artifact': a.artifact,
        'profile': d.get('profile', ''), 'skills': len(d['skills']), 'links': len(links),
        'broken': sum(1 for l in links if l['target_kind'] == 'missing' and l['type'] != 'mention'),
        'broken_inactive': sum(1 for l in links if l['target_kind'] == 'missing' and l['type'] != 'mention' and l.get('note')),
        'scripts_outside': sum(1 for l in links if l['type'] == 'runs' and l['location'] == 'outside'),
        'idle_scripts': sum(1 for l in links if l['type'] == 'idle'),
        'manual_only': sum(1 for s in d['skills'] if s['invocation'] == 'manual'),
    }, ensure_ascii=False))


if __name__ == '__main__':
    main()
