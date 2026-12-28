#!/usr/bin/env python3
"""Staged SEO release: rebuild from live data, check it, and publish what is due (seo/releases.json).

Run from the repo root:  python3 source/release.py [--dry-run] [--merge]
Without --merge it opens a pull request for Gomeh to approve; --merge publishes it (only with his standing approval).
Needs: gh signed in with push access to briefcard/bestvenue-site; BV_SUBMIT_SECRET (the public site token);
BV_BUILD_TOKEN (private: the same value as BUILD_TOKEN in Render, reads the list pages' venues).
Stops without publishing if any check fails. Prints a short report either way.
"""
import filecmp, json, os, re, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC, DIST, PUB = os.path.join(ROOT, "source"), os.path.join(ROOT, "source", "dist"), os.path.join(ROOT, "public")
DRY = "--dry-run" in sys.argv

def run(cmd, **kw):
    return subprocess.run(cmd, cwd=kw.pop("cwd", ROOT), check=True, text=True, capture_output=True, **kw).stdout.strip()

def stop(msg):
    print("RELEASE STOPPED:", msg); sys.exit(1)

if not DRY: run(["git", "checkout", "-q", "main"]); run(["git", "pull", "-q", "origin", "main"])
env = dict(os.environ, BV_SUBMIT_URL=os.environ.get("BV_SUBMIT_URL", "https://api.bestvenue.ai"))
if not env.get("BV_SUBMIT_SECRET"): stop("BV_SUBMIT_SECRET is not set")
if not env.get("BV_BUILD_TOKEN"): stop("BV_BUILD_TOKEN is not set")
if os.path.exists(os.path.join(PUB, "us", "florida", "miami", "venues", "index.html")) and not os.path.exists(env.get("BV_DIRECTORY", "")): stop("BV_DIRECTORY is not set: the venue directory is live, and a build without it would drop its pages (the file is src/data/site_directory.json in the API repository)")
b = subprocess.run([sys.executable, "build.py"], cwd=SRC, env=env, text=True, capture_output=True)
print(b.stdout[-1500:])
if b.returncode != 0 or "seo: API" in b.stderr: stop("build failed or the API was unreachable:\n" + b.stderr[-1500:])

# ---- checks ----
cfg = json.load(open(os.path.join(SRC, "seo", "miami.json")))
problems, indexed = [], []
smap = open(os.path.join(DIST, "sitemap.xml")).read()
urls = re.findall(r"<loc>([^<]+)</loc>", smap)
old_urls = re.findall(r"<loc>([^<]+)</loc>", open(os.path.join(PUB, "sitemap.xml")).read()) if os.path.exists(os.path.join(PUB, "sitemap.xml")) else []
if len(urls) < len(old_urls) - 2: problems.append(f"sitemap shrank from {len(old_urls)} to {len(urls)} pages")
for pg in cfg["pages"]:
    f = os.path.join(DIST, "us", "florida", "miami", pg["slug"], "index.html")
    if not os.path.exists(f): problems.append(f"missing page {pg['slug']}"); continue
    h = open(f).read()
    n = h.count('<article class="lv"')
    if 'content="index,follow"' in h:
        indexed.append(pg["slug"])
        if n < cfg.get("min_venues", 8): problems.append(f"{pg['slug']} is indexed with {n} venues")
    for ref in cfg.get("exclude", []):
        if f"claim={ref}&" in h: problems.append(f"{pg['slug']} lists excluded venue {ref}")
for f in ("robots.txt", "sitemap.xml", "index.html"):
    if not os.path.exists(os.path.join(DIST, f)): problems.append("missing " + f)
if problems: stop("checks failed:\n  " + "\n  ".join(problems))

# ---- what changed ----
added, changed = [], []
for root, _, files in os.walk(DIST):
    for fn in files:
        a = os.path.join(root, fn); rel = os.path.relpath(a, DIST); p = os.path.join(PUB, rel)
        if not os.path.exists(p): added.append(rel)
        elif not filecmp.cmp(a, p, shallow=False): changed.append(rel)
report = {"indexed_list_pages": len(indexed), "sitemap_pages": len(urls), "added": added, "changed": changed}
if not added and [c for c in changed if c != "sitemap.xml"] == []:
    print("NOTHING TO RELEASE", json.dumps(report)); sys.exit(0)
if DRY: print("DRY RUN", json.dumps(report, indent=1)); sys.exit(0)

for rel in added + changed:
    os.makedirs(os.path.dirname(os.path.join(PUB, rel)), exist_ok=True); shutil.copy2(os.path.join(DIST, rel), os.path.join(PUB, rel))
branch = "release-" + re.search(r"lastmod>(\d{4}-\d\d-\d\d)", smap).group(1) + "-" + str(os.getpid())
run(["git", "checkout", "-q", "-b", branch]); run(["git", "add", "public"])
run(["git", "commit", "-q", "-m", f"Staged SEO release: {len(added)} new, {len(changed)} changed files\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"])
run(["git", "push", "-q", "-u", "origin", branch])
pr = run(["gh", "api", "repos/briefcard/bestvenue-site/pulls", "-f", f"title=Staged SEO release ({branch})", "-f", f"head={branch}", "-f", "base=main",
          "-f", "body=Scheduled release from the staged SEO plan. Built from live data; checks passed.\n\n" + "\n".join("- " + x for x in (added + changed)[:60]), "--jq", ".number"])
report["pr"] = int(pr)
if "--merge" in sys.argv:
    run(["gh", "api", "-X", "PUT", f"repos/briefcard/bestvenue-site/pulls/{pr}/merge", "-f", "merge_method=squash"])
    print("RELEASED", json.dumps(report, indent=1))
else:
    print("PR OPENED, NOT MERGED", json.dumps(report, indent=1))
