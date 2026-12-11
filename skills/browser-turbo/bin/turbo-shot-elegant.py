#!/usr/bin/env python3
"""优雅缺陷截图 v3：标签智能避让（右→左→折行），自带视口适配自检"""
import base64, json, subprocess, sys

TURBO = "skills/browser-turbo/bin"

def sh(*args, timeout=120):
    r = subprocess.run(list(args), capture_output=True, text=True, timeout=timeout)
    return r.stdout + r.stderr

def eval_js(target, code):
    b64 = base64.b64encode(code.encode()).decode()
    js = f"eval(new TextDecoder().decode(Uint8Array.from(atob('{b64}'),c=>c.charCodeAt(0))))"
    out = sh("node", f"{TURBO}/turbo-eval.js", "--target", target, js)
    lines = [l for l in out.strip().splitlines() if l.strip()]
    return lines[-1] if lines else ""

def act(target, actions):
    return sh("node", f"{TURBO}/turbo-act.js", "--target", target, "--actions", json.dumps(actions))

MARK_TMPL = r"""
(async()=>{
  const EXPECT = %EXPECT%;
  const LINES = %LINES%;
  const RSPKW = %RSPKW%;
  const USE_TOAST = %USE_TOAST%;
  const deadline = Date.now() + 8000;
  let targetEl = null;
  if (USE_TOAST) {
    while (Date.now() < deadline) {
      const ts = [...document.querySelectorAll('.el-message')].filter(t=>t.innerText.indexOf(EXPECT)>=0);
      if (ts.length) { targetEl = ts[ts.length-1];
        ts.slice(0,-1).forEach(o=>o.style.display='none');
        document.querySelectorAll('.el-message').forEach(m=>{ if(m!==targetEl) m.style.display='none'; });
        break; }
      await new Promise(r=>setTimeout(r,150));
    }
  } else {
    const dlgs=[...document.querySelectorAll('.el-dialog')].filter(d=>d.offsetWidth>0);
    const d=dlgs[dlgs.length-1];
    targetEl = d ? [...d.querySelectorAll('button')].find(b=>b.innerText.trim()==='提交') : null;
  }
  if (!targetEl) return 'target-not-found';
  document.querySelectorAll('.__my_marker').forEach(e=>e.remove());
  const r = targetEl.getBoundingClientRect();
  const box=document.createElement('div'); box.className='__my_marker';
  box.style.cssText='position:fixed;z-index:2147483647;pointer-events:none;border:2px solid #e6323c;border-radius:6px';
  box.style.left=(r.left-6)+'px'; box.style.top=(r.top-6)+'px';
  box.style.width=(r.width+12)+'px'; box.style.height=(r.height+12)+'px';
  document.body.appendChild(box);
  const tag=document.createElement('div'); tag.className='__my_marker';
  const lines = LINES.slice();
  const rsp = RSPKW ? ((window.__lastRsp||[]).slice().reverse().find(x=>x.u.indexOf(RSPKW)>=0)) : null;
  if (rsp) { lines.push('抓包: POST …'+rsp.u.slice(-40)); lines.push('返回: '+rsp.b.slice(0,52)); }
  tag.innerHTML = lines.map(l=>String(l).replace(/</g,'&lt;')).join('<br>');
  tag.style.cssText='position:fixed;z-index:2147483647;pointer-events:none;font:600 13px/1.6 -apple-system,PingFang SC,sans-serif;color:#e6323c;background:#fff;border:1px solid #e6323c;border-radius:4px;padding:4px 10px;white-space:nowrap';
  document.body.appendChild(tag);
  const vw=window.innerWidth, vh=window.innerHeight;
  const tw=tag.offsetWidth, th=tag.offsetHeight;
  let x = r.right + 20;
  if (x + tw > vw - 8) x = r.left - tw - 20;
  let wrapped = false;
  if (x < 8) {
    wrapped = true;
    tag.style.whiteSpace='normal'; tag.style.maxWidth='420px';
    const tw2=tag.offsetWidth, th2=tag.offsetHeight;
    x = Math.max(8, Math.min(r.left, vw - tw2 - 8));
    if (r.top + r.height + 12 + th2 < vh - 8) { /* 可放下方 */ }
  }
  let y = Math.max(8, r.top + r.height/2 - tag.offsetHeight/2);
  if (y + tag.offsetHeight > vh - 8) y = vh - tag.offsetHeight - 8;
  tag.style.left=x+'px'; tag.style.top=y+'px';
  const tr=tag.getBoundingClientRect();
  const fits = tr.left>=0 && tr.right<=vw && tr.top>=0 && tr.bottom<=vh;
  return JSON.stringify({fits, wrapped, tagRect:[Math.round(tr.left),Math.round(tr.top),Math.round(tr.width),Math.round(tr.height)], vw, vh, lines: lines.length});
})()
"""

def mark(target, expect, lines, rsp_kw, use_toast):
    code = MARK_TMPL.replace('%EXPECT%', json.dumps(expect, ensure_ascii=False)) \
                    .replace('%LINES%', json.dumps(lines, ensure_ascii=False)) \
                    .replace('%RSPKW%', json.dumps(rsp_kw or '', ensure_ascii=False)) \
                    .replace('%USE_TOAST%', 'true' if use_toast else 'false')
    return eval_js(target, code)

def shot(target, path):
    out = sh("node", f"{TURBO}/turbo-shot.js", "--target", target)
    for line in out.splitlines():
        if "文件路径" in line:
            subprocess.run(["cp", line.split(":", 1)[1].strip(), path], check=True)
            return path
    raise SystemExit("shot failed: " + out[-300:])

def selfcheck(path, max_frac=0.15):
    from PIL import Image
    im = Image.open(path).convert("RGB"); w, h = im.size
    px = im.load(); xs = []; ys = []
    for y in range(0, h, 3):
        for x in range(0, w, 3):
            r, g, b = px[x, y]
            if r > 180 and g < 80 and b < 80: xs.append(x); ys.append(y)
    if not xs: return False, "无红色标注"
    bw, bh = max(xs)-min(xs), max(ys)-min(ys)
    frac = (bw*bh)/(w*h)
    return (frac <= max_frac), f"红框占比 {frac:.1%} ({bw}x{bh} in {w}x{h})"

FREEZE_ARM = """(()=>{ if(!window.__tsPatched){ window.__tsPatched=1; const orig=window.setTimeout; window.setTimeout=function(fn,ms){ if(typeof ms==='number'&&ms>=2000&&ms<=4500&&window.__freezeOn){ return -1; } return orig(fn,ms); }; } return 'armed' })()"""
RECORDER = """(()=>{ if(!window.__rec2){ window.__rec2=1; window.__lastRsp=[]; const ox=XMLHttpRequest.prototype; const os=ox.send; const oo=ox.open;
 ox.open=function(m,u){this.__u=u; return oo.apply(this,arguments)};
 ox.send=function(b){ this.addEventListener('load',function(){window.__lastRsp.push({u:String(this.__u).slice(-60),s:this.status,b:String(this.responseText).slice(0,90)})}); return os.apply(this,arguments)}; } return 'rec-on' })()"""
URL_PATCH = """(()=>{ if(!window.__urlPatch){ window.__urlPatch=1; const oo=XMLHttpRequest.prototype.open;
 XMLHttpRequest.prototype.open=function(m,u){ if(typeof u==='string'&&u.indexOf('origin-download')>=0){ u=u.replace('origin-download','source/download'); } return oo.apply(this,arguments); }; } return 'url-patched' })()"""
GO = """(()=>{window.__freezeOn=true; document.querySelectorAll('.el-message').forEach(m=>m.style.display='none'); return 'go'})()"""
CLEAN = """(()=>{document.querySelectorAll('.__my_marker').forEach(e=>e.remove()); return 'cleaned'})()"""

def run(name, target, url_patch, month, expect, lines, rsp_kw, use_toast):
    print(f"[{name}] 预备:", eval_js(target, FREEZE_ARM), eval_js(target, RECORDER))
    if url_patch: print(f"[{name}] 地址改写:", eval_js(target, URL_PATCH))
    else: eval_js(target, "(()=>{delete window.__urlPatch; const o=XMLHttpRequest.prototype.open; /* 刷新前无法卸载，改用标志 */ window.__noPatch=true; return 'no-patch'})()")
    print(f"[{name}] 触发:", eval_js(target, GO))
    act(target, [{"click":"button:has-text(\"导出原数据\")"},{"wait":500},
                 {"fill":"[placeholder=\"请选择归属年月\"]","val":month},{"wait":300},
                 {"click":"button:has-text(\"提交\")"},{"wait":600}])
    m = mark(target, expect, lines, rsp_kw, use_toast)
    print(f"[{name}] 标注: {m}")
    try:
        info = json.loads(m)
        if not info.get("fits"):
            return False, None, f"标签溢出画面 {info}"
    except Exception:
        return False, None, "标注失败: " + m
    os.makedirs(".tmp", exist_ok=True)
    out = f".tmp/elegant3_{name}.png"
    shot(target, out)
    ok, msg = selfcheck(out)
    print(f"[{name}] 自检: {'✅' if ok else '❌'} {msg}")
    eval_js(target, CLEAN)
    return ok, out, msg


def _cli():
    import argparse
    p = argparse.ArgumentParser(description="优雅缺陷截图 v3：紧贴红框 + 智能避让旁注（右→左→折行）+ 视口适配/红框占比双重自检")
    p.add_argument("--target", required=True)
    p.add_argument("--label-lines", required=True, help='旁注多行文本 JSON 数组，如 ["第一行","第二行"]')
    p.add_argument("--expect", default="", help="目标Toast关键词（提供则框Toast，否则框弹窗提交按钮）")
    p.add_argument("--rsp-kw", default="", help="抓包响应过滤关键词（需先装 RECORDER）")
    p.add_argument("--actions", required=True, help="turbo-act 动作JSON数组")
    p.add_argument("--url-patch", default="", help="可选：origin-download->source/download")
    p.add_argument("--month", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    ok, path, msg = run(a.out.replace(".tmp/","").replace(".png",""), a.target,
                        bool(a.url_patch), a.month, a.expect,
                        json.loads(a.label_lines), a.rsp_kw or None, bool(a.expect))
    if path:
        subprocess.run(["mv", path, a.out], check=True); path = a.out
    print(("✅" if ok else "❌"), path, msg)
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    if len(sys.argv) > 1:
        _cli()
