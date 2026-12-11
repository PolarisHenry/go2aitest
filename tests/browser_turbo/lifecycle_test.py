#!/usr/bin/env python3
"""真实 Chrome 生命周期回归；仅使用隔离配置、随机本机端口和本地页面。"""
import http.server
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / 'skills/browser-turbo'
BIN = SKILL / 'bin'
UTILS = (SKILL / 'src/utils.js').as_uri()
LIFECYCLE = (SKILL / 'src/lifecycle.js').as_uri()


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class Handler(http.server.BaseHTTPRequestHandler):
    requests = 0

    def do_GET(self):
        Handler.requests += 1
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'<title>Lifecycle local fixture</title>ok')

    def log_message(self, *_):
        pass


class LifecycleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}/'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='browser-lifecycle-')
        self.env = dict(os.environ, CHROME_DEBUG_URL=f'http://127.0.0.1:{free_port()}',
                        BROWSER_TURBO_PROFILE_DIR=self.tmp.name + '/profile',
                        BROWSER_TURBO_RUNTIME_DIR=self.tmp.name + '/runtime')
        self.children = []

    def tearDown(self):
        for child in self.children:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
            if child.stdout:
                child.stdout.close()
            if child.stderr:
                child.stderr.close()
        self.cli('turbo-stop.js', '--force', check=False)
        watcher = Path(self.tmp.name) / 'runtime/watcher.json'
        self.wait_for(lambda: not watcher.exists(), timeout=5)
        self.tmp.cleanup()

    def cli(self, name, *args, check=True):
        return subprocess.run(['node', str(BIN / name), *args], env=self.env,
                              capture_output=True, text=True, timeout=25, check=check)

    def status(self):
        return json.loads(self.cli('turbo-status.js').stdout)

    def start(self, idle='0.5'):
        self.cli('turbo-start.js', '--idle-timeout', idle)

    def wait_for(self, predicate, timeout=10):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.15)
        self.fail('等待状态变化超时')

    def spawn(self, *args):
        child = subprocess.Popen(['node', *args], env=self.env, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True)
        self.children.append(child)
        return child

    def command(self, body):
        return f'const {{connectBrowser}} = await import({json.dumps(UTILS)}); const b = await connectBrowser(); {body}'

    def test_idle_browser_is_reaped_without_stop_command(self):
        self.start()
        self.wait_for(lambda: not self.status()['running'])
        self.assertEqual(self.status()['active'], 0)

    def test_restart_does_not_restore_old_business_pages(self):
        self.start('30')
        script = self.command(f'const p=await b.newPage(); await p.goto({json.dumps(self.url)}); '
                              'await p.setCookie({name:"restore_fixture",value:"kept",expires:Date.now()/1000+3600}); '
                              f'const q=await b.newPage(); await q.goto({json.dumps(self.url)}); b.disconnect();')
        subprocess.run(['node', '--input-type=module', '-e', script], env=self.env,
                       capture_output=True, text=True, timeout=15, check=True)
        self.cli('turbo-stop.js')
        # Copied personal configurations can select a non-Default profile.
        profile_root = Path(self.tmp.name) / 'profile'
        (profile_root / 'Default').rename(profile_root / 'Profile 1')
        state_file = profile_root / 'Local State'
        state = json.loads(state_file.read_text())
        state.setdefault('profile', {})['last_used'] = 'Profile 1'
        state_file.write_text(json.dumps(state))
        preferences = profile_root / 'Profile 1/Preferences'
        data = json.loads(preferences.read_text())
        data.setdefault('session', {}).update(restore_on_startup=4, startup_urls=[self.url])
        data.setdefault('profile', {}).update(exit_type='Crashed', exited_cleanly=False)
        preferences.write_text(json.dumps(data))
        requests_before = Handler.requests
        self.start('30')
        pages = json.loads(self.cli('turbo-tab.js', 'list', '--json').stdout)
        self.assertEqual(Handler.requests, requests_before, '启动时不得请求旧页面')
        self.assertEqual([p['url'] for p in pages], ['about:blank'])
        script = self.command(f'const p=await b.newPage(); await p.goto({json.dumps(self.url)}); '
                              'console.log(JSON.stringify(await p.cookies())); b.disconnect();')
        result = subprocess.run(['node', '--input-type=module', '-e', script], env=self.env,
                                capture_output=True, text=True, timeout=15, check=True)
        self.assertIn({'name': 'restore_fixture', 'value': 'kept'},
                      [{'name': x['name'], 'value': x['value']} for x in json.loads(result.stdout)])

    def test_active_command_blocks_idle_reaper_and_stop(self):
        self.start('1')
        child = self.spawn('--input-type=module', '-e', self.command(
            'console.log("ready"); await new Promise(r=>setTimeout(r,2200)); b.disconnect();'))
        self.assertEqual(child.stdout.readline().strip(), 'ready')
        time.sleep(1.3)
        self.assertTrue(self.status()['running'])
        self.assertEqual(self.cli('turbo-stop.js', check=False).returncode, 1)
        self.assertEqual(child.wait(timeout=8), 0)
        self.wait_for(lambda: not self.status()['running'])

    def test_successful_task_closes_browser_and_preserves_login_cookie(self):
        self.start('30')
        body = self.command(f'const p=await b.newPage(); await p.goto({json.dumps(self.url)}); '
                            'await p.setCookie({name:"login_fixture",value:"kept",expires:Date.now()/1000+3600}); b.disconnect();')
        self.cli('turbo-run.js', '--', 'node', '--input-type=module', '-e', body)
        self.assertFalse(self.status()['running'])
        script = self.command(f'const p=await b.newPage(); await p.goto({json.dumps(self.url)}); '
                              'console.log(JSON.stringify(await p.cookies())); b.disconnect();')
        r = subprocess.run(['node', '--input-type=module', '-e', script], env=self.env,
                           capture_output=True, text=True, timeout=10, check=True)
        self.assertIn({'name': 'login_fixture', 'value': 'kept'},
                      [{'name': x['name'], 'value': x['value']} for x in json.loads(r.stdout)])

    def test_failed_task_preserves_exit_code_and_still_closes(self):
        self.start('30')
        r = self.cli('turbo-run.js', '--', 'node', '-e', 'process.exit(7)', check=False)
        self.assertEqual(r.returncode, 7)
        self.assertFalse(self.status()['running'])

    def test_parallel_sessions_release_only_their_own_pages(self):
        self.start('1')
        slow = self.spawn(str(BIN / 'turbo-run.js'), '--', 'node', '--input-type=module', '-e',
                          self.command(f'const p=await b.newPage(); await p.goto({json.dumps(self.url)}); '
                                       'console.log("ready"); await new Promise(r=>setTimeout(r,4000)); b.disconnect();'))
        self.assertEqual(slow.stdout.readline().strip(), 'ready')
        self.cli('turbo-run.js', '--', 'node', '--input-type=module', '-e',
                 self.command('await b.newPage(); b.disconnect();'))
        self.assertTrue(self.status()['running'])
        self.assertGreaterEqual(self.status()['sessions'], 1)
        r = self.cli('turbo-tab.js', 'list', '--json')
        pages = json.loads(r.stdout)
        self.assertEqual(sum(p['url'] == self.url for p in pages), 1)
        self.assertEqual(len(pages), 2)  # initial blank page plus the slow task's page
        self.assertEqual(slow.wait(timeout=12), 0)
        self.assertFalse(self.status()['running'])

    def test_task_signal_cleans_up(self):
        self.start('30')
        child = self.spawn(str(BIN / 'turbo-run.js'), '--', 'node', '--input-type=module', '-e',
                           self.command('console.log("ready"); await new Promise(r=>setTimeout(r,30000));'))
        self.assertEqual(child.stdout.readline().strip(), 'ready')
        child.send_signal(signal.SIGTERM)
        self.assertEqual(child.wait(timeout=12), 143)
        self.assertFalse(self.status()['running'])

    def test_watchdog_recovers_after_task_is_killed(self):
        self.start('1')
        child = self.spawn(str(BIN / 'turbo-run.js'), '--', 'node', '-e', 'setTimeout(()=>{},1500)')
        self.wait_for(lambda: self.status()['sessions'] == 1)
        child.kill()
        child.wait()
        self.wait_for(lambda: not self.status()['running'])

    def test_stop_refuses_foreign_browser_on_same_endpoint(self):
        # A real Chrome on the configured port with a different profile.
        foreign = self.spawn(str(BIN / 'turbo-start.js'), '--idle-timeout', '30')
        self.assertEqual(foreign.wait(timeout=15), 0)
        other_env = dict(self.env, BROWSER_TURBO_PROFILE_DIR=self.tmp.name + '/other-profile',
                         BROWSER_TURBO_RUNTIME_DIR=self.tmp.name + '/other-runtime')
        result = subprocess.run(['node', str(BIN / 'turbo-stop.js')], env=other_env,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0)
        self.assertTrue(self.status()['running'])

    def test_delivery_check_detects_orphan_without_starting_or_stopping(self):
        guard = str(ROOT / 'tools/qa-checks/qa_preflight.py')
        script = f'import runpy; raise SystemExit(runpy.run_path({guard!r})["_run_browser_lifecycle_check"]())'
        def check():
            return subprocess.run(['python3', '-c', script], env=self.env,
                                  capture_output=True, text=True, timeout=20)
        self.assertEqual(check().returncode, 0)
        self.assertFalse(self.status()['running'])
        self.start('30')
        self.assertEqual(check().returncode, 1)
        self.assertTrue(self.status()['running'])
        child = self.spawn(str(BIN / 'turbo-run.js'), '--', 'node', '-e',
                           'console.log("ready"); setTimeout(()=>{},2000)')
        self.assertEqual(child.stdout.readline().strip(), 'ready')
        self.assertEqual(check().returncode, 0)  # another active task may retain its browser
        self.assertEqual(child.wait(timeout=10), 0)
        self.assertEqual(check().returncode, 0)

    def test_concurrent_start_and_watcher_restart(self):
        first = self.spawn(str(BIN / 'turbo-start.js'), '--idle-timeout', '30')
        second = self.spawn(str(BIN / 'turbo-start.js'), '--idle-timeout', '30')
        self.assertEqual(first.wait(timeout=15), 0)
        self.assertEqual(second.wait(timeout=15), 0)
        self.assertTrue(self.status()['running'])
        watcher = json.loads((Path(self.tmp.name) / 'runtime/watcher.json').read_text())
        os.kill(watcher['pid'], signal.SIGTERM)
        time.sleep(0.2)
        child = self.spawn('--input-type=module', '-e', self.command('b.disconnect();'))
        self.assertEqual(child.wait(timeout=10), 0)
        new_watcher = json.loads((Path(self.tmp.name) / 'runtime/watcher.json').read_text())
        self.assertNotEqual(watcher['pid'], new_watcher['pid'])
        self.assertTrue(self.status()['watcher'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
