#!/usr/bin/env python3
"""Build TradeStackGuide static site from data/*.json into dist/. No dependencies."""
import json, re, shutil, html, zlib
from pathlib import Path
R = Path(__file__).parent; D = R/"data"; OUT = R/"dist"
site = json.loads((D/"site.json").read_text()); aff = json.loads((D/"affiliates.json").read_text())
tools = {t["slug"]: t for t in json.loads((D/"tools.json").read_text())}
trades = json.loads((D/"trades.json").read_text())
current_offers = json.loads((D/"current_offers.json").read_text()).get("offers", [])
PAGE_FILES = sorted((D/"pages").glob("*.json"))
pages = [json.loads(p.read_text()) for p in PAGE_FILES]
BASE, LC = site["base_url"].rstrip("/"), site["last_checked"]
from urllib.parse import quote, urlparse
PREFIX = urlparse(BASE).path.rstrip("/")
e = html.escape
urls = []
import subprocess, datetime
TODAY = datetime.date.today().isoformat()
LASTMOD = {}  # sitemap path -> YYYY-MM-DD
def _git(*a):
    try: return subprocess.run(["git", "-C", str(R), *a], capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception: return ""
GIT_OK = _git("rev-parse", "--is-shallow-repository") == "false"  # shallow/no git -> data dates only
def gitdate(path):
    """Last commit date of a source file (today if it has uncommitted edits); None if unknown."""
    if not GIT_OK: return None
    rel = str(Path(path).resolve().relative_to(R.resolve()))
    if _git("status", "--porcelain", "--", rel): return TODAY
    return _git("log", "-1", "--format=%cs", "--", rel) or None
def lm(path, *dates):
    ds = [d for d in dates if d]; LASTMOD[path] = max(ds) if ds else LC
def fit_desc(lead, names, tail, limit=155):
    """Hub meta description <= limit chars: drop trailing tool names ("and N more") rather than cutting words."""
    for k in range(len(names), 0, -1):
        lst = ", ".join(names[:k]) + (f" and {len(names)-k} more" if k < len(names) else "")
        d = f"{lead}{lst}. {tail}"
        if len(d) <= limit: return d
    d = f"{lead}{names[0] if names else ''}. {tail}"
    return d if len(d) <= limit else d[:limit].rsplit(" ", 1)[0].rstrip(",.:;") + "."

ICONS = {  # simple original inline SVG paths (24x24, stroke)
 "pool": '<path d="M2 18c2 0 2-1.5 4-1.5S8 18 10 18s2-1.5 4-1.5 2 1.5 4 1.5 2-1.5 4-1.5M2 22c2 0 2-1.5 4-1.5S8 22 10 22s2-1.5 4-1.5 2 1.5 4 1.5 2-1.5 4-1.5M8 15V5a2 2 0 0 1 4 0M16 15V5a2 2 0 0 0-4 0M8 9h8"/>',
 "pest": '<ellipse cx="12" cy="14" rx="4" ry="6"/><circle cx="12" cy="6" r="2"/><path d="M8 11 4 9M8 15H3M8 18l-4 2M16 11l4-2M16 15h5M16 18l4 2M11 4 9 2M13 4l2-2"/>',
 "lawn": '<path d="M2 21h20M5 21c0-4-1-7-3-9M8 21c0-6 1-10 4-13M12 21c0-5 0-9-2-12M16 21c0-6 2-10 5-12M19 21c0-3 1-6 3-7"/>',
 "window": '<rect x="4" y="3" width="16" height="18" rx="1"/><path d="M12 3v18M4 12h16M15 6l2 2M7 15l2 2"/>',
 "pressure": '<path d="M3 10h8l2 2h3M5 10V7h5v3M16 12l5-3M16 12l5 0M16 12l5 3M6 14v6M3 20h6"/>',
 "cleaning": '<path d="M6 9h12l-1.5 11H7.5L6 9z"/><path d="M9 9V6.5A3 3 0 0 1 15 6.5V9"/><path d="M4 9h16"/>',
}
IMG = {  # header photos (Pexels license: free commercial use, no attribution required); credits in docs/IMAGE-CREDITS.md
 "hero": ("hero-lawn-care-crew.webp", 1600, 640, "Lawn care worker pushing a mower across a sunlit green lawn", "Magic K", "https://www.pexels.com/photo/man-mowing-lawn-6728933/"),
 "pressure": ("pressure-washing.webp", 1200, 400, "Worker pressure washing a paved surface, black and white", "Nikita Nikitin", "https://www.pexels.com/photo/man-watering-pavement-12111864/"),
 "cleaning": ("house-cleaning.webp", 1200, 400, "Person wiping a kitchen counter with a cloth and holding a spray bottle", "RDNE Stock project", "https://www.pexels.com/photo/a-woman-wiping-a-kitchen-counter-5591852/"),
 "window": ("window-cleaning.webp", 1200, 400, "Gloved hand cleaning a window with a squeegee", "Blissful Place Cleaning company in Perth", "https://www.pexels.com/photo/person-cleaning-window-with-squeegee-and-gloves-31435403/"),
 "pest": ("pest-control.webp", 1200, 400, "Pest control technician in protective suit fogging a warehouse", "Cristian Aragón", "https://www.pexels.com/photo/professional-fumigation-in-warehouse-setting-32055757/"),
 "pool": ("pool-service.webp", 1200, 400, "Clean blue residential swimming pool beside a patio", "Ahmet ÇÖTÜR", "https://www.pexels.com/photo/swimming-pool-in-the-yard-of-a-house-19084144/"),
 "lawn": ("lawn-care.webp", 1200, 400, "Gardener trimming a green hedge with long shears", "el jusuf", "https://www.pexels.com/photo/garden-maintenance-trimming-hedges-in-jakarta-32427439/"),
 # per-page photos (articles + /tools/ pages); see docs/PAGE-IMAGES.md
 "pest2": ("pest-fumigation.webp", 1200, 400, "Technician in a white protective suit fogging a plant with a fumigation wand", "Michelangelo Buonarroti", "https://www.pexels.com/photo/4176548/"),
 "pool2": ("pool-backyard.webp", 1200, 400, "Backyard swimming pool set in a green lawn beside a modern house", "Max Vakhtbovych", "https://www.pexels.com/photo/8134748/"),
 "pool3": ("pool-dusk.webp", 1200, 400, "Residential pool and lounge chairs in a leafy garden at dusk", "Rachel Claire", "https://www.pexels.com/photo/5864697/"),
 "pressure2": ("pressure-washing-steps.webp", 1200, 400, "Worker in hi-vis gear pressure washing stone steps", "Antonio Lorenzana Bermejo", "https://www.pexels.com/photo/14965464/"),
 "window2": ("window-cleaning-facade.webp", 1200, 400, "Window cleaner using a squeegee pole on a glass building front", "Cihat Dede", "https://www.pexels.com/photo/professional-window-cleaner-at-work-outdoors-37440103/"),
 "lawn2": ("lawn-mower-service.webp", 1200, 400, "Gloved worker servicing a lawn mower on the grass", "Gustavo Fring", "https://www.pexels.com/photo/5163424/"),
 # industrial cleaning (directory pages)
 "industrial": ("industrial-tank-hydroblasting.webp", 1200, 400, "Overhead view of workers in hard hats hydro blasting the floor of a large industrial tank", "Saruhan Osmanoğlu", "https://www.pexels.com/photo/industrial-workers-cleaning-large-floor-surface-37443412/"),
 "industrial-card": ("industrial-ppe-spray-card.webp", 480, 320, "Industrial worker in a protective suit and mask spraying with a high-pressure gun on scaffolding", "Caleb Oquendo", "https://www.pexels.com/photo/standing-person-holding-hose-3186687/"),
 "lawn3": ("hedge-trimming.webp", 1200, 400, "Close-up of a gardener trimming a hedge with shears", "Magda Ehlers", "https://www.pexels.com/photo/38936334/"),
 "tool-quoteiq": ("contractor-tablet-quote.webp", 1200, 400, "Contractor in a hard hat and hi-vis vest checking a tablet on a job site", "Mikael Blomkvist", "https://www.pexels.com/photo/an-engineer-using-a-digital-tablet-8961008/"),
 "tool-gorilladesk": ("pest-garden-sprayer.webp", 1200, 400, "Worker with a backpack sprayer treating rows of green plants", "Dinuka Gunawardana", "https://www.pexels.com/photo/man-spraying-plants-in-a-vegetable-garden-using-a-sprayer-17903068/"),
 "calc-quote": ("quote-estimate-notebook.webp", 1200, 400, "Hand writing job notes in a notebook beside garden soil and plants", "Antoni Shkraba", "https://www.pexels.com/photo/a-person-writing-on-a-notebook-7342626/"),
 "checklist-clipboard": ("service-checklist-clipboard.webp", 1200, 400, "Worker in a hi-vis vest holding a pen and a printed checklist on a clipboard", "RDNE Stock project", "https://www.pexels.com/photo/person-in-yellow-reflective-safety-vest-holding-a-pen-and-checklist-of-house-inspection-8293680/"),
 "hvac": ("hvac-technician.webp", 1200, 400, "Technician inspecting an outdoor air-conditioning unit with a flashlight", "Kathleen Austin Kuhn", "https://www.pexels.com/photo/technician-inspecting-outdoor-hvac-unit-32497161/"),
 "crew": ("construction-field-crew.webp", 1200, 400, "Construction workers in hard hats and safety vests working with rebar on a job site", "This Viktọ", "https://www.pexels.com/photo/men-working-on-a-construction-site-while-wearing-hard-hats-10202856/"),
}
PAGE_IMG = {  # explicit picks for existing pages (slug -> IMG key)
 "best/pest-control-software": "pest2", "best/pool-service-software": "pool2", "best/pressure-washing-software": "pressure2",
 "best/window-cleaning-software": "window2", "compare/jobber-vs-housecall-pro": "lawn2", "software-buying-checklist": "checklist-clipboard",
 "job-quote-estimator": "calc-quote",
 "tools/jobber": "lawn", "tools/housecall-pro": "pool", "tools/gorilladesk": "tool-gorilladesk", "tools/skimmer": "pool3",
 "tools/responsibid": "window", "tools/workiz": "pressure", "tools/quoteiq": "tool-quoteiq", "tools/bookingkoala": "window", "tools/service-fusion": "hvac", "tools/clockshark": "crew"}
TOPIC_WORDS = [("pressure", r"pressure|power.?wash|soft.?wash|exterior clean"), ("window", r"window|gutter|squeegee"),
 ("pest", r"pest|termite|mosquito|extermin|bug"), ("pool", r"pool|spa\b|hot.?tub|skimmer"), ("lawn", r"lawn|landscap|mow|turf|garden|tree|snow"),
 ("cleaning", r"house.?clean|maid service|\bmaids?\b|residential clean")]
TOPIC_POOL = {"pressure": ["pressure", "pressure2"], "window": ["window", "window2"], "pest": ["pest", "pest2"],
 "pool": ["pool", "pool2", "pool3"], "lawn": ["lawn", "lawn2", "lawn3"], "cleaning": ["cleaning"]}
DEFAULT_POOL = ["lawn2", "lawn3", "window2", "pressure2"]  # generic field-service fallback
def page_img(slug, text="", topics=(), explicit=None):
    """Pick a header photo key for a page. Order: page JSON "image" -> PAGE_IMG -> keyword match on
    slug/title -> first listed trade/studio type -> DEFAULT_POOL. Pools rotate by a stable slug hash."""
    if explicit in IMG: return explicit
    if slug in PAGE_IMG: return PAGE_IMG[slug]
    hay = f"{slug} {text}".lower(); topic = next((k for k, rx in TOPIC_WORDS if re.search(rx, hay)), None)
    topic = topic or next((t for t in topics if t in TOPIC_POOL), None)
    pool = TOPIC_POOL.get(topic, DEFAULT_POOL)
    return pool[zlib.crc32(slug.encode()) % len(pool)]
def page_targets():
    """(path, slug, image key) for every software page; used by the build and the About credits."""
    out = [(f"/{p['slug']}/", p["slug"], page_img(p["slug"], p.get("h1",""), p.get("trades",[]), p.get("image"))) for p in pages]
    out += [(f"/tools/{x['slug']}/", "tools/"+x["slug"], page_img("tools/"+x["slug"], x["name"], x.get("trades",[]), x.get("image"))) for x in tools.values()]
    return out
def pic(key, cls="ph-img", lazy=True):
    if key not in IMG: return ""
    f, w, h, alt, _, _ = IMG[key]
    att = 'loading="lazy" decoding="async"' if lazy else 'fetchpriority="high" decoding="async"'
    ss = f' srcset="/img/{f[:-5]}-800.webp 800w, /img/{f} {w}w" sizes="(max-width: 820px) 100vw, 1100px"' if key == "hero" else ""
    return f'<img class="{cls}" src="/img/{f}"{ss} width="{w}" height="{h}" alt="{e(alt)}" {att}>'
def credits_html():
    uses = {}
    for path, _, k in page_targets(): uses.setdefault(k, []).append(path)
    rows = "".join(f'<tr><td>{e(v[0])}</td><td>{", ".join(e(u) for u in (["Homepage"] if k=="hero" else []) + (["category page"] if k in ICONS else []) + (["/directory/se-iowa-industrial-contractors/"] if k.startswith("industrial") else []) + uses.get(k, [])) or "-"}</td><td>{e(v[3])}</td><td>{e(v[4])}</td><td><a href="{e(v[5])}" rel="nofollow noopener">{e(v[5])}</a></td></tr>' for k, v in IMG.items())
    return f'<div class="tw" tabindex="0" role="region" aria-label="Photo credits table"><table><tr><th>File</th><th>Used on</th><th>Alt text</th><th>Photographer</th><th>Source (Pexels)</th></tr>{rows}</table></div>'
def icon(key, cls="ic"):
    return f'<svg class="{cls}" viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">{ICONS.get(key,"")}</svg>'
CHECK = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M5 12l5 5 9-10" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>'
CROSS = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>'
def proscons(x):
    if not x.get("pros"): return ""
    return ('<div class="pc"><div><h3 class="pro-h">Pros</h3><ul class="pros">' + "".join(f"<li>{CHECK}{e(p)}</li>" for p in x["pros"]) +
            '</ul></div><div><h3 class="con-h">Cons</h3><ul class="cons">' + "".join(f"<li>{CROSS}{e(c)}</li>" for c in x.get("cons",[])) + '</ul></div></div>')
def toolcard(x, full=False):
    key = x["slug"].replace("-","")
    cta = afflink(key, f"Visit {x['name']}") if key in aff else ""
    return (f'<article class="card tool"><h3><a href="/tools/{x["slug"]}/">{x["name"]}</a></h3>'
            f'<p class="bf"><span class="lbl">Best for</span> {e(x.get("best_for","unknown"))}</p>'
            f'<p class="price"><span class="lbl">Starting price</span> {e(x.get("starting_price", x["plans"][0]["monthly_no_commit"]))}</p>'
            + (proscons(x) if full else "") +
            f'<div class="actions">{cta}<a class="btn2" href="/tools/{x["slug"]}/">Pricing details</a></div>'
            f'<p class="src">Source: <a href="{e(x["sources"][0])}" rel="nofollow">vendor pricing page</a> · verified {x.get("last_verified") or LC}</p></article>')
def trustbar(d=None):
    date = f'<span>✔ Last verified {d}</span>' if d else ''
    return f'<p class="trust">{date}<span>✔ Prices linked to vendor sources</span><span><a href="/about/">✔ Our methodology</a></span><span><a href="/disclosure/">Affiliate disclosure</a></span></p><p class="note disc">We may earn a commission if you buy through some links on this site. It doesn&rsquo;t change our rankings. <a href="/disclosure/">Disclosure</a></p>'
def current_offers_html(tool_slugs):
    """Dated vendor promo notes. Omitted on or after each offer's remove_on. Never invent figures."""
    slugs = set(tool_slugs or [])
    blocks = []
    for o in current_offers:
        if o.get("remove_on") and TODAY >= o["remove_on"]:
            continue
        if slugs.isdisjoint(o.get("tool_slugs") or []):
            continue
        blocks.append(f'<section>{o["body_html"]}<p class="src">Source: <a href="{e(o["source_url"])}" rel="nofollow noopener">{e(o.get("source_label") or o["source_url"])}</a> · verified {o.get("last_verified") or LC}</p></section>')
    if not blocks:
        return ""
    title = "Current offers" if len(blocks) > 1 else "Current offer"
    return f'<aside class="current-offers" aria-label="{title}"><h2>{title}</h2>{"".join(blocks)}</aside>'


def layout(path, title, desc, body, schema=None, noindex=False):
    nav = "".join(f'<a href="/trades/{t["slug"]}/">{t["name"]}</a>' for t in trades)
    cmp_ = next((p for p in pages if p.get("type") == "compare"), None)
    cmp_link = f'<a class="pill" href="/{cmp_["slug"]}/">Compare</a>' if cmp_ else ""
    ld = "".join(f'<script type="application/ld+json">{json.dumps(s)}</script>' for s in (schema or []))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="google-adsense-account" content="ca-pub-3331388349977417"><script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-3331388349977417" crossorigin="anonymous"></script><meta name='impact-site-verification' value='70307236-cb21-47c8-9ebf-a76cad3c57e1'>
<title>{e(title)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{BASE}{path}">
<meta name="theme-color" content="#0f5e4f"><link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/style.css">{og_tags(path, title, desc)}{ROBOTS_NOINDEX if noindex else ""}{ld}</head><body><a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap hd"><a class="logo" href="/"><svg viewBox="0 0 32 32" width="28" height="28" aria-hidden="true"><rect width="32" height="32" rx="7" fill="#0f5e4f"/><path d="M8 11h16M8 16h11M8 21h7" stroke="#fff" stroke-width="3" stroke-linecap="round"/></svg>{site['name']}</a>
<nav class="quick" aria-label="Quick"><a class="pill pri" href="/#trades">Best for my trade</a>{cmp_link}</nav></div>
<nav class="trades wrap" aria-label="Trades">{nav}<a href="/job-quote-estimator/">Calculator</a><a href="/software-buying-checklist/">Checklist</a><a href="/about/">Methodology</a><a href="/directory/se-iowa-industrial-contractors/">SE Iowa Directory</a></nav></header>
<main id="main" class="wrap">{body}</main><footer><div class="wrap"><p><strong>{site['name']}</strong>: {e(site['tagline'])}.</p><p>Last checked: {LC}. Some links may be affiliate links; see our <a href="/disclosure/">affiliate disclosure</a>. Prices come from vendor pages and can change. <a href="/about/">Methodology</a> · <a href="/privacy/">Privacy</a> · <a href="/contact/">Contact</a></p><p class="credits">Photos from <a href="https://www.pexels.com/" rel="nofollow noopener">Pexels</a> (free license). <a href="/about/#photo-credits">Photo credits</a></p><p><a href="/contact/">Contact</a>: <a href="mailto:jacob@tradestackguide.com">jacob@tradestackguide.com</a></p><p>Run a martial arts school or studio? See <a href="https://studiostackguide.com/">StudioStackGuide</a>.</p></div></footer><!-- Cloudflare Web Analytics --><script defer src='https://static.cloudflareinsights.com/beacon.min.js' data-cf-beacon='{{"token": "3c9bce2e6c024eb7a1a4ce2438f2f4ff"}}'></script><!-- End Cloudflare Web Analytics --></body></html>"""

def write(path, content):
    f = OUT/path.strip("/")/"index.html" if path != "/" else OUT/"index.html"
    f.parent.mkdir(parents=True, exist_ok=True); f.write_text(re.sub(r'(href|src)="/(?!/)', lambda m: f'{m.group(1)}="{PREFIX}/', content)); urls.append(path)

def afflink(key, text):
    a = aff[key]; return f'<a class="cta" href="{e(a["url"])}" rel="sponsored nofollow noopener" target="_blank">{e(text)}</a>'

def table(slugs):
    ts = [tools[s] for s in slugs]
    rows = [("Starting price", lambda t: "<br>".join(f'{p["name"]}: {p["monthly_no_commit"]} / {p["annual"]}' for p in t["plans"][:2])),
            ("Users / billing unit", lambda t: t["extra_user"]), ("Free trial", lambda t: t["free_trial"]),
            ("Contract", lambda t: t["contract"]), ("Routing", lambda t: t["routing"]),
            ("Chemical/material tracking", lambda t: t["chemical_tracking"]), ("QuickBooks", lambda t: t["quickbooks"]),
            ("Payment fees", lambda t: t["card_fee"]), ("Rating", lambda t: t["rating"]),
            ("Source", lambda t: " ".join(f'<a href="{s}" rel="nofollow">vendor page</a>' for s in t["sources"]))]
    h = "<tr><th></th>" + "".join(f'<th><a href="/tools/{t["slug"]}/">{t["name"]}</a></th>' for t in ts) + "</tr>"
    b = "".join("<tr><th>"+n+"</th>"+"".join(f"<td>{f(t)}</td>" for t in ts)+"</tr>" for n, f in rows)
    return f'<div class="tw" tabindex="0" role="region" aria-label="Comparison table (scroll sideways)"><table class="cmp">{h}{b}</table></div><p class="hint">Swipe sideways to see every tool →</p><p class="note">Prices as published (monthly no-commitment / annual where shown). "unknown" = not published. Checked {LC}.</p>'

TRADE_LBL = {t["key"]: t["name"] for t in trades}
def pricing_tracker():
    """Every tool in tools.json, one row each, straight from the data (so the tracker never drifts from tool pages)."""
    rows = ""
    for x in sorted(tools.values(), key=lambda y: y["name"].lower()):
        tr = ", ".join(TRADE_LBL.get(k, k) for k in x.get("trades", [])) or "Other trades"
        rows += (f'<tr><td><a href="/tools/{x["slug"]}/">{e(x["name"])}</a></td><td>{e(tr)}</td><td>{e(x.get("starting_price","unknown"))}</td>'
                 f'<td>{e(x.get("extra_user","unknown"))}</td><td>{e(x.get("free_trial","unknown"))}</td><td>{e(x.get("card_fee","unknown"))}</td>'
                 f'<td>{x.get("last_verified") or LC}</td><td><a href="{e(x["sources"][0])}" rel="nofollow">vendor page</a></td></tr>')
    return ('<div class="tw" tabindex="0" role="region" aria-label="Field service software pricing tracker (scroll sideways)"><table class="cmp">'
            '<tr><th>Tool</th><th>Trades covered here</th><th>Starting price (as published)</th><th>Users / billing unit</th><th>Free plan or trial</th><th>Payment fees</th><th>Verified</th><th>Source</th></tr>'
            f'{rows}</table></div><p class="hint">Swipe sideways to see every column →</p><p class="note">{len(tools)} tools. "unknown" = the vendor doesn&rsquo;t publish it. Prices exclude tax, add-ons and card processing unless stated.</p>')

def render(body):
    body = body.replace("{{pricing_tracker}}", pricing_tracker())
    body = re.sub(r"\{\{table:([^}]+)\}\}", lambda m: table(m.group(1).split(",")), body)
    return re.sub(r"\{\{aff:([a-z0-9-]+)\|([^}]+)\}\}", lambda m: afflink(m.group(1), m.group(2)), body)

def crumbs(items):
    return {"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[{"@type":"ListItem","position":i+1,"name":n,"item":BASE+u} for i,(n,u) in enumerate(items)]}

ROBOTS_NOINDEX = '<meta name="robots" content="noindex,nofollow">'
LISTING_TRADE_IMG = {"industrial": "industrial-card"}  # trade -> stock card photo fallback
def listing_img(l, trade):
    """Per-listing photo: l["image"] = IMG key, or {"src","alt","width","height","credit"} supplied by the
    contractor (with permission). Falls back to the trade-matched stock photo."""
    im = l.get("image")
    if isinstance(im, dict) and im.get("src"):
        cr = f'<figcaption>{e(im["credit"])}</figcaption>' if im.get("credit") else ""
        return f'<figure class="lc-img"><img src="{e(im["src"])}" width="{int(im["width"])}" height="{int(im["height"])}" alt="{e(im.get("alt",""))}" loading="lazy" decoding="async">{cr}</figure>'
    key = im if im in IMG else LISTING_TRADE_IMG.get(l.get("trade", trade))
    return f'<figure class="lc-img">{pic(key, "")}</figure>' if key else ""
def listing_card(l, trade="industrial"):
    ul = lambda xs: "<ul>" + "".join(f"<li>{e(x)}</li>" for x in xs) + "</ul>"
    phones = l["phone"] if isinstance(l["phone"], list) else [l["phone"]]
    tels = " · ".join(f'<a href="tel:+1{re.sub(r"[^0-9]", "", p)}">{e(p)}</a>' for p in phones)
    srcs = " ".join(f'<a href="{e(u)}" rel="nofollow">{e(u)}</a>' for u in l["sources"])
    return (f'<article class="card listing">{listing_img(l, trade)}<h2>{e(l["name"])}</h2><p>{e(l["summary"])}</p><ul class="facts">'
            f'<li>Location: {e(l["location"])}</li><li>Phone: {tels}</li>'
            f'<li>Email: <a href="mailto:{e(l["email"])}">{e(l["email"])}</a></li>'
            f'<li>Website: <a href="{e(l["website"])}" rel="nofollow">{e(l["website"])}</a></li><li>{e(l["hours"])}</li></ul>'
            f'<h3>Industrial services</h3>{ul(l["services"])}<h3>Licensing and compliance</h3>{ul(l["credentials"])}'
            f'<p>{e(l["also"])}</p><p class="src">Sources: {srcs} · checked {l["checked"]}</p></article>')
def build_directory():
    """Directory pages: indexed, in sitemap, linked from footer."""
    dd = D/"directory"
    for f in (sorted(dd.glob("*.json")) if dd.exists() else []):
        d = json.loads(f.read_text()); path = "/" + d["slug"] + "/"
        lm(path, gitdate(f), *[l.get("checked") for l in d["listings"]])
        body = f'{pic(d.get("image", "industrial"), lazy=False)}<h1>{e(d["h1"])}</h1><p>{e(d["intro"])}</p>' + "".join(listing_card(l, d.get("trade", "industrial")) for l in d["listings"]) + d.get("guidance_html", "")
        if d.get("get_listed"):
            sub = "Free SE Iowa directory listing request"
            tpl = ("Hi Jacob,\n\nPlease add my business to the free SE Iowa industrial contractors directory.\n\n"
                   "Business name:\nServices:\nTowns served:\nPhone:\nWebsite:\n"
                   "Permission to use our own work photos on the listing (yes/no):\n\nThanks!")
            href = "mailto:jacob@tradestackguide.com?subject=" + quote(sub) + "&body=" + quote(tpl)
            body += (f'<section class="card get-listed" id="get-listed"><h2>Get listed free</h2><p>Run an industrial contracting business in Southeast Iowa? '
                     f'Request a free listing. Listings cost nothing, and we only publish details you send us or that appear on your own website.</p>'
                     f'<p>Include your business name, services, towns served, phone, website, and whether we may use your own work photos (yes/no).</p>'
                     f'<div class="actions"><a class="cta" href="{e(href)}">Request a free listing</a></div>'
                     f'<p class="note">Opens your email app with a prefilled message to <a href="mailto:jacob@tradestackguide.com">jacob@tradestackguide.com</a>.</p></section>')
        write(path, layout(path, d["title"], d.get("description") or d["intro"][:155].rsplit(" ", 1)[0], body))

def build_404():
    """Branded 404 page -> dist/404.html (served by GitHub Pages for missing URLs). Not in sitemap; noindex."""
    links = "".join(f'<li><a href="/trades/{t["slug"]}/">{trade_phrase(t)}</a></li>' for t in trades)
    body = (f"<h1>Page not found</h1><p class='lead'>Sorry, we couldn't find that page. It may have moved or never existed.</p>"
            f"<p><a class='cta' href='/'>Go to the homepage</a></p><h2>Main sections</h2><ul>{links}"
            f"<li><a href='/about/'>Methodology</a></li><li><a href='/disclosure/'>Affiliate disclosure</a></li></ul>")
    html = layout("/404.html", f"Page not found | {site['name']}", "The page you were looking for could not be found.", body)
    html = re.sub(r'<link rel="canonical"[^>]*>', '', html).replace("</head>", '<meta name="robots" content="noindex">' + "</head>", 1)
    (OUT/"404.html").write_text(re.sub(r'(href|src)="/(?!/)', lambda m: f'{m.group(1)}="{PREFIX}/', html))

def build_redirects():
    """Retired pages -> small HTML redirect stubs (GitHub Pages can't send path-level 301s).
    Each stub has a canonical link to the target, an instant meta refresh, a JS fallback and a visible link.
    Stubs are written with their own writer, so they never enter `urls` (the sitemap). Source: data/redirects.json,
    a list of {"from": "best/old-slug", "to": "best/new-slug", "anchor": "optional-id", "label": "short unique name"}."""
    f = D/"redirects.json"
    if not f.exists(): return
    slugs = {p["slug"]: p for p in pages}
    for r in json.loads(f.read_text()):
        assert r["to"] in slugs, f"redirect target is not a built page: {r['to']}"
        assert r["from"] not in slugs, f"redirect source is still a live page: {r['from']}"
        canon = f"{BASE}/{r['to']}/"; dest = canon + (f"#{r['anchor']}" if r.get("anchor") else "")
        h1 = e(slugs[r["to"]]["h1"]); label = e(r.get("label") or r["from"].split("/")[-1].replace("-", " "))
        doc = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Moved: {label} | {e(site["name"])}</title>'
               f'<meta name="viewport" content="width=device-width,initial-scale=1"><link rel="canonical" href="{canon}">'
               f'<meta http-equiv="refresh" content="0; url={dest}"><script>location.replace({json.dumps(dest)});</script></head>'
               f'<body><p>This page has moved to <a href="{dest}">{h1}</a>.</p></body></html>\n')
        out = OUT/r["from"].strip("/")/"index.html"; out.parent.mkdir(parents=True, exist_ok=True); out.write_text(doc)

# --- 2026-11-10 audit fixes: per-page dates, Open Graph, related blocks, signup, JSON-LD offers ---
EXCLUDE_SIMILAR = {"truecoach"}  # kept off content pages (not suggested as a similar tool)
SIGNUP = '<form action="https://buttondown.com/api/emails/embed-subscribe/stackguide" method="post" class="embeddable-buttondown-form sub noprint" aria-labelledby="sub-h"><h2 id="sub-h">Get an email when prices change</h2><p>A short email when the software prices we track change. Unsubscribe anytime.</p><div class="row"><label for="bd-email" class="lbl">Email address</label><input type="email" name="email" id="bd-email" required placeholder="you@example.com" autocomplete="email"><input type="hidden" name="tag" value="tradestackguide"><button type="submit">Email me price changes</button></div></form>'
OG = {}  # path -> IMG key (filled in build())
def og_tags(path, title, desc):
    k = OG.get(path, "hero"); k = k if k in IMG else "hero"; f, w, h, alt = IMG[k][:4]
    return (f'<meta property="og:site_name" content="{e(site["name"])}"><meta property="og:type" content="{"website" if path == "/" else "article"}">'
            f'<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{BASE}{path}">'
            f'<meta property="og:image" content="{BASE}/img/{f}"><meta property="og:image:width" content="{w}"><meta property="og:image:height" content="{h}">'
            f'<meta property="og:image:alt" content="{e(alt)}"><meta name="twitter:card" content="summary_large_image">')
def fit_title(*cands, limit=60):
    for c in cands:
        if len(c) <= limit: return c
    return cands[-1]
def tool_lead(x):
    """Optional first-paragraph link from a tool page to its dedicated pricing page (tools.json "pricing_page": page slug)."""
    pp = x.get("pricing_page")
    if not pp: return ""
    tgt = next((p for p in pages if p["slug"].strip("/") == pp.strip("/")), None)
    if not tgt: return ""
    return f"<p class='lead'>{e(x.get('pricing_lead') or 'For plan-by-plan costs and fees, see')} <a href=\"/{tgt['slug'].strip('/')}/\">{e(tgt['h1'])}</a>.</p>"
def tool_faq(x):
    """Optional tools.json "faq": [[q, a], ...] rendered as a visible FAQ section on the tool page (sourced answers only)."""
    f = x.get("faq") or []
    return ("<h2>FAQ</h2>" + "".join(f"<h3>{e(q)}</h3><p>{e(a)}</p>" for q, a in f)) if f else ""
def tool_title(x):
    if x.get("seo_title"): return x["seo_title"]
    yr = LC[:4]; short = x.get("short_name") or re.sub(r"\s*\([^)]*\)", "", x["name"])
    return fit_title(f"{x['name']} Pricing & Features ({yr}): Sourced Overview", f"{x['name']} Pricing & Features ({yr})",
                     f"{short} Pricing & Features ({yr}): Sourced Overview", f"{short} Pricing & Features ({yr})")
def offer(x):
    """schema.org Offer only when the vendor publishes a plain numeric starting price (never a rating)."""
    s = (x.get("starting_price") or "").strip(); seg = re.split(r"[;(]", s)[0]
    if re.match(r"^Free\b", s): return {"@type": "Offer", "price": "0", "priceCurrency": "USD", "description": s}
    m = re.match(r"^(?:From |from )?(?:USD )?([$£])(\d[\d,]*(?:\.\d+)?)", s)
    if not m or "+" in seg: return None
    return {"@type": "Offer", "price": m.group(2).replace(",", ""), "priceCurrency": "USD" if m.group(1) == "$" else "GBP", "description": s}
def first_commit(path):
    if not GIT_OK: return None
    rel = str(Path(path).resolve().relative_to(R.resolve()))
    out = _git("log", "--diff-filter=A", "--follow", "--format=%cs", "--", rel).splitlines()
    return out[-1] if out else None
# Honest per-page dates: never fall back to the site-wide last_checked for the
# "Last verified" badge or Article dateModified. Internal-link-only edits and
# {{promo}} wrappers do not bump the date.
import difflib, calendar
_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
_MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
_VERBS = r"(?:re-?checked|checked|last verified|verified|updated|as of)"
_GLUE = {"or","and","see","compare","our","the","a","an","for","plus","including","to","from","with","on","in","of","vs","versus","want","shortlist","picks","page","pages","guide","guides","tools","tool","software","also","start","here","looking","related","more","about","its","your","this","that","these","those","new","all","best","by","job","need","needs"}
_INTERNAL_HREF = re.compile(r'<a\b[^>]*href="/(?!/)', re.I)
_CONTENT_DATE_CACHE = {}

def drop_promo_wrappers(text):
    if not text or "{{promo" not in text:
        return text or ""
    def one(m):
        return m.group(1).split("{{else}}")[0]
    text = re.sub(r"\{\{promo:[^}]+\}\}(.*?)\{\{/promo\}\}", one, text, flags=re.S)
    text = re.sub(r"\{\{promo_any:[^}]+\}\}(.*?)\{\{/promo_any\}\}", lambda m: m.group(1), text, flags=re.S)
    return text

def _is_minor_glue(s):
    toks = re.findall(r"[A-Za-z0-9$%+\-]+", re.sub(r"<[^>]+>", " ", s or ""))
    return all(tok.lower() in _GLUE for tok in toks)

def _sentences(html):
    return [p.strip() for p in re.split(r"(?<=[.!])\s+|</p>|<p[^>]*>", html or "") if p.strip()]

def _see_also_sentence(s):
    if _is_minor_glue(s):
        return True
    return bool(_INTERNAL_HREF.search(s)) and not re.search(r"\$\d", s)

def _link_only_html(old, new):
    if old == new:
        return True
    old, new = drop_promo_wrappers(old), drop_promo_wrappers(new)
    if old == new:
        return True
    changed = (set(_sentences(old)) ^ set(_sentences(new)))
    return bool(changed) and all(_see_also_sentence(s) for s in changed)

def _link_only_obj(old, new):
    if old == new:
        return True
    if type(old) is not type(new):
        return False
    if isinstance(old, list):
        return len(old) == len(new) and all(_link_only_obj(a, b) for a, b in zip(old, new))
    if isinstance(old, dict):
        old = {k: v for k, v in old.items() if k not in ("last_verified", "verified")}
        new = {k: v for k, v in new.items() if k not in ("last_verified", "verified")}
        if set(old) != set(new):
            return False
        for k in old:
            if old[k] == new[k]:
                continue
            if k in ("last_verified","verified","title","h1","seo_title","seo_h1","keyword","type","tools","trades","name","starting_price","plans","sources","slug"):
                return False
            if k == "faq":
                if not _link_only_obj(old[k], new[k]):
                    return False
                continue
            if isinstance(old[k], str) and isinstance(new[k], str):
                if not _link_only_html(old[k], new[k]):
                    return False
            elif not _link_only_obj(old[k], new[k]):
                return False
        return True
    if isinstance(old, str) and isinstance(new, str):
        return _link_only_html(old, new)
    return False

def content_commit_date(path):
    """Latest commit that changed this file's content, skipping internal-link-only edits."""
    if not GIT_OK:
        return None
    rel = str(Path(path).resolve().relative_to(R.resolve()))
    if rel in _CONTENT_DATE_CACHE:
        return _CONTENT_DATE_CACHE[rel]
    log = _git("log", "--format=%H %cs", "--", rel)
    result = None
    if log:
        rows = [ln.split(" ", 1) for ln in log.splitlines() if ln]
        for sha, day in rows:
            new, old = _git("show", f"{sha}:{rel}"), _git("show", f"{sha}^:{rel}")
            if not old:
                result = day
                break
            try:
                if not _link_only_obj(json.loads(old), json.loads(new)):
                    result = day
                    break
            except Exception:
                result = day
                break
        else:
            result = rows[-1][1] if rows else None
    _CONTENT_DATE_CACHE[rel] = result
    return result

def extract_verification_dates(text):
    """ISO or month-name dates tied to checked/verified/updated language. Never invent."""
    if not text:
        return []
    found = []
    for m in re.finditer(rf"{_VERBS}\b(?:[^0-9<]{{0,60}}?)(20\d{{2}}-\d{{2}}-\d{{2}})(?:\s*(?:to|through|–|-|and)\s*(20\d{{2}}-\d{{2}}-\d{{2}}))?", text, flags=re.I):
        found.append(m.group(2) or m.group(1))
    for m in re.finditer(
        rf"{_VERBS}\b(?:[^A-Za-z0-9<]{{0,60}}?)(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d{{2}})"
        r"(?:\s*(?:to|through|–|-|and)\s*(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d{{2}}))?",
        text, flags=re.I):
        mon = _MONTHS.get((m.group(4) or m.group(1)).lower())
        day, year = (m.group(5), m.group(6)) if m.group(4) else (m.group(2), m.group(3))
        if mon:
            found.append(f"{int(year):04d}-{mon:02d}-{int(day):02d}")
    for m in re.finditer(
        r"between\s+(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?\s+(\d{1,2})(?:st|nd|rd|th)?"
        r"\s+and\s+(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d{2})",
        text, flags=re.I):
        mon = _MONTHS.get(m.group(3).lower())
        if mon:
            found.append(f"{int(m.group(5)):04d}-{mon:02d}-{int(m.group(4)):02d}")
    return [d for d in found if re.fullmatch(r"20\d{2}-\d{2}-\d{2}", d)]

def page_verified_date(p, pf=None):
    """This page's verification / last content-change date. Never the site-wide last_checked."""
    cands = [d for d in [p.get("last_verified"), p.get("verified")] if d]
    faq = p.get("faq") or []
    faq_text = " ".join(f"{q} {a}" for q, a in faq) if faq else ""
    cands.extend(extract_verification_dates(f"{p.get('body','')} {faq_text}"))
    if pf is not None:
        d = content_commit_date(pf)
        if d:
            cands.append(d)
    return max(cands) if cands else None

def with_offers_after_intro(body_html, offers_html):
    """Render offer notes below the intro (content before the first h2), not above it."""
    if not offers_html:
        return body_html
    m = re.search(r"<h2\b", body_html or "", flags=re.I)
    if not m:
        return f"{body_html}{offers_html}"
    return f"{body_html[:m.start()]}{offers_html}{body_html[m.start():]}"


def page_date(p, pf=None):
    return page_verified_date(p, pf)

FLAGSHIP = {  # trade key -> guide whose tool list is the hub shortlist
    "pool": "best/pool-service-software",
    "pest": "best/pest-control-software",
    "lawn": "best/lawn-care-software",
    "window": "best/window-cleaning-software",
    "pressure": "best/pressure-washing-software",
    "cleaning": "best/house-cleaning-business-software",
}
def trade_phrase(t):
    """Lowercase common noun, e.g. 'pool service software' (not 'Pool Service software')."""
    return f"{t['name'].lower()} software"
def hub_featured(t, all_ts):
    """Most relevant tools for a hub: the flagship guide's list, in that order. Others are linked, not dumped."""
    flag = next((p for p in pages if p["slug"] == FLAGSHIP.get(t["key"])), None)
    slugs = [s for s in (flag.get("tools") or []) if s in tools and t["key"] in tools[s]["trades"]] if flag else []
    featured = [tools[s] for s in slugs]
    rest = [x for x in all_ts if x["slug"] not in slugs] if slugs else []
    if not featured:
        featured, rest = list(all_ts), []
    return featured, rest
REL_TYPES = {"compare", "vs", "alternatives", "pricing"}
def related(p, k=4):
    mine = set(p.get("tools", [])) - EXCLUDE_SIMILAR
    if not mine: return ""
    sc = []
    for q in pages:
        if q is p: continue
        sh = mine & set(q.get("tools", []))
        if not sh: continue
        s = 2 * len(sh) + (3 if q.get("type") in REL_TYPES else 0) + (2 if f'/{q["slug"]}/' not in p.get("body", "") else 0)
        sc.append((-s, q["slug"], q))
    if not sc: return ""
    li = "".join(f'<li><a href="/{q["slug"]}/">{e(q["h1"])}</a></li>' for _, _, q in sorted(sc)[:k])
    return f"<section class='related'><h2>Related comparisons</h2><ul>{li}</ul></section>"
def similar(x, k=4):
    from collections import Counter
    tr = set(x.get("trades", [])); co = Counter()
    for q in pages:
        if x["slug"] in q.get("tools", []): co.update(q["tools"])
    sc = []
    for y in tools.values():
        if y["slug"] == x["slug"] or y["slug"] in EXCLUDE_SIMILAR: continue
        s = 2 * len(tr & set(y.get("trades", []))) + co[y["slug"]]
        if s > 0: sc.append((-s, y["name"], y))
    if not sc: return ""
    li = "".join(f'<li><a href="/tools/{y["slug"]}/">{y["name"]}</a>: {e(y.get("starting_price", "unknown"))} <span class="note">(verified {y.get("last_verified") or LC})</span></li>' for _, _, y in sorted(sc)[:k])
    return f"<section class='related'><h2>Similar tools</h2><ul>{li}</ul></section>"

def build():
    if OUT.exists(): shutil.rmtree(OUT)
    OUT.mkdir(); shutil.copy(R/"static/style.css", OUT/"style.css"); shutil.copy(R/"static/favicon.svg", OUT/"favicon.svg"); shutil.copy(R/"static/ads.txt", OUT/"ads.txt"); shutil.copytree(R/"static/img", OUT/"img")
    _k=(R/"static/indexnow-key.txt").read_text().strip(); (OUT/f"{_k}.txt").write_text(_k)
    OG.update({pth: k for pth, _, k in page_targets()}); OG.update({f'/trades/{t["slug"]}/': t['key'] for t in trades if t['key'] in IMG})
    # home
    cards = "".join(f'<li><a class="card trade" href="/trades/{t["slug"]}/">{icon(t["key"])}<span>{trade_phrase(t)}</span></a></li>' for t in trades)
    arts = "".join(f'<li><a class="card guide" href="/{p["slug"]}/"><span class="tag">{e(p.get("type","guide")).title()}</span>{e(p["h1"])}</a></li>' for p in pages)
    tcards = "".join(toolcard(x) for x in tools.values())
    write("/", layout("/", f"{site['name']}: Pool, Pest, Lawn & Cleaning Software",
        "Sourced comparisons of scheduling, routing and invoicing software for small pool, pest control, lawn care, window cleaning, pressure washing and house cleaning businesses.",
        f"<section class='hero'><div class='banner'>{pic('hero','banner-img',lazy=False)}<div class='banner-txt'><h1>Find the right software for your service business</h1><p class='lead'>{site['tagline']}. Every price links to its source. If a number isn't public, we say unknown.</p></div></div><ul class='grid trades-g' id='trades' aria-label='Choose your trade'>{cards}</ul>{trustbar()}</section><h2>Tools we track</h2><div class='grid tools-g'>{tcards}</div>{SIGNUP}<h2>Guides and comparisons</h2><ul class='grid guides-g'>{arts}</ul>",
        [{"@context":"https://schema.org","@type":"WebSite","name":site["name"],"url":BASE+"/"}]))
    # about
    about_bio_html = (f'<h2 id="who">Who runs this site</h2>{site["about_bio_html"]}' if site.get("about_bio_html") else "")  # set about_bio_html in data/site.json once the bio is ready
    write("/about/", layout("/about/", "About TradeStackGuide and how we verify prices", "How TradeStackGuide collects pricing and feature data, how often it's checked, and how we make money (affiliate disclosure).",
        f"""<h1>About TradeStackGuide and how we verify prices</h1><p class='lead'>TradeStackGuide compares the software that small service businesses use to schedule, quote, route and invoice jobs. Every price links to its source, and when a vendor doesn't publish a number we say <em>unknown</em>.</p>
<h2 id="coverage">What this site covers</h2><p>{len(tools)} software tools across {len(trades)} trades: pool service, pest control, lawn care, window cleaning, pressure washing and house cleaning. Each tool has its own page with plans, prices, trial, contract terms and add-ons. Around those sit best-of guides by trade and by job (scheduling, routing, invoicing, quoting), side-by-side comparisons, alternatives and pricing guides, a <a href="/job-quote-estimator/">job quote estimator</a> and a <a href="/software-buying-checklist/">software buying checklist</a>. We also keep a free <a href="/directory/se-iowa-industrial-contractors/">directory of Southeast Iowa industrial contractors</a>, with listings built only from what each contractor publishes or sends us. Many of these tools charge per user or per technician, so on cost guides and comparisons we show the yearly price at typical crew sizes, with the math.</p>
{about_bio_html}<h2 id="pricing">How we verify prices</h2><ul>
<li><strong>Vendor pages only.</strong> We use information published on each vendor's own public pricing and feature pages. Every tool page lists its source links, so you can check any number yourself.</li>
<li><strong>Last-verified dates.</strong> Pages show the date we last compared them against the vendor's pages (site-wide check currently {LC}). We re-check on a rolling basis and at least quarterly.</li>
<li><strong>Unknown means unknown.</strong> If a vendor doesn't publish a price, a limit or a feature, we write <em>unknown</em> rather than guess. We don't invent ratings, review scores or prices.</li>
<li><strong>What a price includes.</strong> Prices are as published, and usually exclude tax, add-ons and card processing unless the page says otherwise. Promotions change often, so confirm on the vendor's site before you buy.</li>
<li><strong>What we don't do.</strong> Our comparisons are based on what vendors publish, not on hands-on testing.</li></ul>
<h2 id="disclosure">How affiliate links and ads work</h2><p>Some links to software vendors are affiliate or referral links. If you sign up through one, we may earn a commission at no extra cost to you, and those links are marked <code>rel="sponsored"</code> in the page code. Commissions never affect the data we publish or our rankings, and we list tools whether or not they have an affiliate program. Full details are on the <a href="/disclosure/">affiliate disclosure</a> page.</p><p>Some pages show ads from Google AdSense. We don't choose the individual ads, and advertisers can't pay to change our rankings or the data we publish. How ads, analytics and the newsletter handle data is in our <a href="/privacy/">privacy policy</a>.</p>
<h2 id="errors">Spotted a mistake?</h2><p>If a price, limit or feature looks wrong or out of date, tell us on the <a href="/contact/">contact page</a>. Include the page address and, if you can, a link to the vendor page that shows the correct number. We check the vendor's page and correct ours.</p>
<h2 id="contact">Contact</h2><p>Questions, corrections or pricing updates: see the <a href="/contact/">contact page</a> or email <a href="mailto:jacob@tradestackguide.com">jacob@tradestackguide.com</a>.</p><h2 id="elsewhere">Find us elsewhere</h2><p>TradeStackGuide is also listed on <a href="https://www.indiehackers.com/product/tradestackguide" rel="me noopener">Indie Hackers</a> and <a href="https://www.crunchbase.com/organization/tradestackguide" rel="me noopener">Crunchbase</a>.</p><script type="application/ld+json">{json.dumps({"@context":"https://schema.org","@type":"Organization","name":"TradeStackGuide","url":"https://tradestackguide.com/","email":"jacob@tradestackguide.com","founder":{"@type":"Person","name":"Jacob"},"sameAs":["https://www.indiehackers.com/product/tradestackguide","https://www.crunchbase.com/organization/tradestackguide"]}, separators=(",", ":"))}</script><h2 id="photo-credits">Photo credits</h2><p>Photos are from Pexels under the Pexels license (free for commercial use, attribution not required). We credit the photographers anyway:</p>"""+credits_html()+"""""", [{"@context":"https://schema.org","@type":"Person","name":"Jacob"}]))
    # contact
    corr = "mailto:jacob@tradestackguide.com?subject=" + quote("Correction: price or feature") + "&body=" + quote("Page address:\nWhat looks wrong:\nLink to the vendor page showing the right number:\n")
    write("/contact/", layout("/contact/", f"Contact | {site['name']}", "How to reach TradeStackGuide: report a price correction, request a free SE Iowa directory listing, or send a vendor update by email.",
        f"""<h1>Contact TradeStackGuide</h1><p class='lead'>The best way to reach us is email. Replies usually come within a few business days, though it's a small site and sometimes takes longer.</p>
<p><a class="cta" href="mailto:jacob@tradestackguide.com">Email jacob@tradestackguide.com</a></p>
<h2>What to write to us about</h2>
<h3>A price or feature looks wrong</h3><p>Send the page address and the number you see. If you can, include a link to the vendor's pricing page that shows the right one. We check the vendor's page and correct ours. If a vendor doesn't publish a number, we show <em>unknown</em> rather than guess. <a href="{corr}">Start a correction email</a>.</p>
<h3>Get listed in the SE Iowa contractor directory</h3><p>The <a href="/directory/se-iowa-industrial-contractors/">Southeast Iowa industrial contractors directory</a> is free. Use the <a href="/directory/se-iowa-industrial-contractors/#get-listed">request a free listing</a> button on that page, or email us your business name, services, towns served, phone and website. We only publish details you send us or that appear on your own website.</p><h3>You work for a software vendor</h3><p>If a plan, price or feature on TradeStackGuide is out of date, send a link to the public page that shows the current details. We only use information vendors publish publicly. Affiliate links and ads don't change our rankings or published data; see the <a href="/disclosure/">affiliate disclosure</a>.</p>
<h3>Questions about the site</h3><p>Anything about how we compare tools or verify prices is covered on the <a href="/about/">about and methodology</a> page. If something is still unclear, email us.</p>
<h2>What we can't help with</h2><p>We don't run any of the software we cover, so we can't fix account, billing or support problems. Please contact the vendor for those. Please don't email passwords or payment details.</p>
<h2>No contact form</h2><p>This page has no form. The email links open your own email app, and nothing you type here is sent to us until you send the email yourself.</p>""", [crumbs([("Home","/"),("Contact","/contact/")])]))
    # disclosure
    write("/disclosure/", layout("/disclosure/", f"Affiliate Disclosure | {site['name']}", "How TradeStackGuide may earn money from links and why it doesn't change our rankings or published data.",
        f"""<h1>Affiliate disclosure</h1><p class='lead'>We may earn a commission if you buy through some links on this site, at no extra cost to you. It doesn't change our rankings.</p>
<h2>How it works</h2><p>Some links to software vendors may be affiliate or referral links. If you click one and later sign up or buy, the vendor may pay us a commission. Not every link is an affiliate link, and many tools we cover have no affiliate program with us at all. Links that are affiliate links are marked <code>rel="sponsored"</code> in the page code.</p>
<h2>What it doesn't change</h2><p>Commissions never affect our rankings, the prices and features we publish, or which tools we include. We list tools whether or not they have an affiliate program, and every price links to the vendor's own source page. See our <a href="/about/">methodology</a>.</p>
<h2>Advertising</h2><p>Some pages show ads served by Google AdSense. We don't choose the individual ads, advertisers can't pay to change our rankings or data, and ads are labeled by Google. See our <a href="/privacy/">privacy policy</a> for how ad cookies work and how to opt out.</p>
<h2>Questions</h2><p>Email <a href="mailto:jacob@tradestackguide.com">jacob@tradestackguide.com</a>. Last updated 2026-12-02.</p>"""))
    # privacy
    write("/privacy/", layout("/privacy/", f"Privacy Policy | {site['name']}", "What TradeStackGuide collects (very little), the analytics, ads and newsletter services it uses, cookies, and how to opt out.",
        f"""<h1>Privacy policy</h1><p class='lead'>{site['name']} has no accounts or logins and doesn't sell personal information. This page explains the few services that can process data when you visit.</p>
<h2>Analytics</h2><p>We use <a href="https://www.cloudflare.com/web-analytics/" rel="nofollow noopener">Cloudflare Web Analytics</a> to count page views and measure page load speed. Cloudflare says it collects the minimum needed to show site performance and doesn't track individual visitors across websites (<a href="https://developers.cloudflare.com/web-analytics/data-metrics/data-origin-and-collection/" rel="nofollow noopener">Cloudflare docs</a>).</p>
<h2>Advertising and cookies</h2><p>Some pages show ads from Google AdSense. Third-party vendors, including Google, use cookies to serve ads based on your prior visits to this website or other websites. Google's use of advertising cookies enables it and its partners to serve ads to you based on your visits to this and other sites. You can opt out of personalized advertising in <a href="https://adssettings.google.com/" rel="nofollow noopener">Google Ads Settings</a>, or opt out of some third-party vendors' use of cookies for personalized advertising at <a href="https://www.aboutads.info/choices/" rel="nofollow noopener">aboutads.info</a>. Google explains how it uses data from sites that show its ads at <a href="https://policies.google.com/technologies/partner-sites" rel="nofollow noopener">policies.google.com/technologies/partner-sites</a>.</p>
<h2>Newsletter</h2><p>If you sign up for updates, your email address is stored by our email provider, <a href="https://buttondown.com/legal/privacy" rel="nofollow noopener">Buttondown</a>, and used only to send occasional emails about software price changes and new guides. Every email has an unsubscribe link, or email us and we'll remove you.</p>
<h2>Affiliate links</h2><p>Some links to software vendors are affiliate links (see our <a href="/disclosure/">affiliate disclosure</a>). If you click one, the vendor or its affiliate network may set its own cookies on its site to credit the referral. Their privacy policies apply there.</p>
<h2>Calculator</h2><p>The <a href="/job-quote-estimator/">job quote estimator</a> runs entirely in your browser. Nothing you type into it is sent to us or saved.</p>
<h2>Hosting</h2><p>The site is hosted on GitHub Pages. GitHub says it logs visitors' IP addresses for security purposes (<a href="https://docs.github.com/en/pages/getting-started-with-github-pages/about-github-pages#data-collection" rel="nofollow noopener">GitHub docs</a>).</p>
<h2>Contact</h2><p>Questions or removal requests: <a href="mailto:jacob@tradestackguide.com">jacob@tradestackguide.com</a>. Last updated 2026-12-02.</p>"""))
    # trades
    for t in trades:
        all_ts = [x for x in tools.values() if t["key"] in x["trades"]]
        ts, rest = hub_featured(t, all_ts)
        rel = "".join(f'<li><a href="/{p["slug"]}/">{e(p["h1"])}</a></li>' for p in pages if t["key"] in p["trades"])
        li = "".join(f'<li><a href="/tools/{x["slug"]}/">{x["name"]}</a>: from {x["plans"][0]["monthly_no_commit"]}</li>' for x in ts)
        more = (f"<h2>Other tools we track</h2><p>These also list {trade_phrase(t)} on this site. See each tool page for sourced prices.</p><ul>" + "".join(f'<li><a href="/tools/{x["slug"]}/">{x["name"]}</a>: {e(x.get("starting_price") or "unknown")}</li>' for x in rest) + "</ul>") if rest else ""
        path = f"/trades/{t['slug']}/"
        lm(path, gitdate(D/"trades.json"), t.get("last_verified"), *[x.get("last_verified") for x in all_ts])
        write(path, layout(path, (t["seo_title"].replace("{n}", str(len(all_ts))) if t.get("seo_title") else fit_title(f"{trade_phrase(t).title()}: Tools, Prices & Comparisons ({LC[:4]})", f"{trade_phrase(t).title()}: {len(all_ts)} Tools Compared ({LC[:4]})")),
            (t["seo_description"].replace("{n}", str(len(all_ts))) if t.get("seo_description") else None) or fit_desc(f"{trade_phrase(t)} compared: ", [x['name'] for x in ts], f"Sourced prices and trials, checked {t.get('last_verified') or LC}."),
            f"{pic(t['key'])}<div class='ph'>{icon(t['key'],'ic big')}<h1>{e((t.get('h1') or trade_phrase(t)).replace('{n}', str(len(all_ts))))}</h1></div><p class='lead'>{t['intro']}{(' '+t['lead_html']) if t.get('lead_html') else ''}</p>{trustbar(t.get('last_verified'))}{current_offers_html([x['slug'] for x in ts])}<h2>Start here</h2><div class='grid tools-g'>{''.join(toolcard(x) for x in ts)}</div><h2>Side-by-side comparison</h2>{table([x['slug'] for x in ts])}<ul class='sr'>{li}</ul>" + more + (f"<h2>Guides</h2><ul>{rel}</ul>" if rel else "") + SIGNUP,
            [crumbs([("Home","/"),(t["name"],path)])]))
    PIMG = {slug: k for _, slug, k in page_targets()}
    # tools
    for x in tools.values():
        path = f"/tools/{x['slug']}/"; lm(path, x.get("last_verified"))
        plans = "".join(f"<tr><td>{p['name']}</td><td>{p['users']}</td><td>{p['monthly_no_commit']}</td><td>{p['annual']}</td></tr>" for p in x["plans"])
        key = x["slug"].replace("-","")
        cta = afflink(key, f"Visit {x['name']}") if key in aff else ""
        write(path, layout(path, tool_title(x), x.get("seo_description") or f"{x['name']} plans, prices, trial and key features from the vendor's public pricing page, last checked {x.get('last_verified') or LC}.",
            f"{pic(PIMG['tools/'+x['slug']])}<h1>{e(x.get('seo_h1') or x['name']+': pricing and features')}</h1>{trustbar(x.get('last_verified'))}{tool_lead(x)}<div class='summary card'><p class='bf'><span class='lbl'>Best for</span> {e(x.get('best_for','unknown'))}</p><p class='price'><span class='lbl'>Starting price</span> {e(x.get('starting_price','unknown'))}</p>{proscons(x)}<div class='actions'>{cta}</div></div>{current_offers_html([x['slug']])}<h2>Plans</h2><div class='tw' tabindex='0' role='region' aria-label='Plans table'><table><tr><th>Plan</th><th>Users</th><th>Monthly</th><th>Annual</th></tr>{plans}</table></div>"+(f"<h2>Who it's for</h2>{x['who_html']}" if x.get('who_html') else "")+(f"<h2>How it compares</h2>{render(x['compare_html'])}" if x.get('compare_html') else "")+f"<h2>Key facts</h2><ul class='facts'><li>Trial: {x['free_trial']}</li><li>Contract: {x['contract']}</li><li>Extra users/units: {x['extra_user']}</li>"+(f"<li>Add-ons: {e(x['add_ons'])}</li>" if x.get('add_ons') else "")+f"<li>Routing: {x['routing']}</li><li>Payments: {x['card_fee']}</li><li>Rating: {x['rating']}</li></ul><p>Sources: "+" ".join(f'<a href="{s}" rel="nofollow">{s}</a>' for s in x['sources'])+"</p>"+SIGNUP+tool_faq(x)+(("<h2>Guides featuring "+x['name']+"</h2><ul>"+"".join(f'<li><a href="/{p["slug"]}/">{e(p["h1"])}</a></li>' for p in pages if x['slug'] in p.get('tools',[]))+"</ul>") if any(x['slug'] in p.get('tools',[]) for p in pages) else "")+similar(x)+f"<div class='actions'>{cta}</div>",
            [crumbs([("Home","/"),(x["name"],path)]),{**{"@context":"https://schema.org","@type":"SoftwareApplication","name":x["name"],"applicationCategory":"BusinessApplication","url":x["website"]}, **({"offers": offer(x)} if offer(x) else {})}]))
    # articles
    for pf, p in zip(PAGE_FILES, pages):
        path = f"/{p['slug']}/"; vd = page_verified_date(p, pf); lm(path, gitdate(pf), vd)
        faq = "".join(f"<h3>{e(q)}</h3><p>{e(a)}</p>" for q,a in p.get("faq",[]))
        sch = [crumbs([("Home","/"),(p["h1"],path)]),{"@context":"https://schema.org","@type":"Article","headline":p["h1"],"dateModified":vd or first_commit(pf) or TODAY,"datePublished":first_commit(pf) or TODAY,"image":f"{BASE}/img/{IMG.get(PIMG[p['slug']], IMG['hero'])[0]}","author":{"@type":"Organization","name":site["name"]},"publisher":{"@type":"Organization","name":site["name"],"url":BASE+"/"}}]
        if p.get("faq"): sch.append({"@context":"https://schema.org","@type":"FAQPage","mainEntity":[{"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in p["faq"]]})
        write(path, layout(path, p["title"], p["description"], f"{pic(PIMG[p['slug']])}<h1>{e(p['h1'])}</h1>{trustbar(vd)}{with_offers_after_intro(render(p['body']), current_offers_html(p.get('tools') or []))}" + ("" if "buttondown" in json.dumps(p) else SIGNUP) + related(p) + (f"<h2>FAQ</h2>{faq}" if faq else ""), sch))
    build_directory()
    build_404()
    build_redirects()
    shutil.copytree(R/"static/.well-known", OUT/".well-known"); (OUT/".nojekyll").write_text("")
    (OUT/"sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(f"<url><loc>{BASE}{u}</loc><lastmod>{LASTMOD.get(u) or (max(LASTMOD.values()) if u == '/' and LASTMOD else LC)}</lastmod></url>" for u in urls) + "</urlset>\n")
    (OUT/"CNAME").write_text(urlparse(BASE).netloc + "\n")
    (OUT/"robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE}/sitemap.xml\n")
    print(f"Built {len(urls)} pages -> {OUT}")
if __name__ == "__main__": build()
