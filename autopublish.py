import argparse, json, os, sys, time
from datetime import datetime, timezone
from pathlib import Path
import requests
from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps

REPO = "officialsahil925-stack/drive-and-shine-autopublisher"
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
    for f in sorted(Path("brand").iterdir()):
        if f.suffix.lower() in EXTS:
            return f
    return None

def prepare(dry_run):
    history = load_history()
    done = {h.get("source") for h in history if h.get("status") == "PASS"}
    queue = [f for f in sorted(Path("raw_queue").iterdir()) if f.suffix.lower() in EXTS and f.name not in done]
    if not queue:
        print("QUEUE_STATUS: EMPTY (0 remaining photos in raw_queue/)")
        sys.exit(0)
    src = queue[0]
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    im = ImageOps.fit(im, (1080, 1350), Image.Resampling.LANCZOS)
    im = ImageEnhance.Contrast(im).enhance(1.12)
    im = ImageEnhance.Color(im).enhance(1.06)
    im = ImageEnhance.Brightness(im).enhance(0.98)
    im = im.filter(ImageFilter.UnsharpMask(radius=1.4, percent=115, threshold=3))
    logo_path = find_logo()
    if logo_path:
        lg = Image.open(logo_path).convert("RGBA")
        orig_a = lg.split()[3]
        lum_a = lg.convert("L").point(lambda v: 0 if v < 28 else (255 if v > 75 else int((v - 28) * 255 / 47)))
        lg.putalpha(ImageChops.darker(orig_a, lum_a))
        bbox = lg.getbbox()
        if bbox:
            lg = lg.crop(bbox)
        w = 220
        h = max(1, int(lg.height * (w / lg.width)))
        lg = lg.resize((w, h), Image.Resampling.LANCZOS)
        base = im.convert("RGBA")
        base.alpha_composite(lg, (1080 - w - 40, 1350 - h - 40))
        im = base.convert("RGB")
    Path("published").mkdir(exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_name = "preview_test.jpg" if dry_run else f"ds_{ts}.jpg"
    im.save(Path("published") / out_name, "JPEG", quality=94, subsampling=0)
    meta = {"source": src.name, "output": out_name, "caption": CAPTIONS[len(history) % len(CAPTIONS)], "remaining": len(queue) - (0 if dry_run else 1), "dry_run": dry_run}
    Path("pending_meta.json").write_text(json.dumps(meta))
    print(f"PREPARED: {src.name} -> published/{out_name} (logo={logo_path.name if logo_path else 'none'})")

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
    url = f"https://raw.githubusercontent.com/{REPO}/main/published/{m['output']}"
    code = wait_http_200(url)
    page_id = os.environ["META_PAGE_ID"]
    ig_id = os.environ["META_IG_USER_ID"]
    tok = os.environ["META_ACCESS_TOKEN"]
    if m["dry_run"]:
        fb = requests.get(f"{API}/{page_id}", params={"fields": "id,name", "access_token": tok}, timeout=20).json()
        ig = requests.get(f"{API}/{ig_id}", params={"fields": "id,username", "access_token": tok}, timeout=20).json()
        print(f"DRY_RUN REPORT | HTTP={code} | URL={url} | FB_AUTH={fb} | IG_AUTH={ig} | QUEUE_LEFT={m['remaining']}")
        if code != 200 or "error" in fb or "error" in ig:
            sys.exit(1)
        return
    if code != 200:
        sys.exit(f"FAIL: Image URL returned HTTP {code}")
    fb_r = requests.post(f"{API}/{page_id}/photos", data={"url": url, "message": m["caption"], "access_token": tok}, timeout=30).json()
    ig_c = requests.post(f"{API}/{ig_id}/media", data={"image_url": url, "caption": m["caption"], "access_token": tok}, timeout=30).json()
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
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "source": m["source"], "url": url, "http": code, "fb_id": fb_r.get("id"), "fb_err": fb_r.get("error"), "ig_id": ig_p.get("id"), "ig_err": ig_p.get("error") or ig_c.get("error"), "status": "PASS" if (fb_ok and ig_ok) else "FAIL"}
    hist = load_history()
    hist.append(rec)
    save_history(hist)
    print(f"LIVE REPORT | SOURCE={m['source']} | HTTP={code} | FB={'PASS '+str(rec['fb_id']) if fb_ok else 'FAIL '+str(rec['fb_err'])} | IG={'PASS '+str(rec['ig_id']) if ig_ok else 'FAIL '+str(rec['ig_err'])} | QUEUE_LEFT={m['remaining']}")
    if not (fb_ok and ig_ok):
        sys.exit(1)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["prepare", "publish"])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    prepare(args.dry_run) if args.stage == "prepare" else publish()
