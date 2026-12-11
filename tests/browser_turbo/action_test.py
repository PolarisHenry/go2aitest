#!/usr/bin/env python3
"""在独立 Chrome 配置中检查 turbo-act 的真实点击及失败退出。"""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from urllib.parse import quote

from lifecycle_test import BIN, ROOT, UTILS, free_port

HTML = """<title>local click fixture</title>
<input id="query"><button id="save" onclick="document.title=event.isTrusted?'saved':'synthetic'">
<span>保存</span></button><button id="locked" disabled>锁定</button>
<div style="position:relative;width:100px"><button id="covered">遮挡</button>
<div style="position:absolute;inset:0"></div></div>"""


class ActionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix='browser-action-')
        cls.addClassCleanup(tmp.cleanup)
        cls.env = dict(os.environ, CHROME_DEBUG_URL=f'http://127.0.0.1:{free_port()}',
                       BROWSER_TURBO_PROFILE_DIR=tmp.name + '/profile',
                       BROWSER_TURBO_RUNTIME_DIR=tmp.name + '/runtime')
        cls.addClassCleanup(cls.run_node, BIN / 'turbo-stop.js', '--force')
        cls.run_node(BIN / 'turbo-start.js')
        url = 'data:text/html;charset=utf-8,' + quote(HTML)
        setup = (f'const {{connectBrowser}}=await import({json.dumps(UTILS)});'
                 f'const b=await connectBrowser();const p=await b.newPage();await p.goto({json.dumps(url)});'
                 'console.log(p.target()._targetId);await b.disconnect()')
        cls.target = cls.run_node('--input-type=module', '-e', setup).stdout.strip()

    @classmethod
    def run_node(cls, *args, check=True):
        return subprocess.run(['node', *args], env=cls.env, capture_output=True, text=True,
                              timeout=30, check=check)

    def act(self, actions, *options):
        script = Path(os.environ.get('TURBO_ACT_TEST_SCRIPT', BIN / 'turbo-act.js'))
        return self.run_node(script, '--target', self.target, '--actions',
                             json.dumps(actions), *options, check=False)

    def observe(self, expression):
        return self.run_node(BIN / 'turbo-eval.js', '--target', self.target,
                             '--eval', expression).stdout.strip()

    def test_real_click(self):
        result = self.act([{'click': 'button:has-text("保存")'}], '--json')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.observe('document.title'), 'saved')

    def test_unavailable_target_stops_pipeline(self):
        for target in ('#locked', '#covered', '#missing'):
            for options in ([], ['--json']):
                with self.subTest(target=target, options=options):
                    self.observe("document.title='before'")
                    result = self.act([{'click': target}, {'click': '#save'}], *options)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(self.observe('document.title'), 'before')
                    if options:
                        logs = json.loads(result.stdout)['logs']
                        self.assertEqual(len(logs), 1)
                        self.assertIn(logs[0]['status'], ('failed', 'error'))

    def test_fill_regression(self):
        result = self.act([{'fill': '#query', 'val': '商品A'}], '--json')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.observe('document.querySelector("#query").value'), '商品A')


if __name__ == '__main__':
    unittest.main()
