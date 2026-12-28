"""BestVenue.ai static site builder.

One config file per city in cities/. Run:
  python3 build.py            -> dist/     (clean URLs for the live site)
  python3 build.py --preview  -> preview/  (explicit index.html links, for artifact preview)
"""
import datetime, glob, html, json, os, re, shutil, sys, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photos as PH
import directory as VD

SITE = {"domain": "bestvenue.ai", "brand": "BestVenue.ai", "submit_url": os.environ.get("BV_SUBMIT_URL", ""), "submit_secret": os.environ.get("BV_SUBMIT_SECRET", ""),
        "build_token": os.environ.get("BV_BUILD_TOKEN", ""),   # reads the list pages' venues; private, never written to a page
        "turnstile_sitekey": os.environ.get("BV_TURNSTILE_SITEKEY", "0x4AAAAAAGgiAChAnvHiVD97"),
        "places_key": ""}   # no Google photos on our pages (Gomeh's rule); the venue's own or planners' photos only   # public browser key for Google's place photo, restricted to bestvenue.ai and Places API (New) only; empty = no Google photo   # public key; the secret goes in the API settings (TURNSTILE_SECRET)
# Google Ads (account 325-873-7990). The tag goes on every public page so the ad click is remembered;
# the lead conversion fires when a planner confirms her email: on the quiz's code screen, and again on /confirmed/ (Google Ads drops the
# repeat by transaction_id = the event key). See countLead in quiz.html and adsLead in event.html.
GADS_ID = "AW-17713342687"
GADS_TAG = f"""<script async src="https://www.googletagmanager.com/gtag/js?id={GADS_ID}"></script>
<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}gtag('js',new Date());gtag('config','{GADS_ID}');</script>
"""
GADS_LEAD = GADS_ID + "/LJyGCKLjo8cdEN_RsP5B"   # "BestVenue.ai - Planner request confirmed"; fired by event.html on /confirmed/ (enhanced conversions)
PREVIEW = "--preview" in sys.argv
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "preview" if PREVIEW else "dist")
HERE = os.path.dirname(os.path.abspath(__file__))
e = html.escape

BANDS = [
    ("$5k or less", "Studios, lofts and small gardens for a few hours. Basic sound; catering and bar options depend on the space."),
    ("$5k – $20k", "Dedicated event spaces with bar or catering partners, furniture and AV included, on-site staff."),
    ("$20k – $100k", "Full buyouts, full-service catering, professional sound and lighting, security and valet."),
    ("$100k – $500k", "Large warehouses or raw spaces with a full production build. Usually multi-day."),
    ("$500k+", "Brand activations and festival-scale builds, handled by our team end to end."),
]

FAQ_COMMON = [
    ("Is BestVenue.ai free for planners?", "Yes. Planners never pay us. BestVenue.ai is funded by the venues in our network."),
    ("How does the matching work?", "You answer a short set of questions about your event: type, guests, dates, budget range, style and must-haves. We compare that against the spaces in our network and send you a shortlist of the venues that fit best, each with a floor plan laid out for your event and catering options where available. Venues that want your event contact you directly within 3 business days."),
    ("Why not just ask ChatGPT or Claude?", "AI chat assistants are great for ideas, but they recommend the venues that are easiest to find online: the ones with big websites and lots of listings. BestVenue.ai researches spaces venue by venue, including galleries, cafés, studios, courtyards and rooftops that host events but don't advertise it. You get the popular venues and the niche, unexpected ones, matched to your guest count, layout and feel, with floor plans, and the venues that want your event contact you directly."),
    ("Do venues see my budget?", "Venues see your budget range, never an exact figure, so quotes are based on your event rather than on a number you shared."),
    ("Will I talk to the venues directly?", "Yes. Venues that want your event contact you directly, with your details already in hand. No inquiry forms."),
    ("Do you help with catering?", "Where a venue offers in-house catering or works with preferred caterers, we include those options with your matches. Some venues require their own catering; we tell you up front."),
    ("Can I ask for changes to the layouts?", "Yes. Reply with what you'd like changed and our team works with you and the venues on revised options."),
    ("Who handles permits, insurance and staffing?", "Each venue is responsible for its own permits, insurance and event operations. We match you with the right spaces."),
]

CSS = r""".lvs{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:14px}
.lv{border:1px solid var(--line);border-radius:14px;padding:16px;display:flex;flex-direction:column;justify-content:space-between;gap:12px;background:#fff}
.lv h3{margin:0;font-size:18px}.lv .sub{margin:4px 0 0;font-size:14px}.lv .cap{margin:8px 0 0;font-size:14px;font-weight:600}.lv .cap.muted{color:var(--muted);font-weight:400}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}.chips span{font-size:12px;padding:3px 9px;border-radius:999px;background:var(--soft);color:var(--ink)}
.lv .btn.sec{align-self:flex-start;background:#fff;color:var(--ink);border:1px solid var(--ink);height:40px;padding:0 16px;font-size:14px}
.lv .claim{display:block;margin-top:8px;font-size:13px;color:inherit;opacity:.7}
.lv .rt{margin:8px 0 0;font-size:14px}.lv .rt b{font-weight:700}.lv .rt span{white-space:nowrap}.lv .rt em{font-style:normal;color:var(--muted)}
.lv blockquote{margin:10px 0 0;padding:0 0 0 10px;border-left:3px solid var(--line);font-size:14px}.lv blockquote footer{margin-top:4px;font-size:12px;color:var(--muted)}
.lv .ph{display:flex;gap:6px;margin-top:10px}.lv .ph img{width:72px;height:54px;object-fit:cover;border-radius:6px}
.vpage .vrt{display:inline-block;margin:8px 0 4px;font-size:16px;color:inherit;text-decoration:none}.vpage .vrt span{white-space:nowrap}.vpage .vrt:hover{text-decoration:underline}.vpage .vrt .sep{font-style:normal}@media(max-width:640px){.vpage .vrt span{display:block}.vpage .vrt .sep{display:none}}
.vpage .rt2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:12px}.vpage .rbox{border:1px solid var(--line);border-radius:14px;padding:16px}.vpage .rbox .big{font-size:28px;font-weight:700}.vpage .rbox p{margin:4px 0 0;font-size:14px}.vpage .rbox .q{display:flex;justify-content:space-between;gap:8px;font-size:14px;margin-top:6px}
.vpage .rev{border-top:1px solid var(--line);padding:14px 0}.vpage .rev p{margin:6px 0 0}.vpage .rev .who{font-size:13px;color:var(--muted)}.vpage .pics{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:8px;margin-top:12px}.vpage .pics img{width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:10px}
@media(max-width:640px){.vpage .rt2{grid-template-columns:1fr}}
.vpage>.vsec{padding:25px 0 0;margin:0}.vpage>.vsec.vband{padding:25px 0;margin-top:25px;background:var(--soft)}.vpage>.vsec.vlast{padding-bottom:25px}
.vpage .vstack{display:flex;flex-direction:column;gap:25px;padding-bottom:0}.vpage .vstack>*{margin:0}.vpage .vstack h2{margin:0 0 12px}.vpage .crumbs{margin:0}
.vpage .vtitle{margin:0}.vpage .vframe{margin:0}.vpage .vtop{background:linear-gradient(180deg,#f3f6ec,transparent)}
.vpage .fitlist{margin:0 0 12px}.vpage .sub{margin:0}.vpage .vtitle .lede{margin:8px 0 0}.vpage .vcta .sub{margin-top:10px!important}
.fdisc{display:block;margin-top:10px;font-size:12px;opacity:.7;max-width:900px}
.legalpage{padding:28px 0 48px}.legalpage h1{margin:0 0 6px}.legalpage h2{margin:28px 0 8px;font-size:22px}.legalpage p,.legalpage li{line-height:1.6}.legalpage ul{padding-left:20px}
.vhero{padding:18px 0 6px}.vfacts{display:flex;flex-wrap:wrap;gap:12px 40px;padding:18px 0;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}.vfacts span{display:block;font-size:13px;color:var(--muted)}.vfacts b{font-size:20px}.vframe{position:relative;margin:12px 0 0;border-radius:20px;overflow:hidden;background:var(--soft)}
.vframe .track{display:flex;overflow-x:auto;scroll-snap-type:x mandatory;scrollbar-width:none;scroll-behavior:smooth}.vframe .track::-webkit-scrollbar{display:none}
.vframe .slide{flex:0 0 100%;margin:0;scroll-snap-align:start;position:relative}.vframe img{display:block;width:100%;aspect-ratio:21/9;object-fit:cover}
.cbtn{position:absolute;top:50%;transform:translateY(-50%);width:44px;height:44px;border-radius:50%;border:0;background:rgba(255,255,255,.92);box-shadow:0 2px 12px rgba(0,0,0,.18);font-size:22px;line-height:1;color:var(--ink);cursor:pointer;opacity:0;transition:opacity .2s}
.vframe:hover .cbtn,.cbtn:focus-visible{opacity:1}.cprev{left:16px}.cnext{right:16px}@media(hover:none){.cbtn{display:none}}
.vcount{position:absolute;right:14px;bottom:14px;background:rgba(15,46,34,.72);color:#fff;font-size:12px;padding:4px 10px;border-radius:999px}
.vcredit{position:absolute;right:12px;bottom:10px;background:rgba(0,0,0,.5);color:#fff;font-size:11px;padding:3px 8px;border-radius:6px}.vcredit a{color:inherit}.vcredit .gm{font-family:Roboto,Arial,sans-serif;font-weight:500}
.vtitle{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;flex-wrap:wrap;margin-top:22px}.vtitle h1{margin:0}.vtitle .lede{margin:8px 0 0;max-width:640px}.vcta{max-width:340px}.vcta .sub{margin-top:10px!important}
.hero .vtitle{margin-top:6px}
@media(max-width:700px){.vframe{border-radius:14px}.vframe img{aspect-ratio:4/3}.vtitle{display:block}.vcta{margin-top:16px}}
.fitlist{padding-left:18px;margin:8px 0 12px}.fitlist li{margin:6px 0}
.rel{display:flex;flex-wrap:wrap;gap:10px}.rel a{padding:9px 14px;border:1px solid var(--line);border-radius:999px;background:#fff;color:var(--ink);text-decoration:none;font-weight:600;font-size:15px}.rel a:hover{border-color:var(--ink)}


/* ---- homepage animations ---- */
.race{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:6px 0 18px}
.race .pn{border:1px solid var(--line);border-radius:16px;background:#fff;padding:18px 20px;min-height:340px;position:relative;overflow:hidden}
.race .pn.us{border:2px solid var(--accent2);box-shadow:var(--shadow)}
.race .lbl{font-size:13px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:var(--muted);margin:0 0 12px}
.race .us .lbl{color:var(--accent)}
.bub{max-width:88%;padding:10px 14px;border-radius:14px;margin:0 0 10px;font-size:15px;opacity:0;transform:translateY(8px);transition:.45s}
.bub.me{margin-left:auto;background:var(--accent);color:#fff;border-bottom-right-radius:4px}
.bub.ai{background:var(--soft);border-bottom-left-radius:4px}
.bub.on{opacity:1;transform:none}
.bub .nm{display:flex;justify-content:space-between;gap:8px;padding:6px 0;border-top:1px dashed var(--line);font-size:14px}
.bub .nm:first-child{border-top:0}.bub .nm s{color:#b45309;text-decoration:none;font-size:12px;white-space:nowrap}
.race .note{margin:14px 0 0;font-size:14px;color:var(--muted);opacity:0;transition:.5s}.race .note.on{opacity:1}
.pool5{display:grid;grid-template-columns:repeat(6,1fr);gap:6px}
.pool5 .t{position:relative;border-radius:8px;overflow:hidden;aspect-ratio:10/7;transition:opacity .5s,transform .5s,filter .5s,box-shadow .4s}
.pool5 .t svg{width:100%;height:100%;display:block}
.pool5 .t.out{opacity:.12;filter:grayscale(1);transform:scale(.92)}
.pool5 .t.win{box-shadow:0 0 0 3px var(--accent2);transform:scale(1.04);z-index:1}
.pool5 .t b{position:absolute;right:4px;bottom:4px;background:var(--accent);color:#fff;font-size:11px;padding:1px 6px;border-radius:999px;opacity:0;transition:.4s}
.pool5 .t.win b{opacity:1}
.fbar{display:flex;gap:6px;flex-wrap:wrap;margin:12px 0 0;min-height:30px}
.fbar span{font-size:13px;padding:4px 10px;border-radius:999px;background:var(--soft);color:var(--muted);opacity:0;transform:translateY(6px);transition:.4s}
.fbar span.on{opacity:1;transform:none;background:#eef5dc;color:var(--accent)}
.gem{margin-top:10px;font-size:14px;color:var(--green);font-weight:600;opacity:0;transition:.5s}.gem.on{opacity:1}
.replay{background:none;border:0;color:var(--accent);font-weight:600;cursor:pointer;padding:0;font-size:14px}
.tour{display:grid;grid-template-columns:5fr 6fr;gap:26px;align-items:stretch}
.tour .gets{display:grid;gap:10px}
.tour .get{cursor:pointer;border-radius:14px;padding:14px 16px;border:1px solid transparent;transition:.3s;opacity:.55}
.tour .get.on{opacity:1;border-color:var(--line);background:#fff;box-shadow:var(--shadow)}
.tour .get .pr{height:3px;background:var(--line);border-radius:3px;margin-top:10px;overflow:hidden;display:none}
.tour .get.on .pr{display:block}.tour .get .pr i{display:block;height:100%;width:0;background:var(--accent2)}
.tour .get.on .pr i{animation:prog var(--dur,4200ms) linear forwards}
@keyframes prog{to{width:100%}}
.scn{position:relative;border-radius:18px;background:var(--soft);min-height:380px;overflow:hidden;border:1px solid var(--line)}
.scn>div{position:absolute;inset:0;padding:22px;opacity:0;transition:opacity .5s;display:flex;flex-direction:column;justify-content:center;gap:10px}
.scn>div.on{opacity:1}
.scn .vrow{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.scn .vk{background:#fff;border-radius:12px;overflow:hidden;border:1px solid var(--line);transition:.5s}
.scn .vk svg{display:block;width:100%;aspect-ratio:10/7}.scn .vk p{margin:0;padding:8px 10px;font-size:13px}
.scn .vk.dim{opacity:.3;transform:scale(.95)}.scn .vk.top{box-shadow:0 0 0 3px var(--accent2);transform:translateY(-4px)}
.scn .tag{align-self:flex-start;font-size:13px;font-weight:600;padding:5px 11px;border-radius:999px;background:#eef5dc;color:#2f6418;opacity:0;transition:.4s}.scn .tag.on{opacity:1}
.scn img{width:100%;border-radius:12px;clip-path:inset(0 100% 0 0);transition:clip-path 2.2s ease}
.scn .on img.on{clip-path:inset(0 0 0 0)}
.scn .card2{background:#fff;border-radius:14px;padding:16px 18px;border:1px solid var(--line)}
.scn .ln{padding:8px 0;border-top:1px solid var(--line);font-size:15px;opacity:0;transform:translateX(-8px);transition:.4s}.scn .ln:first-of-type{border-top:0}
.scn .ln.on{opacity:1;transform:none}
.scn .smp{z-index:2;position:absolute;top:12px;right:14px;font-size:11px;color:var(--muted);background:#fff;border-radius:999px;padding:2px 8px;border:1px solid var(--line)}
@media(max-width:860px){.tour{grid-template-columns:1fr}.scn{min-height:330px}}
@media(max-width:760px){.race{grid-template-columns:1fr}.pool5{grid-template-columns:repeat(5,1fr)}}

.vs{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:6px}
.vs>div{border:1px solid var(--line);border-radius:16px;padding:22px 24px;background:#fff}
.vs>div.us{border:2px solid var(--accent2);box-shadow:var(--shadow)}
.vs h3{margin:0 0 12px;font-size:18px}.vs ul{margin:0;padding-left:20px}.vs li{margin:8px 0}
.vs>div:not(.us) li{color:var(--muted)}
@media(max-width:760px){.vs{grid-template-columns:1fr}}
:root{color-scheme:light;--bg:#fff;--ink:#0f2e22;--muted:#4e6357;--accent:#3c7a1e;--accent2:#b8e62e;--lime:#b8e62e;--lime2:#c6f432;--green:#3c7a1e;--soft:#f3f6ec;--line:#dde5d6;--shadow:0 12px 32px rgba(15,46,34,.10)}
*{box-sizing:border-box;min-width:0}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font:16.5px/1.6 "Hanken Grotesk",system-ui,-apple-system,Segoe UI,sans-serif;overflow-x:clip}
a{color:var(--accent)}
.wrap{max-width:1200px;margin:0 auto;padding:0 max(4.5vw,18px)}
header.top{position:sticky;top:0;z-index:20;background:rgba(255,255,255,.94);backdrop-filter:saturate(1.4) blur(8px);border-bottom:1px solid var(--line)}
header.top .wrap{display:flex;align-items:center;gap:22px;min-height:68px}
.logo{display:inline-flex;align-items:center;font-weight:800;font-size:20px;color:var(--ink);text-decoration:none;letter-spacing:-.03em;margin-right:auto}.logo span{color:var(--accent)}footer.site .logo{color:#fff}footer.site .logo span{color:var(--lime2)}.bvm{width:1.45em;height:1.45em;vertical-align:-.36em;margin-right:.32em;display:inline-block;flex:none}
.navm{display:none;color:var(--ink);text-decoration:none;font-weight:600;font-size:15px;padding:10px 0}.navlinks{display:flex;gap:22px}.navlinks a{color:var(--ink);text-decoration:none;font-weight:600;font-size:15px}
.btn{display:inline-flex;align-items:center;justify-content:center;min-height:46px;padding:11px 20px;border-radius:10px;background:var(--lime);color:var(--ink);font-weight:700;text-decoration:none;border:0;font:inherit;font-weight:700;cursor:pointer}
.btn:hover{background:var(--lime2)}.btn.green{background:var(--green)}.btn.ghost{background:#fff;color:var(--ink);border:1.5px solid var(--line)}
.btn:focus-visible,a:focus-visible,select:focus-visible,input:focus-visible{outline:3px solid #c6f432;outline-offset:2px}
.crumbs{font-size:14px;color:var(--muted);margin-bottom:10px}.crumbs a{color:var(--muted);text-decoration:none}
.hero{padding:clamp(32px,5vw,72px) 0 clamp(36px,5vw,64px);background:linear-gradient(180deg,#eef5dc 0%,#fff 100%)}
.hero .wrap{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,.9fr);gap:clamp(24px,4vw,56px);align-items:center}
h1{font-size:clamp(34px,5vw,56px);line-height:1.05;letter-spacing:-.03em;margin:0 0 14px;text-wrap:balance}
h1 em{font-style:normal;color:var(--accent)}
h2{font-size:clamp(26px,3vw,36px);line-height:1.12;letter-spacing:-.02em;margin:0 0 8px}
h3{font-size:17px;margin:0 0 4px}
.lede{font-size:18px;color:var(--muted);max-width:54ch;margin:0 0 24px}
.sub{color:var(--muted);margin:0 0 26px;max-width:60ch}
.search{display:grid;grid-template-columns:1.3fr .8fr .9fr auto;gap:0;background:#fff;border:1px solid var(--line);border-radius:16px;box-shadow:var(--shadow);padding:8px}
.search label{display:block;padding:8px 14px;border-right:1px solid var(--line)}
.search label:nth-child(3){border-right:0}
.search span{display:block;font-size:12px;font-weight:700;text-transform:none;color:var(--muted)}
.search select,.search input{width:100%;border:0;background:transparent;font:inherit;font-size:16px;font-weight:600;color:var(--ink);padding:2px 0;outline:none;appearance:none}
.when{position:relative;padding:8px 14px}
.when .lbl{display:block;font-size:12px;font-weight:700;color:var(--muted)}
.dpbtn{display:block;width:100%;text-align:left;border:0;background:transparent;font:inherit;font-size:16px;font-weight:600;color:#93a396;padding:2px 0;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dpbtn.set{color:var(--ink)}
.dp{position:absolute;z-index:40;top:calc(100% + 10px);left:0;width:300px;background:#fff;border:1px solid var(--line);border-radius:16px;box-shadow:0 18px 44px rgba(15,46,34,.18);padding:14px}
.dph{display:flex;align-items:center;justify-content:space-between;margin-bottom:8px}.dph b{font-size:15px}
.dph button{width:36px;height:36px;border-radius:10px;border:1px solid var(--line);background:#fff;font-size:20px;line-height:1;color:var(--ink);cursor:pointer}
.dph button:disabled{opacity:.3;cursor:default}
.dpw,.dpg{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:2px;text-align:center}
.dpw span{font-size:12px;font-weight:700;color:var(--muted);padding:4px 0}
.dpg button{height:38px;border:0;border-radius:10px;background:transparent;font:inherit;font-size:14px;font-weight:600;color:var(--ink);cursor:pointer}
.dpg button:hover:not(:disabled){background:#eef5dc}.dpg button.today{box-shadow:inset 0 0 0 1.5px #c6f432}
.dpg button.sel{background:var(--accent);color:#fff}.dpg button:disabled{color:#c2cdbf;cursor:default}
.dpf{display:flex;justify-content:space-between;margin-top:10px;border-top:1px solid var(--line);padding-top:10px}
.dpf button{border:0;background:none;font:inherit;font-size:14px;font-weight:700;color:var(--accent);cursor:pointer;padding:6px 4px}
.search .btn{min-height:56px;padding:0 26px;border-radius:12px}
.popular{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px;font-size:14px;color:var(--muted);align-items:center}
.popular a{padding:6px 12px;border-radius:99px;background:#fff;border:1px solid var(--line);color:var(--ink);text-decoration:none;font-weight:600}
.collage{display:grid;grid-template-columns:1fr 1fr;grid-template-rows:auto auto;gap:14px}
.listing{background:#fff;border-radius:16px;overflow:hidden;box-shadow:var(--shadow)}
.listing.big{grid-row:span 2;display:flex;flex-direction:column}
.listing svg{display:block;width:100%;height:auto;aspect-ratio:4/3}
.listing.big svg{flex:1 1 auto;aspect-ratio:auto;min-height:200px}
.listing div{padding:10px 12px 12px;font-size:14px;color:var(--muted)}.listing b{display:block;color:var(--ink);font-size:15px}
.check{display:inline-block;margin-top:6px;font-size:12px;font-weight:700;color:var(--green)}
section.band{padding:clamp(40px,6vw,80px) 0}
section.alt{background:var(--soft)}
.cats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-top:22px}
.cat{display:flex;flex-direction:column;gap:10px;align-items:flex-start;padding:16px;border:1px solid var(--line);border-radius:14px;background:#fff;text-decoration:none;color:var(--ink);font-weight:700;font-size:15px;line-height:1.3;transition:border-color .2s,box-shadow .2s}
.cat:hover{border-color:#c6f432;box-shadow:var(--shadow)}
.cat svg{width:28px;height:28px;stroke:var(--accent);fill:none;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.getwrap{display:grid;grid-template-columns:minmax(0,.85fr) minmax(0,1.15fr);gap:clamp(20px,4vw,48px);align-items:center;margin-top:24px}
.gets{display:grid;gap:14px}
.get{display:flex;gap:14px;align-items:flex-start;padding:16px 18px;border:1px solid var(--line);border-radius:14px;background:#fff}
.get svg{flex:none;width:34px;height:34px;padding:6px;border-radius:10px;background:#eef5dc;stroke:var(--accent);fill:none;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.get p{margin:0;color:var(--muted);font-size:15px}
.sample{margin:0;background:#fff;border:1px solid var(--line);border-radius:18px;padding:14px;box-shadow:var(--shadow)}
.sample img{display:block;width:100%;height:auto;border-radius:8px}
.sample figcaption{font-size:13px;color:var(--muted);margin-top:8px;text-align:center}
.steps{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:22px;margin-top:24px}
.vals{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin:26px 0 8px}.val{padding:18px;border:1px solid var(--line);border-radius:16px;background:#fff}.val i{display:grid;place-items:center;width:30px;height:30px;border-radius:9px;background:#eef5dc;color:#2f6418;font-style:normal;font-weight:800;margin-bottom:10px}.val{display:flex;align-items:center;gap:12px}.val i{margin:0;flex:none}.val h3{font-size:17px;margin:0}.val p{margin:0;color:var(--muted);font-size:15px}
.step{background:#fff;border:1px solid var(--line);border-radius:16px;padding:22px}
.step i{display:inline-grid;place-items:center;width:34px;height:34px;border-radius:10px;background:#eef5dc;color:var(--accent);font-style:normal;font-weight:800;margin-bottom:12px}
.step p{margin:0;color:var(--muted);font-size:15.5px}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,260px),1fr));gap:16px;margin-top:24px}
.tile{position:relative;border-radius:16px;overflow:hidden;background:#fff;border:1px solid var(--line)}
.tile .img{aspect-ratio:16/9;overflow:hidden}.tile .img svg{width:100%;height:100%;display:block}
.tile .body{padding:14px 16px 16px}.tile p{margin:0;color:var(--muted);font-size:15px}
.tile .for{display:block;margin-top:8px;font-size:14px}.tile .for b{color:var(--green)}
.citycard{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);border-radius:18px;overflow:hidden;border:1px solid var(--line);text-decoration:none;color:var(--ink);background:#fff;max-width:760px}
.citycard .img svg{width:100%;height:100%;display:block}
.citycard .body{padding:26px}.citycard .live{display:inline-block;font-size:12px;font-weight:800;color:#fff;background:var(--green);padding:3px 10px;border-radius:99px;margin-bottom:10px}
.venues{background:var(--ink);color:#fff}.venues .btn{background:var(--lime);color:var(--ink)}.venues .btn:hover{background:var(--lime2)}.venues .sub{color:#d9ef9a}.venues h2{color:#fff}
.bandrows{margin-top:18px;border-top:1px solid var(--line)}
.bandrow{display:grid;grid-template-columns:170px minmax(0,1fr);gap:16px;padding:14px 0;border-bottom:1px solid var(--line)}
.bandrow b{white-space:nowrap}.bandrow span{color:var(--muted)}
details{border-bottom:1px solid var(--line);padding:16px 0}
summary{font-weight:700;cursor:pointer;list-style:none;display:flex;justify-content:space-between;gap:16px}
summary::after{content:"+";color:var(--accent);font-size:22px;line-height:1}details[open] summary::after{content:"–"}
details p{color:var(--muted);margin:8px 0 0;max-width:70ch}
footer.site{background:var(--ink);color:#bfd3c4;padding:40px 0 56px;font-size:14px}
footer.site .logo{color:#fff;display:inline-block;margin-bottom:10px}
.vcards{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr));gap:18px;margin-top:24px}
.vcard{display:block;border-radius:16px;overflow:hidden;border:1px solid var(--line);background:#fff;text-decoration:none;color:var(--ink);transition:box-shadow .2s}
.vcard:hover{box-shadow:var(--shadow)}
.vcard .ph{aspect-ratio:4/3;overflow:hidden}.vcard .ph svg,.vcard .ph img{width:100%;height:100%;object-fit:cover;display:block}
.vcard .body{padding:14px 16px 16px}.vcard p{margin:2px 0 0;color:var(--muted);font-size:14.5px}
.badge{display:inline-block;font-size:12px;font-weight:800;padding:3px 10px;border-radius:99px;background:#fef3c7;color:#92400e;margin-bottom:8px}
.gallery{display:grid;grid-template-columns:2fr 1fr 1fr;grid-template-rows:1fr 1fr;gap:10px;border-radius:18px;overflow:hidden;height:clamp(260px,42vw,460px)}
.gallery>*{overflow:hidden;background:#eef5dc}.gallery>*:first-child{grid-row:span 2}
.gallery svg,.gallery img{width:100%;height:100%;object-fit:cover;display:block}
.vhead{display:flex;justify-content:space-between;align-items:flex-end;gap:20px;flex-wrap:wrap;margin:18px 0 22px}
.vlayout{display:grid;grid-template-columns:minmax(0,1.6fr) minmax(0,1fr);gap:clamp(20px,4vw,48px);align-items:start}
.facts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:18px 0}
.fact{border:1px solid var(--line);border-radius:14px;padding:14px}.fact b{display:block;font-size:22px}.fact span{font-size:13px;color:var(--muted)}
.amen{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0 0;padding:0;list-style:none}.amen li{padding:6px 12px;border-radius:99px;background:var(--soft);font-size:14px;font-weight:600}
.book{position:sticky;top:88px;border:1px solid var(--line);border-radius:18px;padding:22px;box-shadow:var(--shadow);background:#fff}
.book .btn{width:100%}
.loc{border:1px solid var(--line);border-radius:16px;padding:18px;margin-top:14px}
.areas{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}.areas span{padding:5px 10px;border-radius:99px;font-size:13px;background:var(--soft);color:var(--muted)}.areas span.on{background:var(--accent);color:#fff;font-weight:700}
.plans{display:grid;gap:18px;margin-top:18px}
.plan{margin:0;border:1px solid var(--line);border-radius:16px;overflow:hidden;background:#fff}.plan img{display:block;width:100%;height:auto}
.plan .cap{display:flex;justify-content:space-between;gap:10px;padding:12px 16px;font-size:14px;flex-wrap:wrap}
@media(max-width:860px){.vlayout{grid-template-columns:minmax(0,1fr)}.book{position:static}.gallery{grid-template-columns:1fr 1fr;grid-template-rows:2fr 1fr;height:auto}.gallery>*:first-child{grid-column:span 2;grid-row:auto;aspect-ratio:16/10}.gallery>*:nth-child(n+4){display:none}.gallery>*{aspect-ratio:4/3}.facts{grid-template-columns:repeat(3,minmax(0,1fr))}}
.mcta{display:none}
@media(max-width:980px){.cats{grid-template-columns:repeat(4,minmax(0,1fr))}.hero .wrap{grid-template-columns:minmax(0,1fr)}.collage{max-width:560px}}
@media(max-width:760px){.getwrap{grid-template-columns:minmax(0,1fr)}.navlinks{display:none}.navm{display:block}header.top .wrap{gap:14px}header.top .btn{white-space:nowrap;padding:9px 14px;min-height:42px}.search{grid-template-columns:1fr 1fr}.search label{border-right:0;border-bottom:1px solid var(--line)}.search label:first-child{grid-column:span 2}.search .btn{grid-column:span 2;margin-top:6px}.when{position:static}.search{position:relative}.dp{left:8px;right:8px;width:auto}
 .steps{grid-template-columns:minmax(0,1fr)}.vals{grid-template-columns:minmax(0,1fr)}.citycard{grid-template-columns:minmax(0,1fr)}.bandrow{grid-template-columns:minmax(0,1fr);gap:2px}
 .cats{grid-template-columns:repeat(2,minmax(0,1fr))}.collage .listing:nth-child(3){display:none}.collage{grid-template-columns:1fr 1fr}.listing.big{grid-row:auto}.listing.big svg{aspect-ratio:4/3}
 .mcta{display:block;position:fixed;left:12px;right:12px;bottom:12px;z-index:30}.mcta .btn{width:100%;min-height:54px;box-shadow:var(--shadow)}body.has-mcta footer.site{padding-bottom:96px}}

.hero.dark{background:#0f2e22 url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='48' height='60'%3E%3Cpath d='M0 30A24 24 0 0 1 48 30M-24 60A24 24 0 0 1 24 60M24 60A24 24 0 0 1 72 60' fill='none' stroke='%23f3f6ec' stroke-opacity='.09' stroke-width='1.2'/%3E%3C/svg%3E");color:#f3f6ec}
.hero.dark h1{color:#fff}.hero.dark h1 em{color:var(--lime2)}.hero.dark .lede{color:#bfd3c4}.hero.dark .crumbs,.hero.dark .crumbs a{color:#bfd3c4}
.hero.dark .popular{color:#bfd3c4}.hero.dark .popular a{background:rgba(243,246,236,.1);border-color:rgba(243,246,236,.2);color:#f3f6ec}
.hh{position:relative;width:118%;max-width:620px;aspect-ratio:620/600;margin:0 -18% 0 0}
.hh-mark{position:absolute;left:6.45%;top:0;width:87.1%;height:90%}
.hh-ph{position:absolute;inset:0;clip-path:url(#hhDomes);background:#1b3f31}
.hh-ph img{position:absolute;left:6.5%;top:7.3%;width:87%;height:34.6%;object-fit:cover;object-position:center 55%;opacity:0;transform:scale(1);transition:opacity 1s ease,transform 4.5s ease-out}
.hh-ph img.on{opacity:1;transform:scale(1.06)}
.hh-ov{position:absolute;inset:0;width:100%;height:100%}
.hh-brief{position:absolute;left:0;top:60%;width:270px;max-width:46%;padding:14px 16px;border-radius:18px;background:rgba(15,46,34,.9);color:#f3f6ec;box-shadow:0 12px 30px rgba(0,0,0,.25)}
.hh-brief small{display:block;font-size:12px;font-weight:700;letter-spacing:1.8px;color:var(--lime2);margin-bottom:6px}
.hh-st{position:relative}.hh-st>div{position:absolute;inset:0;opacity:0;transform:translateY(10px);transition:opacity .5s,transform .5s}.hh-st>div.on{opacity:1;transform:none}
.hh-brief .hh-st{height:66px}.hh-brief b{display:block;font-size:22px;font-weight:800;letter-spacing:-.03em;line-height:1.15;margin-bottom:4px}.hh-brief span{display:block;font-size:14px;line-height:1.35}
.hh-card{position:absolute;left:57%;top:58%;width:264px;max-width:46%;min-width:210px;height:140px;border-radius:20px;background:#fff;color:#0f2e22;box-shadow:0 18px 40px rgba(0,0,0,.28);overflow:hidden}
.hh-card .hh-st{height:100%}.hh-card .hh-st>div{padding:14px 18px;display:flex;flex-direction:column;gap:2px}
.hh-card .sc{display:flex;align-items:center;gap:8px;font-size:26px;font-weight:800;letter-spacing:-.03em;line-height:1.2}.hh-card .sc svg{width:22px;height:22px}.hh-card .sc small{font-size:12px;letter-spacing:1.4px;color:var(--accent)}
.hh-card .nm{font-weight:700;font-size:17px;line-height:1.3}.hh-card .ar{font-size:14px;color:var(--muted)}.hh-card .why{font-size:14px;font-weight:700;color:var(--accent)}
.hh-th{position:absolute;left:0;top:92%;display:flex;gap:12px;flex-wrap:wrap}
.hh-th button{display:flex;align-items:center;gap:6px;border:0;background:none;padding:0;cursor:pointer;color:#f3f6ec;font:inherit;font-weight:700;font-size:14px}
.hh-th i{width:40px;height:40px;border-radius:50%;overflow:hidden;border:3px solid rgba(243,246,236,.35);display:block}.hh-th img{width:100%;height:100%;object-fit:cover;display:block}
.hh-th button.on i{border-color:var(--lime2)}.hh-th span{opacity:.55}.hh-th button.on span{opacity:1}
@media(max-width:1240px){.hh{width:100%;margin:0 auto}.hh-th span{display:none}.hh-brief span{font-size:13px}.hh-brief b{font-size:19px}}
@media(max-width:560px){.hh{margin-top:56px;margin-bottom:60px}.hh-th{top:auto;bottom:-58px}.hh-brief{top:-11%;left:0;max-width:62%;padding:10px 12px}.hh-brief b{font-size:17px}.hh-brief span{font-size:12px}.hh-brief .hh-st{height:52px}.hh-card{min-width:0;width:62%;max-width:none;left:auto;right:0;top:60%;height:126px}.hh-th{gap:8px}}
@media(prefers-reduced-motion:reduce){.hh *{transition:none!important}}
"""

ART = {  # venue-type illustrations (stand-ins until real partner photos)
 "warehouse": '<rect width="100" height="70" fill="#e8eee0"/><path d="M10 70 L10 40 L30 28 L30 40 L50 28 L50 40 L70 28 L70 40 L90 28 L90 70Z" fill="#0f2e22"/><rect x="22" y="50" width="14" height="20" fill="#b8e62e"/><rect x="44" y="48" width="34" height="8" fill="#d9ef9a"/>',
 "rooftop": '<rect width="100" height="70" fill="#e6efd2"/><circle cx="62" cy="24" r="9" fill="#fbbf24"/><rect x="8" y="30" width="12" height="40" fill="#4e6357"/><rect x="24" y="18" width="14" height="52" fill="#0f2e22"/><rect x="74" y="26" width="16" height="44" fill="#4e6357"/><rect x="0" y="56" width="100" height="2" fill="#0f2e22"/>',
 "garden": '<rect width="100" height="70" fill="#e8f1dc"/><path d="M5 20 Q50 34 95 20" stroke="#0f2e22" fill="none"/><circle cx="20" cy="25" r="1.6" fill="#fbbf24"/><circle cx="40" cy="28" r="1.6" fill="#fbbf24"/><circle cx="60" cy="28" r="1.6" fill="#fbbf24"/><circle cx="80" cy="25" r="1.6" fill="#fbbf24"/><circle cx="16" cy="46" r="14" fill="#3c7a1e"/><circle cx="84" cy="44" r="16" fill="#0c7f58"/><rect x="38" y="54" width="24" height="3" fill="#0f2e22"/>',
 "water": '<rect width="100" height="70" fill="#dcecf6"/><circle cx="74" cy="22" r="9" fill="#fbbf24"/><path d="M0 50 Q12 46 25 50 T50 50 T75 50 T100 50 L100 70 L0 70Z" fill="#4f7cc4"/><rect x="8" y="44" width="46" height="4" fill="#0f2e22"/>',
 "gallery": '<rect width="100" height="70" fill="#f5f7f1"/><rect x="12" y="20" width="22" height="16" fill="#b8e62e"/><rect x="42" y="16" width="16" height="22" fill="#0f2e22"/><rect x="66" y="22" width="22" height="14" fill="#3c7a1e"/><rect x="0" y="60" width="100" height="10" fill="#dde5d6"/>',
 "hall": '<rect width="100" height="70" fill="#eef2e6"/><path d="M10 70 L10 34 L50 16 L90 34 L90 70Z" fill="#0f2e22"/><rect x="22" y="40" width="6" height="30" fill="#e8eee0"/><rect x="38" y="40" width="6" height="30" fill="#e8eee0"/><rect x="54" y="40" width="6" height="30" fill="#e8eee0"/><rect x="70" y="40" width="6" height="30" fill="#e8eee0"/><rect x="10" y="34" width="80" height="4" fill="#b8e62e"/>',
 "city": '<rect width="100" height="70" fill="#e6efd2"/><circle cx="78" cy="18" r="8" fill="#fbbf24"/><rect x="6" y="30" width="10" height="30" fill="#4e6357"/><rect x="18" y="18" width="12" height="42" fill="#0f2e22"/><rect x="32" y="26" width="10" height="34" fill="#b8e62e"/><rect x="44" y="12" width="12" height="48" fill="#0f2e22"/><rect x="58" y="28" width="10" height="32" fill="#4e6357"/><path d="M0 58 Q15 54 30 58 T60 58 T100 58 L100 70 L0 70Z" fill="#4f7cc4"/>',
}
HOOD_ART = ["warehouse", "gallery", "rooftop", "water", "garden"]

def art(k, label="Illustration of a venue type"):
    return f'<svg viewBox="0 0 100 70" preserveAspectRatio="xMidYMid slice" role="img" aria-label="{e(label)}">{ART[k]}</svg>'

ICONS = {
 "Match": '<path d="M12 21s-7-6.5-7-11a7 7 0 0 1 14 0c0 4.5-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/>',
 "Layout": '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><circle cx="15" cy="15" r="2"/><path d="M15 6v3M6 15h3"/>',
 "Catering": '<path d="M4 15h16M5 15a7 7 0 0 1 14 0M12 8V6M3 19h18"/>',
 "Intro": '<circle cx="8" cy="8" r="3"/><circle cx="17" cy="10" r="2.5"/><path d="M2 20c0-3.3 2.7-6 6-6s6 2.7 6 6M14 20c0-2.5 1.5-4.5 3-4.5s4 1.5 4 4.5"/>',
 "Corporate": '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2M3 13h18"/>',
 "Party": '<path d="M8 21h8M12 15v6M6 3h12l-6 12z"/>',
 "Launch": '<path d="M5 15c-1.5 1.5-2 5-2 5s3.5-.5 5-2M14 4c4 0 6 2 6 6-2 4-6 7-9 8l-5-5c1-3 4-7 8-9z"/><circle cx="14.5" cy="9.5" r="1.5"/>',
 "Conference": '<rect x="3" y="4" width="18" height="12" rx="1"/><path d="M12 16v4M8 20h8"/>',
 "Gallery": '<rect x="3" y="4" width="18" height="16" rx="1"/><path d="M3 16l5-5 4 4 3-3 6 6"/>',
 "Private": '<path d="M4 21h16M5 21v-7h14v7M12 14V9M12 6a1.5 1.5 0 1 0 0-.01"/>',
 "Wedding": '<circle cx="9" cy="14" r="5"/><circle cx="15" cy="14" r="5"/><path d="M10 5l2-2 2 2"/>',
 "Wellness": '<circle cx="12" cy="5" r="2"/><path d="M12 8v6M6 11l6 2 6-2M8 20l4-6 4 6M3 21h18"/>',
}
CATS = [("Corporate events", "Corporate"), ("Holiday & company parties", "Party"), ("Launches & activations", "Launch"),
        ("Conferences & offsites", "Conference"), ("Gallery & pop-ups", "Gallery"), ("Private celebrations", "Private"), ("Weddings", "Wedding"), ("Wellness & fitness", "Wellness")]
US_STATES = {"Alabama":"AL","Alaska":"AK","Arizona":"AZ","Arkansas":"AR","California":"CA","Colorado":"CO","Connecticut":"CT","Delaware":"DE","District of Columbia":"DC","Florida":"FL","Georgia":"GA","Hawaii":"HI","Idaho":"ID","Illinois":"IL","Indiana":"IN","Iowa":"IA","Kansas":"KS","Kentucky":"KY","Louisiana":"LA","Maine":"ME","Maryland":"MD","Massachusetts":"MA","Michigan":"MI","Minnesota":"MN","Mississippi":"MS","Missouri":"MO","Montana":"MT","Nebraska":"NE","Nevada":"NV","New Hampshire":"NH","New Jersey":"NJ","New Mexico":"NM","New York":"NY","North Carolina":"NC","North Dakota":"ND","Ohio":"OH","Oklahoma":"OK","Oregon":"OR","Pennsylvania":"PA","Rhode Island":"RI","South Carolina":"SC","South Dakota":"SD","Tennessee":"TN","Texas":"TX","Utah":"UT","Vermont":"VT","Virginia":"VA","Washington":"WA","West Virginia":"WV","Wisconsin":"WI","Wyoming":"WY"}
def city_label(c):
    """Miami, FL · the one way a city is written in data, search and admin."""
    st = c["state"].get("abbr") or US_STATES.get(c["state"]["name"], c["state"]["name"])
    return f'{c["name"]}, {st}'

QUIZ_TYPES = {"Corporate events": "Corporate event", "Holiday & company parties": "Company or holiday party", "Launches & activations": "Product launch or brand activation",
              "Conferences & offsites": "Conference, meeting or offsite", "Gallery & pop-ups": "Gallery, pop-up or exhibition", "Private celebrations": "Private celebration", "Weddings": "Wedding", "Wellness & fitness": "Wellness or fitness"}

def link(rel_root, path, query=""):
    p = rel_root + path
    if PREVIEW and (path == "" or path.endswith("/")): p += "index.html"
    return p + query

def icon(k): return f'<svg viewBox="0 0 24 24" aria-hidden="true">{ICONS[k]}</svg>'

def search_form(action, city_options):
    types = "".join(f'<option value="{e(v)}">{e(k)}</option>' for k, v in QUIZ_TYPES.items())
    city = (f'<label><span>City</span><select name="city">{city_options}</select></label>' if city_options else "")
    first = city or f'<label><span>What are you planning?</span><select name="type"><option value="">Any event</option>{types}</select></label>'
    return f"""<form class="search" action="{action}" method="get" data-search>
{first}<label><span>Guests</span><input name="guests" type="number" inputmode="numeric" min="1" placeholder="e.g. 120"></label>
<div class="when" data-dp><span class="lbl">When</span><button type="button" class="dpbtn" aria-haspopup="dialog" aria-expanded="false">Add a date</button><input type="hidden" name="date"><div class="dp" role="dialog" aria-label="Choose a date" hidden></div></div><button class="btn" type="submit">Find venues</button></form>"""

ANIM_JS = r"""
<script>{
const reduce=matchMedia("(prefers-reduced-motion: reduce)").matches;
function race(el){
 const T=[];const t=(ms,f)=>T.push(setTimeout(f,reduce?0:ms));
 el._stop&&el._stop();el._stop=()=>T.forEach(clearTimeout);
 el.querySelectorAll(".on").forEach(x=>x.classList.remove("on"));el.querySelectorAll(".t").forEach(x=>x.classList.remove("out","win"));
 const ts=[...el.querySelectorAll(".t")],W=[4,13,21],keep=[[4,13,21,1,7,9,10,15,16,18,22,2,5,11],[4,13,21,1,9,15,16,18,22],[4,13,21]];
 t(300,()=>el.querySelector('[data-s="1"]').classList.add("on"));
 t(1500,()=>el.querySelector('[data-s="2"]').classList.add("on"));
 keep.forEach((k,n)=>t(1200+n*1500,()=>{el.querySelector(`[data-f="${n+1}"]`).classList.add("on");ts.forEach((x,j)=>x.classList.toggle("out",!k.includes(j)))}));
 t(5600,()=>{W.forEach(j=>ts[j].classList.add("win"));el.querySelector(".gem").classList.add("on");el.querySelector('[data-s="3"]').classList.add("on")});
}
function tour(el){
 const gets=[...el.querySelectorAll(".get")],sc=[...el.querySelectorAll("[data-sc]")];let cur=-1,timer;const DUR=4200;
 function show(i){cur=i;clearTimeout(timer);gets.forEach((g,k)=>{g.classList.toggle("on",k===i);const p=g.querySelector(".pr i");if(p){p.style.animation="none";p.offsetWidth;p.style.animation=""}});
  sc.forEach((s,k)=>{s.classList.toggle("on",k===i);s.querySelectorAll(".ln,.tag,img,.vk").forEach(x=>x.classList.remove("on","dim","top"))});
  const s=sc[i],L=[...s.querySelectorAll(".ln")];
  L.forEach((x,k)=>setTimeout(()=>x.classList.add("on"),reduce?0:400+k*450));
  const img=s.querySelector("img");if(img)setTimeout(()=>img.classList.add("on"),reduce?0:150);
  if(i===0){setTimeout(()=>{s.querySelectorAll(".vk.a").forEach(x=>x.classList.add("dim"));s.querySelector(".vk.b").classList.add("top")},reduce?0:900)}
  setTimeout(()=>s.querySelectorAll(".tag").forEach(x=>x.classList.add("on")),reduce?0:(i===1?2300:1500));
  if(!reduce)timer=setTimeout(()=>show((i+1)%gets.length),DUR);}
 gets.forEach((g,k)=>g.addEventListener("click",()=>show(k)));
 el._start=()=>{if(cur<0)show(0)};el._pause=()=>clearTimeout(timer);
}
const io=new IntersectionObserver(es=>es.forEach(x=>{const el=x.target;
 if(el.dataset.anim==="race"&&x.isIntersecting&&!el._ran){el._ran=1;race(el)}
 if(el.dataset.anim==="tour"){if(!el._init){tour(el);el._init=1}if(x.isIntersecting)el._start();}
}),{threshold:.35});
document.querySelectorAll("[data-anim]").forEach(el=>io.observe(el));
document.querySelectorAll("[data-replay]").forEach(b=>b.addEventListener("click",()=>race(document.querySelector('[data-anim="race"]'))));
}</script>"""
SEARCH_JS = """<script>{try{const q=new URLSearchParams(location.search),o={};["utm_source","utm_medium","utm_campaign","utm_term","utm_content","gclid","fbclid"].forEach(k=>{if(q.get(k))o[k]=q.get(k)});if(Object.keys(o).length){o.landing_page=location.pathname;localStorage.setItem("bv_src",JSON.stringify(o))}else if(!localStorage.getItem("bv_src")){localStorage.setItem("bv_src",JSON.stringify({landing_page:location.pathname,referrer:document.referrer.split("/")[2]||""}))}}catch(e){}}
{
document.querySelectorAll('[data-dp]').forEach(w=>{
 const btn=w.querySelector('.dpbtn'), pop=w.querySelector('.dp'), inp=w.querySelector('input');
 const today=new Date(); today.setHours(0,0,0,0); let view=new Date(today.getFullYear(),today.getMonth(),1);
 const fmt=d=>d.toLocaleDateString('en-US',{weekday:'short',month:'short',day:'numeric',year:'numeric'});
 const iso=d=>d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
 function draw(){
  const y=view.getFullYear(),m=view.getMonth(),first=new Date(y,m,1).getDay(),days=new Date(y,m+1,0).getDate();
  const prevOk = view > new Date(today.getFullYear(),today.getMonth(),1);
  let cells=''; for(let k=0;k<first;k++) cells+='<span></span>';
  for(let d=1;d<=days;d++){const dt=new Date(y,m,d);const past=dt<today;const sel=inp.value===iso(dt);
   cells+=`<button type="button" data-d="${iso(dt)}" ${past?'disabled':''} class="${sel?'sel':''} ${+dt===+today?'today':''}" aria-label="${fmt(dt)}">${d}</button>`;}
  pop.innerHTML=`<div class="dph"><button type="button" data-nav="-1" aria-label="Previous month" ${prevOk?'':'disabled'}>‹</button><b>${view.toLocaleString('en-US',{month:'long',year:'numeric'})}</b><button type="button" data-nav="1" aria-label="Next month">›</button></div>
   <div class="dpw">${['Su','Mo','Tu','We','Th','Fr','Sa'].map(x=>`<span>${x}</span>`).join('')}</div><div class="dpg">${cells}</div>
   <div class="dpf"><button type="button" data-flex>I'm flexible</button>${inp.value?'<button type="button" data-clear>Clear</button>':''}</div>`;
 }
 const open=()=>{pop.hidden=false;btn.setAttribute('aria-expanded','true');draw();(pop.querySelector('.sel')||pop.querySelector('.dpg button:not([disabled])'))?.focus();};
 const close=()=>{pop.hidden=true;btn.setAttribute('aria-expanded','false');};
 btn.addEventListener('click',()=>pop.hidden?open():close());
 pop.addEventListener('click',ev=>{ev.stopPropagation();const t=ev.target.closest('button');if(!t)return;
  if(t.dataset.nav){view=new Date(view.getFullYear(),view.getMonth()+ +t.dataset.nav,1);draw();return;}
  if(t.dataset.d){inp.value=t.dataset.d;const [Y,M,D]=t.dataset.d.split('-');btn.textContent=fmt(new Date(+Y,+M-1,+D));btn.classList.add('set');close();btn.focus();return;}
  if(t.dataset.flex!==undefined){inp.value='';btn.textContent='Flexible';btn.classList.add('set');close();btn.focus();return;}
  if(t.dataset.clear!==undefined){inp.value='';btn.textContent='Add a date';btn.classList.remove('set');draw();}});
 document.addEventListener('click',ev=>{if(!w.contains(ev.target))close();});
 w.addEventListener('keydown',ev=>{if(ev.key==='Escape'){close();btn.focus();}});
});

document.querySelectorAll('[data-search]').forEach(f=>f.addEventListener('submit',ev=>{
 const d=Object.fromEntries(new FormData(f));try{sessionStorage.setItem('bv_prefill',JSON.stringify(d))}catch(e){}
 ev.preventDefault();const sel=f.querySelector('select[name=city]');const q=new URLSearchParams();Object.entries(d).forEach(([k,v])=>{if(k!=='city'&&String(v).trim())q.set(k,v)});
 const base=sel?sel.value:(f.getAttribute('action')||location.pathname);location.href=base+(q.toString()?(base.includes('?')?'&':'?')+q:'');}));}</script>"""

def page(title, desc, canonical, body, rel_root, schema, robots="index,follow", mcta=None, mcta_label="Find my venue", mcta_venue=None, mcta_venue_id=None, image=None):
    nav = (f'<a class="navm" href="{link(rel_root, BROWSE)}">Venues</a>' if BROWSE else "") + f'<nav class="navlinks">{f"""<a href="{link(rel_root, BROWSE)}">Browse venues</a>""" if BROWSE else ""}<a href="{link(rel_root, "")}#how">How it works</a><a href="{link(rel_root, "")}#cities">Cities</a><a href="{link(rel_root, "partners/")}">For venues</a><a href="{link(rel_root, "track/")}">Track my event</a></nav>'
    sticky = f'<div class="mcta"><a class="btn" href="{mcta}"{f' data-venue="{e(mcta_venue)}" data-venue-id="{e(mcta_venue_id or "")}"' if mcta_venue else ""}>{e(mcta_label)}</a></div>' if mcta else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title><meta name="description" content="{e(desc)}"><meta name="robots" content="{robots}">
<link rel="canonical" href="{canonical}"><meta name="theme-color" content="#0f2e22"><link rel="icon" href="/favicon.ico" sizes="32x32"><link rel="icon" href="/brand/mark.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="/brand/apple-touch-icon.png">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{canonical}"><meta property="og:type" content="website">{f'<meta property="og:image" content="{e(image)}"><meta name="twitter:card" content="summary_large_image">' if image else ""}
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>{CSS}</style>
<script type="application/ld+json">{json.dumps(schema, ensure_ascii=False)}</script>
{GADS_TAG}</head><body class="{'has-mcta' if mcta else ''}">
<header class="top"><div class="wrap"><a class="logo" href="{link(rel_root, '')}"><svg class="bvm" viewBox="0 0 120 120" aria-hidden="true"><clipPath id="hdr"><path d="M8.00 45.96A37.00 37.00 0 0 1 82.00 45.96Q82.00 49.96 78.00 49.96H12.00Q8.00 49.96 8.00 45.96Z"/></clipPath><path d="M8.00 45.96A37.00 37.00 0 0 1 82.00 45.96Q82.00 49.96 78.00 49.96H12.00Q8.00 49.96 8.00 45.96Z" fill="#0F2E22"/><path d="M38.00 45.96A37.00 37.00 0 0 1 112.00 45.96Q112.00 49.96 108.00 49.96H42.00Q38.00 49.96 38.00 45.96Z" fill="#0F2E22"/><path d="M38.00 45.96A37.00 37.00 0 0 1 112.00 45.96Q112.00 49.96 108.00 49.96H42.00Q38.00 49.96 38.00 45.96Z" fill="#B8E62E" clip-path="url(#hdr)"/><path d="M8.00 52.96H38.00L60 75.84L60 101.79L54.95 101.79Z" fill="#B8E62E"/><path d="M112.00 52.96H82.00L60 75.84L60 101.79L65.05 101.79Z" fill="#8DBA12"/><path d="M54.95 101.79A7 7 0 0 0 60 104.73V75.84Z" fill="#B8E62E"/><path d="M60 104.73A7 7 0 0 0 65.05 101.79L60 75.84Z" fill="#8DBA12"/></svg>BestVenue<span>.ai</span></a>{nav}<a class="btn" href="{mcta or link(rel_root, 'us/florida/miami/start/')}">Find a venue</a></div></header>
{body}{sticky}
<footer class="site"><div class="wrap"><a class="logo" href="{link(rel_root, '')}"><svg class="bvm" viewBox="0 0 120 120" aria-hidden="true"><clipPath id="ftr"><path d="M8.00 45.96A37.00 37.00 0 0 1 82.00 45.96Q82.00 49.96 78.00 49.96H12.00Q8.00 49.96 8.00 45.96Z"/></clipPath><path d="M8.00 45.96A37.00 37.00 0 0 1 82.00 45.96Q82.00 49.96 78.00 49.96H12.00Q8.00 49.96 8.00 45.96Z" fill="#F3F6EC"/><path d="M38.00 45.96A37.00 37.00 0 0 1 112.00 45.96Q112.00 49.96 108.00 49.96H42.00Q38.00 49.96 38.00 45.96Z" fill="#F3F6EC"/><path d="M38.00 45.96A37.00 37.00 0 0 1 112.00 45.96Q112.00 49.96 108.00 49.96H42.00Q38.00 49.96 38.00 45.96Z" fill="#C6F432" clip-path="url(#ftr)"/><path d="M8.00 52.96H38.00L60 75.84L60 101.79L54.95 101.79Z" fill="#C6F432"/><path d="M112.00 52.96H82.00L60 75.84L60 101.79L65.05 101.79Z" fill="#A6D61E"/><path d="M54.95 101.79A7 7 0 0 0 60 104.73V75.84Z" fill="#C6F432"/><path d="M60 104.73A7 7 0 0 0 65.05 101.79L60 75.84Z" fill="#A6D61E"/></svg>BestVenue<span>.ai</span></a><br>Free for planners. {e(SITE['brand'])} is funded by its venue partners. Each venue is responsible for its own permits, insurance and event operations.<br>{f'<a href="{link(rel_root, BROWSE)}" style="color:inherit">Browse venues</a> · ' if BROWSE else ''}<a href="{link(rel_root, 'track/')}" style="color:inherit">Track my event</a> · <a href="{link(rel_root, 'venues/')}" style="color:inherit">Venue partner login</a> · <a href="{link(rel_root, 'terms/')}" style="color:inherit">Terms of Use</a> · <a href="{link(rel_root, 'privacy/')}" style="color:inherit">Privacy Policy</a><!--POPULAR:{rel_root}--><br><span class="fdisc">Venue information is compiled from public sources and may be incomplete or out of date. Unless marked as claimed, venues are not affiliated with BestVenue.ai and have not reviewed or endorsed their listings. Matches are our tool's estimates, not venues' statements. Names and trademarks belong to their owners.</span></div></footer>
{SEARCH_JS}{ANIM_JS}{VD.save_js(link(rel_root, BROWSE), link(rel_root, 'us/florida/miami/start/'), SITE['submit_url'], mcta_venue_id if mcta_venue_id in DIRECTORY else '') if BROWSE and 'data-save=' in body else ''}</body></html>"""

def faq_html(items):
    return "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in items)
def faq_schema(items):
    return {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in items]}
def crumb_trail(c, base, path, extra):
    """Home / State / City / ...: the trail list and venue pages show (country hub left out, like the URL reads)."""
    st = c["state"]; return [("Home", base), (st["name"], f'{base}{c["country"]["slug"]}/{st["slug"]}/'), (c["name"], base + path)] + extra
def crumbs_html(trail, base, root):
    return " / ".join(f'<a href="{link(root, u.replace(base, ""))}">{e(n)}</a>' for n, u in trail[:-1]) + " / " + e(trail[-1][0])

def crumbs_schema(trail):
    return {"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(trail)]}
# staged releases: an item goes live on or after its date (seo/releases.json); BV_TODAY overrides the date for a test build
RELEASES = {k: v for k, v in json.load(open(os.path.join(HERE, "seo", "releases.json"))).items() if not k.startswith("_")} if os.path.exists(os.path.join(HERE, "seo", "releases.json")) else {}
TODAY = os.environ.get("BV_TODAY") or (datetime.datetime.utcnow() - datetime.timedelta(hours=5)).date().isoformat()
def released(k): return k in RELEASES and TODAY >= RELEASES[k]
POPULAR = []   # (label, path) of indexed list pages for the site-wide footer, filled during the build
# venue pages go out in dated batches (releases.json "venue_batches"); BV_VENUE_PREVIEW=1 builds them all, for review only
def venue_pages_released():
    if os.environ.get("BV_VENUE_PREVIEW"): return None   # None = every venue
    raw = json.load(open(os.path.join(HERE, "seo", "releases.json"))) if os.path.exists(os.path.join(HERE, "seo", "releases.json")) else {}
    return {i for b in raw.get("venue_batches", []) if TODAY >= b.get("date", "9999") for i in b.get("ids", [])}
VENUE_IDS = venue_pages_released()
def has_venue_page(vid): return VENUE_IDS is None or vid in VENUE_IDS

def write(path, content):
    full = os.path.join(OUT, path); os.makedirs(os.path.dirname(full), exist_ok=True); open(full, "w").write(content)

def cover_or_collage(rel_root):
    if os.path.exists(os.path.join(HERE, "assets", "cover.jpg")):
        return f'<figure class="sample" style="padding:0;overflow:hidden"><img src="{rel_root}assets/cover.jpg" alt="Guests at an event in a venue" style="border-radius:0;aspect-ratio:4/3;object-fit:cover"></figure>'
    return collage()

def collage():
    items = [("warehouse", "Warehouse", "Little River"), ("rooftop", "Rooftop terrace", "Brickell"), ("garden", "Garden courtyard", "Upper East Side")]
    return '<div class="collage" aria-label="Examples of venue types">' + "".join(
        f'<div class="listing{" big" if i == 0 else ""}">{art(k)}<div><b>{e(n)}</b>{e(a)}<br><span class="check">✓ Fits your event</span></div></div>'
        for i, (k, n, a) in enumerate(items)) + "</div>"

HERO_MATCHES = [("warehouse", "Warehouse", "Little River", 94, "Fits 120 seated", "Seated dinner", "120 guests · Industrial feel"),
                ("conference", "Event hall", "Downtown", 91, "Fits 200 theater-style", "Conference", "200 guests · Theater-style"),
                ("rooftop", "Rooftop terrace", "Brickell", 89, "Fits 80 for cocktails", "Cocktail party", "80 guests · Skyline views"),
                ("wellness", "Beach club", "Miami Beach", 92, "Fits 40 mats at sunrise", "Wellness morning", "40 guests · Beach, sunrise"),
                ("garden", "Garden courtyard", "Upper East Side", 86, "Fits 60 under the palms", "Welcome dinner", "60 guests · Tropical, open-air")]
HH_DOMES = "M8.00 45.96A37.00 37.00 0 0 1 82.00 45.96Q82.00 49.96 78.00 49.96H12.00Q8.00 49.96 8.00 45.96Z M38.00 45.96A37.00 37.00 0 0 1 112.00 45.96Q112.00 49.96 108.00 49.96H42.00Q38.00 49.96 38.00 45.96Z"
HH_OVER = """<clipPath id="hhOv"><path d="M8.00 45.96A37.00 37.00 0 0 1 82.00 45.96Q82.00 49.96 78.00 49.96H12.00Q8.00 49.96 8.00 45.96Z"/></clipPath><path d="M8.00 45.96A37.00 37.00 0 0 1 82.00 45.96Q82.00 49.96 78.00 49.96H12.00Q8.00 49.96 8.00 45.96Z" fill="transparent"/><path d="M38.00 45.96A37.00 37.00 0 0 1 112.00 45.96Q112.00 49.96 108.00 49.96H42.00Q38.00 49.96 38.00 45.96Z" fill="transparent"/><path d="M38.00 45.96A37.00 37.00 0 0 1 112.00 45.96Q112.00 49.96 108.00 49.96H42.00Q38.00 49.96 38.00 45.96Z" fill="rgba(184,230,46,0.55)" clip-path="url(#hhOv)"/><path d="M8.00 52.96H38.00L60 75.84L60 101.79L54.95 101.79Z" fill="#B8E62E"/><path d="M112.00 52.96H82.00L60 75.84L60 101.79L65.05 101.79Z" fill="#8DBA12"/><path d="M54.95 101.79A7 7 0 0 0 60 104.73V75.84Z" fill="#B8E62E"/><path d="M60 104.73A7 7 0 0 0 65.05 101.79L60 75.84Z" fill="#8DBA12"/>"""
HH_MARK = """<clipPath id="{U}"><path d="M8.00 45.96A37.00 37.00 0 0 1 82.00 45.96Q82.00 49.96 78.00 49.96H12.00Q8.00 49.96 8.00 45.96Z"/></clipPath><path d="M8.00 45.96A37.00 37.00 0 0 1 82.00 45.96Q82.00 49.96 78.00 49.96H12.00Q8.00 49.96 8.00 45.96Z" fill="#0F2E22"/><path d="M38.00 45.96A37.00 37.00 0 0 1 112.00 45.96Q112.00 49.96 108.00 49.96H42.00Q38.00 49.96 38.00 45.96Z" fill="#0F2E22"/><path d="M38.00 45.96A37.00 37.00 0 0 1 112.00 45.96Q112.00 49.96 108.00 49.96H42.00Q38.00 49.96 38.00 45.96Z" fill="#B8E62E" clip-path="url(#{U})"/><path d="M8.00 52.96H38.00L60 75.84L60 101.79L54.95 101.79Z" fill="#B8E62E"/><path d="M112.00 52.96H82.00L60 75.84L60 101.79L65.05 101.79Z" fill="#8DBA12"/><path d="M54.95 101.79A7 7 0 0 0 60 104.73V75.84Z" fill="#B8E62E"/><path d="M60 104.73A7 7 0 0 0 65.05 101.79L60 75.84Z" fill="#8DBA12"/>"""
HH_JS = """<script>(function(){var h=document.querySelector('.hh');if(!h)return;var n=h.querySelectorAll('.hh-th button').length,c=0,t;
function show(i){c=i;h.querySelectorAll('[data-i]').forEach(function(el){el.classList.toggle('on',+el.dataset.i===i)})}
function go(){clearInterval(t);if(window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches)return;t=setInterval(function(){show((c+1)%n)},4200)}
h.querySelectorAll('.hh-th button').forEach(function(b){b.addEventListener('click',function(){show(+b.dataset.i);go()})});go()})();</script>"""

def heart_hero(rel_root):
    """Venue photos inside the Folded heart's domes, with the event brief and match card cycling together."""
    src = lambda k: f'{rel_root}brand/hero/{k}'
    on = lambda i: ' class="on"' if i == 0 else ""
    ph = "".join(f'<picture><source srcset="{src(k)}.webp" type="image/webp"><img data-i="{i}"{on(i)} src="{src(k)}.jpg" alt="Example: {e(n)} in {e(a)}" loading="{"eager" if i == 0 else "lazy"}" width="720" height="720"></picture>' for i, (k, n, a, *_r) in enumerate(HERO_MATCHES))
    br = "".join(f'<div data-i="{i}"{on(i)}><b>{e(ev)}</b><span>{e(evd)}</span></div>' for i, (k, n, a, sc, why, ev, evd) in enumerate(HERO_MATCHES))
    cd = "".join(f'<div data-i="{i}"{on(i)}><span class="sc"><svg viewBox="0 0 120 120" aria-hidden="true">{HH_MARK.replace("{U}", "hc" + str(i))}</svg>{sc}%<small>MATCH</small></span><span class="nm">{e(n)}</span><span class="ar">{e(a)}</span><span class="why">{e(why)}</span></div>' for i, (k, n, a, sc, why, ev, evd) in enumerate(HERO_MATCHES))
    th = "".join(f'<button type="button" data-i="{i}"{on(i)} aria-label="Show {e(n)}"><i><img src="{src(k)}.jpg" alt="" loading="lazy" width="40" height="40"></i><span>{sc}%</span></button>' for i, (k, n, a, sc, *_r) in enumerate(HERO_MATCHES))
    return (f'<div class="hh" aria-label="Example matches: an event and a venue that fits">'
            f'<svg width="0" height="0" aria-hidden="true" style="position:absolute"><clipPath id="hhDomes" clipPathUnits="objectBoundingBox"><path transform="scale(0.0083333)" d="{HH_DOMES}"/></clipPath></svg>'
            f'<div class="hh-mark"><div class="hh-ph">{ph}</div><svg class="hh-ov" viewBox="0 0 120 120" aria-hidden="true">{HH_OVER}</svg></div>'
            f'<div class="hh-brief"><small>YOUR EVENT</small><div class="hh-st" aria-live="polite">{br}</div></div>'
            f'<div class="hh-card"><div class="hh-st" aria-live="polite">{cd}</div></div>'
            f'<div class="hh-th">{th}</div></div>{HH_JS}')

import base64
SAMPLE_IMG = "data:image/jpeg;base64," + base64.b64encode(open(os.path.join(HERE, "sample_layout.jpg"), "rb").read()).decode()
GETS = [("Match", "Venues that actually fit", "Guests, budget, date and feel."),
        ("Layout", "Floor plans laid out for your event", "Seated, cocktail or presentation."),
        ("Catering", "Catering options, when available", "In-house or preferred caterers."),
        ("Intro", "Venues come to you", "Within 3 business days. No forms.")]
def gets_html(sample_note=True):
    cards = "".join(f'<div class="get{" on" if i == 0 else ""}" data-i="{i}">{icon(k)}<div><h3>{e(t)}</h3><p>{e(d)}</p><div class="pr"><i></i></div></div></div>' for i, (k, t, d) in enumerate(GETS))
    vk = lambda k, n, a, c="": f'<div class="vk {c}">{art(k)}<p><b>{e(n)}</b><br>{e(a)}</p></div>'
    return f"""<div class="tour" data-anim="tour"><div class="gets">{cards}</div>
<div class="scn" aria-live="polite"><span class="smp">Sample</span>
<div class="on" data-sc="0"><div class="vrow">{vk("rooftop","Rooftop","Too small","a")}{vk("warehouse","Warehouse","Fits 160","b")}{vk("garden","Courtyard","No indoor backup","a")}</div><span class="tag">✓ 92% match · fits 160 with a seated dinner</span></div>
<div data-sc="1"><img src="{SAMPLE_IMG}" alt="Sample floor plan: a converted warehouse laid out for a 128-guest seated dinner with stage, dance floor, catering station, lounge and bar" loading="lazy" width="1100" height="712"><span class="tag">✓ Laid out for 128 guests, seated dinner</span></div>
<div data-sc="2"><div class="card2"><b>Catering at this venue</b><div class="ln">In-house menu, plated or family style</div><div class="ln">3 preferred caterers on file</div><div class="ln">Outside catering allowed with a kitchen fee</div><div class="ln">Full bar run by the venue</div></div></div>
<div data-sc="3"><div class="card2"><b>The venue's events manager contacts you</b><div class="ln">Your date, guest count and layout already in hand</div><div class="ln">Within 3 business days</div><div class="ln">No inquiry forms</div></div><span class="tag">✓ Interested</span></div>
</div></div>"""

WHY_AI_HTML = """<div class="vs">
<div><h3>Asking an AI chat assistant</h3><ul>
<li>Suggests the venues that are written about most online</li>
<li>Misses spaces that host events but don't market them</li>
<li>Capacity and rules come from whatever pages it can read</li>
<li>You still fill out every inquiry form yourself</li></ul></div>
<div class="us"><h3>BestVenue.ai</h3><ul>
<li>The popular venues <b>and</b> the niche, unexpected spaces that fit your event</li>
<li>Researched venue by venue, including galleries, cafés, studios, courtyards and rooftops that don't advertise private events</li>
<li>Matched on your guest count, layout, setup days and feel, with a match score for each venue</li>
<li>Floor plans laid out for your guests, then the venues that want your event contact you</li></ul></div></div>"""

POOL_KEYS = ["warehouse","gallery","rooftop","garden","hall","water"]
WINNERS = {4: "94%", 13: "89%", 21: "86%"}
def race_html():
    ts = "".join(f'<span class="t" data-k="{k}">{art(POOL_KEYS[(k*7 + k//6) % 6])}<b>{WINNERS.get(k, "")}</b></span>' for k in range(24))
    return f"""<div class="race" data-anim="race">
<div class="pn"><p class="lbl">An AI chat assistant</p>
<div class="bub me" data-s="1">Event venue in Miami for 160 people, industrial feel, under $60k?</div>
<div class="bub ai" data-s="2"><div class="nm"><span>The most-reviewed hotel ballroom</span><s>capacity unverified</s></div><div class="nm"><span>A big-name rooftop bar</span><s>may not host 160</s></div><div class="nm"><span>The venue every list mentions</span><s>date not checked</s></div></div>
<p class="note" data-s="3">The same few names everyone gets, from whatever pages it could read. Then you fill in every inquiry form yourself.</p></div>
<div class="pn us"><p class="lbl">BestVenue.ai</p><div class="pool5">{ts}</div>
<div class="fbar"><span data-f="1">160 guests · 14 fit</span><span data-f="2">Mixed seated + standing · 9 fit</span><span data-f="3">Industrial feel · 3 strong fits</span></div>
<p class="gem">✓ One of them is a studio that never advertises private events</p></div></div>
<p style="margin:0 0 4px"><button class="replay" data-replay="race">↻ Replay</button> <span style="color:var(--muted);font-size:13px">Illustration</span></p>"""

VALUES = [("Less hassle, better options", "One request reaches every venue that fits. No inquiry forms."),
          ("Doesn't care about SEO", "We match on fit, not on who ranks on Google."),
          ("Not sponsored", "Venues can't pay to rank higher."),
          ("Responses within 72 hours", "Weekends and holidays don't count. Then the request closes.")]
VALUES_HTML = '<div class="vals">' + "".join(f'<div class="val"><i>✓</i><h3>{e(t)}</h3></div>' for t, d in VALUES) + '</div>'

def why_ai(start_href, city=""):
    return f'<section class="band" id="why"><div class="wrap"><h2>Why BestVenue.ai over ChatGPT or Claude?</h2>{VALUES_HTML}{race_html()}<p style="margin-top:22px"><a class="btn" href="{start_href}">Find my venue</a></p></div></section>'

STEPS_HTML = """<div class="steps">
<div class="step"><i>1</i><h3>Tell us about your event</h3><p>About 2 minutes.</p></div>
<div class="step"><i>2</i><h3>Get your matches</h3><p>Floor plans included.</p></div>
<div class="step"><i>3</i><h3>Venues come to you</h3><p>Within 3 business days.</p></div></div>"""


import subprocess
LAYOUT_DIR = os.environ.get("BV_LAYOUT_DIR", os.path.join(HERE, "..", "..", "layout_engine"))
PHOTO_SLOT = """<svg viewBox="0 0 160 100" preserveAspectRatio="xMidYMid slice" role="img" aria-label="Photo placeholder"><defs><linearGradient id="pg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#eef5dc"/><stop offset="1" stop-color="#dde5d6"/></linearGradient></defs><rect width="160" height="100" fill="url(#pg)"/><g transform="translate(68 36)" fill="none" stroke="#8fa08f" stroke-width="2"><rect x="0" y="6" width="24" height="18" rx="3"/><circle cx="12" cy="15" r="5"/><path d="M7 6l2-4h6l2 4"/></g><text x="80" y="76" text-anchor="middle" font-size="9" fill="#4e6357" font-family="sans-serif">{label}</text></svg>"""

def photo(venue, i, label="Venue photo"):
    ph = venue.get("photos", [])
    if i < len(ph):
        return f'<img src="{e(ph[i]["src"])}" alt="{e(ph[i].get("alt", venue["name"]))}" loading="lazy">'
    return PHOTO_SLOT.format(label=e(label))

def load_venues(city_slug):
    vs = []
    for f in sorted(glob.glob(os.path.join(HERE, "venues", city_slug, "*.json"))):
        v = json.load(open(f))
        if v.get("status") == "live" or (PREVIEW and v.get("status") == "example"): vs.append(v)
    return vs

def starter_layouts(v, outdir):
    """Generate this venue's starter floor plans with the layout generator (same code as planner PDFs)."""
    made = []
    room = os.path.join(LAYOUT_DIR, v["room"])
    for k, lead in enumerate(v.get("starter_layouts", [])):
        lp = os.path.join("/tmp", f"bv_lead_{v['slug']}_{k}.json"); json.dump(lead, open(lp, "w"))
        base = os.path.join(outdir, f"layout-{k+1}")
        r = subprocess.run([sys.executable, os.path.join(LAYOUT_DIR, "engine3.py"), room, lp, base], capture_output=True, text=True, cwd=LAYOUT_DIR)
        if r.returncode == 0 and os.path.exists(base + ".png"):
            from PIL import Image
            im = Image.open(base + ".png").convert("RGB"); im.thumbnail((1400, 1400)); im.save(base + ".jpg", quality=84, optimize=True); os.remove(base + ".png")
            made.append((lead["title"], lead["guests"], f"layout-{k+1}.jpg", f"layout-{k+1}.pdf"))
        else:
            print("layout skipped:", v["slug"], lead["title"], (r.stdout + r.stderr).strip()[-160:])
    return made


# ---------- SEO list pages (seo/<city>.json) ----------
# Each page sends a typical request to the API's matcher (the same one the quiz uses); the venues it returns fill the page.
# The response is cached in seo/cache/ so a build without the API still has the last good data.
def fetch_seo(city, cfg):
    cache = os.path.join(HERE, "seo", "cache", city["slug"] + ".json")
    briefs = [{"id": p["slug"], "req": p["brief"], "min": 70, "limit": 24, "boats": bool(p.get("boats")), **p.get("require", {})} for p in cfg["pages"]]
    if SITE["submit_url"] and SITE["build_token"] and not os.environ.get("BV_SEO_OFFLINE"):
        try:
            body = json.dumps({"secret": SITE["build_token"], "type": "seo_match", "city": city["name"], "briefs": briefs, "audit": bool(os.environ.get("BV_SEO_AUDIT"))}).encode()
            r = json.loads(urllib.request.urlopen(urllib.request.Request(SITE["submit_url"], body, {"Content-Type": "application/json"}), timeout=120).read())
            if r.get("ok"):
                os.makedirs(os.path.dirname(cache), exist_ok=True); json.dump(r, open(cache, "w"), indent=1); return r
            print("seo: API said", r.get("error"), file=sys.stderr)
        except Exception as ex: print("seo: API unreachable:", ex, file=sys.stderr)
    return json.load(open(cache)) if os.path.exists(cache) else None

def plural_areas(xs):
    xs = [x for x in xs if x]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""

def seo_facts(vs):
    hoods = {}
    for v in vs:
        if v["neighborhood"]: hoods[v["neighborhood"]] = hoods.get(v["neighborhood"], 0) + 1
    top = [h for h, _ in sorted(hoods.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]
    seated = sorted(v["seated"] for v in vs if v.get("seated")); standing = sorted(v["standing"] for v in vs if v.get("standing"))
    return top, seated, standing

def seo_reviews(v):
    """Planner ratings (events and working with them, shown apart), the latest approved review, approved event photos."""
    r = v.get("ratings") or {}
    def one(x, label): return f'<span><b>★ {x["avg"]:.1f}</b> <em>{label} ({x["count"]})</em></span>' if x else ""
    parts = [p for p in (one(r.get("event"), "events"), one(r.get("working"), "working with them")) if p]
    out = f'<p class="rt">{" · ".join(parts)}</p>' if parts else ""
    for x in (v.get("reviews") or [])[:1]:
        who = " · ".join(y for y in [x.get("author", ""), x.get("event_type", "")] if y)
        out += f'<blockquote>“{e(x["body"][:280])}{"…" if len(x["body"]) > 280 else ""}”<footer>{e(who)}, verified booking</footer></blockquote>'
    ph = (v.get("event_photos") or [])[:3]
    if ph: out += '<div class="ph">' + "".join(f'<img src="{e(p["url"])}" alt="Event at {e(v["name"])}" loading="lazy" width="72" height="54">' for p in ph) + "</div>"
    return out

LVP_CSS = "<style>.lvp{margin:-16px -16px 0;aspect-ratio:3/2;overflow:hidden;border-radius:14px 14px 0 0;background:var(--soft,#f3f6ec)}.lvp img{width:100%;height:100%;object-fit:cover;display:block}</style>"   # only on list pages that have photos
def seo_card(v, start, root, vhref=None, city=""):
    claim = link(root, "partners/")
    meta = " · ".join(x for x in [v["neighborhood"], v["type"]] if x)
    cap = " · ".join(x for x in [f'{v["seated"]:,} seated' if v.get("seated") else "", f'{v["standing"]:,} standing' if v.get("standing") else ""] if x) or (f'{v["guests"]:,} guests' if v.get("guests") else "")
    chips = "".join(f"<span>{e(x)}</span>" for x in (v["settings"] + v["styles"])[:5])
    pic = venue_photos(v, city)[:1] if city else []
    shot = f'<div class="lvp">{PH.tag(pic[0], root, "(max-width:620px) 100vw, 380px")}</div>' if pic else ""
    return (f'<article class="lv">{shot}<div><h3>{f'<a href="{vhref}" style="color:inherit">{e(v["name"])}</a>' if vhref else e(v["name"])}</h3><p class="sub">{e(meta)}{" · <b>Claimed by venue</b>" if v.get("claimed") else ""}</p>'
            + (f'<p class="cap">Up to {cap}</p>' if cap else '<p class="cap muted">Capacity on request</p>')
            + seo_reviews(v)
            + (f'<div class="chips">{chips}</div>' if chips else "")
            + ("" if v.get("claimed") else f'<a class="claim" href="{claim}?claim={urllib.parse.quote(v["id"])}&amp;name={urllib.parse.quote(v["name"])}" rel="nofollow">Own this venue? Claim it</a>')
            + f'</div><a class="btn sec" href="{cta(v["id"], start)[0]}" data-venue="{e(v["name"])}" data-venue-id="{e(v["id"])}">{cta(v["id"], start, True)[1]}</a>{VD.heart(v["id"], v["name"]) if v["id"] in DIRECTORY else ""}</article>')

VENUE_JS = r"""(function(){
document.querySelectorAll('[data-carousel]').forEach(function(c){var t=c.querySelector('.track'),n=t.children.length,k=c.querySelector('.vcount b');if(n<2)return;
 function at(){return Math.round(t.scrollLeft/t.clientWidth)}function go(i){t.scrollTo({left:((i+n)%n)*t.clientWidth})}
 t.addEventListener('scroll',function(){clearTimeout(t._s);t._s=setTimeout(function(){if(k)k.textContent=at()+1},60)});
 c.querySelector('.cprev').onclick=function(){go(at()-1)};c.querySelector('.cnext').onclick=function(){go(at()+1)};
 c.tabIndex=0;c.addEventListener('keydown',function(e){if(e.key==='ArrowLeft')go(at()-1);if(e.key==='ArrowRight')go(at()+1)})});
// the floating phone button: prefills this venue, and stays hidden while the page's own button is on screen
document.addEventListener('DOMContentLoaded',function(){var own=document.querySelector('.vcta .btn'),fl=document.querySelector('.mcta'),a=fl&&fl.querySelector('[data-venue]');
 if(a)a.addEventListener('click',function(){try{sessionStorage.setItem('bv_prefill',JSON.stringify({venue:a.dataset.venue,venue_id:a.dataset.venueId||''}))}catch(err){}});
 if(own&&fl&&'IntersectionObserver' in window)new IntersectionObserver(function(es){fl.style.display=es[0].isIntersecting?'none':''}).observe(own)});
var g=document.querySelector('.gphoto');if(!g)return;
// Google's featured photo for this place, fetched now (never stored), shown with the photographer's credit and Google Maps attribution
fetch('https://places.googleapis.com/v1/places/'+encodeURIComponent(g.dataset.place),{headers:{'X-Goog-Api-Key':g.dataset.key,'X-Goog-FieldMask':'photos'}}).then(function(r){return r.ok?r.json():{}}).then(function(j){
 var ph=(j.photos||[])[0];if(!ph)return;var img=g.querySelector('img');img.src='https://places.googleapis.com/v1/'+ph.name+'/media?maxWidthPx=1200&key='+encodeURIComponent(g.dataset.key);
 var cap=g.querySelector('figcaption'),a=(ph.authorAttributions||[])[0];cap.innerHTML='';if(a){var l=document.createElement('a');l.href=a.uri;l.target='_blank';l.rel='noopener nofollow';l.textContent=a.displayName;cap.append('Photo: ',l,' · ')}
 var gm=document.createElement('span');gm.className='gm';gm.textContent='Google Maps';cap.append(gm);img.onload=function(){g.hidden=false}}).catch(function(){})})();"""

def fetch_similar():
    """similar: {venue id: the ids most like it}, from the matcher's own fields; closed: the venues we can't send requests to right now (the API's similar_spaces). No token: only ids of listed venues."""
    cache = os.path.join(HERE, "seo", "cache", "similar.json")
    if SITE["submit_url"] and not os.environ.get("BV_SEO_OFFLINE"):
        try:
            r = json.loads(urllib.request.urlopen(SITE["submit_url"].rstrip("/") + "/?a=similar_spaces", timeout=120).read())
            if r.get("ok") and r.get("similar"): json.dump({k: r.get(k) for k in ("similar", "closed")}, open(cache, "w"), indent=0, sort_keys=True); return r
        except Exception as ex: print("similar spaces: API unreachable:", ex, file=sys.stderr)
    return json.load(open(cache)) if os.path.exists(cache) else {}
DIRECTORY = VD.load(); _SIM = fetch_similar() if DIRECTORY else {}; SIMILAR = _SIM.get("similar") or {}; VD.CLOSED.update(_SIM.get("closed") or []); DROWS = list(DIRECTORY.values())   # the public venue directory (directory.py); empty without BV_DIRECTORY
BROWSE = "us/florida/miami/venues/" if DIRECTORY else ""
def cta(vid, start, short=False):
    """(link, label) of a venue's button: check its fit, or find similar venues when we can't send it requests."""
    if vid in VD.CLOSED: return start + "?like=1", "Find similar" if short else "Find similar venues"
    return start, "Check fit" if short else "Check fit for my event"
def dhref(vid, root): return link(root, BROWSE + DIRECTORY[vid]["slug"] + "/")
PHOTOS = {}      # venue id -> its photos, written once and reused by its page and its cards
PAGE_PHOTOS = {} # page url -> photos on it, for the sitemap
def venue_photos(v, city, photos=None):
    """This venue's photos, ready to show: its own uploads if it claimed the listing, else the ones in the directory file."""
    if v["id"] in PHOTOS: return PHOTOS[v["id"]]
    d = DIRECTORY.get(v["id"]) or {}
    if not photos and d.get("photos") and "files" in d["photos"][0]: PHOTOS[v["id"]] = d["photos"]; return d["photos"]   # ready-made
    items = [dict(p, credit="") for p in photos or []] or d.get("photos") or []
    if not items: return []
    import hashlib
    cache = os.path.join(HERE, "seo", "cache", "photos"); os.makedirs(cache, exist_ok=True)
    kind, hood = d.get("kind") or v["type"] or "event space", v["neighborhood"] or city; name = PH.file_base(v["name"], kind, hood, city); out = []
    for i, p in enumerate(items[:8], 1):
        try:
            src = p.get("file")
            if not src:
                src = os.path.join(cache, hashlib.sha1(p["key"].encode()).hexdigest()[:16])
                if not os.path.exists(src): open(src, "wb").write(urllib.request.urlopen(p["url"], timeout=60).read())
            out.append(dict(PH.save(src, OUT, "media/venue/" + v["slug"], name, i), alt=PH.alt(v["name"], kind, hood, city, p.get("room") or p.get("shows") or ""), credit=p.get("credit") or ""))
        except Exception as ex: print(f"seo: photo for {v['id']} skipped: {ex}", file=sys.stderr)
    PHOTOS[v["id"]] = out
    return out

def month_name(m):
    try: return datetime.date(int(m[:4]), int(m[5:7]), 1).strftime("%B %Y")
    except Exception: return ""

def venue_rating_totals(v):
    """Top of the page: the two rating totals only, linking to the breakdown at the bottom."""
    r = v.get("ratings") or {}
    one = lambda y, label: f'<span><b>★ {y["avg"]:.1f}</b> {label} ({y["count"]})</span>' if y else ""
    parts = [x for x in (one(r.get("event"), "events"), one(r.get("working"), "working with them")) if x]
    return f'<a class="vrt" href="#ratings">{"<i class=\"sep\"> · </i>".join(parts)}</a>' if parts else ""

def venue_event_content(v, name, photos=True):
    """The middle of the page: planners' event photos (unless they already lead the page), then their reviews."""
    out = ""
    ph = (v.get("event_photos") or []) if photos else []
    if ph: out += "<div><h2>From planners' events</h2><div class=\"pics\">" + "".join(f'<img src="{e(p["url"])}" alt="{e(p.get("event_type") or "Event")} at {e(name)}" loading="lazy">' for p in ph) + "</div></div>"
    revs = v.get("reviews") or []
    if revs:
        stars = lambda x: f'<b>★ {x["stars"]:.1f}</b>' if x.get("stars") else ""
        item = lambda x: (f'<div class="rev">{stars(x)}<p>{e(x["body"])}</p>'
                          f'<div class="who">{e(" · ".join(y for y in [x.get("author"), x.get("event_type"), month_name(x.get("month") or "")] if y))} · Verified booking</div></div>')
        out += "<div><h2>Reviews</h2>" + "".join(item(x) for x in revs) + "</div>"
    return out

def venue_ratings_breakdown(v):
    """Bottom of the page: each kind of rating by question, and where the ratings come from."""
    r = v.get("ratings") or {}
    def box(k, title, who):
        y = r.get(k)
        if not y: return ""
        qs = "".join(f'<div class="q"><span>{e(q["label"])}</span><b>★ {q["avg"]:.1f}</b></div>' for q in y.get("questions") or [])
        return f'<div class="rbox"><b>{title}</b><div style="margin-top:6px"><span class="big">★ {y["avg"]:.1f}</span> <span class="sub">from {y["count"]} planner{"s" if y["count"] != 1 else ""}</span></div><p class="sub">{who}</p>{qs}</div>'
    boxes = box("event", "Events", "Planners who held their event here.") + box("working", "Working with them", "Planners who planned with this venue.")
    if not boxes and not v.get("reviews"): return ""
    return (f'<section class="vsec" id="ratings"><div class="wrap vstack"><div>' + (f'<h2>Planner ratings</h2><div class="rt2">{boxes}</div>' if boxes else "")
            + '<p class="sub" style="font-size:13px">Ratings and reviews come only from planners who used BestVenue.ai. Our team checks reviews and photos before they appear. Venues can\'t pay to change them.</p></div></div></section>')

def venue_review_schema(v):
    """Review markup only from our own planners: the event rating, and approved reviews with each planner's event rating."""
    ev, out = (v.get("ratings") or {}).get("event"), {}
    if not ev: return out
    out["@type"] = ["LocalBusiness", "EventVenue"]   # Google shows review stars for local businesses; an event venue is one
    out["aggregateRating"] = {"@type": "AggregateRating", "ratingValue": f'{ev["avg"]:.1f}', "ratingCount": ev["count"], "bestRating": "5", "worstRating": "1"}
    revs = [x for x in v.get("reviews") or [] if x.get("stars")]
    if revs: out["review"] = [dict({"@type": "Review", "author": {"@type": "Person", "name": x["author"]}, "reviewBody": x["body"],
                                    "reviewRating": {"@type": "Rating", "ratingValue": f'{x["stars"]:.1f}', "bestRating": "5", "worstRating": "1"}}, **({"datePublished": x["date"]} if x.get("date") else {})) for x in revs[:10]]
    return out

STRONG_FIT = 80
VTWO_CSS = """<style>.vtwo{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:clamp(22px,3.4vw,48px);align-items:center}.vtwo .vframe img{aspect-ratio:3/2}.vtwo h1{margin:0;font-size:clamp(30px,3.6vw,46px);line-height:1.08}.vtwo .lede{margin:10px 0 0}.vtwo .vfacts{margin:18px 0;padding:14px 0}.vtwo .vfacts b{font-size:18px}.vtwo .vcta{max-width:none;margin:0}
@media(max-width:860px){.vtwo{grid-template-columns:minmax(0,1fr)}.vtwo .vframe img{aspect-ratio:4/3}}</style>"""
# how a venue's stated event types and amenities read in a sentence (keys = the API's fixed lists)
EVENT_NOUNS = {"Corporate event": "corporate events", "Company or holiday party": "company parties", "Product launch or brand activation": "product launches",
               "Conference, meeting or offsite": "conferences", "Gallery, pop-up or exhibition": "pop-ups", "Private celebration": "private celebrations",
               "Wedding": "weddings", "Wellness or fitness": "wellness events"}
AMENITY_NOUNS = {"In-house catering": "in-house catering", "Full bar": "a full bar", "Sound and AV": "sound and AV",
                 "Stage or screen": "a stage or screen", "Outdoor area": "an outdoor area", "Parking or valet": "parking or valet", "Step-free access": "step-free access"}
def and_list(xs): xs = [x for x in xs if x]; return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""
def room_cap(r):
    parts = [f'{r["seated"]:,} seated' if r.get("seated") else "", f'{r["standing"]:,} standing' if r.get("standing") else "", f'{r["theater"]:,} theater' if r.get("theater") and not r.get("seated") else ""]
    return " or ".join(x for x in parts if x)
def seo_venue_page(c, path, v, on, vmap, vslug, vhref, base, trail, media=None):
    """One venue, from what we know and how it matched our list pages. Facts only: what the venue states and our evidenced labels."""
    vpath = path + "venues/" + vslug[v["id"]] + "/"; vurl = base + vpath; r = "../../../../../"
    start = link(r, path + "start/")
    name, hood, kind = v["name"], v["neighborhood"] or c["name"], (v["type"] or "event space")
    cap = [f'{v["seated"]:,} seated' if v.get("seated") else "", f'{v["standing"]:,} standing' if v.get("standing") else ""]
    cap = " and ".join(x for x in cap if x) or (f'{v["guests"]:,} guests' if v.get("guests") else ""); inn = v["id"] in DIRECTORY
    on = sorted(on, key=lambda t: -t[1])
    kind_l = kind.lower()
    where = hood if c["name"].lower() in hood.lower() else f"{hood}, {c['name']}"   # "Downtown Miami", not "Downtown Miami, Miami"
    lede = f"{name} is {'an' if kind_l[0] in 'aeiou' else 'a'} {kind_l} in {where}."
    rooms = [x for x in (v.get("rooms") or []) if room_cap(x)]
    evs = [EVENT_NOUNS[x] for x in (v.get("events") or []) if x in EVENT_NOUNS]
    ams = [AMENITY_NOUNS[x] for x in (v.get("amenities") or []) if x in AMENITY_NOUNS]
    own_food = "Bring our own catering" in (v.get("amenities") or [])
    if cap: lede += f" It holds up to {cap}, as the venue lists it."
    if rooms: lede += " Spaces include " + and_list([(f'{x["name"]}, {room_cap(x)}' if "(" in x["name"] else f'{x["name"]} ({room_cap(x)})') for x in rooms[:3]]) + "."
    elif v["settings"]: lede += " Spaces: " + ", ".join(x.lower() for x in v["settings"]) + "."
    if evs: lede += " The venue lists " + and_list(evs[:4]) + "."
    elif v.get("mentions"): lede += " Its website mentions " + and_list(v["mentions"][:4]) + "."
    if ams: lede += " It offers " + and_list(ams[:4]) + "."
    if own_food: lede += " Outside catering is allowed."
    fits = "".join(f'<li><a href="{link(r, path + pg["slug"] + "/")}">{e(pg["h1"])}</a><span class="mut"> · {"strong match" if fit >= STRONG_FIT else "match"} in our tool for {e(pg["for"])}</span></li>' for pg, fit in on)
    near = [x["v"] for k, x in vmap.items() if k != v["id"] and x["v"]["area"] and x["v"]["area"] == v["area"] and vhref(k, r)]
    near = sorted(near, key=lambda y: -len(vmap[y["id"]]["on"]))[:6]
    near_html = "".join(f'<a href="{vhref(y["id"], r)}">{e(y["name"])}</a>' for y in near)
    chips = "".join(f"<span>{e(x)}</span>" for x in v["settings"] + v["styles"])
    claim = ('<p class="sub vaff" style="margin-top:14px;font-size:14px">This venue manages its listing on BestVenue.ai.</p>') if v.get("claimed") else '<p class="sub vaff" style="margin-top:14px;font-size:14px">BestVenue.ai is not affiliated with this venue.</p>' + f'<p class="sub" style="margin-top:14px;font-size:14px">Own or manage {e(name)}? <a href="{link(r, "partners/")}?claim={urllib.parse.quote(v["id"])}&amp;name={urllib.parse.quote(name)}" rel="nofollow">Claim this venue</a> to add photos, capacity and the events you host.</p>'
    spaces_html = ('<div><h2>Spaces</h2><ul class="fitlist">' + "".join(f'<li><b>{e(x["name"])}</b><span class="mut"> · {e(room_cap(x))}</span></li>' for x in rooms) + '</ul><p class="sub">As the venue lists them. Confirm with the venue.</p></div>') if rooms else ""
    stat = lambda label, val: f'<div><span>{label}</span><b>{val}</b></div>'
    facts = '<div class="vfacts">' + (stat("Seated", f'{v["seated"]:,}') if v.get("seated") else "") + (stat("Standing", f'{v["standing"]:,}') if v.get("standing") else "") + (stat("Guests", f'Up to {v["guests"]:,}') if v.get("guests") and not (v.get("seated") or v.get("standing")) else "") \
        + ("" if cap else stat("Capacity", "On request")) + stat("Neighborhood", e(hood)) + (stat("Area", e(v["area"])) if v["area"] and v["area"] != hood and not inn else "") + "</div>"
    cap_ans = (f"Up to {cap}, as the venue lists it." if cap else "") + ((" " if cap else "") + "By space: " + "; ".join(f'{x["name"]}, {room_cap(x)}' for x in rooms) + "." if rooms else "")
    faqs = [(f"How many guests does {name} hold?", cap_ans or "The venue hasn't published a capacity. Tell us your guest count and we'll confirm with the venue."),
            (f"Where is {name}?", f"In {hood}, {c['name']}. The exact address comes from the venue when it contacts you."),
            *([(f"What events does {name} host?", "The venue lists " + and_list(evs) + ". Confirm your date and format with the venue.")] if evs else []),
            *([(f"What events does {name} host?", "Its website mentions " + and_list(v["mentions"]) + ". Confirm your date and format with the venue.")] if v.get("mentions") and not evs else []),
            *([(f"What events does {name} match in BestVenue.ai?", "In our matching tool: " + "; ".join(f'{pg["noun"]} ({pg["for"]})' for pg, _ in on[:3]) + ". This is our estimate, not the venue's statement. Confirm what it hosts with the venue.")] if on else [])]
    # hero photo: the venue's own (claimed, rights confirmed), swipeable when there are several;
    # otherwise Google's featured photo, loaded from Google when the page is viewed (never stored), with its credit
    media = media or {}; own = venue_photos(v, c["name"], media.get("photos")); PAGE_PHOTOS[vurl] = own
    vtrail = crumb_trail(c, base, path, ([("Venues", base + BROWSE)] if inn else []) + [(name, vurl)])
    crumbs = f'<div class="crumbs">{crumbs_html(vtrail, base, r)}</div>'
    notice = ""
    head = f'<div class="vtitle"><div><h1>{e(name)}</h1>{venue_rating_totals(v)}<p class="lede">{e(lede)}</p></div><div class="vcta"><a class="btn" href="{cta(v["id"], start)[0]}" data-venue="{e(name)}" data-venue-id="{e(v["id"])}">{cta(v["id"], start)[1]}</a>{claim}</div></div>'
    if own:
        slides = "".join(f'<figure class="slide">{PH.tag(p, r, "(max-width:700px) 100vw, 1180px", i == 0, "height:auto")}{f'<figcaption class="vcredit" style="left:12px;right:auto">Photo: {e(p["credit"])}</figcaption>' if p["credit"] else ""}</figure>' for i, p in enumerate(own))
        ctl = f'<button class="cbtn cprev" aria-label="Previous photo">‹</button><button class="cbtn cnext" aria-label="Next photo">›</button><span class="vcount"><b>1</b> / {len(own)}</span>' if len(own) > 1 else ""
        frame = f'<div class="vframe" data-carousel><div class="track">{slides}</div>{ctl}</div>'
    elif v.get("event_photos"):
        # no photos from the venue: approved photos from planners' events lead the page, each credited
        evp = v["event_photos"][:8]
        cred = lambda p: " · ".join(x for x in [p.get("author"), p.get("event_type")] if x)
        slides = "".join(f'<figure class="slide"><img src="{e(p["url"])}" sizes="(max-width:700px) 100vw, 1180px" alt="{e(p.get("event_type") or "Event")} at {e(name)}" loading="{"eager" if i == 0 else "lazy"}"{" fetchpriority=\"high\"" if i == 0 else ""}><figcaption class="vcredit" style="left:12px;right:auto">Planner photo{": " + e(cred(p)) if cred(p) else ""}</figcaption></figure>' for i, p in enumerate(evp))
        ctl = f'<button class="cbtn cprev" aria-label="Previous photo">‹</button><button class="cbtn cnext" aria-label="Next photo">›</button><span class="vcount"><b>1</b> / {len(evp)}</span>' if len(evp) > 1 else ""
        frame = f'<div class="vframe" data-carousel><div class="track">{slides}</div>{ctl}</div>'
    else: frame = ""
    # every block on a venue page is 25px from the next (vpage rules in the CSS)
    hero = f'<section class="vsec{" vhero" if frame else " vtop"}"><div class="wrap vstack">{crumbs}{frame}{head}{notice}</div></section>'
    if own and inn:   # photo and facts side by side: most venues' photos are too small to fill the page's width
        hero = f'<section class="vsec vhero"><div class="wrap vstack">{VTWO_CSS}{crumbs}<div class="vtwo">{frame}<div><h1>{e(name)}</h1>{venue_rating_totals(v)}<p class="lede">{e(lede)}</p>{facts}<div class="vcta"><div class="cta2"><a class="btn" href="{cta(v["id"], start)[0]}" data-venue="{e(name)}" data-venue-id="{e(v["id"])}">{cta(v["id"], start)[1]}</a>{VD.heart(v["id"], name, "btn ghost hs", "Save")}</div>{claim}</div></div></div></div></section>'; facts = ""
        near_html = ""; sim = [DIRECTORY[i] for i in SIMILAR[v["id"]] if i in DIRECTORY] if SIMILAR.get(v["id"]) else VD.similar(DIRECTORY[v["id"]], DROWS)
        similar_html = f'<section class="vsec vband"><div class="wrap vstack"><div>{VD.CSS}<h2>Similar spaces</h2><div class="vcs two">{"".join(VD.card(d, r, dhref(d["id"], r)) for d in sim)}</div></div></div></section>'
    else: similar_html = ""
    body = f"""<main class="vpage">{hero}
<section class="vsec"><div class="wrap vstack">{facts}{f'<div class="chips">{chips}</div>' if chips else ''}{venue_event_content(v, name, photos=bool(own))}
{spaces_html}
{f'''<div><h2>How it matches</h2><ul class="fitlist">{fits}</ul><p class="sub">Our matching tool's estimate from public information, not the venue's statement. Confirm capacity, events and availability with the venue.</p></div>''' if fits else ''}</div></section>
{similar_html}{f'<section class="vsec vband"><div class="wrap vstack"><div><h2>More in {e(v["area"])}</h2><div class="rel">{near_html}</div></div></div></section>' if near_html else ''}
{venue_ratings_breakdown(v)}
<section class="vsec vlast"><div class="wrap vstack"><div><h2>Questions</h2>{faq_html(faqs)}</div></div></section></main>
<script>{{document.querySelectorAll('[data-venue]').forEach(a=>a.addEventListener('click',()=>{{try{{sessionStorage.setItem('bv_prefill',JSON.stringify({{venue:a.dataset.venue,venue_id:a.dataset.venueId||''}}))}}catch(err){{}}}}))}}</script>
<script>{VENUE_JS}</script>"""
    venue = {"@type": "EventVenue", "name": name, "url": vurl, "address": {"@type": "PostalAddress", "addressLocality": c["name"], "addressRegion": c["state"]["name"], "addressCountry": "US"},
             **({"maximumAttendeeCapacity": max(v.get("seated") or 0, v.get("standing") or 0, v.get("guests") or 0)} if cap else {}),
             **({"image": [PH.markup(p, base) for p in own]} if own else {})}
    venue.update(venue_review_schema(v))
    # a page is worth indexing only with something specific: a stated capacity, an evidenced setting, or two or more list pages
    r_ = v.get("ratings") or {}
    # T-012: a page is indexed only with facts specific to this venue (its numbers, rooms, stated events, amenities or settings,
    # or planner ratings); matching our list pages alone reads like every other venue page and gets folded as a duplicate
    worth = bool(cap or rooms or evs or v.get("mentions") or ams or own_food or v["settings"] or r_.get("event") or r_.get("working") or v.get("reviews"))
    top = max([v.get("seated") or 0, v.get("standing") or 0, v.get("guests") or 0] + [max(x.get("seated") or 0, x.get("standing") or 0) for x in rooms])
    tkind = kind[:1].upper() + kind[1:]; tkind = f"{tkind} for up to {top:,}" if top else tkind
    desc = (lede + " Free for planners.") if len(lede) > 90 else (f"{name}: {kind_l} in {where}" + (f", up to {cap}" if cap else "") + ". See where it fits and check it for your event. Free for planners.")
    desc = desc[:300]
    write(vpath + "index.html", page(f"{name} | {tkind} in {where} | {SITE['brand']}", desc, vurl, body, r,
          {"@context": "https://schema.org", "@graph": [crumbs_schema(vtrail), venue, faq_schema(faqs)]}, "index,follow" if worth and has_venue_page(v["id"]) else "noindex,follow", mcta=cta(v["id"], start)[0], mcta_label=cta(v["id"], start)[1], mcta_venue=name, mcta_venue_id=v["id"], image=base + own[0]["src"] if own else None))

def build():
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(os.path.join(HERE, "static"), OUT, dirs_exist_ok=True); VD.copy_photos(OUT)
    base = f"https://{SITE['domain']}/"
    cities = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(HERE, "cities", "*.json")))]
    live = [c for c in cities if c.get("live")]
    urls = [base]; org = {"@type": "Organization", "name": SITE["brand"], "url": base}
    cpath = lambda c: f'{c["country"]["slug"]}/{c["state"]["slug"]}/{c["slug"]}/'

    # ---------- homepage ----------
    city_opts = "".join(f'<option value="{link("", cpath(c) + "start/")}">{e(c["name"])}, {e(c["state"]["name"])}</option>' for c in live)
    cats = "".join(f'<a class="cat" href="{link("", cpath(live[0]) + "start/")}" data-type="{e(QUIZ_TYPES[n])}">{icon(k)}{e(n)}</a>' for n, k in CATS)
    cityc = "".join(f'<a class="citycard" href="{link("", cpath(c))}"><div class="img">{art("city", c["name"] + " skyline illustration")}</div><div class="body"><span class="live">Live</span><h3 style="font-size:24px">{e(c["name"])}</h3><p class="sub" style="margin:6px 0 0">Find a venue ›</p></div></a>' for c in live)
    home_faq = FAQ_COMMON[:4]
    body = f"""<main>
<section class="hero dark"><div class="wrap"><div><h1>Find the right venue for your <em>next event</em>.</h1>
<p class="lede">Venues that fit, with your event laid out in each. Free for planners.</p>
{search_form("", city_opts)}
<div class="popular">Popular: {''.join(f'<a href="{link("", cpath(live[0]) + "start/")}" data-type="{e(QUIZ_TYPES[n])}">{e(n)}</a>' for n, _ in CATS[:3])}</div></div>
{heart_hero('')}</div></section>
{VD.teaser(DROWS, '', dhref, link('', BROWSE), live[0]['name']) if DIRECTORY else ''}
<section class="band{' alt' if DIRECTORY else ''}" id="what"><div class="wrap"><h2>More than a list of venues</h2>{gets_html()}</div></section>
{why_ai(link('', 'us/florida/miami/start/'))}
<section class="band alt"><div class="wrap"><h2>What are you planning?</h2><div class="cats">{cats}</div></div></section>
<section class="band alt" id="how"><div class="wrap"><h2>How it works</h2>{STEPS_HTML}</div></section>
<section class="band" id="cities"><div class="wrap"><h2>Cities</h2>{cityc}</div></section>
<section class="band venues" id="venues"><div class="wrap"><h2>Own or manage a space?</h2><p class="sub">Meet planners with their date, budget and vision ready.</p><a class="btn green" href="{link('', 'partners/')}">List your space</a></div></section>
<section class="band"><div class="wrap" style="max-width:860px"><h2>Questions</h2>{faq_html(home_faq)}</div></section>
</main>
<script>{{document.querySelectorAll('[data-type]').forEach(a=>a.addEventListener('click',()=>{{try{{sessionStorage.setItem('bv_prefill',JSON.stringify({{type:a.dataset.type}}))}}catch(e){{}}}}))}}</script>"""
    schema = {"@context": "https://schema.org", "@graph": [org, {"@type": "WebSite", "name": SITE["brand"], "url": base}, faq_schema(home_faq)]}
    write("index.html", page(f"{SITE['brand']} | Find the right venue for your event", "Tell us about your event and get matched venues with floor plans laid out for your guests. Free for planners.", base, body, "", schema))

    # ---------- hubs (noindex until 2+ live cities) ----------
    by = {}
    for c in live: by.setdefault((c["country"]["slug"], c["country"]["name"]), {}).setdefault((c["state"]["slug"], c["state"]["name"]), []).append(c)
    def hub(path, root, title, h1, crumbs, cards, idx, trail):
        url = base + path
        body = f'<main><section class="hero" style="padding-bottom:24px"><div class="wrap" style="display:block"><div class="crumbs">{crumbs}</div><h1>{e(h1)}</h1></div></section><section class="band" style="padding-top:12px"><div class="wrap">{cards}</div></section></main>'
        write(path + "index.html", page(title, h1 + ", matched to your event.", url, body, root, {"@context": "https://schema.org", "@graph": [crumbs_schema(trail)]}, "index,follow" if idx else "noindex,follow"))
        if idx: urls.append(url)
    for (cs, cn), states in by.items():
        n = sum(len(v) for v in states.values())
        cards = "".join(f'<a class="citycard" style="margin-bottom:16px" href="{link("../", cs + "/" + ss + "/")}"><div class="img">{art("city")}</div><div class="body"><h3 style="font-size:22px">{e(sn)}</h3><p class="sub" style="margin:0">{len(v)} cit{"y" if len(v)==1 else "ies"}</p></div></a>' for (ss, sn), v in states.items())
        hub(f"{cs}/", "../", f"Event venues in the {cn} | {SITE['brand']}", f"Event venues in the {cn}", f'<a href="{link("../","")}">Home</a> / {e(cn)}', cards, n >= 2, [("Home", base), (cn, f"{base}{cs}/")])
        for (ss, sn), cl in states.items():
            cards = "".join(f'<a class="citycard" style="margin-bottom:16px" href="{link("../../", cpath(c))}"><div class="img">{art("city")}</div><div class="body"><span class="live">Live</span><h3 style="font-size:22px">{e(c["name"])}</h3><p class="sub" style="margin:0">{e(c["lede"])}</p></div></a>' for c in cl)
            hub(f"{cs}/{ss}/", "../../", f"Event venues in {sn} | {SITE['brand']}", f"Event venues in {sn}", f'<a href="{link("../../","")}">Home</a> / <a href="{link("../../", cs + "/")}">{e(cn)}</a> / {e(sn)}', cards, len(cl) >= 2, [("Home", base), (cn, f"{base}{cs}/"), (sn, f"{base}{cs}/{ss}/")])

    # ---------- city pages + quiz ----------
    quiz_urls = {}   # city → its quiz page
    quiz_tpl = open(os.path.join(HERE, "templates", "quiz.html")).read().replace("/*{{SEEN}}*/", VD.SEEN_JS)
    for c in live:
        cs, ss, path = c["country"]["slug"], c["state"]["slug"], cpath(c); url = base + path; root = "../../../"
        start = link(root, path + "start/")
        venues = load_venues(c["slug"])
        vcards = "".join(f'<a class="vcard" href="{link(root, path + "venues/" + v["slug"] + "/")}"><div class="ph">{photo(v, 0)}</div><div class="body">{'<span class="badge">Template preview</span>' if v.get("status") == "example" else ""}<h3>{e(v["name"])}</h3><p>{e(v["neighborhood"])}</p><p>Up to {v["capacity"].get("seated", "–")} seated · {v["capacity"].get("standing", "–")} standing</p></div></a>' for v in venues)
        venues_sec = f'<section class="band" id="venues-list"><div class="wrap"><h2>Venues in {e(c["name"])}</h2><p class="sub">A selection of spaces in our network. Tell us about your event and we\'ll match the ones that fit.</p><div class="vcards">{vcards}</div></div></section>' if venues else ""
        hoods = "".join(f'<div class="tile"><div class="img">{art(HOOD_ART[i % len(HOOD_ART)], h["name"])}</div><div class="body"><h3>{e(h["name"])}</h3><p>{e(h["text"])}</p><span class="for"><b>Good for:</b> {e(h["good_for"])}</span></div></div>' for i, h in enumerate(c["neighborhoods"]))
        cats = "".join(f'<a class="cat" href="{start}" data-type="{e(QUIZ_TYPES[n])}">{icon(k)}{e(n)}</a>' for n, k in CATS)
        bands = "".join(f'<div class="bandrow"><b>{e(l)}</b><span>{e(d)}</span></div>' for l, d in BANDS)
        faqs = FAQ_COMMON + [(f"Which areas of {c['name']} do you cover?", f"We match spaces across {', '.join(c['areas'][:-1])} and {c['areas'][-1]}.")]
        body = f"""<main>
<section class="hero dark"><div class="wrap"><div><div class="crumbs"><a href="{link(root, '')}">Home</a> / <a href="{link(root, cs + '/')}">{e(c['country']['name'])}</a> / <a href="{link(root, cs + '/' + ss + '/')}">{e(c['state']['name'])}</a> / {e(c['name'])}</div>
<h1>{e(c['headline'])}</h1><p class="lede">{e(c['lede'])}</p>{search_form(start, "")}</div>{heart_hero(root)}</div></section>
<section class="band"><div class="wrap"><h2>What you get for your {e(c['name'])} event</h2>{gets_html()}</div></section>
{why_ai(start, c['name'])}
<section class="band alt"><div class="wrap"><h2>What are you planning in {e(c['name'])}?</h2><p class="sub">Pick an event type to start.</p><div class="cats">{cats}</div></div></section>
{venues_sec}
<section class="band"><div class="wrap"><h2>Where to host an event in {e(c['name'])}</h2><p class="sub">Every area has its own character. Tell us which ones you like and we'll match within them.</p><div class="tiles">{hoods}</div></div></section>
<section class="band alt" id="how"><div class="wrap"><h2>How it works</h2>{STEPS_HTML}</div></section>
<section class="band alt"><div class="wrap" style="max-width:900px"><h2>What your budget gets you</h2><p class="sub">Total event budget: venue, catering, rentals and production together.</p><div class="bandrows">{bands}</div></div></section>
<section class="band"><div class="wrap" style="max-width:900px"><h2>When to book in {e(c['name'])}</h2><p class="sub">{e(c['timing'])}</p><a class="btn" href="{start}">Find my venue</a></div></section>
<section class="band alt"><div class="wrap" style="max-width:860px"><h2>Questions</h2>{faq_html(faqs)}</div></section>
</main>
<script>{{document.querySelectorAll('[data-type]').forEach(a=>a.addEventListener('click',()=>{{try{{sessionStorage.setItem('bv_prefill',JSON.stringify({{type:a.dataset.type}}))}}catch(e){{}}}}))}}</script>"""
        trail = [("Home", base), (c["country"]["name"], f"{base}{cs}/"), (c["state"]["name"], f"{base}{cs}/{ss}/"), (c["name"], url)]
        service = {"@type": "Service", "name": f"Event venue matching in {c['name']}", "serviceType": "Event venue matching", "provider": org,
                   "areaServed": {"@type": "City", "name": c["name"], "containedInPlace": {"@type": "State", "name": c["state"]["name"]}}}
        # list pages first, so the city page can link the ones that made it
        cfg_path = os.path.join(HERE, "seo", c["slug"] + ".json")
        listed = []
        if os.path.exists(cfg_path):
            cfg = json.load(open(cfg_path)); data = fetch_seo(c, cfg)
            by_slug = {p["slug"]: p for p in cfg["pages"]}
            if DIRECTORY and not data: sys.exit("The venue directory needs the list pages' data: set BV_BUILD_TOKEN, or build once online first")
            if data:
                for p in data["pages"].values(): p["venues"] = [VD.as_venue(DIRECTORY[v["id"]], v) if v["id"] in DIRECTORY else v for v in p["venues"]]
                # indexed only with enough venues, and only if it isn't mostly the same venues as a page listed before it
                kept = []
                for pg in cfg["pages"]:
                    vs = [v for v in (data["pages"].get(pg["slug"]) or {}).get("venues") or [] if v["id"] not in cfg.get("exclude", [])]
                    ids = {v["id"] for v in vs}
                    if pg.get("hold"): continue
                    if len(vs) < cfg.get("min_venues", 8): continue
                    twin = next((k for k, kid in kept if len(ids & kid) > cfg.get("max_overlap", 0.6) * min(len(ids), len(kid))), None)
                    if twin: print(f"seo: {pg['slug']} noindex, mostly the same venues as {twin}", file=sys.stderr); continue
                    kept.append((pg["slug"], ids)); listed.append(pg)
                # every venue on an indexed list page, with the pages it's on: these are the venue page candidates
                vmap, vslug, used = {}, {}, set()
                for pg in listed:
                    for v in (data["pages"].get(pg["slug"]) or {}).get("venues") or []:
                        if v["id"] in cfg.get("exclude", []): continue
                        vmap.setdefault(v["id"], {"v": v, "on": []})["on"].append((pg, v.get("fit", 0)))
                for vid, d in DIRECTORY.items():
                    if vid not in cfg.get("exclude", []): vmap.setdefault(vid, {"v": VD.as_venue(d), "on": []}); vslug[vid] = d["slug"]; used.add(d["slug"])
                for vid, x in sorted(vmap.items()):
                    if vid in vslug: continue
                    sl = x["v"]["slug"] or vid.lower()
                    if sl in used: sl = sl + "-" + vid.lower()
                    used.add(sl); vslug[vid] = sl
                vhref = lambda vid, r: link(r, path + "venues/" + vslug[vid] + "/") if vid in vslug and (vid in DIRECTORY or has_venue_page(vid)) else None
                for pg in cfg["pages"]:
                    vs = [v for v in (data["pages"].get(pg["slug"]) or {}).get("venues") or [] if v["id"] not in cfg.get("exclude", [])]
                    if DIRECTORY:   # cards with photos; venues without one only fill a short page (what gets indexed is decided above, on all of them)
                        withph = [v for v in vs if v["id"] in DIRECTORY]; vs = withph + ([] if len(withph) >= cfg.get("min_venues", 8) else [v for v in vs if v["id"] not in DIRECTORY])
                    lpath = path + pg["slug"] + "/"; lurl = base + lpath; lroot = "../../../../"
                    q = "?" + "&".join(x for x in [("type=" + urllib.parse.quote(pg["type"])) if pg.get("type") else "", f'guests={pg["guests"]}'] if x)
                    lstart = link(lroot, path + "start/") + q
                    top, seated, standing = seo_facts(vs); n = len(vs)
                    where = f", mostly in {plural_areas(top)}" if top else ""
                    capline = f" Listed seated capacity runs from {seated[0]:,} to {seated[-1]:,} guests." if len(seated) >= 2 else ""
                    intro = f"{n} {pg['noun']} in {c['name']} that fit {pg['for']}{where}.{capline}"
                    faqs_l = [(f"How many {pg['noun']} are there in {c['name']}?", f"This page lists {n} that fit {pg['for']}. Tell us your date, guest count and budget and we match from every venue in our network, including ones not shown here.")]
                    if top: faqs_l.append((f"Which areas have the most {pg['noun']}?", f"Among the venues on this page: {plural_areas(top)}."))
                    if len(seated) >= 2 or len(standing) >= 2:
                        parts = [f"seated from {seated[0]:,} to {seated[-1]:,} guests" if len(seated) >= 2 else "", f"standing from {standing[0]:,} to {standing[-1]:,}" if len(standing) >= 2 else ""]
                        faqs_l.append(("How many guests do they hold?", "Where the venue lists it: " + " and ".join(x for x in parts if x) + "."))
                    faqs_l.append(FAQ_COMMON[0])
                    rel_ids = list(dict.fromkeys(pg.get("related", []) + (pg.get("related_more", []) if released("crosslinks") else [])))
                    rel = [by_slug[r] for r in rel_ids if r in by_slug and by_slug[r] in listed and r != pg["slug"]][:6]
                    rel_html = "".join(f'<a href="{link(lroot, path + r["slug"] + "/")}">{e(r["h1"])}</a>' for r in rel)
                    lbody = f"""<main><section class="hero" style="padding-bottom:18px"><div class="wrap" style="display:block">
<div class="crumbs">{crumbs_html(crumb_trail(c, base, path, [(pg["h1"], lurl)]), base, lroot)}</div>
<h1>{e(pg['h1'])}</h1><p class="lede">{e(intro)}</p><a class="btn" href="{lstart}">Get matched for your date</a></div></section>
<section class="band" style="padding-top:18px"><div class="wrap">{LVP_CSS if any(venue_photos(v, c['name']) for v in vs) else ''}<div class="lvs">{''.join(seo_card(v, lstart, lroot, vhref(v["id"], lroot), c["name"]) for v in vs)}</div>
<p class="sub" style="margin-top:18px">Chosen by the same matching as our planner quiz, for {e(pg['for'])}. Your shortlist changes with your date, guests and budget.</p></div></section>
{f'<section class="band alt"><div class="wrap"><h2>More in {e(c["name"])}</h2><div class="rel">{rel_html}</div></div></section>' if rel_html else ''}
<section class="band"><div class="wrap" style="max-width:860px"><h2>Questions</h2>{faq_html(faqs_l)}</div></section></main>
<script>{{document.querySelectorAll('[data-venue]').forEach(a=>a.addEventListener('click',()=>{{try{{sessionStorage.setItem('bv_prefill',JSON.stringify({{venue:a.dataset.venue,venue_id:a.dataset.venueId||''}}))}}catch(err){{}}}}))}}</script>"""
                    ltrail = crumb_trail(c, base, path, [(pg["h1"], lurl)])
                    items = {"@type": "ItemList", "name": pg["h1"], "numberOfItems": n, "itemListElement": [dict({"@type": "ListItem", "position": i + 1, "name": v["name"]}, **({"url": base + path + "venues/" + vslug[v["id"]] + "/"} if vhref(v["id"], "") else {})) for i, v in enumerate(vs)]}
                    desc = f"{n} {pg['noun']} in {c['name']} matched for {pg['for']}. See capacity and area, then get matched for your date. Free for planners."
                    title = pg["title"] if len(pg["title"]) > 52 else pg["title"] + " | " + SITE["brand"]
                    write(lpath + "index.html", page(title, desc, lurl, lbody, lroot, {"@context": "https://schema.org", "@graph": [crumbs_schema(ltrail), items, faq_schema(faqs_l)]},
                          "index,follow" if pg in listed else "noindex,follow", mcta=lstart))
                # ---------- data venue pages (staged batches) ----------
                for vid, x in vmap.items():
                    if not (vid in DIRECTORY or has_venue_page(vid)): continue
                    seo_venue_page(c, path, x["v"], x["on"], vmap, vslug, vhref, base, trail, (data.get("media") or {}).get(vid))
        if DIRECTORY:
            rows = [d for d in DROWS if d["id"] in vslug]; dpath = path + "venues/"; durl = base + dpath; droot = "../../../../"; dtrail = crumb_trail(c, base, path, [("Venues", durl)])
            ds = sum(1 for d in rows if d["kind"] == "Event space")
            write(dpath + "index.html", page(f"Browse {len(rows)} Event Venues in {c['name']} | {SITE['brand']}", f"See photos, capacity and area for {len(rows)} places to host an event in {c['name']}: event spaces, rooftops, gardens, studios, restaurants and more. Free for planners.", durl,
                  VD.browse_page(rows, droot, dhref, link(droot, path + "start/"), crumbs_html(dtrail, base, droot), c["name"]), droot,
                  {"@context": "https://schema.org", "@graph": [crumbs_schema(dtrail), {"@type": "ItemList", "name": f"Event venues in {c['name']}", "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": d["name"], "url": base + dpath + d["slug"] + "/"} for i, d in enumerate([d for d in rows if has_venue_page(d["id"])])]}]}, mcta=link(droot, path + "start/"), mcta_label="Find my venue"))
        if released("hood_tiles"):   # each area tile links to that area's list page
            for area, slug in cfg.get("area_pages", {}).items() if listed else []:
                if slug in [pg["slug"] for pg in listed]: body = body.replace(f"<h3>{e(area)}</h3>", f'<h3><a href="{link(root, path + slug + "/")}" style="color:inherit">{e(area)}</a></h3>', 1)
        for slug in (cfg.get("popular", []) if listed else []):
            pgp = next((x for x in listed if x["slug"] == slug), None)
            if pgp: POPULAR.append((pgp["h1"], path + slug + "/"))
        browse = "".join(f'<a href="{link(root, path + pg["slug"] + "/")}">{e(pg["h1"].replace(" in " + c["name"], ""))}</a>' for pg in listed)
        if browse: body = body.replace('<section class="band alt" id="how">', (VD.teaser(DROWS, root, dhref, link(root, BROWSE), c["name"]) if DIRECTORY else "") + f'<section class="band" id="browse"><div class="wrap"><h2>{e(c["name"]) + " venue guides" if DIRECTORY else "Browse " + e(c["name"]) + " venues"}</h2><div class="rel">{browse}</div></div></section>\n<section class="band alt" id="how">', 1)
        write(path + "index.html", page(f"Event Venues in {c['name']} | Matched to Your Event | {SITE['brand']}", c["meta_description"], url, body, root,
              {"@context": "https://schema.org", "@graph": [crumbs_schema(trail), service, faq_schema(faqs)]}, mcta=start))
        urls.append(url)

        # ---------- venue pages ----------
        for v in venues:
            vpath = path + "venues/" + v["slug"] + "/"; vroot = "../../../../../"; vurl = base + vpath
            outdir = os.path.join(OUT, vpath); os.makedirs(outdir, exist_ok=True)
            plans = starter_layouts(v, outdir)
            vstart = link(vroot, path + "start/")
            gal = "".join(f"<div>{photo(v, k, 'Venue photo' if k else 'Cover photo')}</div>" for k in range(5))
            facts = f'<div class="facts"><div class="fact"><b>{v["capacity"].get("seated","–")}</b><span>seated (venue-stated)</span></div><div class="fact"><b>{v["capacity"].get("standing","–")}</b><span>standing</span></div><div class="fact"><b>{v["sqft"]:,}</b><span>sq ft</span></div></div>'
            areas = "".join(f'<span class="{"on" if a == v["neighborhood"] else ""}">{e(a)}</span>' for a in c["areas"])
            hood = next((h for h in c["neighborhoods"] if h["name"] == v["neighborhood"]), None)
            plan_html = "".join(f'<figure class="plan"><img src="{e(img)}" alt="Starter floor plan: {e(t)} for {g} guests at {e(v["name"])}" loading="lazy"><figcaption class="cap"><b>{e(t)} · {g} guests</b><a href="{e(pdf)}">Download PDF</a></figcaption></figure>' for t, g, img, pdf in plans)
            banner = '<p class="badge">Template preview: example content, not a real venue</p>' if v.get("status") == "example" else ""
            body = f"""<main><div class="wrap" style="padding-top:22px">
<div class="crumbs"><a href="{link(vroot, '')}">Home</a> / <a href="{link(vroot, path)}">{e(c['name'])}</a> / {e(v['name'])}</div>{banner}
<div class="gallery">{gal}</div>
<div class="vhead"><div><h1 style="font-size:clamp(28px,4vw,42px);margin:0">{e(v['name'])}</h1><p class="sub" style="margin:6px 0 0">{e(v['neighborhood'])}, {e(c['name'])}</p></div></div>
<div class="vlayout"><div>
<p class="lede" style="max-width:none">{e(v['description'])}</p>{facts}
<h3 style="margin-top:22px">What's included</h3><ul class="amen">{''.join(f'<li>{e(a)}</li>' for a in v['amenities'])}</ul>
<h3 style="margin-top:22px">Catering</h3><p class="sub" style="margin:4px 0 0">{e(v['catering'])}</p>
<h2 style="margin-top:42px">Starter floor plans</h2><p class="sub">Generated from this venue's floor plan. Your version is laid out for your exact guest count and setup.</p>
<div class="plans">{plan_html}</div>
<h2 style="margin-top:42px">Location</h2>
<div class="loc"><b>{e(v['neighborhood'])}</b><p class="sub" style="margin:6px 0 0">{e(hood['text'] if hood else '')} The exact address is shared when the venue contacts you.</p><div class="areas">{areas}</div></div>
</div>
<aside class="book"><h3 style="font-size:20px">Interested in this space?</h3><p class="sub" style="margin:6px 0 16px">Tell us about your event. Venues that fit contact you within 3 business days.</p>
<a class="btn" href="{vstart}" data-venue="{e(v['name'])}">Check fit for my event</a><p class="note" style="font-size:13px;color:var(--muted);margin-top:10px">Free for planners.</p></aside>
</div></div>
<section class="band"></section></main>
<script>{{document.querySelectorAll('[data-venue]').forEach(a=>a.addEventListener('click',()=>{{try{{sessionStorage.setItem('bv_prefill',JSON.stringify({{venue:a.dataset.venue,venue_id:a.dataset.venueId||''}}))}}catch(err){{}}}}))}}</script>"""
            vschema = {"@context": "https://schema.org", "@graph": [crumbs_schema([("Home", base), (c["name"], url), (v["name"], vurl)]),
                       {"@type": "EventVenue", "name": v["name"], "description": v["description"], "maximumAttendeeCapacity": v["capacity"].get("standing"),
                        "address": {"@type": "PostalAddress", "addressLocality": c["name"], "addressRegion": c["state"]["name"], "addressCountry": "US"}}]}
            live_v = v.get("status") == "live"
            write(vpath + "index.html", page(f"{v['name']} | Event Venue in {v['neighborhood']}, {c['name']} | {SITE['brand']}", v["description"][:155], vurl, body, vroot, vschema,
                  "index,follow" if live_v else "noindex,nofollow", mcta=vstart))
            if live_v: urls.append(vurl)
        cfg = {"name": c["name"], "label": city_label(c), "slug": c["slug"], "areas": c["areas"], "sample": c["sample"], "home": link("../../../../", "")}
        quiz_urls[city_label(c)] = "/" + path + "start/"
        write(path + "start/index.html", quiz_tpl.replace("{{GADS_LEAD}}", GADS_LEAD).replace("{{TS_SITEKEY}}", SITE["turnstile_sitekey"]).replace("{{CITY_NAME}}", e(c["name"])).replace("{{CANONICAL}}", url + "start/").replace("{{CITY_JSON}}", json.dumps(cfg, ensure_ascii=False)).replace('const SUBMIT_URL = "";', "const SUBMIT_URL = " + json.dumps(SITE["submit_url"]) + "; const SUBMIT_SECRET = " + json.dumps(SITE["submit_secret"]) + ";").replace("</head>", GADS_TAG + "</head>", 1))


    # ---------- venue partner onboarding ----------
    areas_all = sorted({a for c in live for a in c["areas"]})
    ob = open(os.path.join(HERE, "templates", "onboard.html")).read()
    ob = ob.replace("{{CANONICAL}}", base + "partners/").replace("{{HOME}}", link("../", "")).replace("{{AREAS}}", json.dumps(areas_all, ensure_ascii=False)).replace("{{CITIES}}", e(", ".join(c["name"] for c in live))).replace('const SUBMIT_URL = "";', "const SUBMIT_URL = " + json.dumps(SITE["submit_url"]) + "; const SUBMIT_SECRET = " + json.dumps(SITE["submit_secret"]) + ";")
    write("partners/index.html", ob); urls.append(base + "partners/")

    # ---------- legal: terms of use and privacy policy ----------
    for slug, title, desc in (("terms", "Terms of Use", "The terms for using BestVenue.ai, including how venue listings work and binding individual arbitration."),
                              ("privacy", "Privacy Policy", "How BestVenue.ai collects, uses and shares information.")):
        html = open(os.path.join(HERE, "legal", slug + ".html")).read().replace("{{PRIVACY}}", link("../", "privacy/")).replace("{{TERMS}}", link("../", "terms/"))
        write(slug + "/index.html", page(f"{title} | {SITE['brand']}", desc, base + slug + "/", f'<main class="legalpage"><div class="wrap" style="max-width:820px;display:block">{html}</div></main>', "../",
              {"@context": "https://schema.org", "@graph": [org]}, "index,follow"))
        urls.append(base + slug + "/")

    # ---------- venue partner pages: login, portal, claim, survey (signed links; never indexed) ----------
    vp = open(os.path.join(HERE, "templates", "venues.html")).read().replace("{{API}}", SITE["submit_url"]).replace("{{CITIES}}", json.dumps([city_label(c) for c in live]))
    write("venues/index.html", vp)

    # ---------- team admin (sign-in by emailed link; never indexed) ----------
    write("admin/index.html", open(os.path.join(HERE, "templates", "admin.html")).read().replace("{{API}}", SITE["submit_url"]))

    # ---------- planner event page (private, signed link from email; never indexed) ----------
    ev = open(os.path.join(HERE, "templates", "event.html")).read().replace("{{API}}", SITE["submit_url"]).replace("{{GADS_LEAD}}", GADS_LEAD).replace("{{QUIZ_URLS}}", json.dumps(quiz_urls))
    write("m/index.html", page(f"Your event | {SITE['brand']}", "Your event, your matches and the venues that want to host it.", base + "m/", ev, "../", {"@context": "https://schema.org", "@graph": [org]}, "noindex,nofollow"))
    # where every planner lands right after confirming their email, whatever the city (the ads conversion page)
    write("confirmed/index.html", page(f"You're confirmed | {SITE['brand']}", "Your event is confirmed.", base + "confirmed/", ev, "../", {"@context": "https://schema.org", "@graph": [org]}, "noindex,nofollow"))
    # look up an event by Event ID and last name (same page, no key)
    write("track/index.html", page(f"Track my event | {SITE['brand']}", "Look up your event with your Event ID and last name.", base + "track/", ev, "../", {"@context": "https://schema.org", "@graph": [org]}, "noindex,follow"))
    # site-wide footer links to the main list pages (staged), filled in now that every page is known
    for f in glob.glob(os.path.join(OUT, "**", "*.html"), recursive=True):
        h = open(f).read()
        if "<!--POPULAR:" not in h: continue
        def pop(m):
            if not (released("footer") and POPULAR): return ""
            return '<br><span style="opacity:.8">Popular in Miami:</span> ' + " · ".join(f'<a href="{link(m.group(1), p)}" style="color:inherit">{e(t)}</a>' for t, p in POPULAR)
        open(f, "w").write(re.sub(r"<!--POPULAR:([^>]*)-->", pop, h))
    # sitemap and uniqueness check from the pages actually written: every indexable page, and no two share a title, description or H1
    pages_idx, seen, dupes = [], {}, []
    for f in sorted(glob.glob(os.path.join(OUT, "**", "index.html"), recursive=True)):
        h = open(f).read()
        rb = re.search(r'<meta name="robots" content="([^"]*)"', h)
        if rb and "noindex" in rb.group(1): continue
        can = re.search(r'<link rel="canonical" href="([^"]+)"', h)
        if not can: continue
        title = re.search(r"<title>(.*?)</title>", h, re.S); desc = re.search(r'<meta name="description" content="([^"]*)"', h); h1 = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S)
        pages_idx.append(can.group(1))
        for k, v in (("title", title), ("description", desc), ("h1", h1)):
            val = re.sub(r"<[^>]+>|\s+", " ", v.group(1)).strip().lower() if v else ""
            if not val: continue
            if (k, val) in seen: dupes.append(f"{k} '{val}' on {seen[(k, val)]} and {can.group(1)}")
            seen[(k, val)] = can.group(1)
    if dupes: sys.exit("Duplicate page fields:\n  " + "\n  ".join(dupes))
    today = TODAY
    pub = os.path.join(HERE, "..", "public")
    old_mod = dict(re.findall(r"<loc>([^<]+)</loc><lastmod>([^<]+)</lastmod>", open(os.path.join(pub, "sitemap.xml")).read())) if os.path.exists(os.path.join(pub, "sitemap.xml")) else {}
    def lastmod(u):   # a page keeps its date unless its HTML changed since the published build
        rel = u.replace(base, "") + "index.html"; a, b = os.path.join(OUT, rel), os.path.join(pub, rel)
        return old_mod.get(u, today) if os.path.exists(b) and open(a).read() == open(b).read() else today
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n' + "".join(f"  <url><loc>{u}</loc><lastmod>{lastmod(u)}</lastmod>{PH.sitemap_entries(PAGE_PHOTOS.get(u) or [], base)}</url>\n" for u in sorted(set(pages_idx), key=lambda u: (u.count("/"), u))) + "</urlset>\n")
    print(f"sitemap: {len(set(pages_idx))} pages")
    # search engines and AI answers stay welcome (they send planners); tools that copy whole sites are not
    copiers = ["Bytespider", "Scrapy", "HTTrack", "WebCopier", "SiteSnagger", "WebZIP", "Offline Explorer", "Teleport", "WebReaper", "img2dataset", "ImagesiftBot", "Diffbot", "omgili", "omgilibot", "magpie-crawler", "DataForSeoBot", "MJ12bot", "BLEXBot", "python-requests", "Wget", "curl"]
    write("robots.txt", "User-agent: *\nAllow: /\nDisallow: /m/\nDisallow: /confirmed/\nDisallow: /admin/\nDisallow: /venues/\n\n" + "".join(f"User-agent: {x}\n" for x in copiers) + f"Disallow: /\n\nSitemap: {base}sitemap.xml\n")
    print("built", OUT)

build()
