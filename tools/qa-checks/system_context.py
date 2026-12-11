"""Validate per-task source understanding and freshness without running business code."""
import hashlib
import re
import subprocess
from pathlib import Path


def validate_context(v, manifest, required=False):
    supplied=manifest.get('system_context')
    if supplied is None and not required:
        return
    context=v.obj(supplied,'system_context',('mode','reference','reason','repository_paths','anchors','flows','unresolved'))
    unresolved=v.array(context.get('unresolved',[]),'system_context.unresolved')
    for i,gap in enumerate(unresolved):
        v.string(gap,f'system_context.unresolved[{i}]')
        v.gaps.append('system_context unresolved: '+str(gap))
    mode=context.get('mode')
    v.reference(context.get('reference'),'system_context.reference')
    if mode=='isolated':
        v.string(context.get('reason'),'system_context.reason')
        if any(context.get(field) for field in ('repository_paths','anchors','flows')):
            v.error('system_context','isolated exercise cannot claim repository flows')
        # An isolated teaching/evaluation fixture is not production business acceptance evidence.
        return
    if mode!='repository':
        v.error('system_context.mode','must be repository or isolated (local synthetic exercise only)')
        return
    paths=context.get('repository_paths')
    if not isinstance(paths,dict) or not paths:
        v.error('system_context.repository_paths','must map every baseline repository to its local checkout')
        paths={}
    if set(paths)!=set(v.revisions):
        v.error('system_context.repository_paths','must match revisions repositories exactly')
    roots={}
    for repo,value in paths.items():
        value=v.string(value,'system_context.repository_paths.'+repo)
        path=(v.root/value).resolve()
        try:
            def git(*args):
                return subprocess.run(['git','-C',str(path),*args],capture_output=True,text=True,
                                      check=True,timeout=10).stdout.strip()
            if Path(git('rev-parse','--show-toplevel')).resolve()!=path:
                raise ValueError('path must be a repository root')
            head=git('rev-parse','HEAD')
            if not head.lower().startswith(v.revisions.get(repo,'!')):
                v.gaps.append('system_context: repository baseline changed: '+repo)
            roots[repo]=path
        except (OSError, ValueError, subprocess.SubprocessError):
            v.error('system_context.repository_paths',repo+': inaccessible local Git repository')
    anchors={}
    for i,item in enumerate(v.array(context.get('anchors'),'system_context.anchors')):
        where=f'system_context.anchors[{i}]'
        a=v.obj(item,where,('id','repo','path','line','sha256'))
        aid=v.register(a,where)
        anchors[aid]=a
        repo=v.string(a.get('repo'),where+'.repo')
        name=v.string(a.get('path'),where+'.path')
        line=a.get('line')
        if type(line) is not int or line<1:
            v.error(where,'line must be a positive integer')
        digest=a.get('sha256')
        if not isinstance(digest,str) or not re.fullmatch('[0-9a-f]{64}',digest):
            v.error(where,'sha256 must be a full lowercase file digest')
        if repo not in roots:
            v.error(where,'unknown or inaccessible repo')
            continue
        path=roots[repo]/name
        try:
            if Path(name).is_absolute() or not path.resolve().is_relative_to(roots[repo]) or path.is_symlink():
                raise ValueError('anchor must stay in its repository')
            raw=path.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=digest:
                v.gaps.append(where+': source content changed; re-read and re-review')
            if type(line) is int and line>len(raw.splitlines()):
                v.error(where,'line beyond file end')
        except (OSError, ValueError):
            v.error(where,'missing or invalid source file')
    if not anchors:
        v.error('system_context.anchors','must not be empty')
    anchored={a.get('repo') for a in anchors.values() if isinstance(a.get('repo'),str)}
    for repo in set(paths)-anchored:
        v.error('system_context.anchors','no source anchor for baseline repository '+repo)
    cases={r.get('id') for r in manifest.get('cases',[]) if isinstance(r,dict) and isinstance(r.get('id'),str)} if isinstance(manifest.get('cases'),list) else set()
    flows=v.array(context.get('flows'),'system_context.flows')
    covered=set()
    for i,item in enumerate(flows):
        where=f'system_context.flows[{i}]'
        f=v.obj(item,where,('id','entry','anchor_ids','consumer','case_ids'))
        v.register(f,where)
        for field in ('entry','consumer'):
            v.string(f.get(field),where+'.'+field)
        v.references(f.get('anchor_ids'),anchors,where+'.anchor_ids')
        covered.update(v.references(f.get('case_ids'),cases,where+'.case_ids'))
    if not flows:
        v.error('system_context.flows','must not be empty')
    for case in sorted(cases-covered):
        v.gaps.append('system_context: case has no impact flow: '+case)
