import json
import os
import subprocess
import tempfile
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SYNC_SCRIPT = os.path.join(REPO_ROOT, "scripts", "sync-repos.sh")


def _run(cmd, cwd=None):
    return subprocess.run(
        cmd,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _init_bare_with_commit(base_dir):
    bare_dir = os.path.join(base_dir, "upstream.git")
    seed_dir = os.path.join(base_dir, "seed")
    os.makedirs(bare_dir, exist_ok=True)
    res = _run(["git", "init", "--bare", bare_dir])
    if res.returncode != 0:
        raise RuntimeError(res.stderr)

    res = _run(["git", "clone", bare_dir, seed_dir])
    if res.returncode != 0:
        raise RuntimeError(res.stderr)

    _run(["git", "checkout", "-b", "main"], cwd=seed_dir)
    with open(os.path.join(seed_dir, "README.md"), "w", encoding="utf-8") as fh:
        fh.write("v1\n")
    _run(["git", "add", "README.md"], cwd=seed_dir)
    res = _run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "commit",
            "-m",
            "initial commit",
        ],
        cwd=seed_dir,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr)
    res = _run(["git", "push", "-u", "origin", "main"], cwd=seed_dir)
    if res.returncode != 0:
        raise RuntimeError(res.stderr)
    _run(["git", "--git-dir", bare_dir, "symbolic-ref", "HEAD", "refs/heads/main"])
    return bare_dir, seed_dir


class SyncReposTests(unittest.TestCase):
    def test_clone_and_readonly_update_preserves_local_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            bare_dir, seed_dir = _init_bare_with_commit(tmp)
            repos_dir = os.path.join(tmp, "repos")
            cfg_path = os.path.join(tmp, "repos.local.json")
            with open(cfg_path, "w", encoding="utf-8") as fh:
                json.dump(
                    {
                        "repos": [
                            {
                                "name": "backend/demo-service",
                                "url": bare_dir,
                                "branch": "main",
                            }
                        ]
                    },
                    fh,
                )

            # 1. Initial clone
            res = _run([SYNC_SCRIPT, "--config", cfg_path, "--repos-dir", repos_dir])
            self.assertEqual(res.returncode, 0, res.stderr)
            clone_dir = os.path.join(repos_dir, "backend", "demo-service")
            self.assertTrue(os.path.isdir(os.path.join(clone_dir, ".git")))
            with open(os.path.join(clone_dir, "README.md"), "r", encoding="utf-8") as fh:
                self.assertEqual(fh.read().strip(), "v1")

            # Add an untracked note in the clone and push a new upstream commit
            local_note = os.path.join(clone_dir, "LOCAL_NOTE.txt")
            with open(local_note, "w", encoding="utf-8") as fh:
                fh.write("keep me untouched\n")

            with open(os.path.join(seed_dir, "README.md"), "w", encoding="utf-8") as fh:
                fh.write("v2\n")
            _run(["git", "add", "README.md"], cwd=seed_dir)
            _run(
                [
                    "git",
                    "-c",
                    "user.name=Test",
                    "-c",
                    "user.email=test@example.com",
                    "commit",
                    "-m",
                    "second commit",
                ],
                cwd=seed_dir,
            )
            res = _run(["git", "push", "origin", "main"], cwd=seed_dir)
            self.assertEqual(res.returncode, 0, res.stderr)

            # 2. Without --update, existing clone is skipped
            res = _run([SYNC_SCRIPT, "--config", cfg_path, "--repos-dir", repos_dir])
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("Skipping existing repo", res.stdout)

            # 3. With --update, fetch updates origin/main without overwriting working tree or untracked files
            res = _run([SYNC_SCRIPT, "--config", cfg_path, "--repos-dir", repos_dir, "--update"])
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertTrue(os.path.exists(local_note))
            with open(os.path.join(clone_dir, "README.md"), "r", encoding="utf-8") as fh:
                self.assertEqual(fh.read().strip(), "v1")
            remote_show = _run(["git", "show", "origin/main:README.md"], cwd=clone_dir)
            self.assertEqual(remote_show.returncode, 0, remote_show.stderr)
            self.assertEqual(remote_show.stdout.strip(), "v2")

    def test_rejects_embedded_credentials_without_leaking_secret(self):
        secret = "topsecret_token_98765"
        with tempfile.TemporaryDirectory() as tmp:
            repos_dir = os.path.join(tmp, "repos")
            cfg_path = os.path.join(tmp, "repos.local.json")
            with open(cfg_path, "w", encoding="utf-8") as fh:
                json.dump(
                    {
                        "repos": [
                            {
                                "name": "demo-app",
                                "url": "https://user:%s@example.com/org/demo.git" % secret,
                                "branch": "main",
                            }
                        ]
                    },
                    fh,
                )

            res = _run([SYNC_SCRIPT, "--config", cfg_path, "--repos-dir", repos_dir])
            self.assertNotEqual(res.returncode, 0)
            self.assertNotIn(secret, res.stdout)
            self.assertNotIn(secret, res.stderr)

    def test_rejects_path_traversal_in_repo_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            repos_dir = os.path.join(tmp, "repos")
            cfg_path = os.path.join(tmp, "repos.local.json")
            with open(cfg_path, "w", encoding="utf-8") as fh:
                json.dump(
                    {
                        "repos": [
                            {
                                "name": "../escaped-dir",
                                "url": "https://example.com/org/demo.git",
                            }
                        ]
                    },
                    fh,
                )

            res = _run([SYNC_SCRIPT, "--config", cfg_path, "--repos-dir", repos_dir])
            self.assertNotEqual(res.returncode, 0)

    def test_missing_default_config_exits_cleanly_and_explicit_missing_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            explicit_res = _run(
                [SYNC_SCRIPT, "--config", os.path.join(tmp, "missing.json"), "--repos-dir", tmp]
            )
            self.assertNotEqual(explicit_res.returncode, 0)

        default_cfg = os.path.join(REPO_ROOT, "config", "repos.local.json")
        if not os.path.exists(default_cfg):
            with tempfile.TemporaryDirectory() as tmp:
                default_res = _run([SYNC_SCRIPT, "--repos-dir", tmp])
                self.assertEqual(default_res.returncode, 0, default_res.stderr)
                self.assertIn("config/repos.example.json", default_res.stdout)


if __name__ == "__main__":
    unittest.main()
