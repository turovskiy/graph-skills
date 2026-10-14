"""Tests for plugins/skill-graph/skills/skill-graph/scripts. Run: python3 -m unittest discover -s tests -v

Each test builds a throwaway ~/.claude tree, runs the scripts as the user would and checks data.json / the page.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'plugins', 'skill-graph', 'skills', 'skill-graph', 'scripts')
sys.path.insert(0, SCRIPTS)
import scan_skills  # noqa: E402
import sgenv  # noqa: E402


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(textwrap.dedent(text).lstrip('\n'))


def skill(base, name, body, desc='test skill', extra_fm=''):
    write(os.path.join(base, name, 'SKILL.md'), '---\nname: %s\ndescription: "%s"\n%s---\n\n%s\n' % (name, desc, extra_fm, body))


class Fixture:
    """A fake home with personal skills, commands, agents, installed/disabled/foreign plugins and a project."""

    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.home = os.path.join(t, 'home')
        self.work = os.path.join(t, 'work')
        self.project = os.path.join(t, 'proj')
        c = os.path.join(self.home, '.claude')
        os.makedirs(os.path.join(self.project, '.git'))
        sk = os.path.join(c, 'skills')
        skill(sk, 'alpha', textwrap.dedent('''
            Use `beta-tool` instead when you need charts.
            Then invoke the `plug-skill` skill to publish.
            Run `/plug:plug-skill` for the namespaced form.
            See beta-tool.
            Paths like skills/beta-tool/SKILL.md are files, not references.
            For layout use `margin-inline` and `grid-template`.
            Hand off to the `ghost-helper` skill for exports.
            Use the `off-skill` skill when the toolkit is on.
            Spawn the `general-purpose` agent for search.
            Use the `docs` skill for API lookups.
            Run `python3 scripts/main.py --out x` to build.
            Then `bash ~/.claude/scripts/outside-tool.sh` syncs.
        '''))
        write(os.path.join(sk, 'alpha', 'scripts', 'main.py'), 'from helper import go\ngo()\n')
        write(os.path.join(sk, 'alpha', 'scripts', 'helper.py'), 'def go():\n    pass\n')
        write(os.path.join(sk, 'alpha', 'scripts', 'orphan.py'), 'print(1)\n')
        write(os.path.join(sk, 'alpha', 'scripts', '__init__.py'), '')
        skill(sk, 'beta-tool', 'Draws charts. Delegate reviews to the `code-critic` agent.')
        skill(sk, 'docs', 'Looks things up.', extra_fm='disable-model-invocation: true\n')
        skill(sk, 'dotted', 'If a human must click, drive them with `scripts/hitl-loop.template.sh`.')
        write(os.path.join(sk, 'dotted', 'scripts', 'hitl-loop.template.sh'), 'echo hi\n')
        # an Anthropic builtin synced into the account: its findings are not the user's to fix
        acc = os.path.join(sk, 'synced', 'org_user')
        write(os.path.join(acc, 'manifest.json'), '{"skills": [{"name": "pdfx", "creatorType": "anthropic", "enabled": true}]}')
        skill(acc, 'pdfx', 'Fill forms.')
        write(os.path.join(acc, 'pdfx', 'scripts', 'lonely.py'), 'print(1)\n')
        # BOM + CRLF + folded description
        write(os.path.join(sk, 'crlf-skill', 'SKILL.md'), '\ufeff---\r\nname: crlf-skill\r\ndescription: >-\r\n  folded\r\n  text\r\n---\r\nbody\r\n')
        write(os.path.join(c, 'commands', 'wrap-up.md'), '---\ndescription: wrap\n---\nCall the `alpha` skill.\n')
        write(os.path.join(c, 'agents', 'code-critic.md'), '---\nname: code-critic\n---\nreviews\n')
        # installed, enabled plugin in the cache under a version folder
        pv = os.path.join(c, 'plugins', 'cache', 'mk', 'plug', '1.2.0')
        write(os.path.join(pv, '.claude-plugin', 'plugin.json'), '{"name": "plug"}')
        skill(os.path.join(pv, 'skills'), 'plug-skill', 'Plugin skill. Run `node scripts/tool.mjs`.')
        write(os.path.join(pv, 'scripts', 'tool.mjs'), 'console.log(1)\n')
        skill(os.path.join(pv, 'skills'), 'alpha', 'Same name as a personal skill.')
        # an older cached version and a marketplace catalog entry: never part of the inventory
        skill(os.path.join(c, 'plugins', 'cache', 'mk', 'plug', '1.0.0', 'skills'), 'stale-skill', 'old')
        skill(os.path.join(c, 'plugins', 'marketplaces', 'mk', 'plugins', 'cat', 'skills'), 'catalog-only', 'not installed')
        # disabled plugin and a plugin enabled only in another project
        po = os.path.join(c, 'plugins', 'cache', 'mk', 'off', '1.0.0')
        write(os.path.join(po, '.claude-plugin', 'plugin.json'), '{"name": "off"}')
        skill(os.path.join(po, 'skills'), 'off-skill', 'disabled')
        pf = os.path.join(c, 'plugins', 'cache', 'mk', 'foreign', '1.0.0')
        write(os.path.join(pf, '.claude-plugin', 'plugin.json'), '{"name": "foreign"}')
        skill(os.path.join(pf, 'skills'), 'foreign-skill', 'other project')
        write(os.path.join(c, 'plugins', 'installed_plugins.json'), json.dumps({'version': 2, 'plugins': {
            'plug@mk': [{'scope': 'user', 'installPath': pv, 'version': '1.2.0'}],
            'off@mk': [{'scope': 'user', 'installPath': po, 'version': '1.0.0'}],
            'foreign@mk': [{'scope': 'project', 'projectPath': os.path.join(t, 'elsewhere'), 'installPath': pf}],
            'gone@mk': [{'scope': 'user', 'installPath': os.path.join(t, 'missing')}],
        }}))
        write(os.path.join(c, 'settings.json'), json.dumps({'enabledPlugins': {'plug@mk': True, 'off@mk': False}}))
        skill(os.path.join(self.project, '.claude', 'skills'), 'proj-skill', 'Project skill, pairs with `alpha`.')

    def env(self):
        e = dict(os.environ, HOME=self.home, USERPROFILE=self.home)
        for k in ('XDG_CACHE_HOME', 'SKILL_GRAPH_WORK', 'SKILL_GRAPH_WIN_HOME'):
            e.pop(k, None)
        return e

    def run(self, script, *args, check=True):
        r = subprocess.run([sys.executable, '-I', os.path.join(SCRIPTS, script)] + list(args), cwd=self.project,
                           env=self.env(), capture_output=True, text=True, encoding='utf-8')
        if check and r.returncode != 0:
            raise AssertionError('%s failed:\n%s\n%s' % (script, r.stdout, r.stderr))
        return r

    def scan(self, *args):
        r = self.run('scan_skills.py', '--profile', 'code', '--work', self.work, *args)
        summary = json.loads(r.stdout)
        with open(os.path.join(self.work, 'data.json'), encoding='utf-8') as f:
            return summary, json.load(f)

    def cleanup(self):
        self.tmp.cleanup()


def link(data, frm, to):
    return next((l for l in data['links'] if l['from'] == frm and l['to'] == to), None)


class ScanTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = Fixture()
        cls.summary, cls.data = cls.fx.scan()
        cls.skills = {s['name']: s for s in cls.data['skills']}

    @classmethod
    def tearDownClass(cls):
        cls.fx.cleanup()

    def test_inventory_comes_from_registry_not_plugin_folder_walk(self):
        names = set(self.skills)
        self.assertTrue({'alpha', 'beta-tool', 'docs', 'crlf-skill', 'wrap-up', 'plug-skill', 'proj-skill'} <= names)
        self.assertNotIn('stale-skill', names)    # older cached version
        self.assertNotIn('catalog-only', names)   # marketplace catalog, not installed
        self.assertNotIn('off-skill', names)      # disabled plugin
        self.assertNotIn('foreign-skill', names)  # enabled only in another project
        self.assertTrue(any('gone@mk' in n for n in self.summary['notes']))

    def test_script_name_with_inner_dot_counts_as_mentioned(self):
        self.assertEqual(link(self.data, 'dotted', 'hitl-loop.template.sh')['type'], 'runs')

    def test_builtin_skill_scripts_are_not_reported_unmentioned(self):
        self.assertEqual(self.skills['pdfx']['source'], 'builtin')
        self.assertIsNone(link(self.data, 'pdfx', 'lonely.py'))

    def test_duplicates_list_every_copy_with_its_path(self):
        dup = self.summary['duplicates']
        self.assertEqual(len(dup['alpha']), 2)
        self.assertTrue(any(os.sep + '1.2.0' + os.sep in p for p in dup['alpha']))
        self.assertNotIn('beta-tool', dup)

    def test_plugin_root_reports_where_the_plugin_is_installed(self):
        pv = os.path.join(self.fx.home, '.claude', 'plugins', 'cache', 'mk', 'plug', '1.2.0')
        summary, _ = self.fx.scan('--plugin-root', pv)
        inst = summary['install']
        self.assertEqual(inst['plugin_root'], os.path.realpath(pv))
        self.assertIn('skills', inst['around'][pv.rstrip(os.sep)])
        self.assertIn('1.2.0', inst['around'][os.path.dirname(pv)])

    def test_unsubstituted_plugin_root_is_a_note_not_a_crash(self):
        summary, _ = self.fx.scan('--plugin-root', '${CLAUDE_PLUGIN_ROOT}')
        self.assertIsNone(summary['install'])
        self.assertTrue(any('not substituted' in n for n in summary['notes']))

    def test_personal_skills_are_own_even_with_commands_and_agents_folders(self):
        self.assertEqual(self.skills['alpha']['source'], 'own')
        self.assertEqual(self.skills['alpha']['package'], '')
        self.assertEqual(self.skills['alpha']['origin'], 'personal')
        self.assertEqual(self.skills['proj-skill']['origin'], 'project')
        self.assertEqual(self.skills['wrap-up']['kind'], 'command')

    def test_plugin_name_comes_from_manifest_not_version_folder(self):
        self.assertEqual(self.skills['plug-skill']['package'], 'plug')

    def test_name_clash_gets_namespaced_id(self):
        self.assertIn('plug:alpha', self.skills)
        self.assertEqual(self.skills['plug:alpha']['source'], 'plugin')

    def test_reference_types(self):
        self.assertEqual(link(self.data, 'alpha', 'beta-tool')['type'], 'recommend')
        self.assertEqual(link(self.data, 'alpha', 'plug-skill')['type'], 'call')
        self.assertEqual(link(self.data, 'wrap-up', 'alpha')['type'], 'call')
        self.assertEqual(link(self.data, 'beta-tool', 'code-critic')['target_kind'], 'agent')
        self.assertEqual(link(self.data, 'proj-skill', 'alpha')['type'], 'recommend')

    def test_sentence_final_dot_still_matches(self):
        self.assertGreaterEqual(link(self.data, 'alpha', 'beta-tool')['count'], 2)

    def test_missing_candidates(self):
        ghost = link(self.data, 'alpha', 'ghost-helper')
        self.assertEqual(ghost['target_kind'], 'missing')
        self.assertIsNone(link(self.data, 'alpha', 'margin-inline'))
        self.assertIsNone(link(self.data, 'alpha', 'grid-template'))

    def test_inactive_target_is_flagged_not_guessed(self):
        off = link(self.data, 'alpha', 'off-skill')
        self.assertEqual(off['target_kind'], 'missing')
        self.assertIn('disabled', off['note'])
        self.assertIn('off-skill', [i['name'] for i in self.data['inactive']])

    def test_builtin_agent_is_an_agent(self):
        self.assertEqual(link(self.data, 'alpha', 'general-purpose')['target_kind'], 'agent')

    def test_scripts(self):
        self.assertEqual(link(self.data, 'alpha', 'main.py')['location'], 'in-skill')
        self.assertEqual(link(self.data, 'alpha', 'outside-tool.sh')['location'], 'outside')
        self.assertEqual(link(self.data, 'plug-skill', 'tool.mjs')['location'], 'in-plugin')
        self.assertEqual(link(self.data, 'alpha', 'orphan.py')['type'], 'idle')
        self.assertIsNone(link(self.data, 'alpha', 'helper.py'))     # imported by main.py
        self.assertIsNone(link(self.data, 'alpha', '__init__.py'))

    def test_frontmatter_bom_crlf_folded(self):
        self.assertEqual(self.skills['crlf-skill']['desc'], 'folded text')
        self.assertEqual(self.skills['docs']['invocation'], 'manual')

    def test_review_lists_only_undecided_rows(self):
        with open(os.path.join(self.fx.work, 'review.md'), encoding='utf-8') as f:
            review = f.read()
        self.assertIn('`alpha` -> `ghost-helper`', review)
        self.assertIn('`alpha` -> `docs`', review)
        self.assertIn('outside-tool.sh', review)


class OverridesTest(unittest.TestCase):
    def test_verdicts_are_applied_and_hidden_from_review(self):
        fx = Fixture()
        try:
            _, data = fx.scan()
            ov = {'missing_drop': ['ghost-helper'], 'keep': [['alpha', 'outside-tool.sh']],
                  'retype': {'alpha>beta-tool': 'call', 'alpha>docs': 'mention'}}  # a retyped generic match is decided too
            ov['keep'] += [[l['from'], l['to']] for l in data['links'] if l['target_kind'] in ('skill', 'agent', 'missing')]
            write(os.path.join(fx.work, 'overrides.json'), json.dumps(ov))
            summary, data = fx.scan()  # picked up from the work folder without --overrides
            self.assertIsNone(link(data, 'alpha', 'ghost-helper'))
            self.assertEqual(link(data, 'alpha', 'docs')['type'], 'mention')
            self.assertEqual(link(data, 'alpha', 'beta-tool')['type'], 'call')
            self.assertEqual(summary['needs_verdict'], {'missing': 0, 'generic': 0, 'outside': 0, 'link_types': 0})
        finally:
            fx.cleanup()


class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = Fixture()
        cls.fx.scan()
        data_path = os.path.join(cls.fx.work, 'data.json')
        with open(data_path, encoding='utf-8') as f:
            d = json.load(f)
        d['links'][0]['evidence'] = 'tricky </script><!-- <script> text'
        with open(data_path, 'w', encoding='utf-8') as f:
            json.dump(d, f)

    @classmethod
    def tearDownClass(cls):
        cls.fx.cleanup()

    def test_inline_page_is_self_contained_and_escaped(self):
        r = self.fx.run('build_graph.py', '--work', self.fx.work, '--lang', 'en')
        out = json.loads(r.stdout)
        with open(out['out'], encoding='utf-8') as f:
            html = f.read()
        self.assertTrue(html.startswith('<!doctype html>'))
        self.assertIn('<html lang="en">', html)
        self.assertNotIn('<script src=', html)
        data = re.search(r'<script id="sg-data" type="application/json">(.*?)</script>', html, re.S).group(1)
        self.assertNotIn('<', data)
        self.assertEqual(json.loads(data)['links'][0]['evidence'], 'tricky </script><!-- <script> text')
        for ph in ('/*TITLE*/', '/*RFCSS*/', '/*DATA*/', '<!--SG:'):
            self.assertNotIn(ph, html)

    def test_artifact_body_has_no_document_skeleton(self):
        r = self.fx.run('build_graph.py', '--work', self.fx.work, '--artifact')
        out = json.loads(r.stdout)['out']
        self.assertTrue(out.endswith('skill-graph-artifact.html'))
        with open(out, encoding='utf-8') as f:
            html = f.read()
        self.assertTrue(html.startswith('<title>'))
        for tag in ('<!doctype', '<html', '<head>', '</head>', '<body>', '</body>', '</html>'):
            self.assertNotIn(tag, html.lower())
        self.assertIn('<div id="root"></div>', html)

    def test_cdn_page_pins_versions_with_sri(self):
        out = os.path.join(self.fx.work, 'cdn.html')
        self.fx.run('build_graph.py', '--work', self.fx.work, '--cdn', '--out', out)
        with open(out, encoding='utf-8') as f:
            tags = re.findall(r'<script src="([^"]+)" integrity="(sha384-[^"]+)"', f.read())
        self.assertEqual(len(tags), 4)
        self.assertTrue(all(re.search(r'@?\d+\.\d+\.\d+', u) for u, _ in tags))

    def test_vendor_files_match_sri(self):
        import base64
        import hashlib
        import build_graph
        for fname, _, sri in build_graph.LIBS.values():
            with open(os.path.join(build_graph.VENDOR, fname), 'rb') as f:
                digest = base64.b64encode(hashlib.sha384(f.read()).digest()).decode()
            self.assertEqual('sha384-' + digest, sri, fname)

    def test_schema_violation_fails_loudly(self):
        bad = os.path.join(self.fx.work, 'bad.json')
        write(bad, json.dumps({'skills': [{'name': 'a', 'source': 'own', 'invocation': 'auto'}],
                               'links': [{'id': 'a>b', 'from': 'a', 'to': 'b', 'type': 'call', 'target_kind': 'skill'}]}))
        r = self.fx.run('build_graph.py', '--data', bad, '--out', os.path.join(self.fx.work, 'bad.html'), check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('is not a skill in the data', r.stderr)

    def test_dashboard_url_must_be_http(self):
        r = self.fx.run('build_graph.py', '--work', self.fx.work, '--dashboard-url', 'javascript:alert(1)', check=False)
        self.assertNotEqual(r.returncode, 0)


def sandbox_scan(with_claude_home):
    """Claude Desktop chat as seen on 2026-10-14: builtins in /mnt/skills/public, account skills synced into
    ~/.claude/skills/synced/<bucket> and mirrored three times in /mnt/skills/{user,private,organization},
    plugins in ~/.claude/plugins/synced/<bucket>/<plugin>. claude.ai in a browser has only /mnt/skills."""
    tmp = tempfile.TemporaryDirectory()
    t = tmp.name
    mnt, home = os.path.join(t, 'mnt'), os.path.join(t, 'home')
    skill(os.path.join(mnt, 'public'), 'docx', 'Documents.')
    for mount in ('user', 'private', 'organization'):
        skill(os.path.join(mnt, mount), 'teach', 'Explains things.')
        skill(os.path.join(mnt, mount), 'docx', 'Documents.')
    skill(os.path.join(mnt, 'user'), 'clash', 'One text.')
    skill(os.path.join(mnt, 'private'), 'clash', 'Another text.')
    if with_claude_home:
        acc = os.path.join(home, '.claude', 'skills', 'synced', 'org_user')
        skill(acc, 'teach', 'Explains things.')
        skill(acc, 'docx', 'Documents.')
        skill(acc, 'forge-content', 'Writes content.')
        bucket = os.path.join(home, '.claude', 'plugins', 'synced', 'org_user')
        write(os.path.join(bucket, 'forge', '.claude-plugin', 'plugin.json'), '{"name": "forge"}')
        write(os.path.join(bucket, 'forge.meta.json'), '{}')
        skill(os.path.join(bucket, 'forge', 'skills'), 'forge-content', 'Writes content.')
    os.makedirs(home, exist_ok=True)
    env = dict(os.environ, HOME=home, USERPROFILE=home, SKILL_GRAPH_SANDBOX=mnt)
    for k in ('XDG_CACHE_HOME', 'SKILL_GRAPH_WORK', 'SKILL_GRAPH_WIN_HOME'):
        env.pop(k, None)
    work = os.path.join(t, 'work')
    r = subprocess.run([sys.executable, '-I', os.path.join(SCRIPTS, 'scan_skills.py'), '--work', work],
                       cwd=t, env=env, capture_output=True, text=True, encoding='utf-8')
    try:
        if r.returncode:
            raise AssertionError(r.stdout + r.stderr)
        with open(os.path.join(work, 'data.json'), encoding='utf-8') as f:
            return json.loads(r.stdout), {s['name']: s for s in json.load(f)['skills']}
    finally:
        tmp.cleanup()


class SandboxDesktopTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary, cls.skills = sandbox_scan(True)

    def test_auto_picks_sandbox(self):
        self.assertEqual(self.summary['profile'], 'sandbox')

    def test_mirrors_are_not_scanned_when_account_skills_are_synced(self):
        self.assertEqual(sorted(k for k in self.skills if k.startswith('teach')), ['teach'])
        self.assertNotIn('clash', self.skills)

    def test_builtin_synced_into_account_counts_once_as_builtin(self):
        self.assertEqual(sorted(k for k in self.skills if k.startswith('docx')), ['docx'])
        self.assertEqual(self.skills['docx']['source'], 'builtin')
        self.assertTrue(any('identical' in n for n in self.summary['notes']))

    def test_synced_plugins_are_scanned_and_real_duplicates_stay(self):
        self.assertIn('forge:forge-content', self.skills)
        self.assertEqual(len(self.summary['duplicates']['forge-content']), 2)


class SandboxBrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary, cls.skills = sandbox_scan(False)

    def test_identical_mirrors_count_once(self):
        self.assertEqual(sorted(k for k in self.skills if k.startswith('teach')), ['teach'])
        self.assertEqual(sorted(k for k in self.skills if k.startswith('docx')), ['docx'])
        self.assertNotIn('teach', self.summary['duplicates'])

    def test_different_copies_stay_a_clash(self):
        self.assertEqual(len(self.summary['duplicates']['clash']), 2)


class EnvTest(unittest.TestCase):
    def test_path_translation_from_windows_into_wsl(self):
        orig = sgenv.is_wsl
        try:
            sgenv.is_wsl = lambda: True
            if sgenv.IS_WINDOWS:
                self.skipTest('posix-only translation')
            self.assertEqual(sgenv.to_local_path(r'C:\Users\me\.claude\plugins\x'), '/mnt/c/Users/me/.claude/plugins/x')
            self.assertEqual(sgenv.to_local_path(r'\\wsl.localhost\Ubuntu-22.04\home\me\proj'), '/home/me/proj')
            self.assertEqual(sgenv.to_local_path('/home/me'), '/home/me')
        finally:
            sgenv.is_wsl = orig

    def test_plugin_name_skips_version_and_hash_folders(self):
        with tempfile.TemporaryDirectory() as t:
            for leaf in ('1.2.0', '8bd00f08f0b0', 'v2.0.1-beta'):
                d = os.path.join(t, 'cache', 'mk', 'myplug', leaf)
                os.makedirs(d)
                self.assertEqual(scan_skills.plugin_name(d), 'myplug')
            d = os.path.join(t, 'synced', 'cowork-plugin-management~g3')
            os.makedirs(d)
            self.assertEqual(scan_skills.plugin_name(d), 'cowork-plugin-management')

    def test_open_page_print_only(self):
        fx = Fixture()
        try:
            fx.scan()
            fx.run('build_graph.py', '--work', fx.work)
            out = json.loads(fx.run('open_page.py', '--work', fx.work, '--print-only').stdout)
            self.assertFalse(out['opened'])
            self.assertTrue(out['path'].endswith('skill-graph.html'))
        finally:
            fx.cleanup()


if __name__ == '__main__':
    unittest.main()
