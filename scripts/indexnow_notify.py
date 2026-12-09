"""Notify only newly eligible article content. No credentials or repository writes."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

BASE = "https://tsumagi-cho.github.io/genba/"
HOST = "tsumagi-cho.github.io"
BASELINE = "0257feadd14651559193b5e46c615d086d204809"
ARTICLE = re.compile(r"articles/[a-z0-9][a-z0-9-]*\.html\Z")
MAX_URLS = 5

def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL)

def blob(rev, path):
    try:
        return git("show", f"{rev}:{path}")
    except subprocess.CalledProcessError:
        return None

def listed(data):
    if data is None:
        raise ValueError("missing sitemap")
    return {u[len(BASE):] for node in ET.fromstring(data).findall("{*}url/{*}loc")
            if (u := (node.text or "").strip()).startswith(BASE)
            and ARTICLE.fullmatch(u[len(BASE):])}

class Body(HTMLParser):
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input",
            "link", "meta", "param", "source", "track", "wbr"}
    IGNORE = {"meta", "related", "article-share", "diy-jump", "reading-toc"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.skip = 0
        self.parts = []
        self.seen = False

    def handle_starttag(self, tag, attrs):
        if not self.stack and tag != "article":
            return
        if tag == "article":
            self.seen = True
        a = dict(attrs)
        excluded = tag in ("script", "style", "noscript") or bool(
            set(a.get("class", "").split()) & self.IGNORE)
        if tag in self.VOID:
            if not self.skip and not excluded and tag == "img":
                self.parts.append(a.get("alt", ""))
            return
        self.stack.append((tag, excluded))
        self.skip += int(excluded)

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i][0] == tag:
                self.skip -= sum(int(item[1]) for item in self.stack[i:])
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.stack and not self.skip:
            self.parts.append(data)


def fingerprint(data):
    if data is None:
        return None
    parser = Body()
    parser.feed(data.decode("utf-8"))
    if not parser.seen:
        return None
    normalized = re.sub(r"\s+", "", "".join(parser.parts))
    return hashlib.sha256(normalized.encode()).hexdigest() if normalized else None

def ancestor(older, newer):
    return subprocess.run(["git", "merge-base", "--is-ancestor", older, newer],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0

def candidates(before, head):
    current = listed(blob(head, "sitemap.xml"))
    previous = listed(blob(before, "sitemap.xml"))
    changed = set(git("diff", "--name-only", "-z", before, head).decode().split("\0"))
    eligible = sorted((changed | (current - previous)) & current)
    sitemap_cache = {before: previous, head: current}
    results = []
    for path in eligible:
        new = fingerprint(blob(head, path))
        if not new:
            print("SKIP missing article body", path)
            continue
        # Reject identical previous text and all previously eligible versions since baseline.
        # A never-listed newly created page can be submitted when its sitemap entry arrives.
        revisions = [BASELINE, before]
        revisions += git("log", "--format=%H", f"{BASELINE}..{before}",
                         "--", path, "sitemap.xml").decode().splitlines()
        seen = False
        for rev in dict.fromkeys(revisions):
            if rev not in sitemap_cache:
                sitemap_cache[rev] = listed(blob(rev, "sitemap.xml"))
            if path in sitemap_cache[rev] and fingerprint(blob(rev, path)) == new:
                seen = True
                break
        if seen:
            print("SKIP previously eligible text", path)
            continue
        results.append(path)
    return results

# One-time recovery: run 48105792607/job 147617038369 recorded NO POST.
# Restricted to the next direct push after the reviewed parent; no replay.
RECOVERY_PARENT = "1015754cc202ac13bc67e3eb391c7e7b02974262"
RECOVERY_REV = "f0f403fb53d8cdcc2618737705b8c4ba1294ebb6"
RECOVERY_PATH = "articles/concrete-core-testing.html"

def recovery_candidate(before, head):
    if before != RECOVERY_PARENT:
        return []
    if git("rev-parse", head + "^").decode().strip() != before:
        return []
    if RECOVERY_PATH not in listed(blob(head, "sitemap.xml")):
        return []
    original = fingerprint(blob(RECOVERY_REV, RECOVERY_PATH))
    current = fingerprint(blob(head, RECOVERY_PATH))
    if not original or original != current:
        return []
    print("RECOVERY confirmed previous NO POST", RECOVERY_PATH)
    return [RECOVERY_PATH]

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "GenbaIndexNow/1.0",
                                               "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=8) as response:
        if response.status != 200 or response.geturl() != url:
            raise ValueError("unexpected status or redirect")
        return response.read(2_000_001)

def verify_key():
    keys = [p.stem for p in Path(".").glob("*.txt")
            if re.fullmatch(r"[A-Za-z0-9-]{8,128}", p.stem)
            and p.stat().st_size <= 512 and p.read_text(encoding="utf-8-sig").strip() == p.stem]
    if len(keys) != 1:
        raise ValueError("ambiguous or missing key")
    key = keys[0]
    key_url = BASE + key + ".txt"
    if fetch(key_url).decode("utf-8-sig").strip() != key:
        raise ValueError("published key mismatch")
    return key, key_url

def published_paths(paths, head):
    pending = set(paths)
    ready = set()
    # Retry read-only verification, never the notification POST.
    deadline = time.monotonic() + 120
    for attempt in range(13):
        try:
            public = listed(fetch(BASE + "sitemap.xml"))
        except Exception as exc:
            print("Public sitemap unavailable", type(exc).__name__)
            public = set()
        for path in sorted(pending & public):
            try:
                if fetch(BASE + path) == blob(head, path):
                    ready.add(path)
                    print("VERIFIED public content", path)
            except Exception as exc:
                print("Public check failed", path, type(exc).__name__)
        pending -= ready
        if not pending:
            break
        remaining = deadline - time.monotonic()
        if remaining <= 0 or attempt == 12:
            break
        time.sleep(min(10, remaining))
    for path in sorted(pending):
        print("PENDING not yet published or mismatch", path, "head", head,
              "fingerprint", fingerprint(blob(head, path)))
    return sorted(ready)

def notify(paths, key, key_url):
    urls = [BASE + path for path in paths]
    payload = json.dumps({"host": HOST, "key": key, "keyLocation": key_url,
                          "urlList": urls}).encode()
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=payload,
                                 headers={"Content-Type": "application/json; charset=utf-8",
                                          "User-Agent": "GenbaIndexNow/1.0"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            code = response.status
    except urllib.error.HTTPError as exc:
        code = exc.code
    except Exception as exc:
        print("IndexNow outcome unknown; no retry", type(exc).__name__)
        return 1
    print("IndexNow HTTP", code, "submitted_urls", len(urls))
    for url in urls:
        print("Submitted", url)
    return 0 if code in (200, 202) else 1

def self_test():
    assert fingerprint(b"<article>hello world</article>") == fingerprint(
        b"<article><p>hello  world</p></article><footer>changed</footer>")
    assert fingerprint(b'<article>hello<p class="meta">old date</p></article>') == fingerprint(b'<article>hello<p class="meta">new date</p><div class="related">more</div></article>')
    assert fingerprint(b"<article>one</article>") != fingerprint(b"<article>two</article>")
    assert fingerprint(b"<main>no article</main>") is None
    assert listed(("<urlset><url><loc>" + BASE + "articles/test.html</loc></url>"
                   "<url><loc>" + BASE + "index.html</loc></url></urlset>").encode()) == {"articles/test.html"}
    assert recovery_candidate("not-the-reviewed-parent", "unused") == []
    print("SELF TEST OK (no network notification)")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--before")
    ap.add_argument("--head")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--send", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        self_test()
        return 0
    if not args.before or not args.head:
        raise ValueError("missing revisions")
    if not ancestor(BASELINE, args.before) or not ancestor(args.before, args.head):
        print("SKIP non-linear or pre-baseline history")
        return 0
    paths = sorted(set(candidates(args.before, args.head) +
                       recovery_candidate(args.before, args.head)))
    print("CANDIDATES", json.dumps(paths))
    if not paths or not args.send:
        print("NO POST (empty or dry run)")
        return 0
    if os.environ.get("GITHUB_EVENT_NAME") != "push" or os.environ.get("GITHUB_RUN_ATTEMPT") != "1":
        print("SKIP rerun or non-push")
        return 0
    if len(paths) > MAX_URLS:
        print("SKIP large batch; operator review required")
        return 0
    key, key_url = verify_key()
    ready = published_paths(paths, args.head)
    if not ready:
        print("NO POST (published content not verified)")
        return 0
    return notify(ready, key, key_url)

if __name__ == "__main__":
    raise SystemExit(main())
