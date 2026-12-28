"""Venue photos on the site, built to be found in image search.

- the file name says what the picture is: the-club-of-knights-event-venue-coral-gables-miami-1.webp
- each photo comes in three widths, so a phone never downloads a desktop image
- the alt text says what is shown and where; width and height are always set, so the page doesn't jump
- the page's markup carries an ImageObject with the credit, and the sitemap lists every photo

Only photos we may show get here: the venue's own (claimed, rights confirmed), planners' approved photos, or, when
BV_DIRECTORY points at a file, photos the owner of the site decided to publish with a credit. Never Google's.
"""
import html, json, os, re, sys, unicodedata

WIDTHS = (480, 960, 1600)
QUALITY = 74
e = html.escape

def slug(s, n=80):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower().replace("&", " and ").replace("'", "")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:n].strip("-")

def place(hood, city):
    return hood if city.lower() in (hood or "").lower() else ", ".join(x for x in (hood, city) if x)

def file_base(name, kind, hood, city):
    """venue-kind-area-city, without repeating a word the name already has ('Wynwood Studios')."""
    out = slug(name, 48).split("-")
    for part in (kind, hood, city):
        out += [w for w in slug(part).split("-") if w and w not in out and w not in ("or", "and", "the")]
    return "-".join(out)[:90].strip("-")

def alt(name, kind, hood, city, shows=""):
    k = kind[:1].lower() + kind[1:]
    return f"{shows + ' at ' if shows else ''}{name}, {'an' if k[0] in 'aeiou' else 'a'} {k} in {place(hood, city)}"

def save(src, out_dir, rel_dir, base, i, widths=WIDTHS):
    """Write one photo in every width it is big enough for. Returns what the page needs to show it."""
    from PIL import Image, ImageCms, ImageOps
    import io
    im = ImageOps.exif_transpose(Image.open(src))
    icc = im.info.get("icc_profile")
    im = im.convert("RGB")
    if icc:
        try: im = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB"))
        except Exception: pass
    W, H = im.size; files = []
    for w in widths:
        w = min(w, W)
        if files and w <= files[-1][1]: continue
        h = round(H * w / W); rel = f"{rel_dir}/{base}-{i}-{w}.webp"; f = os.path.join(out_dir, rel)
        os.makedirs(os.path.dirname(f), exist_ok=True); im.resize((w, h), Image.LANCZOS).save(f, "WEBP", quality=QUALITY, method=5); files.append((rel, w, h))
    return {"files": files, "src": files[-1][0], "w": files[-1][1], "h": files[-1][2]}

def tag(p, root, sizes, eager=False, style=""):
    srcset = ", ".join(f"{e(root + f)} {w}w" for f, w, _ in p["files"])
    mid = p["files"][min(1, len(p["files"]) - 1)][0]
    return (f'<img src="{e(root + mid)}" srcset="{srcset}" sizes="{e(sizes)}" width="{p["w"]}" height="{p["h"]}" alt="{e(p["alt"])}"'
            + (' loading="eager" fetchpriority="high"' if eager else ' loading="lazy"') + ' decoding="async"' + (f' style="{style}"' if style else "") + ">")

def markup(p, base):
    out = {"@type": "ImageObject", "contentUrl": base + p["src"], "width": p["w"], "height": p["h"], "caption": p["alt"]}
    if p.get("credit"): out["creditText"] = p["credit"]
    return out

def sitemap_entries(photos, base):
    return "".join(f"<image:image><image:loc>{e(base + p['src'])}</image:loc></image:image>" for p in photos)

def directory():
    """Photos the site owner decided to publish, by venue id. The file stays off this (public) repository."""
    f = os.environ.get("BV_DIRECTORY")
    if not f: return {}
    if not os.path.exists(f): sys.exit("BV_DIRECTORY: no such file: " + f)
    return {v["id"]: v for v in json.load(open(f))}
