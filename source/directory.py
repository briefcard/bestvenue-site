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
    """Close in kind, area, size and what they host. Only for a venue the API's own list (build.py, fetch_similar) doesn't have yet."""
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
.vi{position:relative}.vc h3{margin:11px 0 0;font-size:18px;line-height:1.25;letter-spacing:-.01em}.vc:hover h3{text-decoration:underline}.vc p{margin:2px 0 0;font-size:15px;color:var(--muted)}.vc p.cap{color:var(--ink);font-weight:600}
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

HEART = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.6 4.3 13a5 5 0 0 1 7-7.1l.7.7.7-.7a5 5 0 0 1 7 7.1z"/></svg>'
CLOSED = set()   # venues we can't send requests to right now (build.py, fetch_similar): no heart, and their button finds similar ones
def heart(vid, name, cls="hb", label=""):
    """Saves the venue in this browser (SAVE_JS). label: a button with words, for the venue's own page."""
    if vid in CLOSED: return ""
    return f'<button type="button" class="{cls}" data-save="{e(vid)}" data-name="{e(name)}" aria-pressed="false" aria-label="Save {e(name)}">{HEART}{f"<span>{label}</span>" if label else ""}</button>'

SAVE_CSS = """<style>
.hb{position:absolute;right:8px;top:8px;z-index:2;display:grid;place-items:center;width:44px;height:44px;padding:0;border:0;border-radius:50%;background:rgba(255,255,255,.94);box-shadow:0 2px 10px rgba(0,0,0,.18);cursor:pointer}
.hb svg,.hs svg{width:22px;height:22px;fill:none;stroke:var(--ink);stroke-width:2;stroke-linejoin:round}.hb:hover svg{fill:#dfeebf}
[data-save][aria-pressed=true] svg{fill:#e0344b;stroke:#e0344b}.hb:focus-visible,.hs:focus-visible{outline:3px solid var(--lime2);outline-offset:2px}
.cta2{display:flex;flex-wrap:wrap;gap:10px}.cta2 .btn{margin:0;min-height:50px}.hs{gap:8px}.lv{position:relative}
.sbar{position:fixed;left:0;right:0;bottom:0;z-index:31;background:#fff;border-top:1px solid var(--line);box-shadow:0 -10px 30px rgba(15,46,34,.12);padding-bottom:env(safe-area-inset-bottom,0px)}.sbar[hidden]{display:none}
.sbar .wrap{display:flex;align-items:center;gap:14px;min-height:72px}.sbar .l{display:flex;align-items:center;gap:12px;flex:1;min-width:0;color:inherit;text-decoration:none;font-weight:700;font-size:16px}
.sbar .th{display:flex}.sbar .th i{width:44px;height:44px;border-radius:10px;border:2px solid #fff;margin-left:-16px;background:var(--soft) center/cover}.sbar .th i:first-child{margin-left:0}
body.has-sbar .mcta{display:none}body.has-sbar footer.site{padding-bottom:110px}
</style>"""

SAVE_JS = r"""<script>(function(){var K='bv_saved',MAX=10,me=document.currentScript,B=me.dataset.b,S=me.dataset.s,mem=[];
__SEEN__
if(me.dataset.p)seen('view',me.dataset.p);
function get(){try{var a=JSON.parse(localStorage.getItem(K)||'[]');return (Array.isArray(a)?a:[]).filter(function(x){return x&&/^PR?-\d{1,6}$/.test(x.id)}).slice(0,MAX)}catch(e){return mem}}
function put(a){mem=a;try{localStorage.setItem(K,JSON.stringify(a))}catch(e){}draw();document.dispatchEvent(new Event('bv:saved'))}
function ev(n,p){try{if(typeof gtag==='function')gtag('event',n,p||{})}catch(e){}}
function shot(b){var i=(b.closest('.vi,.lv')||document).querySelector('.pic img,.lvp img,.vframe img');if(!i)return'';var u=(i.getAttribute('srcset')||i.getAttribute('src')||'').split(' ')[0];try{return u?new URL(u,location.href).pathname:''}catch(e){return''}}
var bar=document.createElement('div');bar.className='sbar';bar.hidden=true;bar.setAttribute('role','region');bar.setAttribute('aria-label','Saved venues');
bar.innerHTML='<div class="wrap"><a class="l"><span class="th"></span><span class="n" aria-live="polite"></span></a><a class="btn q">Get quotes</a></div>';document.body.appendChild(bar);
bar.querySelector('.l').href=B+'?saved=1';bar.querySelector('.q').href=S;bar.querySelector('.q').addEventListener('click',function(){ev('quotes_start',{saved:get().length})});
function draw(){var a=get(),on={};a.forEach(function(x){on[x.id]=1});
 document.querySelectorAll('[data-save]').forEach(function(b){var y=!!on[b.dataset.save];b.setAttribute('aria-pressed',String(y));b.setAttribute('aria-label',(y?'Remove ':'Save ')+b.dataset.name);var t=b.querySelector('span');if(t)t.textContent=y?'Saved':'Save'});
 bar.hidden=!a.length;document.body.classList.toggle('has-sbar',!!a.length);bar.querySelector('.n').textContent=a.length+' saved';
 var h=bar.querySelector('.th');h.textContent='';a.filter(function(x){return x.img}).slice(-3).forEach(function(x){var i=document.createElement('i');i.style.backgroundImage='url("'+String(x.img).replace(/["\\]/g,'')+'")';h.appendChild(i)})}
function add(b,fit){var a=get();if(a.length>=MAX){bar.querySelector('.n').textContent='You can save up to '+MAX;setTimeout(draw,2200);return}a.push({id:b.dataset.save,name:b.dataset.name,img:shot(b)});put(a);if(!fit){seen('like',b.dataset.save);ev('venue_save',{venue:b.dataset.name})}}
document.addEventListener('click',function(e){var b=e.target.closest('[data-save]');
 if(b){e.preventDefault();var a=get();if(a.some(function(x){return x.id===b.dataset.save})){put(a.filter(function(x){return x.id!==b.dataset.save}));seen('unlike',b.dataset.save)}else add(b);return}
 // "Check fit" saves the venue too, so the form shows it with the others
 var c=e.target.closest('a[data-venue-id]');if(c){seen('fit',c.dataset.venueId);var s=get(),h=document.querySelector('[data-save="'+c.dataset.venueId+'"]');if(h&&!s.some(function(x){return x.id===c.dataset.venueId}))add(h,1)}},true);
addEventListener('storage',function(e){if(e.key===K)draw()});addEventListener('pageshow',draw);draw()})();</script>"""

# Counts what a visitor does with a venue (the API's site_interest: view, like, unlike, fit), once per visit. A visit is a random id kept
# in this browser until 30 minutes pass without a page or a tap. Nothing is sent for our team or a signed-in venue. The form uses it too.
SEEN_JS = r"""function seen(k,v){try{if(!API||localStorage.getItem('bv_admin')||localStorage.getItem('bv_vauth'))return;var n=Date.now(),s=null;try{s=JSON.parse(localStorage.getItem('bv_visit')||'null')}catch(e){}
if(!s||!s.id||n-s.at>18e5)s={id:(window.crypto&&crypto.randomUUID)?crypto.randomUUID():n.toString(36)+'-'+Math.random().toString(36).slice(2)+Math.random().toString(36).slice(2)};s.at=n;localStorage.setItem('bv_visit',JSON.stringify(s));
var b=JSON.stringify({a:'seen',s:s.id,e:[[k,v]]});if(!(navigator.sendBeacon&&navigator.sendBeacon(API,b)))fetch(API,{method:'POST',body:b,keepalive:true,mode:'no-cors',headers:{'Content-Type':'text/plain'}}).catch(function(){})}catch(e){}}"""
def save_js(browse, start, api="", page=""):
    tag = f'<script data-b="{browse}" data-s="{start}"' + (f' data-p="{e(page)}"' if page else "") + ">"
    return SAVE_CSS + SAVE_JS.replace("<script>", tag, 1).replace("__SEEN__", "var API=" + json.dumps(api) + ";" + SEEN_JS)

def card(d, root, href, eager=False):
    """Photo first. The name under it is the credit, unless someone else took or published the photo."""
    p = d["photos"][0]; cap = cap_text(d)
    other = f'<span class="cr">Photo: {e(p["credit"])}</span>' if p["credit"] != d["name"] else ""
    return (f'<div class="vi" data-n="{e(d["name"].lower())}" data-k="{e(LABEL[d["kind"]])}" data-a="{d["area"]}" data-c="{top_cap(d)}" data-v="{e(d["id"])}"><a class="vc" href="{href}"><div class="pic">{PH.tag(p, root, "(max-width:560px) 100vw, 290px", eager)}{other}</div>'
            f'<h3>{e(d["name"])}</h3><p>{e(" · ".join(x for x in (d["neighborhood"] or "Miami", d["noun"][:1].upper() + d["noun"][1:]) if x))}</p>' + (f'<p class="cap">{e(cap)}</p>' if cap else "") + "</a>" + heart(d["id"], d["name"]) + "</div>")

def kinds_present(rows):
    have = [LABEL[d["kind"]] for d in rows]
    return [x for x in dict.fromkeys(l for _, l in KINDS) if x in have]

FIND_JS = r"""<script>(function(){
var g=document.getElementById('vlist'),A=[].slice.call(g.children),B=24,n=B,kind='',only=false,V=document.getElementById('vsv'),q=document.getElementById('vq'),s=document.getElementById('vs'),a=document.getElementById('va'),K=document.getElementById('vk'),M=document.getElementById('vm'),C=document.getElementById('vn'),N=document.getElementById('v0');
function flat(x){return x.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[\u2019']/g,'')}
A.forEach(function(c,i){c._i=i;c._t=flat(c.dataset.n)});
var u=new URLSearchParams(location.search);if(u.get('q'))q.value=u.get('q');if(u.get('kind'))kind=u.get('kind');if(u.get('guests'))s.value=[].slice.call(s.options).map(function(o){return o.value}).filter(function(v){return +v>=+u.get('guests')})[0]||'';if(u.get('area'))a.value=u.get('area');only=u.get('saved')==='1';
function kept(){try{return JSON.parse(localStorage.getItem('bv_saved')||'[]').map(function(x){return x.id})}catch(e){return[]}}
function draw(){var I=kept();if(!I.length)only=false;V.hidden=!I.length;V.querySelector('b').textContent=I.length;V.setAttribute('aria-pressed',String(only));
 var t=flat(q.value.trim()),w=+s.value||0,L=A.filter(function(c){var k=+c.dataset.c;return(!only||I.indexOf(c.dataset.v)>-1)&&(!t||c._t.indexOf(t)>-1)&&(!kind||c.dataset.k===kind)&&(!a.value||c.dataset.a===a.value)&&(!w||!k||k>=w)});
 // with a guest count, venues that publish enough capacity come first; the rest need checking
 L.sort(function(x,y){return w?(!!+y.dataset.c-!!+x.dataset.c)||x._i-y._i:x._i-y._i});
 A.forEach(function(c){c.hidden=true});L.forEach(function(c,i){c.hidden=i>=n;g.appendChild(c)});
 C.textContent=L.length+(L.length===1?' venue':' venues');M.hidden=L.length<=n;N.hidden=!!L.length;
 K.querySelectorAll('[data-k]').forEach(function(b){b.setAttribute('aria-pressed',String(b.dataset.k===kind))});}
function go(){n=B;draw();var p=new URLSearchParams();[['q',q.value.trim()],['kind',kind],['guests',s.value],['area',a.value],['saved',only?'1':'']].forEach(function(x){if(x[1])p.set(x[0],x[1])});try{history.replaceState(null,'',location.pathname+(p.toString()?'?'+p:''))}catch(e){}}
q.addEventListener('input',go);s.addEventListener('change',go);a.addEventListener('change',go);
K.addEventListener('click',function(ev){var b=ev.target.closest('button');if(!b)return;if(b===V){only=!only;return go()}kind=b.dataset.k===kind?'':b.dataset.k;go()});
M.querySelector('button').addEventListener('click',function(){var f=n;n+=B;draw();var c=g.children[f];if(c)c.querySelector('a').focus({preventScroll:true})});
N.querySelector('button').addEventListener('click',function(){q.value='';s.value='';a.value='';kind='';only=false;go()});document.addEventListener('bv:saved',draw);draw()})();</script>"""

def browse_page(rows, root, href, start, crumbs, city):
    """Every venue is a plain link in the page, so search engines and people without scripts get all of them."""
    kinds = "".join(f'<button type="button" data-k="{e(k)}" aria-pressed="false">{e(k)}</button>' for k in kinds_present(rows))
    sizes = "".join(f'<option value="{n}">{n:,} or more</option>' for n in (25, 50, 100, 200, 500))
    areas = "".join(f'<option value="{k}">{e(a)}</option>' for k, a in AREAS.items() if any(d["area"] == k for d in rows))
    cards = "".join(card(d, root, href(d["id"], root), i < 4) for i, d in enumerate(rows))
    return f"""<main>{CSS}{FIND_CSS}<section class="hero" style="padding-bottom:18px"><div class="wrap" style="display:block"><div class="crumbs">{crumbs}</div>
<h1>Browse {e(city)} event venues</h1>
<div class="vfind"><label for="vq">Venue name<input id="vq" type="search" placeholder="Any venue" autocomplete="off"></label><label for="vs">Guests<select id="vs"><option value="">Any size</option>{sizes}</select></label><label for="va">Area<select id="va"><option value="">Any area</option>{areas}</select></label></div>
<div class="vkinds" id="vk" role="group" aria-label="Kind of space"><button type="button" id="vsv" aria-pressed="false" hidden>Saved&nbsp;<b></b></button>{kinds}</div></div></section>
<section class="band" style="padding-top:20px"><div class="wrap"><p id="vn" aria-live="polite" style="font-weight:700;font-size:17px;margin:0 0 14px">{len(rows)} venues</p>
<div class="vcs" id="vlist">{cards}</div>
<div id="v0" hidden style="padding:30px 0"><b style="font-size:20px">No venues match.</b> <button type="button" class="btn ghost" style="margin-left:12px">Clear filters</button></div>
<div id="vm" hidden style="display:flex;justify-content:center;margin-top:34px"><button type="button" class="btn ghost" style="border-color:var(--ink)">Show more</button></div>
<style>#vm[hidden],#v0[hidden],.vi[hidden],#vsv[hidden]{{display:none!important}}</style></div></section></main>{FIND_JS}"""

def teaser(rows, root, href, browse, city, n=8, sub=""):
    """The homepage and city page section: search, kinds, the first venues and a way to all of them."""
    kinds = "".join(f'<a href="{browse}?kind={urllib.parse.quote(k)}">{e(k)}</a>' for k in kinds_present(rows)[:9])
    return f"""<section class="band" id="venue-directory">{CSS}{FIND_CSS}<div class="wrap"><h2>Browse {e(city)} venues</h2>
<form action="{browse}" method="get" role="search" style="display:flex;gap:10px;max-width:560px;margin:16px 0 0"><input name="q" type="search" aria-label="Venue name" placeholder="Search by venue name" autocomplete="off" style="flex:1;min-width:0;height:50px;border:1px solid var(--line);border-radius:12px;padding:0 16px;font:inherit;font-size:16px;background:#fff;color:var(--ink)"><button class="btn" type="submit">Search</button></form>
<div class="vkinds" style="margin-bottom:24px">{kinds}</div>
<div class="vcs two">{"".join(card(d, root, href(d["id"], root)) for d in rows[:n])}</div>
<p style="margin:28px 0 0"><a class="btn ghost" style="border-color:var(--ink)" href="{browse}">See all {len(rows)} venues</a></p></div></section>"""
