import argparse, html, json, os, re, subprocess, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import gdown, requests
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps, ImageStat

T0 = time.time()
REPO = "officialsahil925-stack/drive-and-shine-autopublisher"
DRIVE_URL = "https://drive.google.com/drive/folders/1WN4bOPT_weupC-Cm8gGDmj56faKVHfKw"
API = "https://graph.facebook.com/v21.0"
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
VID_EXTS = {".mp4", ".mov", ".m4v"}
CAPTIONS = [
    "Mirror-deep gloss crafted at Drive & Shine, Balitikuri, Howrah. Multi-stage Bosch machine rubbing and genuine 3M & Waxpol grade compounds safely remove swirl marks and oxidation while preserving your clear coat. Serving Balitikuri, Bankra, Santragachi & Howrah. Open Mon-Sun 9 AM - 8 PM. Call/WhatsApp 6292070697 | https://wa.me/916292070697 #CarPolishingHowrah #Balitikuri #CarDetailingHowrah #PaintCorrection #DriveAndShine",
    "Showroom reflection under studio lighting at Drive & Shine, Sekh para, Near HP Petrol Pump, Balitikuri. Precision car rubbing, machine polishing, interior deep cleaning, headlight restoration, ceramic & PPF protection with transparent INR quotes. WhatsApp 6292070697 | https://wa.me/916292070697 #CarRubbingHowrah #Santragachi #Bankra #HowrahCars #DriveAndShine",
    "Dull paint and fine scratches restored safely before you consider repainting. Visit Drive & Shine in Balitikuri, Howrah for mirror-finish car & bike polishing starting at Rs. 399 for bikes, interior vacuum detailing, and 9H ceramic protection. Book your inspection: 6292070697 #BikePolishingHowrah #InteriorCleaningHowrah #Liluah #Shibpur #DriveAndShineHowrah"
]

def log(msg):
    print(f"[+{int(time.time()-T0):03d}s] {msg}", flush=True)

def notify(text):
    tok, cid = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and cid:
        try:
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", data={"chat_id": cid, "text": f"Drive & Shine: {text}"}, timeout=12)
        except Exception as e:
            log(f"TG_WARN: {e}")

def load_history():
    p = Path("logs/publish_history.json")
    try:
        return json.loads(p.read_text()) if p.exists() else []
    except Exception:
        return []

def save_history(items):
    Path("logs").mkdir(exist_ok=True)
    Path("logs/publish_history.json").write_text(json.dumps(items, indent=2))

def ist_now():
    return datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)

def already_posted_recently(history):
    now = datetime.now(timezone.utc)
    for h in reversed(history):
        if h.get("status") == "PASS" and h.get("ts"):
            try:
                ts = datetime.fromisoformat(h["ts"].replace("Z", "+00:00"))
                if (now - ts).total_seconds() < 21600:
                    return True
            except Exception:
                pass
    return False

def parse_drive_entries(key):
    pairs = []
    try:
        r = requests.get(f"https://drive.google.com/embeddedfolderview?id={key}#list", timeout=20)
        if r.status_code == 200:
            for fid, nm in re.findall(r'id="entry-([^"]+)".*?<div class="flip-entry-title">([^<]+)</div>', r.text, re.S):
                pairs.append((fid, html.unescape(nm).strip()))
    except Exception as e:
        log(f"DRIVE_HTML_WARN: {e}")
    return pairs

def discover_vault():
    root_key = DRIVE_URL.rstrip("/").split("/")[-1].split("?")[0]
    root_entries = parse_drive_entries(root_key)
    after_key, before_key = None, None
    for fid, nm in root_entries:
        low = nm.lower()
        if low == "after":
            after_key = fid
        elif low == "before":
            before_key = fid
    if not after_key:
        log("VAULT_ERR: 'After' subfolder not found inside root Drive vault. Blocking standalone fallback.")
        return [], []
    after_items = [(fid, nm) for fid, nm in parse_drive_entries(after_key) if Path(nm).suffix.lower() in (IMG_EXTS | VID_EXTS)]
    before_items = [(fid, nm) for fid, nm in parse_drive_entries(before_key) if Path(nm).suffix.lower() in IMG_EXTS] if before_key else []
    log(f"VAULT_OK: after={len(after_items)} files | before={len(before_items)} images")
    return after_items, before_items

def download_item(fid, name):
    cache = Path("/tmp/drive_cache")
    cache.mkdir(parents=True, exist_ok=True)
    out_p = cache / name
    if out_p.exists() and out_p.stat().st_size > 15000:
        return out_p
    try:
        gdown.download(id=fid, output=str(out_p), quiet=True)
    except Exception as e:
        log(f"GDOWN_WARN {name}: {e}")
    if not out_p.exists() or out_p.stat().st_size < 15000:
        try:
            r = requests.get(f"https://drive.google.com/uc?export=download&id={fid}", allow_redirects=True, timeout=30)
            if r.status_code == 200 and len(r.content) > 15000:
                out_p.write_bytes(r.content)
        except Exception as e:
            log(f"REQ_WARN {name}: {e}")
    return out_p if out_p.exists() and out_p.stat().st_size > 15000 else None

def score_pil(im, fname="", size_bytes=0):
    w, h = im.size
    res_pts = (min(12.0, (w * h) / 1_000_000.0) / 12.0) * 35.0
    size_pts = min(20.0, (size_bytes / 1_000_000.0) * 15.0)
    g = im.resize((640, max(1, int(640 * h / w)))).convert("L")
    luma = ImageStat.Stat(g).mean[0]
    if luma < 24 or luma > 240:
        return -10.0
    sharp = min(30.0, ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).stddev[0] * 0.9)
    gloss = min(20.0, ImageStat.Stat(g).stddev[0] * 0.35)
    pen = -25.0 if min(w, h) < 600 else 0.0
    return round(res_pts + size_pts + sharp + gloss + pen, 1)

def extract_best_frame(vid_path):
    dur_p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(vid_path)], capture_output=True, text=True, timeout=20)
    try:
        dur = max(1.0, float(dur_p.stdout.strip()))
    except Exception:
        dur = 5.0
    best = None
    fdir = Path("/tmp/vid_frames")
    fdir.mkdir(parents=True, exist_ok=True)
    for i in range(8):
        ts = dur * (0.15 + 0.70 * (i / 7.0))
        fp = fdir / f"{vid_path.stem}_{i}.jpg"
        subprocess.run(["ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", str(vid_path), "-frames:v", "1", "-q:v", "2", str(fp)], capture_output=True, timeout=25)
        if fp.exists() and fp.stat().st_size > 10000:
            im = ImageOps.exif_transpose(Image.open(fp)).convert("RGB")
            sc = score_pil(im, fp.name, fp.stat().st_size * 4)
            if best is None or sc > best[0]:
                best = (sc, im, round(ts, 1))
    return best

def enhance_photo(im):
    luma = ImageStat.Stat(im.convert("L")).mean[0]
    if luma < 90:
        im = ImageEnhance.Brightness(im).enhance(1.13)
        im = ImageEnhance.Contrast(im).enhance(1.15)
        im = ImageEnhance.Color(im).enhance(1.09)
        im = im.filter(ImageFilter.UnsharpMask(radius=1.3, percent=130, threshold=3))
    else:
        im = ImageEnhance.Brightness(im).enhance(0.99)
        im = ImageEnhance.Contrast(im).enhance(1.12)
        im = ImageEnhance.Color(im).enhance(1.06)
        im = im.filter(ImageFilter.UnsharpMask(radius=1.4, percent=120, threshold=3))
    return im

def find_logo():
    bp = Path("brand")
    if not bp.exists():
        return None
    return next((f for f in sorted(bp.iterdir()) if f.suffix.lower() in IMG_EXTS), None)

def stamp_logo(im, avoid_top=False):
    lp = find_logo()
    if not lp:
        return im, "none"
    lg = Image.open(lp).convert("RGBA")
    orig_a = lg.split()[3]
    lum_a = lg.convert("HSV").split()[2].point(lambda v: 0 if v < 24 else (255 if v > 64 else int((v - 24) * 255 / 40)))
    rgb = ImageEnhance.Color(ImageEnhance.Brightness(lg.convert("RGB")).enhance(1.25)).enhance(1.22)
    lg = rgb.convert("RGBA")
    lg.putalpha(ImageChops.darker(orig_a, lum_a))
    if lg.getbbox():
        lg = lg.crop(lg.getbbox())
    w = 320
    h = max(1, int(lg.height * (w / lg.width)))
    if h > 210:
        h, w = 210, max(1, int(lg.width * (210 / lg.height)))
    lg = lg.resize((w, h), Image.Resampling.LANCZOS)
    W, H = im.size
    pad = 34
    gray = im.convert("L")
    edges = gray.filter(ImageFilter.FIND_EDGES)
    cands = [("bottom_left", pad, H - h - pad), ("bottom_right", W - w - pad, H - h - pad)] if avoid_top else [("top_left", pad, pad), ("top_right", W - w - pad, pad), ("bottom_left", pad, H - h - pad), ("bottom_right", W - w - pad, H - h - pad)]
    best = None
    for nm, x, y in cands:
        box = (max(0, x - 12), max(0, y - 12), min(W, x + w + 12), min(H, y + h + 12))
        e_st, g_st = ImageStat.Stat(edges.crop(box)), ImageStat.Stat(gray.crop(box))
        clutter = e_st.mean[0] + e_st.stddev[0] * 0.5 + g_st.stddev[0] * 0.35
        if best is None or clutter < best[0]:
            best = (clutter, nm, x, y, g_st.mean[0])
    _, corner, lx, ly, bluma = best
    base = im.convert("RGBA")
    scrim_a = 95 if bluma < 70 else (145 if bluma < 150 else 185)
    scrim = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(scrim).rounded_rectangle((max(0, lx - 16), max(0, ly - 14), min(W, lx + w + 16), min(H, ly + h + 14)), radius=26, fill=(5, 5, 8, scrim_a))
    base = Image.alpha_composite(base, scrim.filter(ImageFilter.GaussianBlur(20)))
    sh = Image.new("RGBA", lg.size, (0, 0, 0, 220))
    sh.putalpha(lg.split()[3])
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(4)), (min(W - w, lx + 2), min(H - h, ly + 3)))
    base.alpha_composite(lg, (lx, ly))
    return base.convert("RGB"), corner

def make_split(bef_im, aft_im):
    canvas = Image.new("RGB", (1080, 1350), (14, 14, 16))
    top = ImageOps.fit(bef_im, (1080, 672), Image.Resampling.LANCZOS)
    bot = ImageOps.fit(enhance_photo(aft_im), (1080, 672), Image.Resampling.LANCZOS)
    canvas.paste(top, (0, 0))
    canvas.paste(bot, (0, 678))
    dr = ImageDraw.Draw(canvas)
    dr.rectangle((0, 672, 1080, 678), fill=(212, 175, 55))
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 30)
    except OSError:
        font = ImageFont.load_default()
    for txt, by in [("BEFORE", 30), ("AFTER", 706)]:
        dr.rounded_rectangle((30, by, 210, by + 54), radius=12, fill=(12, 12, 14))
        dr.text((52, by + 10), txt, fill=(240, 210, 120) if txt == "AFTER" else (235, 235, 235), font=font)
    return stamp_logo(canvas, avoid_top=True)

def transcode_reel(in_mp4, out_mp4):
    cmd = ["ffmpeg", "-y", "-i", str(in_mp4), "-t", "55", "-vf", "scale='min(1080,iw)':-2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "24", "-preset", "veryfast", "-movflags", "+faststart", "-c:a", "aac", "-b:a", "128k", str(out_mp4)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    return r.returncode == 0 and out_mp4.exists() and out_mp4.stat().st_size <= 19_000_000

def prune_published():
    pub = Path("published")
    if not pub.exists():
        return
    olds = sorted(pub.glob("ds_*.jpg"), key=lambda x: x.stat().st_mtime, reverse=True)
    for f in olds[12:]:
        f.unlink(missing_ok=True)

def prepare(dry_run, mode_req):
    history = load_history()
    if not dry_run and already_posted_recently(history):
        log("ALREADY_POSTED_TODAY: Skipping duplicate run cleanly.")
        sys.exit(0)
    after_items, before_items = discover_vault()
    done = {h.get("source") for h in history if h.get("status") == "PASS"}
    after_imgs = [(fid, nm) for fid, nm in after_items if Path(nm).suffix.lower() in IMG_EXTS and nm not in done]
    after_vids = [(fid, nm) for fid, nm in after_items if Path(nm).suffix.lower() in VID_EXTS and nm not in done]
    if not after_imgs and not after_vids:
        log("QUEUE_STATUS: EMPTY (0 unposted After files)")
        notify("After folder queue empty. Drop new After photos/videos into Drive.")
        sys.exit(0)
    day = ist_now().weekday()
    chosen = mode_req
    if chosen == "auto":
        if day == 5 and after_vids and not dry_run:
            chosen = "reel"
        elif after_imgs and (len(history) % 2 == 0 or not after_vids):
            chosen = "after_photo"
        elif after_vids:
            chosen = "video_frame"
        else:
            chosen = "after_photo"
    Path("published").mkdir(exist_ok=True)
    prune_published()
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    media_kind, corner, src_name, score = "image", "none", "", 0.0
    if chosen == "reel" and after_vids:
        after_vids.sort(key=lambda x: x[1])
        fid, src_name = after_vids[0]
        vp = download_item(fid, src_name)
        out_name = "reel_latest.mp4"
        if vp and transcode_reel(vp, Path("published") / out_name):
            media_kind = "reel"
            log(f"REEL_READY: {src_name} -> published/{out_name} ({(Path('published')/out_name).stat().st_size//1024} KB)")
        else:
            log("REEL_FALLBACK: Transcode failed/oversize; falling back to video_frame.")
            chosen = "video_frame"
    if media_kind == "image":
        if chosen == "split" and before_items and after_imgs:
            bfid, bnm = before_items[0]
            afid, anm = after_imgs[0]
            bp, ap = download_item(bfid, bnm), download_item(afid, anm)
            if bp and ap:
                im, corner = make_split(ImageOps.exif_transpose(Image.open(bp)).convert("RGB"), ImageOps.exif_transpose(Image.open(ap)).convert("RGB"))
                src_name = f"{anm}+SPLIT"
            else:
                chosen = "after_photo"
        if chosen == "video_frame" and after_vids:
            best_v = None
            for fid, nm in after_vids[:5]:
                vp = download_item(fid, nm)
                if vp:
                    res = extract_best_frame(vp)
                    if res and (best_v is None or res[0] > best_v[0]):
                        best_v = (res[0], res[1], nm, res[2])
            if best_v:
                score, raw_im, src_name, fts = best_v
                im, corner = stamp_logo(enhance_photo(ImageOps.fit(raw_im, (1080, 1350), Image.Resampling.LANCZOS)))
                log(f"FRAME_PICK: {src_name} @ {fts}s (score={score})")
            else:
                chosen = "after_photo"
        if not src_name and after_imgs:
            cands = []
            for fid, nm in after_imgs[:9]:
                fp = download_item(fid, nm)
                if fp:
                    raw = ImageOps.exif_transpose(Image.open(fp)).convert("RGB")
                    cands.append((score_pil(raw, nm, fp.stat().st_size), raw, nm))
            cands.sort(key=lambda x: x[0], reverse=True)
            if not cands:
                sys.exit("FAIL: Could not download any After photo.")
            score, raw_im, src_name = cands[0]
            im, corner = stamp_logo(enhance_photo(ImageOps.fit(raw_im, (1080, 1350), Image.Resampling.LANCZOS)))
            log(f"PHOTO_PICK: {src_name} (score={score}) | corner={corner}")
        out_name = "preview_v4.jpg" if dry_run else f"ds_{ts}.jpg"
        im.save(Path("published") / out_name, "JPEG", quality=94, subsampling=0)
    rem = max(0, len(after_imgs) + len(after_vids) - (0 if dry_run else 1))
    meta = {"mode": f"AFTER_{chosen.upper()}", "media_kind": media_kind, "source": src_name, "score": score, "corner": corner, "output": out_name, "caption": CAPTIONS[len(history) % len(CAPTIONS)], "remaining": rem, "dry_run": dry_run}
    Path("pending_meta.json").write_text(json.dumps(meta))
    log(f"PREPARED | {meta['mode']} | SOURCE={src_name} | OUT=published/{out_name} | CORNER={corner} | QUEUE_LEFT={rem}")

def wait_http_200(url):
    for _ in range(12):
        try:
            if requests.get(url, timeout=15).status_code == 200:
                return 200
        except Exception:
            pass
        time.sleep(5)
    return 0

def publish():
    if not Path("pending_meta.json").exists():
        log("No pending_meta.json; skipping publish.")
        return
    m = json.loads(Path("pending_meta.json").read_text())
    url = f"https://raw.githubusercontent.com/{REPO}/main/published/{m['output']}"
    blob = f"https://github.com/{REPO}/blob/main/published/{m['output']}"
    code = wait_http_200(url)
    page_id, ig_id, tok = os.environ["META_PAGE_ID"], os.environ["META_IG_USER_ID"], os.environ["META_ACCESS_TOKEN"]
    if m["dry_run"]:
        fb = requests.get(f"{API}/{page_id}", params={"fields": "id,name", "access_token": tok}, timeout=20).json()
        ig = requests.get(f"{API}/{ig_id}", params={"fields": "id,username", "access_token": tok}, timeout=20).json()
        log(f"DRY_RUN REPORT | MODE={m['mode']} | SOURCE={m['source']} | SCORE={m['score']} | CORNER={m['corner']} | HTTP={code} | BLOB={blob} | FB_AUTH={fb.get('name','ERR').strip()} | IG_AUTH={ig.get('username','ERR')} | QUEUE_LEFT={m['remaining']}")
        if code != 200 or "error" in fb or "error" in ig:
            sys.exit(1)
        return
    if code != 200:
        notify(f"FAIL HTTP {code} on {m['output']}")
        sys.exit(f"FAIL: URL HTTP {code}")
    if m["media_kind"] == "reel":
        fb_r = requests.post(f"{API}/{page_id}/videos", data={"file_url": url, "description": m["caption"], "access_token": tok}, timeout=60).json()
        ig_c = requests.post(f"{API}/{ig_id}/media", data={"media_type": "REELS", "video_url": url, "caption": m["caption"], "share_to_feed": "true", "access_token": tok}, timeout=60).json()
    else:
        fb_r = requests.post(f"{API}/{page_id}/photos", data={"url": url, "message": m["caption"], "access_token": tok}, timeout=30).json()
        ig_c = requests.post(f"{API}/{ig_id}/media", data={"image_url": url, "caption": m["caption"], "access_token": tok}, timeout=30).json()
    ig_p = {}
    if "id" in ig_c:
        cid = ig_c["id"]
        for _ in range(24):
            st = requests.get(f"{API}/{cid}", params={"fields": "status_code", "access_token": tok}, timeout=20).json()
            sc = st.get("status_code")
            if sc == "FINISHED":
                break
            if sc in ("ERROR", "EXPIRED"):
                ig_p = {"error": st}
                break
            time.sleep(5)
        if "error" not in ig_p:
            ig_p = requests.post(f"{API}/{ig_id}/media_publish", data={"creation_id": cid, "access_token": tok}, timeout=30).json()
    fb_ok, ig_ok = "id" in fb_r, "id" in ig_p
    err_str = str(fb_r.get("error") or ig_p.get("error") or ig_c.get("error") or "")
    if "190" in err_str:
        notify("TOKEN_EXPIRED (code 190): Refresh META_ACCESS_TOKEN!")
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "mode": m["mode"], "source": m["source"], "score": m["score"], "corner": m["corner"], "http": code, "fb_id": fb_r.get("id"), "fb_err": fb_r.get("error"), "ig_id": ig_p.get("id"), "ig_err": ig_p.get("error") or ig_c.get("error"), "status": "PASS" if (fb_ok and ig_ok) else "FAIL"}
    hist = load_history()
    hist.append(rec)
    save_history(hist)
    msg = f"LIVE | {m['mode']} | {m['source']} | FB={'PASS '+str(rec['fb_id']) if fb_ok else 'FAIL'} | IG={'PASS '+str(rec['ig_id']) if ig_ok else 'FAIL'} | LEFT={m['remaining']}"
    log(msg)
    notify(msg)
    if not (fb_ok and ig_ok):
        sys.exit(1)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["prepare", "publish"])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--mode", default="auto", choices=["auto", "after_photo", "video_frame", "split", "reel"])
    args = ap.parse_args()
    prepare(args.dry_run, args.mode) if args.stage == "prepare" else publish()
