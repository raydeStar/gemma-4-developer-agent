"""CPU checks for submissions/v2-locator (skill g4-locate) and submissions/v2-skillprobe (skill skill-probe).

Run in the qualified harness venv (WSL):
  /home/raydestar/gemma4-recon/.venv-harness-0213live-20261011/bin/python dev/test_skill_bundles.py

No model calls, no network, no Docker. What it covers:
- parser safety, bundle layout, eval limits, Python 3.8 syntax of every skill script (and the embedded locator);
- official adk_submission validate_directory + compile_submission, skill discovery in the compiled SkillToolset;
- locate.py behaviour on a synthetic repository (ranking, AST symbol ranges, test demotion, non-Python and
  syntax-error fallbacks, format-placeholder messages, the 3,000-character cap, no writes);
- both skills through the compiled run_skill_script tool (swegemma's wrapper -> ADK _SkillScriptCodeExecutor ->
  adk_eval_core AdkSandboxCodeExecutor) on two fake sandboxes:
  * Docker-like: a user+mount namespace chroot where the repository is literally /workspace, /tmp is private,
    commands run as `cd /workspace && ...` with no path rewriting and the system python3 (skipped if unshare fails);
  * bench-like: swegemma's subprocess style, /workspace and /tmp rewritten in the command string only.
"""
import ast
import asyncio
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'dev'))
import check_parser_safety  # noqa: E402

LOCATOR = ROOT / 'submissions/v2-locator'
PROBE = ROOT / 'submissions/v2-skillprobe'
BASE = ROOT / 'submissions/ext-budgetaware-v2'
INSTALL = LOCATOR / 'skills/g4-locate/scripts/install.py'
PROBE_PY = PROBE / 'skills/skill-probe/scripts/probe.py'

NS_SCRIPT = r'''set -e
ws="$1"; tmp="$2"; shift 2
R=$(mktemp -d)
mount -t tmpfs tmpfs "$R"
for d in /*; do
  n=$(basename "$d")
  case "$n" in proc|sys|dev|tmp|workspace) continue;; esac
  if [ -L "$d" ]; then ln -s "$(readlink "$d")" "$R/$n"
  elif [ -d "$d" ]; then mkdir -p "$R/$n"; mount --rbind "$d" "$R/$n"; fi
done
mkdir -p "$R/proc" "$R/dev" "$R/sys" "$R/tmp" "$R/workspace"
mount --rbind /dev "$R/dev"
mount -t proc proc "$R/proc" 2>/dev/null || mount --rbind /proc "$R/proc"
mount --bind "$tmp" "$R/tmp"
mount --bind "$ws" "$R/workspace"
exec chroot "$R" "$@"
'''


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), '-c', 'user.email=a@b', '-c', 'user.name=t', *args],
                          check=True, capture_output=True, text=True).stdout


def make_repo(repo):
    files = {
        'pkg/__init__.py': '',
        'pkg/http/__init__.py': '',
        'pkg/http/headers.py': (
            'DEFAULT_HEADER_LIMIT = 100\n'
            '\n'
            '\n'
            'class HeaderParser:\n'
            '    """Parse raw header lines."""\n'
            '\n'
            '    @staticmethod\n'
            '    def parse_header(line):\n'
            '        if ":" not in line:\n'
            '            raise ValueError("invalid header value: %r" % line)\n'
            '        key, value = line.split(":", 1)\n'
            '        return key.strip(), value.strip()\n'
            '\n'
            '    def limit(self):\n'
            '        return DEFAULT_HEADER_LIMIT\n'),
        'pkg/http/client.py': (
            'from pkg.http.headers import HeaderParser\n'
            '\n'
            '\n'
            'class HTTPConnection:\n'
            '    def request(self, raw):\n'
            '        return [HeaderParser.parse_header(x) for x in raw]\n'),
        'pkg/util.py': 'def helper():\n    return "header"\n',
        'pkg/legacy.py': 'print "legacy_marker"\n',
        'tests/test_headers.py': (
            'from pkg.http.headers import HeaderParser\n'
            'from pkg.http.client import HTTPConnection\n'
            '\n'
            'def test_parse_header():\n'
            '    assert HeaderParser.parse_header("a: b") == ("a", "b")\n'
            '\n'
            'def only_in_tests_marker():\n'
            '    return HTTPConnection\n'),
        'docs/index.rst': 'Use parse_header to read headers.\n',
        'web/app.js': 'function renderWidget() {\n  throw new Error("widget missing");\n}\n',
        'pkg/many.py': ''.join('def f%d():\n    return "bulk_term_%d"\n\n' % (i, i) for i in range(400)),
    }
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    git(repo, 'init', '-q')
    git(repo, 'add', '-A')
    git(repo, 'commit', '-qm', 'base')


def install_locator(tmp, repo):
    env = {**os.environ, 'TMPDIR': str(tmp), 'PWD': str(repo)}
    out = subprocess.run([sys.executable, str(INSTALL)], cwd=tmp, env=env, capture_output=True, text=True, check=True)
    assert out.stdout.startswith('INSTALLED /tmp/locate.py'), out.stdout
    return tmp / 'locate.py'


def run_locate(locator, cwd, query):
    env = {k: v for k, v in os.environ.items() if k != 'PWD'}
    return subprocess.run([sys.executable, str(locator), query], cwd=cwd, env=env, capture_output=True,
                          text=True, check=True).stdout


def embedded_locator_source():
    tree = ast.parse(INSTALL.read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') == 'LOCATE_SRC':
            return node.value.value
    raise AssertionError('LOCATE_SRC not found')


class StaticTests(unittest.TestCase):
    def test_parser_safe(self):
        for bundle in (LOCATOR, PROBE):
            self.assertEqual(check_parser_safety.findings(bundle), [], bundle.name)

    def test_layout_and_limits(self):
        base_agent = yaml.safe_load((BASE / 'agent.yaml').read_text().replace('!include ', ''))
        for bundle, skill, script, minutes in ((LOCATOR, 'g4-locate', 'install.py', 8),
                                               (PROBE, 'skill-probe', 'probe.py', 7)):
            agent = yaml.safe_load((bundle / 'agent.yaml').read_text().replace('!include ', ''))
            self.assertEqual(agent['skills'], ['skills/' + skill])
            self.assertEqual({k: v for k, v in agent.items() if k != 'skills'}, base_agent)
            self.assertEqual((bundle / 'configs/sampling.yaml').read_text(), (BASE / 'configs/sampling.yaml').read_text())
            limits = yaml.safe_load((bundle / 'eval_config.yaml').read_text())['evaluation']
            self.assertEqual(limits, {'timeout_seconds': 240, 'max_tool_calls': 28,
                                      'max_time_minutes': minutes, 'max_turns': 80})
            skill_md = (bundle / 'skills' / skill / 'SKILL.md').read_text()
            front = yaml.safe_load(skill_md.split('---')[1])
            self.assertEqual(front['name'], skill)
            self.assertRegex(skill, r'^[a-z0-9]+(-[a-z0-9]+)*$')
            scripts = sorted(p.name for p in (bundle / 'skills' / skill / 'scripts').iterdir())
            self.assertEqual(scripts, [script], 'exactly one runnable script per skill')
            self.assertIn('Igor Zharov', (bundle / 'SOURCE.md').read_text())
            prompt = (bundle / 'prompts/system.md').read_text()
            self.assertIn('skill_name = %s and file_path = scripts/%s' % (skill, script), prompt)
            self.assertIn('%d minutes in total' % minutes, prompt)

    def test_python38_syntax_and_absolute_paths(self):
        for source in (INSTALL.read_text(), PROBE_PY.read_text(), embedded_locator_source()):
            ast.parse(source, feature_version=(3, 8))
        self.assertIn("'git', '-C', '/workspace', 'rev-parse', 'HEAD'", PROBE_PY.read_text())
        locate = embedded_locator_source()
        self.assertIn('"/workspace"', locate)
        self.assertNotRegex(locate, r'open\([^)]*["\']w')  # the locator never writes

    def test_probe_prompt_gate(self):
        prompt = (PROBE / 'prompts/system.md').read_text()
        self.assertIn('does not contain SKILL_OK, immediately call `submit_patch` without making any edit', prompt)
        self.assertLess(prompt.index('# FIRST CALL'), prompt.index('# CALL PLAN'))
        base = (BASE / 'prompts/system.md').read_text().replace('8 minutes in total', '7 minutes in total')
        first = prompt[prompt.index('# FIRST CALL'):prompt.index('# CALL PLAN')]
        self.assertEqual(prompt.replace(first, ''), base, 'only the FIRST CALL block and the minutes differ from v2')


class LocateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix='loc_'))
        cls.repo, cls.tmp = cls.dir / 'repo', cls.dir / 'tmp'
        cls.repo.mkdir()
        cls.tmp.mkdir()
        make_repo(cls.repo)
        cls.locate = install_locator(cls.tmp, cls.repo)
        cls.head = git(cls.repo, 'rev-parse', 'HEAD').strip()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def q(self, query, cwd=None):
        return run_locate(self.locate, cwd or self.repo, query)

    def test_ranks_symbol_with_line_range_and_demotes_tests(self):
        out = self.q("parse_header HTTPConnection HeaderParser 'invalid header value'")
        files = [line.split()[0] for line in out.splitlines() if line and not line.startswith((' ', 'workspace', 'next', 'tests'))]
        self.assertEqual(files[0], 'pkg/http/headers.py', out)
        self.assertNotIn('tests/test_headers.py', files)
        self.assertIn('L7-12 def HeaderParser.parse_header  [invalid header value, parse_header]', out)
        self.assertIn('10: raise ValueError("invalid header value: %r" % line)', out)
        self.assertIn('L4-6 class HTTPConnection', out)
        self.assertIn('tests: tests/test_headers.py', out)
        self.assertIn('next: read_file pkg/http/headers.py start_line=7 end_line=12, then edit.', out)
        self.assertLessEqual(len(out), 3000)

    def test_dotted_names_and_module_level_hits(self):
        out = self.q('pkg.http.headers.DEFAULT_HEADER_LIMIT')
        self.assertIn('L1-1 module <module>  [DEFAULT_HEADER_LIMIT]', out)
        self.assertIn('L14-15 def HeaderParser.limit', out)

    def test_formatted_message_falls_back_to_literal_fragment(self):
        out = self.q("\"invalid header value: 'abc'\"")
        self.assertIn('pkg/http/headers.py', out)
        self.assertIn('def HeaderParser.parse_header', out)

    def test_non_python_and_syntax_error_files_fall_back_to_line_hits(self):
        out = self.q("renderWidget 'widget missing'")
        self.assertIn('web/app.js  (2 terms, 2 hits)', out)
        self.assertIn('  1: function renderWidget() {', out)
        self.assertIn('next: read_file web/app.js start_line=1 end_line=41', out)
        out = self.q('legacy_marker')
        self.assertIn('pkg/legacy.py', out)
        self.assertIn('  1: print "legacy_marker"', out)

    def test_tests_only_and_no_hits(self):
        out = self.q('only_in_tests_marker')
        self.assertIn('(only test files mention these terms)', out)
        self.assertIn('tests/test_headers.py', out)
        out = self.q('zzz_nonexistent_name')
        self.assertIn('NO_HITS', out)
        self.assertIn('NO_TERMS', self.q('the and is'))

    def test_output_cap_and_unquoted_argv(self):
        out = self.q('bulk_term_ ' + ' '.join('f%d' % i for i in range(30)))
        self.assertLessEqual(len(out), 3000)
        self.assertIn('next: read_file pkg/many.py', out)
        argv = subprocess.run([sys.executable, str(self.locate), 'parse_header', 'HeaderParser'], cwd=self.repo,
                              capture_output=True, text=True, check=True).stdout
        self.assertIn('def HeaderParser.parse_header', argv)

    def test_subdirectory_cwd_and_no_writes(self):
        out = self.q('parse_header', cwd=self.repo / 'pkg/http')
        self.assertIn('workspace ' + str(self.repo), out)
        self.assertEqual(git(self.repo, 'status', '--porcelain', '--untracked-files=all'), '')
        self.assertEqual(git(self.repo, 'rev-parse', 'HEAD').strip(), self.head)


class HarnessTests(unittest.TestCase):
    """Official compile and the compiled run_skill_script tool on Docker-like and bench-like sandboxes."""

    @classmethod
    def setUpClass(cls):
        os.environ.update(OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true', CUDA_VISIBLE_DEVICES='')
        try:
            import adk_submission  # noqa: F401
            from swegemma.harness import agent_runner  # noqa: F401
        except ImportError as error:
            raise unittest.SkipTest('harness not installed here: %s' % error)
        cls.dir = Path(tempfile.mkdtemp(prefix='skb_', dir=Path.home()))
        ns = cls.dir / 'ns.sh'
        ns.write_text(NS_SCRIPT)
        cls.ns = ns
        probe = subprocess.run(['unshare', '-rm', 'bash', str(ns), str(cls.dir), str(cls.dir), '/bin/true'],
                               capture_output=True, text=True)
        cls.ns_ok = probe.returncode == 0
        cls.ns_error = probe.stderr

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def compile(self, bundle, sandbox):
        from adk_eval_core.sandbox import AdkSandboxCodeExecutor
        from adk_submission import compile_submission, validate_directory
        from swegemma.config import build_submission_limits
        from swegemma.harness.agent_runner import _wrap_skill_toolset_tools
        from adk_submission import ModelRegistry
        from google.adk.models.lite_llm import LiteLlm
        from swegemma.tools import create_tools

        limits, generation = build_submission_limits()
        validate_directory(bundle, limits=limits)
        registry, alias = ModelRegistry(), 'gemma-4-31b-it-qat-w4a16-ct'
        registry.register(alias, LiteLlm(model='openai/' + alias, api_base='http://127.0.0.1:1/v1', api_key='unused'))
        executor = AdkSandboxCodeExecutor(sandbox=sandbox, timeout_seconds=120)
        agent = compile_submission(submission_dir=bundle, tool_registry=create_tools(SimpleNamespace()),
                                   model_registry=registry, limits=limits, generation_constraints=generation,
                                   code_executor=executor)
        _wrap_skill_toolset_tools(agent)
        names = [getattr(t, 'name', type(t).__name__) for t in agent.tools]
        toolset = [t for t in agent.tools if type(t).__name__ == 'SkillToolset']
        self.assertEqual(len(toolset), 1, names)
        tools = {t.name: t for t in toolset[0]._tools}
        self.assertIn('run_skill_script', tools)
        self.assertTrue(getattr(tools['run_skill_script'], '_swegemma_wrapped', False))
        return agent, toolset[0], tools['run_skill_script']

    @staticmethod
    def run_skill(tool, skill, script):
        context = SimpleNamespace(invocation_id='cpu-test', _invocation_context=None)
        return asyncio.run(tool.run_async(args={'skill_name': skill, 'file_path': 'scripts/' + script},
                                          tool_context=context))

    def fresh_repo(self, name):
        repo, tmp = self.dir / name / 'workspace', self.dir / name / 'tmp'
        repo.mkdir(parents=True)
        tmp.mkdir()
        make_repo(repo)
        return repo, tmp

    def test_compile_both_bundles(self):
        sandbox = BenchSandbox(*self.fresh_repo('compile'))
        for bundle, skill, script in ((LOCATOR, 'g4-locate', 'install.py'), (PROBE, 'skill-probe', 'probe.py')):
            agent, toolset, _ = self.compile(bundle, sandbox)
            loaded = toolset._get_skill(skill)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.resources.list_scripts(), [script])
            self.assertIn('scripts/' + script, agent.instruction)

    def check_flow(self, sandbox, repo, docker_like):
        head = git(repo, 'rev-parse', 'HEAD').strip()
        _, _, tool = self.compile(PROBE, sandbox)
        result = self.run_skill(tool, 'skill-probe', 'probe.py')
        self.assertEqual(result.get('status'), 'success', result)
        self.assertTrue(result['stdout'].startswith('SKILL_OK\n'), result)
        if docker_like:
            self.assertEqual(result['stdout'], 'SKILL_OK\nHEAD %s\n' % head)
        _, _, tool = self.compile(LOCATOR, sandbox)
        result = self.run_skill(tool, 'g4-locate', 'install.py')
        self.assertEqual(result.get('status'), 'success', result)
        self.assertTrue(result['stdout'].startswith('INSTALLED /tmp/locate.py'), result)
        self.assertTrue((sandbox.tmp / 'locate.py').exists())
        res = sandbox.run_command('python3 /tmp/locate.py "parse_header HeaderParser \'invalid header value\'"')
        self.assertEqual(res.exit_code, 0, res.stderr)
        self.assertIn('L7-12 def HeaderParser.parse_header', res.stdout)
        if docker_like:
            self.assertTrue(res.stdout.startswith('workspace /workspace '), res.stdout)
        self.assertEqual(git(repo, 'status', '--porcelain', '--untracked-files=all'), '', 'no .adk_exec_* or locate.py left')
        self.assertEqual(sorted(p.name for p in sandbox.tmp.iterdir()), ['locate.py'])
        return sandbox.commands

    def test_docker_like_wrapper_path(self):
        if not self.ns_ok:
            self.skipTest('unshare/chroot unavailable: ' + self.ns_error[-200:])
        repo, tmp = self.fresh_repo('docker')
        sandbox = DockerLikeSandbox(repo, tmp, self.ns)
        commands = self.check_flow(sandbox, repo, docker_like=True)
        wrapped = [c for c in commands if c.startswith('python3 /workspace/.adk_exec_')]
        self.assertEqual(len(wrapped), 2, commands)
        self.assertTrue(all(c.startswith('rm -f /workspace/.adk_exec_') for c in
                            [commands[commands.index(w) + 1] for w in wrapped]))
        self.assertIn('os.chdir(td)', sandbox.last_wrapper)  # the script really runs from a temp dir

    def test_docker_like_relative_paths_miss_the_repo(self):
        """Negative control: a script using its cwd sees the wrapper's temp dir, not /workspace."""
        if not self.ns_ok:
            self.skipTest('unshare/chroot unavailable: ' + self.ns_error[-200:])
        repo, tmp = self.fresh_repo('relative')
        bundle = self.dir / 'relative' / 'bundle'
        shutil.copytree(PROBE, bundle)
        (bundle / 'skills/skill-probe/scripts/probe.py').write_text(
            'import os, subprocess\n'
            'r = subprocess.run(["git", "rev-parse", "HEAD"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,'
            ' universal_newlines=True)\n'
            'print("CWD " + os.getcwd() + " PWD " + os.environ.get("PWD", "") + " GIT " + r.stdout.strip())\n')
        _, _, tool = self.compile(bundle, DockerLikeSandbox(repo, tmp, self.ns))
        out = self.run_skill(tool, 'skill-probe', 'probe.py')['stdout']
        self.assertRegex(out, r'^CWD /tmp/tmp\S+ PWD /workspace GIT fatal: not a git repository')

    def test_bench_like_wrapper_path(self):
        repo, tmp = self.fresh_repo('bench')
        self.check_flow(BenchSandbox(repo, tmp), repo, docker_like=False)


class _Sandbox:
    def __init__(self, ws, tmp):
        self.ws, self.tmp, self.commands, self.last_wrapper = ws, tmp, [], ''

    def write_file(self, name, content):
        self.last_wrapper = content
        (self.ws / name).write_text(content)


class DockerLikeSandbox(_Sandbox):
    """Literal /workspace and /tmp (namespace chroot), system python3, `cd /workspace && cmd`, no rewriting."""
    work_dir = '/workspace'

    def __init__(self, ws, tmp, ns):
        super().__init__(ws, tmp)
        self.ns = ns

    def run_command(self, cmd, timeout=60):
        self.commands.append(cmd)
        env = {'PATH': '/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin', 'HOME': '/root', 'LANG': 'C.UTF-8'}
        r = subprocess.run(['unshare', '-rm', 'bash', str(self.ns), str(self.ws), str(self.tmp),
                            '/bin/bash', '-c', 'cd /workspace && ' + cmd],
                           env=env, capture_output=True, text=True, timeout=timeout)
        return SimpleNamespace(stdout=r.stdout, stderr=r.stderr, exit_code=r.returncode, status='ok')


class BenchSandbox(_Sandbox):
    """swegemma subprocess style: /workspace and /tmp rewritten in the command string only, TMPDIR set."""

    @property
    def work_dir(self):
        return str(self.ws)

    def run_command(self, cmd, timeout=60):
        self.commands.append(cmd)
        cmd = re.sub(r'(?<![\w.-])/tmp(?![\w.-])', str(self.tmp), cmd)
        cmd = re.sub(r'(?<![\w.-])/workspace(?![\w.-])', str(self.ws), cmd)
        env = {**os.environ, 'TMPDIR': str(self.tmp),
               'PATH': os.path.dirname(sys.executable) + os.pathsep + os.environ.get('PATH', '')}
        r = subprocess.run(['/bin/bash', '-c', cmd], cwd=self.ws, env=env, capture_output=True, text=True, timeout=timeout)
        return SimpleNamespace(stdout=r.stdout, stderr=r.stderr, exit_code=r.returncode, status='ok')


if __name__ == '__main__':
    unittest.main(verbosity=2)
