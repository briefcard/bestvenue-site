"""The venue directory: Browse Miami venues, a page for each venue in it, and the homepage section.

The venues, their facts and their photos come from one private file (BV_DIRECTORY, kept in the API repository), never from
this public one. Its photos sit next to it in media/ and are copied into the build.
"""
import html, json, os, re, shutil, sys, urllib.parse
import photos as PH

e = html.escape
AREAS = {1: "Wynwood / Design District", 2: "Downtown / Brickell", 3: "Miami Beach", 4: "Coconut Grove / Coral Gables", 5: "Little River / Upper East Side"}
# the filter's kinds, in the order they show: event spaces first
KINDS = [("Event space", "Event spaces"), ("Garden or outdoor", "Outdoor"), ("Rooftop", "Rooftops"), ("Gallery or studio", "Studios and galleries"), ("Hotel", "Hotels"), ("Restaurant", "Restaurants"),
         ("Bar", "Bars"), ("Theater", "Theaters"), ("Boat", "Boats"), ("Meeting space", "Meeting spaces"), ("Cafe", "Cafes"), ("Play space", "Dance and play"), ("Dance or yoga studio", "Dance and play")]
LABEL = dict(KINDS)

def noun(d):
    """How the kind reads in a sentence."""
    k, n = d["kind"], d["name"].lower()
    if k == "Gallery or studio":
        return "museum" if "museum" in n or "institute" in n or n == "the bass" else "gallery" if re.search(r"galler|gallery|galeria|art cent", n) else "studio" if re.search(r"studio|gym|academy|ceramics", n) else "art space"
    return {"Garden or outdoor": "outdoor space", "Dance or yoga studio": "studio", "Boat": "event boat", "Cafe": "cafe"}.get(k, k.lower())

def load():
    d = PH.directory()
    for r in d.values():
        r["noun"] = noun(r); r["area_name"] = AREAS.get(r["area"], "")
        for i, p in enumerate(r["photos"]): p["alt"] = PH.alt(r["name"], r["noun"], r["neighborhood"], "Miami") + (f", photo {i + 1}" if i else "")
    return d

def copy_photos(out):
    f = os.environ.get("BV_DIRECTORY")
    src = os.path.join(os.path.dirname(f), "media") if f else ""
    if src and os.path.isdir(src): shutil.copytree(src, os.path.join(out, "media"), dirs_exist_ok=True)

def as_venue(d, live=None):
    """One directory row in the shape the page builder uses. What the matcher returned today (live) wins for facts that change."""
    live = live or {}
    g = lambda k, z: live.get(k) or d.get(k) or z
    return {**live, "id": d["id"], "slug": d["slug"], "name": d["name"], "neighborhood": d["neighborhood"], "area": d["area_name"], "type": d["noun"][:1].upper() + d["noun"][1:], "kind": d["kind"], "claimed": bool(live.get("claimed") or d.get("claimed")),
            "seated": g("seated", None), "standing": g("standing", None), "guests": d.get("guests"), "settings": g("settings", []), "styles": g("styles", []), "events": g("events", []), "amenities": g("amenities", []),
            "rooms": g("rooms", []), "mentions": d.get("mentions") or []}

def cap_text(v):
    s = " · ".join(x for x in (f'{v["seated"]:,} seated' if v.get("seated") else "", f'{v["standing"]:,} standing' if v.get("standing") else "") if x)
    return s or (f'Up to {v["guests"]:,} guests' if v.get("guests") else "")
def top_cap(v): return max(v.get("seated") or 0, v.get("standing") or 0, v.get("guests") or 0)

def similar(d, rows, n=8):
    """Close in kind, area, size and what they host. A rough guide for browsing: the planner's own matches come from the matcher."""
    c, ev = top_cap(d), set(d.get("mentions") or []) | set(d.get("events") or [])
    def score(x):
        s = 3.0 * (x["kind"] == d["kind"]) + 2.0 * (bool(d["area"]) and x["area"] == d["area"]) + 1.0 * (bool(d["neighborhood"]) and x["neighborhood"] == d["neighborhood"])
        k = top_cap(x)
        if c and k: s += 2.0 * min(c, k) / max(c, k)
        return s + min(1.5, .3 * len(ev & (set(x.get("mentions") or []) | set(x.get("events") or []))))
    pool = [(score(x), -i, x) for i, x in enumerate(rows) if x["id"] != d["id"]]
    return [x for _, _, x in sorted(pool, key=lambda t: (-t[0], -t[1]))[:n]]

CSS = """<style>
.vcs{display:grid;grid-template-columns:repeat(auto-fill,minmax(232px,1fr));gap:28px 20px}
.vc{display:block;color:inherit;text-decoration:none}.vc .pic{position:relative;border-radius:16px;overflow:hidden;background:var(--soft);aspect-ratio:4/3}
.vc img{display:block;width:100%;height:100%;object-fit:cover;transition:transform .5s}.vc:hover img{transform:scale(1.03)}
.vc h3{margin:11px 0 0;font-size:18px;line-height:1.25;letter-spacing:-.01em}.vc:hover h3{text-decoration:underline}.vc p{margin:2px 0 0;font-size:15px;color:var(--muted)}.vc p.cap{color:var(--ink);font-weight:600}
.vc .cr{position:absolute;left:10px;bottom:10px;background:rgba(15,46,34,.76);color:#fff;font-size:11px;padding:2px 8px;border-radius:999px;max-width:calc(100% - 20px);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
@media(prefers-reduced-motion:reduce){.vc img{transition:none}}@media(max-width:560px){.vcs{grid-template-columns:1fr;gap:24px}}
@media(max-width:560px){.vcs.two{grid-template-columns:repeat(2,minmax(0,1fr));gap:18px 12px}.vcs.two h3{font-size:16px}.vcs.two p{font-size:14px}}
</style>"""
FIND_CSS = """<style>
.vfind{display:grid;grid-template-columns:1.4fr 1fr 1fr;max-width:860px;margin:20px 0 0;background:#fff;border:1px solid var(--line);border-radius:16px;box-shadow:var(--shadow)}
.vfind label{display:block;padding:10px 18px 9px;font-size:13px;font-weight:600;color:var(--muted)}.vfind label+label{border-left:1px solid var(--line)}
.vfind input,.vfind select{display:block;width:100%;height:30px;margin-top:1px;border:0;background:transparent;font:inherit;font-size:16px;font-weight:700;color:var(--ink);padding:0}.vfind input::placeholder{color:#6d7f73;font-weight:600}
.vkinds{display:flex;gap:8px;overflow-x:auto;scrollbar-width:none;margin:16px 0 0;padding:3px}.vkinds::-webkit-scrollbar{display:none}
.vkinds>*{flex:none;display:inline-flex;align-items:center;border:1px solid var(--line);background:#fff;border-radius:999px;min-height:44px;padding:0 17px;font:inherit;font-weight:600;font-size:15px;color:var(--ink);text-decoration:none;cursor:pointer}.vkinds>*:hover{border-color:var(--ink)}
.vkinds>[aria-pressed=true]{background:var(--ink);border-color:var(--ink);color:#fff}
@media(min-width:900px){.vkinds{flex-wrap:wrap}}@media(max-width:700px){.vfind{grid-template-columns:1fr 1fr}.vfind label:first-child{grid-column:1/-1;border-bottom:1px solid var(--line)}.vfind label:nth-child(2){border-left:0}}
</style>"""

def card(d, root, href, eager=False):
    """Photo first. The name under it is the credit, unless someone else took or published the photo."""
    p = d["photos"][0]; cap = cap_text(d)
    other = f'<span class="cr">Photo: {e(p["credit"])}</span>' if p["credit"] != d["name"] else ""
    return (f'<a class="vc" href="{href}" data-n="{e(d["name"].lower())}" data-k="{e(LABEL[d["kind"]])}" data-a="{d["area"]}" data-c="{top_cap(d)}"><div class="pic">{PH.tag(p, root, "(max-width:560px) 100vw, 290px", eager)}{other}</div>'
            f'<h3>{e(d["name"])}</h3><p>{e(" · ".join(x for x in (d["neighborhood"] or "Miami", d["noun"][:1].upper() + d["noun"][1:]) if x))}</p>' + (f'<p class="cap">{e(cap)}</p>' if cap else "") + "</a>")

def kinds_present(rows):
    have = [LABEL[d["kind"]] for d in rows]
    return [x for x in dict.fromkeys(l for _, l in KINDS) if x in have]

FIND_JS = r"""<script>(function(){
var g=document.getElementById('vlist'),A=[].slice.call(g.children),B=24,n=B,kind='',q=document.getElementById('vq'),s=document.getElementById('vs'),a=document.getElementById('va'),K=document.getElementById('vk'),M=document.getElementById('vm'),C=document.getElementById('vn'),N=document.getElementById('v0');
function flat(x){return x.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[\u2019']/g,'')}
A.forEach(function(c,i){c._i=i;c._t=flat(c.dataset.n)});
var u=new URLSearchParams(location.search);if(u.get('q'))q.value=u.get('q');if(u.get('kind'))kind=u.get('kind');if(u.get('guests'))s.value=[].slice.call(s.options).map(function(o){return o.value}).filter(function(v){return +v>=+u.get('guests')})[0]||'';if(u.get('area'))a.value=u.get('area');
function draw(){var t=flat(q.value.trim()),w=+s.value||0,L=A.filter(function(c){var k=+c.dataset.c;return(!t||c._t.indexOf(t)>-1)&&(!kind||c.dataset.k===kind)&&(!a.value||c.dataset.a===a.value)&&(!w||!k||k>=w)});
 // with a guest count, venues that publish enough capacity come first; the rest need checking
 L.sort(function(x,y){return w?(!!+y.dataset.c-!!+x.dataset.c)||x._i-y._i:x._i-y._i});
 A.forEach(function(c){c.hidden=true});L.forEach(function(c,i){c.hidden=i>=n;g.appendChild(c)});
 C.textContent=L.length+(L.length===1?' venue':' venues');M.hidden=L.length<=n;N.hidden=!!L.length;
 K.querySelectorAll('button').forEach(function(b){b.setAttribute('aria-pressed',String(b.dataset.k===kind))});}
function go(){n=B;draw();var p=new URLSearchParams();[['q',q.value.trim()],['kind',kind],['guests',s.value],['area',a.value]].forEach(function(x){if(x[1])p.set(x[0],x[1])});try{history.replaceState(null,'',location.pathname+(p.toString()?'?'+p:''))}catch(e){}}
q.addEventListener('input',go);s.addEventListener('change',go);a.addEventListener('change',go);
K.addEventListener('click',function(ev){var b=ev.target.closest('button');if(!b)return;kind=b.dataset.k===kind?'':b.dataset.k;go()});
M.querySelector('button').addEventListener('click',function(){var f=n;n+=B;draw();var c=g.children[f];if(c)c.focus({preventScroll:true})});
N.querySelector('button').addEventListener('click',function(){q.value='';s.value='';a.value='';kind='';go()});draw()})();</script>"""

def browse_page(rows, root, href, start, crumbs, city):
    """Every venue is a plain link in the page, so search engines and people without scripts get all of them."""
    kinds = "".join(f'<button type="button" data-k="{e(k)}" aria-pressed="false">{e(k)}</button>' for k in kinds_present(rows))
    sizes = "".join(f'<option value="{n}">{n:,} or more</option>' for n in (25, 50, 100, 200, 500))
    areas = "".join(f'<option value="{k}">{e(a)}</option>' for k, a in AREAS.items() if any(d["area"] == k for d in rows))
    cards = "".join(card(d, root, href(d["id"], root), i < 4) for i, d in enumerate(rows))
    return f"""<main>{CSS}{FIND_CSS}<section class="hero" style="padding-bottom:18px"><div class="wrap" style="display:block"><div class="crumbs">{crumbs}</div>
<h1>Browse {e(city)} event venues</h1>
<div class="vfind"><label for="vq">Venue name<input id="vq" type="search" placeholder="Any venue" autocomplete="off"></label><label for="vs">Guests<select id="vs"><option value="">Any size</option>{sizes}</select></label><label for="va">Area<select id="va"><option value="">Any area</option>{areas}</select></label></div>
<div class="vkinds" id="vk" role="group" aria-label="Kind of space">{kinds}</div></div></section>
<section class="band" style="padding-top:20px"><div class="wrap"><p id="vn" aria-live="polite" style="font-weight:700;font-size:17px;margin:0 0 14px">{len(rows)} venues</p>
<div class="vcs" id="vlist">{cards}</div>
<div id="v0" hidden style="padding:30px 0"><b style="font-size:20px">No venues match.</b> <button type="button" class="btn ghost" style="margin-left:12px">Clear filters</button></div>
<div id="vm" hidden style="display:flex;justify-content:center;margin-top:34px"><button type="button" class="btn ghost" style="border-color:var(--ink)">Show more</button></div>
<style>#vm[hidden],#v0[hidden],.vc[hidden]{{display:none!important}}</style></div></section></main>{FIND_JS}"""

def teaser(rows, root, href, browse, city, n=8, sub=""):
    """The homepage and city page section: search, kinds, the first venues and a way to all of them."""
    kinds = "".join(f'<a href="{browse}?kind={urllib.parse.quote(k)}">{e(k)}</a>' for k in kinds_present(rows)[:9])
    return f"""<section class="band" id="venue-directory">{CSS}{FIND_CSS}<div class="wrap"><h2>Browse {e(city)} venues</h2>
<form action="{browse}" method="get" role="search" style="display:flex;gap:10px;max-width:560px;margin:16px 0 0"><input name="q" type="search" aria-label="Venue name" placeholder="Search by venue name" autocomplete="off" style="flex:1;min-width:0;height:50px;border:1px solid var(--line);border-radius:12px;padding:0 16px;font:inherit;font-size:16px;background:#fff;color:var(--ink)"><button class="btn" type="submit">Search</button></form>
<div class="vkinds" style="margin-bottom:24px">{kinds}</div>
<div class="vcs two">{"".join(card(d, root, href(d["id"], root)) for d in rows[:n])}</div>
<p style="margin:28px 0 0"><a class="btn ghost" style="border-color:var(--ink)" href="{browse}">See all {len(rows)} venues</a></p></div></section>"""
