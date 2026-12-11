#!/usr/bin/env python3
"""Read-only lexical source index. No services, credentials, builds or network calls."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

EXTENSIONS = {
    '.go', '.vue', '.ts', '.tsx', '.js', '.jsx', '.py',
    '.java', '.kt', '.rs', '.rb', '.php', '.cs', '.proto', '.sql',
}
MANIFESTS = {
    'go.mod', 'go.work', 'package.json', 'package-lock.json',
    'pnpm-lock.yaml', 'yarn.lock', 'pyproject.toml', 'requirements.txt',
    'Cargo.toml', 'pom.xml', 'build.gradle',
}
SKIP = {'.git', 'node_modules', 'vendor', 'dist', 'output', 'testdata', 'fixtures', '__pycache__', '.venv', 'venv'}


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), *args], check=True,
                          capture_output=True, timeout=30).stdout


def source_files(repo):
    names = git(repo, 'ls-files', '-z', '--cached', '--others', '--exclude-standard').decode().split('\0')
    return sorted({name for name in names if name and (Path(name).suffix in EXTENSIONS or Path(name).name in MANIFESTS)
                   and not set(Path(name).parts) & SKIP and not name.endswith('.pb.go')
                   and not (repo / name).is_symlink() and (repo / name).is_file()})


def repo_state(repo):
    return {'revision':git(repo,'rev-parse','HEAD').decode().strip(),
            'branch':git(repo,'branch','--show-current').decode().strip(),
            'dirty':bool(git(repo,'status','--porcelain','--untracked-files=normal'))}


def lexical_record(repo_id, name, raw):
    text = raw.decode('utf-8', errors='replace')
    symbols, imports, tables, routes = [], set(), set(), []
    in_import = False
    for line_no, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith(('//', '--', '*', '#')):
            continue
        match = (
            re.match(r'func\s+(?:\([^)]*\)\s*)?(\w+)\s*\(', stripped)
            or re.match(r'(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\(', stripped)
            or re.match(r'(?:export\s+)?(?:const|class)\s+(\w+)\s*(?:=|extends|\{|implements)', stripped)
            or re.match(r'(?:async\s+)?(?:def|class)\s+(\w+)\s*[:(]', stripped)
        )
        if match:
            symbols.append({'name':match[1], 'line':line_no})
        if stripped.startswith('import ('):
            in_import = True
        elif in_import and stripped == ')':
            in_import = False
        elif in_import or stripped.startswith(('import ', 'from ')):
            for value in re.findall(r'[\"\']([^\"\']+)[\"\']', stripped):
                if re.fullmatch(r'[\w@./-]+',value):
                    imports.add(value)
        # Names only: never copy arbitrary source literals, config values or raw lines.
        tables.update(re.findall(r'\bt_[a-z][a-z0-9_]+\b', line))
        match = re.search(r'\.(GET|POST|PUT|PATCH|DELETE|get|post|put|patch|delete)\(\s*["\']([/\w:{}.-]+)["\']', line)
        if match:
            routes.append({'method':match[1].upper(), 'path_fragment':match[2], 'line':line_no})
    return {'repo':repo_id, 'path':name, 'sha256':hashlib.sha256(raw).hexdigest(),
            'line_count':len(text.splitlines()), 'symbols':symbols,
            'imports':sorted(imports), 'table_hints':sorted(tables), 'route_hints':routes}


def discover(root):
    root = Path(root)
    found = {}
    for git_dir in sorted(root.glob('*/.git')):
        found[git_dir.parent.resolve()] = git_dir.parent
    for git_dir in sorted(root.glob('*/*/.git')):
        repo = git_dir.parent
        parent = repo.parent.resolve()
        if parent not in found:
            found[repo.resolve()] = repo
    return sorted(found.values(), key=lambda p: p.as_posix())


def build(root):
    root = Path(root).resolve()
    repos, files = [], []
    for repo in discover(root):
        rid = repo.relative_to(root).as_posix()
        before = repo_state(repo)
        names = source_files(repo)
        for name in names:
            files.append(lexical_record(rid, name, (repo/name).read_bytes()))
        after = repo_state(repo)
        if before != after or names != source_files(repo):
            raise ValueError('repository changed during indexing: '+rid)
        repos.append({'id':rid, **after, 'source_files':len(names)})
    if not repos:
        raise ValueError('no Git repositories under '+str(root))
    index = {'schema_version':1, 'repos_root':str(root), 'kind':'lexical_navigation_only',
            'limitations':['Not a resolved call graph or authoritative schema.',
                           'Generated pb.go, fixture data and configuration literals excluded.',
                           'Working tree source hashes matter even when HEAD is unchanged.'],
            'repositories':repos,'files':files,
            'workspace_inputs':[{'path':p.relative_to(root).as_posix(),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
                                for p in sorted(list(root.glob('go.work')) + list(root.glob('*/go.work')))
                                if p.is_file() and not p.is_symlink()]}
    errors=check(index,root)
    if errors:
        raise ValueError('source changed during indexing: '+errors[0])
    return index


def check(index, root=None):
    root = Path(root or index['repos_root']).resolve()
    errors = []
    if 'workspace_inputs' in index:
        current={p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in list(root.glob('go.work')) + list(root.glob('*/go.work'))
                 if p.is_file() and not p.is_symlink()}
        expected={p['path']:p['sha256'] for p in index['workspace_inputs']}
        if current!=expected:errors.append('workspace dependency inputs changed')
    indexed = {r['id'] for r in index['repositories']}
    actual = {p.relative_to(root).as_posix() for p in discover(root)}
    if indexed != actual:
        errors.append('repository set changed; rebuild index')
    for repo in index['repositories']:
        path = root / repo['id']
        try:
            if repo_state(path) != {k:repo[k] for k in ('revision','branch','dirty')}:
                errors.append(repo['id']+': baseline changed')
            expected = {r['path']:r['sha256'] for r in index['files'] if r['repo']==repo['id']}
            names = source_files(path)
            if index.get("kind") == "curated_navigation_only":
                if not set(expected).issubset(names):
                    errors.append(repo["id"]+": curated anchor missing")
            elif set(names) != set(expected):
                errors.append(repo["id"]+": source file set changed")
            for name in set(names) & set(expected):
                if hashlib.sha256((path/name).read_bytes()).hexdigest()!=expected[name]:
                    errors.append(repo['id']+'/'+name+': content changed')
        except (OSError, subprocess.SubprocessError) as exc:
            errors.append(repo['id']+': inaccessible: '+str(exc))
    return errors


def query(index, terms, limit):
    words = terms.casefold().split()
    scored = []
    for row in index['files']:
        path = (row['repo']+'/'+row['path']).casefold()
        names = ' '.join(s['name'] for s in row['symbols']).casefold()
        hints = ' '.join(row['imports']+row['table_hints']).casefold()
        score = sum(5*(w in path)+3*(w in names)+(w in hints) for w in words)
        if score:
            scored.append((score,row))
    scored.sort(key=lambda x:(-x[0],x[1]['repo'],x[1]['path']))
    return {'index_kind':index.get('kind','unknown'), 'total_candidates':len(scored),'truncated':len(scored)>limit,
            'results':[row for _,row in scored[:limit]]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('build')
    p.add_argument('--repos', type=Path, default=Path('repos'))
    p.add_argument('--output', type=Path, default=Path('.tmp/system-atlas.json'))
    for command in ('query','check','summary'):
        p = sub.add_parser(command)
        p.add_argument('--index', type=Path, default=Path('.tmp/system-atlas.json'))
        if command=='query':
            p.add_argument('--query',required=True)
            p.add_argument('--limit',type=int,default=12)
    args=parser.parse_args()
    try:
        if args.command=='build':
            # Derived cache must never be written inside the read-only source tree.
            if args.output.resolve().is_relative_to(args.repos.resolve()):
                raise ValueError('output must be outside repositories')
            index=build(args.repos)
            args.output.parent.mkdir(parents=True,exist_ok=True)
            args.output.write_text(json.dumps(index,ensure_ascii=False))
            print(json.dumps({'repositories':index['repositories'],'files':len(index['files']),
                              'output':str(args.output)},ensure_ascii=False,indent=2))
        else:
            index=json.loads(args.index.read_text())
            if args.command=='check':
                errors=check(index)
                print(json.dumps({'fresh':not errors,'errors':errors},ensure_ascii=False,indent=2))
                return int(bool(errors))
            if args.command=='query':
                if args.limit<1:raise ValueError('limit must be positive')
                errors=check(index)
                if errors:raise ValueError('stale index; run build: '+errors[0])
                print(json.dumps(query(index,args.query,args.limit),ensure_ascii=False,indent=2))
            else:
                print(json.dumps({'kind':index['kind'],'repositories':index['repositories'],
                                  'files':len(index['files']), 'limitations':index['limitations']},ensure_ascii=False,indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(json.dumps({'error':str(exc)},ensure_ascii=False))
        return 1


if __name__=='__main__':
    raise SystemExit(main())
