#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

exec python3 - "$ROOT_DIR" "$@" <<'PY'
import argparse
import json
import os
import stat
import subprocess
import sys
import tempfile
import urllib.parse


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="sync-repos.sh",
        description="Sync read-only target repositories into repos/ without persisting credentials.",
    )
    parser.add_argument(
        "--config",
        default=None,
        help="Path to repo manifest JSON (default: <root>/config/repos.local.json)",
    )
    parser.add_argument(
        "--repos-dir",
        default=None,
        help="Target directory for mounted repos (default: <root>/repos)",
    )
    parser.add_argument(
        "--update",
        action="store_true",
        help="Run read-only git fetch --prune on existing clones instead of skipping them.",
    )
    return parser.parse_args(argv)


def validate_dest(repos_dir, name):
    if not isinstance(name, str) or not name.strip() or os.path.isabs(name):
        raise ValueError("Repository 'name' must be a non-empty relative path.")
    base = os.path.abspath(repos_dir)
    dest = os.path.abspath(os.path.join(base, name))
    if dest == base or not dest.startswith(base + os.sep):
        raise ValueError("Repository 'name' escapes repos directory: %s" % name)
    return dest


def validate_url(name, url):
    if not isinstance(url, str) or not url.strip():
        raise ValueError("Repository '%s' is missing a valid 'url'." % name)
    parsed = urllib.parse.urlparse(url)
    if parsed.username is not None or parsed.password is not None:
        raise ValueError(
            "Repository '%s' URL must not embed credentials. "
            "Use SSH, your OS credential helper, or 'auth_env' instead." % name
        )


def make_askpass_script():
    fd, path = tempfile.mkstemp(prefix="go2aitest-askpass-", suffix=".sh")
    try:
        os.write(
            fd,
            (
                "#!/bin/sh\n"
                "case \"$1\" in\n"
                "  *Username*|*username*) printf '%s\\n' \"${GO2AITEST_GIT_USER:-x-access-token}\" ;;\n"
                "  *) printf '%s\\n' \"${GO2AITEST_GIT_TOKEN}\" ;;\n"
                "esac\n"
            ).encode("utf-8"),
        )
    finally:
        os.close(fd)
    os.chmod(path, stat.S_IRWXU)
    return path


def run_git(cmd, env):
    proc = subprocess.run(
        cmd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError("git command failed (%s): %s" % (" ".join(cmd), detail))
    return proc


def sync_entry(entry, repos_dir, update):
    if not isinstance(entry, dict):
        raise ValueError("Each item in 'repos' must be a JSON object.")
    name = entry.get("name", "")
    url = entry.get("url", "")
    branch = entry.get("branch")
    auth_env = entry.get("auth_env")
    auth_username = entry.get("auth_username") or "x-access-token"

    dest = validate_dest(repos_dir, name)
    validate_url(name, url)

    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    askpass_path = None

    try:
        if isinstance(auth_env, str) and auth_env.strip():
            token = os.environ.get(auth_env.strip(), "")
            if token:
                askpass_path = make_askpass_script()
                env["GIT_ASKPASS"] = askpass_path
                env["GO2AITEST_GIT_USER"] = str(auth_username)
                env["GO2AITEST_GIT_TOKEN"] = token

        git_dir = os.path.join(dest, ".git")
        if os.path.isdir(git_dir):
            if update:
                print("[sync] Updating %s (fetch --prune, read-only)..." % name)
                run_git(["git", "-C", dest, "fetch", "--prune", "--quiet"], env)
            else:
                print("[sync] Skipping existing repo %s (pass --update to fetch)." % name)
            return

        if os.path.exists(dest):
            print("[sync] Skipping existing non-git directory %s." % name)
            return

        os.makedirs(os.path.dirname(dest), exist_ok=True)
        cmd = ["git", "clone"]
        if isinstance(branch, str) and branch.strip():
            cmd.extend(["--branch", branch.strip()])
        cmd.extend([url, dest])
        print("[sync] Cloning %s -> %s..." % (name, dest))
        run_git(cmd, env)
    finally:
        if askpass_path and os.path.exists(askpass_path):
            try:
                os.remove(askpass_path)
            except OSError:
                pass


def main():
    if len(sys.argv) < 2:
        sys.stderr.write("Missing root directory argument.\n")
        return 1

    root_dir = os.path.abspath(sys.argv[1])
    args = parse_args(sys.argv[2:])

    config_explicit = args.config is not None
    config_path = (
        os.path.abspath(args.config)
        if config_explicit
        else os.path.join(root_dir, "config", "repos.local.json")
    )
    repos_dir = (
        os.path.abspath(args.repos_dir)
        if args.repos_dir is not None
        else os.path.join(root_dir, "repos")
    )

    if not os.path.exists(config_path):
        if config_explicit:
            sys.stderr.write("[sync] Config file not found: %s\n" % config_path)
            return 1
        print(
            "[sync] No config/repos.local.json found.\n"
            "       Copy config/repos.example.json -> config/repos.local.json,\n"
            "       symlink an existing local clone into repos/,\n"
            "       or hand your repository URL and read-only token to your AI assistant."
        )
        return 0

    try:
        with open(config_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as exc:
        sys.stderr.write("[sync] Failed to read config %s: %s\n" % (config_path, exc))
        return 1

    repos = data.get("repos") if isinstance(data, dict) else None
    if not isinstance(repos, list):
        sys.stderr.write("[sync] Config must contain a top-level 'repos' array.\n")
        return 1

    os.makedirs(repos_dir, exist_ok=True)
    for entry in repos:
        try:
            sync_entry(entry, repos_dir, args.update)
        except Exception as exc:
            sys.stderr.write("[sync] Error: %s\n" % exc)
            return 1

    print("[sync] Done (%d configured entries)." % len(repos))
    return 0


if __name__ == "__main__":
    sys.exit(main())
PY
