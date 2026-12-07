#!/usr/bin/env python3
"""Prepare reviewable patches, never write to public HTML or send analytics events."""
import difflib
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "audit-output"
COUNTER = "https://www.stats4u.net/s4u.js"
COMPANY = "https://www.navida.ne.jp/snavi/100401_1.html"
class Tags(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.offsets = [0]
        for line in source.splitlines(keepends=True):
            self.offsets.append(self.offsets[-1]+len(line))
        self.tags = []
        self.feed(source)
        self.close()
    def handle_starttag(self, tag, attrs):
        row,col = self.getpos()
        raw = self.get_starttag_text()
        self.tags.append((tag,dict(attrs),self.offsets[row-1]+col,raw))
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag,attrs)

def plan(source):
    tags = Tags(source).tags
    edits = []
    reasons = []
    scripts = [a for t,a,_,_ in tags if t=="script" and a.get("src")==COUNTER]
    # Do not introduce third-party scripts, change policy, links, destinations or ad disclosures.
    enabled = len(scripts)==1 and scripts[0].get("data-id")=="4227535141"
    if enabled:
        company = [a for t,a,_,_ in tags if t=="a" and a.get("href")==COMPANY]
        for t,a,pos,raw in tags:
            if t!="a" or "data-s4u-event" in a or "href" not in a or not raw.endswith(">"):
                continue
            if len(re.findall(r"\bhref\s*=",raw,re.I))!=1 or raw.endswith("/>"):
                continue
            href=a["href"]
            try:
                u=urlsplit(href)
                if u.scheme!="https" or u.username or u.password or u.port is not None: continue
            except (TypeError,ValueError): continue
            rel=set((a.get("rel") or "").split())
            event=None
            if u.hostname in ("www.amazon.co.jp","amazon.co.jp") and parse_qs(u.query).get("tag")==["genbatsunagi-22"] and "sponsored" in rel and ("広告" in source or "アソシエイト" in source):
                event="amazon-click"
            elif href==COMPANY and len(company)==1 and {"sponsored","noopener","noreferrer"}<=rel and "関係会社" in source:
                event="diamond-kogyo-click"
            if event:
                edits.append((pos+len(raw)-1,pos+len(raw)-1,' data-s4u-event="'+event+'"'))
                reasons.append(event)
    # Conservative skip-link candidate: single explicit body/main, no conflicting IDs or tabindex.
    bodies=[(pos,raw) for t,a,pos,raw in tags if t=="body"]
    mains=[(a,pos,raw) for t,a,pos,raw in tags if t=="main"]
    skip=any(t=="a" and "skip-content" in (a.get("class") or "").split() for t,a,_,_ in tags)
    if len(bodies)==len(mains)==1 and not skip:
        a,pos,raw=mains[0]
        if "id" not in a and "tabindex" not in a and not any(x.get("id")=="main-content" for _,x,_,_ in tags):
            bp,br=bodies[0]
            edits.extend([(pos+len(raw)-1,pos+len(raw)-1,' id="main-content" tabindex="-1"'),(bp+len(br),bp+len(br),'<a class="skip-content" href="#main-content">本文へ移動</a>')])
            reasons.append("skip-link")
    result=source
    for start,end,replacement in sorted(edits,reverse=True):
        result=result[:start]+replacement+result[end:]
    return result,reasons

def selftest():
    source='<html><body><main><script src="'+COUNTER+'" data-id="4227535141"></script><p>広告</p><a href="https://www.amazon.co.jp/s?k=x&amp;tag=genbatsunagi-22" rel="sponsored">商品</a></main></body></html>'
    new,reasons=plan(source)
    assert reasons==["amazon-click","skip-link"],reasons
    assert 'data-s4u-event="amazon-click"' in new and 'id="main-content" tabindex="-1"' in new
    assert plan(new)==(new,[])
    assert "amazon-click" not in plan(source.replace('rel="sponsored"','rel="nofollow"'))[1]
    assert "amazon-click" not in plan(source.replace(COUNTER,"local.js"))[1]
    assert "amazon-click" not in plan(source.replace("genbatsunagi-22","other-22"))[1]
    assert "skip-link" not in plan(source.replace("<main>","<main id='custom'>"))[1]
    company='<body><main><script src="'+COUNTER+'" data-id="4227535141"></script><p>関係会社</p><a href="'+COMPANY+'" rel="sponsored noopener noreferrer">案内</a></main></body>'
    assert "diamond-kogyo-click" in plan(company)[1]
    assert "diamond-kogyo-click" not in plan(company.replace("関係会社","会社"))[1]
    print("repair candidate self-tests passed")

def run():
    selftest()
    report=json.loads((OUT/"report.json").read_text(encoding="utf-8"))
    byfile={}
    for item in report["issues"]:
        byfile.setdefault(item["file"],[]).append(item["rule"])
    rows=[]
    patches=[]
    for f in sorted((ROOT/"articles").glob("*.html")):
        path=f.relative_to(ROOT).as_posix()
        source=f.read_bytes().decode("utf-8")
        updated,reasons=plan(source)
        if source==updated: continue
        assert plan(updated)==(updated,[]),path
        patch="".join(difflib.unified_diff(source.splitlines(keepends=True),updated.splitlines(keepends=True),fromfile="a/"+path,tofile="b/"+path))
        # Some existing pages have no final newline: unified diff requires an explicit marker.
        patch="".join(line if line.endswith("\n") else line+"\n\\ No newline at end of file\n" for line in patch.splitlines(keepends=True))
        priority=0 if any(x.endswith("-click") for x in reasons) else 1
        rows.append({"file":path,"priority":priority,"changes":reasons,"audit_rules":sorted(set(byfile.get(path,[])))})
        patches.append((priority,path,patch))
    rows.sort(key=lambda x:(x["priority"],x["file"]))
    # Keep proposals for semantic / privacy-sensitive fixes separate; no guessing or new tracking.
    manual=[i for i in report["issues"] if i["rule"] not in ("skip_link_review",) or not any(r["file"]==i["file"] and "skip-link" in r["changes"] for r in rows)]
    payload={"base_commit":report["commit"],"candidate_files":len(rows),"candidates":rows,"manual_review":manual,"status":"proposals only; review before applying; verify current SHA; no source files changed"}
    (OUT/"repair-candidates.json").write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (OUT/"repair-candidates.patch").write_text("".join(p for _,_,p in sorted(patches)),encoding="utf-8")
    # Verify that the actual combined diff applies to the audited tree, without changing it.
    if patches:
        import subprocess
        subprocess.run(["git","apply","--check",str(OUT/"repair-candidates.patch")],cwd=ROOT,check=True)
    print("Reviewable candidate files:",len(rows),"; manual review entries:",len(manual))
    import os
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:
            f.write("\n## Repair candidates (not applied)\n\n- Files: "+str(len(rows))+"\n- Manual review entries: "+str(len(manual))+"\n- Artifact: repair-candidates.json and repair-candidates.patch\n")
if __name__=="__main__":
    if "--self-test" in sys.argv: selftest()
    else: run()
