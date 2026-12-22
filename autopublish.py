import argparse, html, json, os, re, sys, time
from datetime import datetime, timezone
from pathlib import Path
import gdown, requests
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageOps, ImageStat

REPO = "officialsahil925-stack/drive-and-shine-autopublisher"
DRIVE_URL = "https://drive.google.com/drive/folders/1WN4bOPT_weupC-Cm8gGDmj56faKVHfKw"
API = "https://graph.facebook.com/v21.0"
EXTS = {".jpg", ".jpeg", ".png", ".webp"}
CAPTIONS = [
    "Mirror-black paint correction crafted at Drive & Shine, Balitikuri, Howrah. Multi-stage Bosch machine rubbing and genuine 3M & Waxpol compounds restore liquid-deep gloss while preserving your clear coat. Open Mon-Sun 9 AM - 8 PM. Call or WhatsApp 6292070697 | https://wa.me/916292070697 #DriveAndShineHowrah #Balitikuri #CarDetailingHowrah #PaintCorrection",
    "True showroom reflection starts with precision detailing. Swirl marks, dull oxidation, and hard-water spots removed safely at Drive & Shine near HP Petrol Pump, Balitikuri, Howrah. Cars & bikes welcome Mon-Sun 9 AM - 8 PM. Book via Call/WhatsApp 6292070697 #DriveAndShineHowrah #HowrahCars #BikeDetailing #MirrorGloss",
    "Deep gloss finish without compromise. Visit Drive & Shine in Balitikuri, Howrah for professional machine polishing, rubbing, interior detailing, and ceramic protection. Transparent INR pricing & free paint inspection. WhatsApp 6292070697 | https://wa.me/916292070697 #DriveAndShine #Santragachi #HowrahDetailing #CeramicCoating"
]

def load_history():
    p = Path("logs/publish_history.json")
    return json.loads(p.read_text()) if p.exists() else []

def save_history(items):
    Path("logs").mkdir(exist_ok=True)
    Path("logs/publish_history.json").write_text(json.dumps(items, indent=2))

def find_logo():
    bp = Path("brand")
    if not bp.exists():
        return None
    for f in sorted(bp.iterdir()):
        if f.suffix.lower() in EXTS:
            return f
    return None

def list_drive_files():
    pairs = []
    try:
        items = gdown.download_folder(url=DRIVE_URL, output="/tmp/drive_cache", quiet=True, skip_download=True) or []
        for it in items:
            fid = getattr(it, "id", None)
            raw_p = getattr(it, "path", "") or getattr(it, "local_path", "")
            if fid and raw_p:
                pairs.append((fid, Path(raw_p).name))
    except Exception as e:
        print(f"DRIVE_GDOWN_WARN: {e}")
    if not pairs:
        try:
            key = DRIVE_URL.rstrip("/").split("/")[-1].split("?")[0]
            r = requests.get(f"https://drive.google.com/embeddedfolderview?id={key}#list", timeout=20)
            if r.status_code == 200:
                for fid, nm in re.findall(r'id="entry-([^"]+)".*?<div class="flip-entry-title">([^<]+)</div>', r.text, re.S):
                    pairs.append((fid, html.unescape(nm).strip()))
        except Exception as e:
            print(f"DRIVE_HTML_WARN: {e}")
    return pairs

def fetch_from_drive(done):
    cache = Path("/tmp/drive_cache")
    cache.mkdir(parents=True, exist_ok=True)
    cands = []
    seen = set()
    for fid, name in list_drive_files():
        low = name.lower()
        if fid not in seen and Path(name).suffix.lower() in EXTS and name not in done and not low.startswith(("design", "logo", "file_")):
            seen.add(fid)
            cands.append((0 if name.startswith("IMG_") else 1, name, fid))
    cands.sort()
    downloaded = []
    for _, name, fid in cands[:12]:
        out_p = cache / name
        if not out_p.exists():
            try:
                gdown.download(id=fid, output=str(out_p), quiet=True)
            except Exception as e:
                print(f"DRIVE_DL_WARN {name}: {e}")
        if not out_p.exists() or out_p.stat().st_size < 20000:
            try:
                r = requests.get(f"https://drive.google.com/uc?export=download&id={fid}", allow_redirects=True, timeout=30)
                if r.status_code == 200 and len(r.content) > 20000 and ("image" in r.headers.get("Content-Type", "").lower() or r.content[:2] == b"\xff\xd8" or r.content[:4] == b"\x89PNG"):
                    out_p.write_bytes(r.content)
            except Exception as e:
                print(f"DRIVE_REQ_WARN {name}: {e}")
        if out_p.exists() and out_p.stat().st_size > 20000:
            downloaded.append(out_p)
    return downloaded, len(cands)

def score_photo(p):
    try:
        im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
        w, h = im.size
        res_pts = (min(16.0, (w * h) / 1_000_000.0) / 16.0) * 40.0
        orig_bonus = 20.0 if p.name.startswith("IMG_") else 0.0
        low_pen = -20.0 if min(w, h) < 720 else 0.0
        g = im.resize((640, max(1, int(640 * h / w)))).convert("L")
        sharp_pts = min(30.0, ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).stddev[0] * 0.85)
        gloss_pts = min(20.0, ImageStat.Stat(g).stddev[0] * 0.35)
        return round(res_pts + orig_bonus + low_pen + sharp_pts + gloss_pts, 1)
    except Exception:
        return -1.0

def choose_best_corner(im, logo_w, logo_h, pad=36):
    W, H = im.size
    gray = im.convert("L")
    edges = gray.filter(ImageFilter.FIND_EDGES)
    cands = [
        ("top_left", pad, pad, 0.0),
        ("top_right", W - logo_w - pad, pad, 1.0),
        ("bottom_left", pad, H - logo_h - pad, 3.0),
        ("bottom_right", W - logo_w - pad, H - logo_h - pad, 4.0),
    ]
    best = None
    scores = {}
    for name, x, y, bias in cands:
        box = (max(0, x - 12), max(0, y - 12), min(W, x + logo_w + 12), min(H, y + logo_h + 12))
        e_stat = ImageStat.Stat(edges.crop(box))
        g_stat = ImageStat.Stat(gray.crop(box))
        clutter = e_stat.mean[0] + (e_stat.stddev[0] * 0.5) + (g_stat.stddev[0] * 0.35) + bias
        scores[name] = round(clutter, 1)
        if best is None or clutter < best[0]:
            best = (clutter, name, x, y, g_stat.mean[0])
    _, bname, bx, by, bluma = best
    return bname, bx, by, bluma, scores

def prepare(dry_run):
    history = load_history()
    done = {h.get("source") for h in history if h.get("status") == "PASS"}
    imgs, total_avail = fetch_from_drive(done)
    mode = "GOOGLE_DRIVE"
    if not imgs and Path("raw_queue").exists():
        imgs = [f for f in sorted(Path("raw_queue").iterdir()) if f.suffix.lower() in EXTS and f.name not in done]
        mode = "RAW_QUEUE_FALLBACK"
        total_avail = len(imgs)
    if not imgs:
        print("QUEUE_STATUS: EMPTY (0 remaining unposted photos)")
        sys.exit(0)
    ranked = sorted([(score_photo(f), f) for f in imgs], key=lambda x: x[0], reverse=True)
    best_score, src = ranked[0]
    top5 = [f"{f.name}({sc})" for sc, f in ranked[:5]]
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    im = ImageOps.fit(im, (1080, 1350), Image.Resampling.LANCZOS)
    im = ImageEnhance.Contrast(im).enhance(1.12)
    im = ImageEnhance.Color(im).enhance(1.06)
    im = ImageEnhance.Brightness(im).enhance(0.99)
    im = im.filter(ImageFilter.UnsharpMask(radius=1.4, percent=118, threshold=3))
    corner = "none"
    corner_scores = {}
    logo_path = find_logo()
    if logo_path:
        lg = Image.open(logo_path).convert("RGBA")
        orig_a = lg.split()[3]
        val = lg.convert("HSV").split()[2]
        lum_a = val.point(lambda v: 0 if v < 24 else (255 if v > 64 else int((v - 24) * 255 / 40)))
        alpha = ImageChops.darker(orig_a, lum_a)
        rgb = ImageEnhance.Brightness(lg.convert("RGB")).enhance(1.25)
        rgb = ImageEnhance.Color(rgb).enhance(1.22)
        lg = rgb.convert("RGBA")
        lg.putalpha(alpha)
        bbox = lg.getbbox()
        if bbox:
            lg = lg.crop(bbox)
        w = 340
        h = max(1, int(lg.height * (w / lg.width)))
        if h > 220:
            h = 220
            w = max(1, int(lg.width * (h / lg.height)))
        lg = lg.resize((w, h), Image.Resampling.LANCZOS)
        corner, lx, ly, bluma, corner_scores = choose_best_corner(im, w, h, pad=36)
        base = im.convert("RGBA")
        scrim_a = 90 if bluma < 70 else (145 if bluma < 150 else 185)
        scrim = Image.new("RGBA", base.size, (0, 0, 0, 0))
        dr = ImageDraw.Draw(scrim)
        dr.rounded_rectangle((max(0, lx - 18), max(0, ly - 16), min(base.width, lx + w + 18), min(base.height, ly + h + 16)), radius=28, fill=(5, 5, 8, scrim_a))
        scrim = scrim.filter(ImageFilter.GaussianBlur(22))
        base = Image.alpha_composite(base, scrim)
        sh = Image.new("RGBA", lg.size, (0, 0, 0, 220))
        sh.putalpha(lg.split()[3])
        sh = sh.filter(ImageFilter.GaussianBlur(4))
        base.alpha_composite(sh, (min(base.width - w, lx + 2), min(base.height - h, ly + 3)))
        base.alpha_composite(lg, (lx, ly))
        im = base.convert("RGB")
    Path("published").mkdir(exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_name = "preview_v3.jpg" if dry_run else f"ds_{ts}.jpg"
    im.save(Path("published") / out_name, "JPEG", quality=94, subsampling=0)
    meta = {"mode": mode, "source": src.name, "score": best_score, "top5": top5, "corner": corner, "corner_scores": corner_scores, "output": out_name, "caption": CAPTIONS[len(history) % len(CAPTIONS)], "remaining": max(0, total_avail - (0 if dry_run else 1)), "dry_run": dry_run}
    Path("pending_meta.json").write_text(json.dumps(meta))
    print(f"PREPARED | MODE={mode} | PICK={src.name} (score={best_score}) | CORNER={corner} {corner_scores} | TOP5={top5}")

def wait_http_200(url):
    for _ in range(12):
        r = requests.get(url, timeout=15)
        if r.status_code == 200:
            return 200
        time.sleep(5)
    return 0

def publish():
    if not Path("pending_meta.json").exists():
        print("No pending_meta.json; skipping publish.")
        return
    m = json.loads(Path("pending_meta.json").read_text())
    raw_url = f"https://raw.githubusercontent.com/{REPO}/main/published/{m['output']}"
    blob_url = f"https://github.com/{REPO}/blob/main/published/{m['output']}"
    pages_url = f"https://officialsahil925-stack.github.io/drive-and-shine-autopublisher/published/{m['output']}"
    code = wait_http_200(raw_url)
    page_id = os.environ["META_PAGE_ID"]
    ig_id = os.environ["META_IG_USER_ID"]
    tok = os.environ["META_ACCESS_TOKEN"]
    if m["dry_run"]:
        fb = requests.get(f"{API}/{page_id}", params={"fields": "id,name", "access_token": tok}, timeout=20).json()
        ig = requests.get(f"{API}/{ig_id}", params={"fields": "id,username", "access_token": tok}, timeout=20).json()
        print(f"DRY_RUN REPORT | MODE={m['mode']} | PICK={m['source']} (score={m['score']}) | CORNER={m.get('corner', 'unknown')} {m.get('corner_scores', {})} | HTTP={code} | BLOB={blob_url} | PAGES={pages_url} | FB_AUTH={fb} | IG_AUTH={ig} | QUEUE_LEFT={m['remaining']}")
        if code != 200 or "error" in fb or "error" in ig:
            sys.exit(1)
        return
    if code != 200:
        sys.exit(f"FAIL: Image URL returned HTTP {code}")
    fb_r = requests.post(f"{API}/{page_id}/photos", data={"url": raw_url, "message": m["caption"], "access_token": tok}, timeout=30).json()
    ig_c = requests.post(f"{API}/{ig_id}/media", data={"image_url": raw_url, "caption": m["caption"], "access_token": tok}, timeout=30).json()
    ig_p = {}
    if "id" in ig_c:
        cid = ig_c["id"]
        for _ in range(12):
            st = requests.get(f"{API}/{cid}", params={"fields": "status_code", "access_token": tok}, timeout=20).json()
            if st.get("status_code") == "FINISHED":
                break
            time.sleep(5)
        ig_p = requests.post(f"{API}/{ig_id}/media_publish", data={"creation_id": cid, "access_token": tok}, timeout=30).json()
    fb_ok = "id" in fb_r
    ig_ok = "id" in ig_p
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "mode": m["mode"], "source": m["source"], "score": m["score"], "corner": m.get("corner", "unknown"), "url": raw_url, "http": code, "fb_id": fb_r.get("id"), "fb_err": fb_r.get("error"), "ig_id": ig_p.get("id"), "ig_err": ig_p.get("error") or ig_c.get("error"), "status": "PASS" if (fb_ok and ig_ok) else "FAIL"}
    hist = load_history()
    hist.append(rec)
    save_history(hist)
    print(f"LIVE REPORT | MODE={m['mode']} | SOURCE={m['source']} | CORNER={rec['corner']} | HTTP={code} | FB={'PASS '+str(rec['fb_id']) if fb_ok else 'FAIL '+str(rec['fb_err'])} | IG={'PASS '+str(rec['ig_id']) if ig_ok else 'FAIL '+str(rec['ig_err'])} | QUEUE_LEFT={m['remaining']}")
    if not (fb_ok and ig_ok):
        sys.exit(1)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["prepare", "publish"])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    prepare(args.dry_run) if args.stage == "prepare" else publish()
