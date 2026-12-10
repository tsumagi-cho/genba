#!/usr/bin/env python3
"""Read-only site audit. Standard library only; never visits advertising URLs."""
import collections
import json
import os
import re
import subprocess
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://tsumagi-cho.github.io/genba/"
issues = []
amazon_inventory = []
stats = collections.Counter()
descriptions = collections.defaultdict(list)
titles = collections.defaultdict(list)
def issue(path, rule, detail):
    issues.append({"file": str(path), "rule": rule, "detail": str(detail)})
class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.jsonld = []
        self.title = ""
        self.in_title = False
        self.in_ld = False
        self.ld = ""
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append((tag,a))
        if tag == "title": self.in_title = True
        if tag == "script" and a.get("type") == "application/ld+json":
            self.in_ld, self.ld = True, ""
    def handle_endtag(self, tag):
        if tag == "title": self.in_title = False
        if tag == "script" and self.in_ld:
            self.in_ld = False
            self.jsonld.append(self.ld)
    def handle_data(self, data):
        if self.in_title: self.title += data
        if self.in_ld: self.ld += data
    def attrs(self, tag):
        return [a for t,a in self.tags if t == tag]
    def meta(self, name):
        return next((a.get("content","") for a in self.attrs("meta") if a.get("name")==name or a.get("property")==name),"")
def types(obj):
    if isinstance(obj, dict):
        t = obj.get("@type",[])
        yield from ([t] if isinstance(t,str) else t if isinstance(t,list) else [])
        for value in obj.values(): yield from types(value)
    elif isinstance(obj,list):
        for value in obj: yield from types(value)
def local_target(href, p):
    u = urllib.parse.urlsplit(urllib.parse.urljoin(BASE+str(p), href))
    if u.scheme not in ("http","https") or u.hostname != "tsumagi-cho.github.io" or not u.path.startswith("/genba/"):
        return None
    target = ROOT / urllib.parse.unquote(u.path[len("/genba/"):])
    if u.path.endswith("/"): target /= "index.html"
    return target
catalog = (ROOT/"catalog.js").read_text(encoding="utf-8")
m = re.search(r"\bARTICLE_CATALOG\s*=\s*",catalog)
entries, _ = json.JSONDecoder().raw_decode(catalog[m.end():])
slugs = [x["slug"] for x in entries]
stats["catalog_articles"] = len(slugs)
for slug,n in collections.Counter(slugs).items():
    if n>1: issue("catalog.js","duplicate_slug",slug)
sitemap = ET.parse(ROOT/"sitemap.xml")
locations = [e.text for e in sitemap.findall(".//{*}loc") if e.text]
stats["sitemap_urls"] = len(locations)
for url,n in collections.Counter(locations).items():
    if n>1: issue("sitemap.xml","duplicate_url",url)
for slug in sorted(set(slugs)):
    p = "articles/"+slug+".html"
    if not (ROOT/p).is_file(): issue(p,"catalog_missing_file",slug)
    if BASE+p not in locations: issue(p,"sitemap_missing_article",BASE+p)
for url in locations:
    if url.startswith(BASE):
        target = local_target(url,Path("index.html"))
        if target and not target.is_file(): issue("sitemap.xml","missing_target",url)
pages = sorted(ROOT.glob("*.html")) + sorted((ROOT/"articles").glob("*.html"))
for f in pages:
    p = f.relative_to(ROOT)
    page = Page()
    page.feed(f.read_text(encoding="utf-8"))
    stats["html_pages"] += 1
    article = p.parts[0]=="articles"
    if article and p.stem not in slugs: issue(p,"uncatalogued_article",p.stem)
    if not page.title.strip(): issue(p,"missing_title","")
    else: titles[page.title.strip()].append(str(p))
    d = page.meta("description").strip()
    if not d: issue(p,"missing_description","")
    else: descriptions[d].append(str(p))
    if not any(a.get("lang")=="ja" for a in page.attrs("html")): issue(p,"lang_not_ja","")
    canonical = [a.get("href","") for a in page.attrs("link") if "canonical" in a.get("rel","").split()]
    expected = BASE+("" if str(p)=="index.html" else str(p))
    if canonical != [expected]: issue(p,"canonical_mismatch",canonical)
    for field in ("og:title","og:description","og:url","og:image","twitter:card"):
        if not page.meta(field): issue(p,"missing_metadata",field)
    for a in page.attrs("img"):
        if "alt" not in a: issue(p,"missing_alt",a.get("src",""))
    ldtypes = set()
    for data in page.jsonld:
        try: ldtypes.update(types(json.loads(data)))
        except (ValueError,TypeError): issue(p,"invalid_jsonld","")
    if article:
        for t in ("Article","BreadcrumbList"):
            if t not in ldtypes: issue(p,"missing_schema",t)
    analytics = [a for a in page.attrs("script") if a.get("src")=="https://www.stats4u.net/s4u.js"]
    if analytics:
        stats["analytics_js_pages"] += 1
        if article: stats["analytics_js_articles"] += 1
        if len(analytics)!=1 or analytics[0].get("data-id")!="4227535141": issue(p,"analytics_config","unexpected count or ID")
    elif article: issue(p,"analytics_js_missing","review privacy policy before migration")
    if article:
        static_skip = any(a.get("href","").startswith("#") and "skip-content" in a.get("class","").split() for a in page.attrs("a"))
        shared_accessibility = any(a.get("src") in ("../catalog.js","/genba/catalog.js") for a in page.attrs("script")) and "const initAccessibility" in catalog
        if static_skip:
            stats["articles_static_skip_link"] += 1
        else:
            if shared_accessibility:
                stats["articles_shared_skip_link_possible"] += 1
            issue(p,"skip_link_review","static skip link absent; shared catalog.js may supply it; verify keyboard behavior" if shared_accessibility else "static skip link absent; verify keyboard behavior")
    company_count = 0
    for a in page.attrs("a"):
        href = a.get("href","")
        if not href: continue
        try:
            u = urllib.parse.urlsplit(href)
            host = u.hostname or ""
            target = local_target(href,p)
        except ValueError:
            issue(p,"invalid_href",href); continue
        if target is not None and not target.exists(): issue(p,"broken_internal_link",href)
        rel = set(a.get("rel","").split())
        event = a.get("data-s4u-event","")
        if host in ("amazon.co.jp","www.amazon.co.jp","amzn.to","www.amzn.to"):
            short = host in ("amzn.to","www.amzn.to")
            params = urllib.parse.parse_qs(u.query, keep_blank_values=True)
            tags = params.get("tag", [])
            if not short and not tags and "sponsored" not in rel and u.path.startswith("/gp/help/"):
                stats["amazon_nonaffiliate_help_links"] += 1
                continue
            kind = ("short" if short else "product" if re.search(r"/(?:dp|gp/product)/[A-Z0-9]{10}(?:/|$)", u.path, re.I)
                    else "search" if u.path.rstrip("/") == "/s" else "other")
            stats["amazon_all_links"] += 1
            stats["amazon_" + kind + "_links"] += 1
            if tags and not short: stats["amazon_links"] += 1
            if short: issue(p,"amazon_short_review","Check original SiteStripe link in account; no automated redirect: "+href)
            elif tags != ["genbatsunagi-22"]: issue(p,"amazon_tag_review",href)
            if u.scheme != "https": issue(p,"amazon_scheme_review",href)
            if "sponsored" not in rel: issue(p,"amazon_rel_missing",href)
            policy = a.get("referrerpolicy") or page.meta("referrer")
            if policy == "no-referrer" or "noreferrer" in rel:
                shared_policy = any(a.get("src") in ("../catalog.js","/genba/catalog.js","catalog.js") for a in page.attrs("script")) and "initAmazonReferralPolicy" in catalog and "sponsored" in rel and (short or tags == ["genbatsunagi-22"])
                issue(p,"amazon_referrer_shared_review" if shared_policy else "amazon_referrer_review",href)
            if event!="amazon-click" or not analytics: issue(p,"amazon_event_review",href)
            amazon_inventory.append({"file": str(p), "kind": kind, "href": href, "tags": tags,
                                     "rel": sorted(rel), "referrer_policy": policy,
                                     "event_configured": event == "amazon-click" and bool(analytics)})
        if href.startswith("https://www.navida.ne.jp/snavi/100401_1.html"):
            company_count += 1
            stats["company_links"] += 1
            if not {"sponsored","noopener","noreferrer"}.issubset(rel): issue(p,"company_rel_missing",href)
            if event!="diamond-kogyo-click" or not analytics: issue(p,"company_event_review",href)
    if company_count>1: issue(p,"company_duplicate",company_count)
for rule,group in [("duplicate_title",titles),("duplicate_description",descriptions)]:
    for value,paths in group.items():
        if len(paths)>1:
            for p in paths: issue(p,rule,", ".join(paths))
# Public checks use only the site's own static URLs, not counters or ads.
http = []
if os.environ.get("CHECK_PUBLIC")=="1":
    for url in [BASE, BASE+"robots.txt", BASE+"sitemap.xml"]:
        try:
            req=urllib.request.Request(url,headers={"User-Agent":"GenbaSiteAudit/1.0"})
            with urllib.request.urlopen(req,timeout=15) as res:
                http.append({"url":url,"status":res.status,"final_url":res.geturl()})
        except (urllib.error.URLError,TimeoutError,OSError) as exc:
            http.append({"url":url,"error":str(exc)})
result = {"commit":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
          "counts":dict(stats),"issue_counts":dict(collections.Counter(i["rule"] for i in issues)),
          "issues":issues,"amazon_inventory":amazon_inventory,"public_http":http,
          "limitations":"Static checks only; no real-device, contrast, tap-size, external-link, search-index, traffic or click-count verification. Missing fields are review candidates. Amazon inventory is static; short URLs are never resolved, and account validity, attribution and actual click counts require Amazon reports or official tools."}
out=ROOT/"audit-output"
out.mkdir(exist_ok=True)
(out/"report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({k:v for k,v in result.items() if k!="issues"},ensure_ascii=False,indent=2))
if os.environ.get("GITHUB_STEP_SUMMARY"):
    with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:
        f.write("## Genba site audit\n\nCommit: "+result["commit"]+"\n\n")
        for k,v in stats.items(): f.write("- "+k+": "+str(v)+"\n")
        f.write("\n### Review candidates\n")
        for k,v in sorted(result["issue_counts"].items()): f.write("- "+k+": "+str(v)+"\n")
        f.write("\nFull file-level report: site-audit artifact. No automatic edits.\n")
