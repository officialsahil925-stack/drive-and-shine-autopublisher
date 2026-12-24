import argparse
import html
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2
import gdown
import numpy as np
import requests
from PIL import (
    Image,
    ImageChops,
    ImageDraw,
    ImageEnhance,
    ImageFilter,
    ImageFont,
    ImageOps,
    ImageStat,
)

T0 = time.time()
REPO = "officialsahil925-stack/drive-and-shine-autopublisher"
DRIVE_URL = "https://drive.google.com/drive/folders/1WN4bOPT_weupC-Cm8gGDmj56faKVHfKw"
GRAPH_VER = os.environ.get("META_GRAPH_VERSION", "v21.0").strip() or "v21.0"
API = f"https://graph.facebook.com/{GRAPH_VER}"
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
VID_EXTS = {".mp4", ".mov", ".m4v"}

BRAND_NAME = "Drive & Shine"
BRAND_ADDR = "Sekh para, Balitikuri, Near HP Petrol Pump, Howrah 711403"
BRAND_PHONE = "6292070697"

CAPTIONS = [
    (
        "Mirror-deep gloss crafted at Drive & Shine, Balitikuri, Howrah. "
        "Multi-stage Bosch machine rubbing and genuine 3M & Waxpol grade compounds "
        "safely remove swirl marks and oxidation while preserving your clear coat. "
        "Serving Balitikuri, Bankra, Santragachi & Howrah. Open Mon-Sun 9 AM - 8 PM. "
        "Call/WhatsApp 6292070697 | https://wa.me/916292070697 "
        "#CarPolishingHowrah #Balitikuri #CarDetailingHowrah #PaintCorrection #DriveAndShine"
    ),
    (
        "Showroom reflection under studio lighting at Drive & Shine, Sekh para, "
        "Near HP Petrol Pump, Balitikuri. Precision car rubbing, machine polishing, "
        "interior deep cleaning, headlight restoration, ceramic & PPF protection "
        "with transparent INR quotes. WhatsApp 6292070697 | https://wa.me/916292070697 "
        "#CarRubbingHowrah #Santragachi #Bankra #HowrahCars #DriveAndShine"
    ),
    (
        "Dull paint and fine scratches restored safely before you consider repainting. "
        "Visit Drive & Shine in Balitikuri, Howrah for mirror-finish car & bike polishing "
        "starting at Rs. 399 for bikes, interior vacuum detailing, and 9H ceramic protection. "
        "Book your inspection: 6292070697 "
        "#BikePolishingHowrah #InteriorCleaningHowrah #Liluah #Shibpur #DriveAndShineHowrah"
    ),
]


def log(msg):
    print(f"[+{int(time.time() - T0):03d}s] {msg}", flush=True)


def notify(text):
    tok = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    cid = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if tok and cid:
        try:
            requests.post(
                f"https://api.telegram.org/bot{tok}/sendMessage",
                data={"chat_id": cid, "text": f"{BRAND_NAME}: {text}"},
                timeout=12,
            )
        except Exception as e:
            log(f"TG_WARN: {e}")


def load_history():
    p = Path("logs/publish_history.json")
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    except Exception:
        return []


def save_history(items):
    Path("logs").mkdir(exist_ok=True)
    Path("logs/publish_history.json").write_text(
        json.dumps(items, indent=2), encoding="utf-8"
    )


def ist_now():
    return datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)


def already_posted_recently(history, window_seconds=21600):
    now = datetime.now(timezone.utc)
    for h in reversed(history):
        if h.get("status") == "PASS" and h.get("ts"):
            try:
                ts = datetime.fromisoformat(h["ts"].replace("Z", "+00:00"))
                if (now - ts).total_seconds() < window_seconds:
                    return True
            except Exception:
                pass
    return False


def parse_drive_entries(folder_key):
    pairs = []
    try:
        r = requests.get(
            f"https://drive.google.com/embeddedfolderview?id={folder_key}#list",
            timeout=20,
        )
        if r.status_code == 200:
            pattern = r'id="entry-([^"]+)".*?<div class="flip-entry-title">([^<]+)</div>'
            for fid, nm in re.findall(pattern, r.text, re.S):
                pairs.append((fid, html.unescape(nm).strip()))
    except Exception as e:
        log(f"DRIVE_HTML_WARN: {e}")
    if not pairs:
        try:
            url = f"https://drive.google.com/drive/folders/{folder_key}"
            items = gdown.download_folder(
                url=url, output="/tmp/drive_cache", quiet=True, skip_download=True
            ) or []
            for it in items:
                fid = getattr(it, "id", None)
                raw_p = getattr(it, "path", "") or getattr(it, "local_path", "")
                if fid and raw_p:
                    pairs.append((fid, Path(raw_p).name))
        except Exception as e:
            log(f"DRIVE_GDOWN_LIST_WARN: {e}")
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
        log("VAULT_ERR: 'After' subfolder not found inside root Drive vault.")
        return [], []
    after_items = [
        (fid, nm)
        for fid, nm in parse_drive_entries(after_key)
        if Path(nm).suffix.lower() in (IMG_EXTS | VID_EXTS)
    ]
    before_items = (
        [
            (fid, nm)
            for fid, nm in parse_drive_entries(before_key)
            if Path(nm).suffix.lower() in IMG_EXTS
        ]
        if before_key
        else []
    )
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
            r = requests.get(
                f"https://drive.google.com/uc?export=download&id={fid}",
                allow_redirects=True,
                timeout=35,
            )
            if r.status_code == 200 and len(r.content) > 15000:
                out_p.write_bytes(r.content)
        except Exception as e:
            log(f"REQ_WARN {name}: {e}")
    return out_p if out_p.exists() and out_p.stat().st_size > 15000 else None


def score_pil(im, size_bytes=0):
    w, h = im.size
    res_pts = (min(12.0, (w * h) / 1_000_000.0) / 12.0) * 35.0
    size_pts = min(20.0, (size_bytes / 1_000_000.0) * 15.0)
    g = im.resize((640, max(1, int(640 * h / w)))).convert("L")
    luma = ImageStat.Stat(g).mean[0]
    if luma < 22 or luma > 242:
        return -10.0
    g_cv = np.array(g)
    lap_var = float(cv2.Laplacian(g_cv, cv2.CV_64F).var())
    sharp_pts = min(35.0, lap_var * 0.08)
    gloss_pts = min(20.0, ImageStat.Stat(g).stddev[0] * 0.35)
    low_pen = -25.0 if min(w, h) < 600 else 0.0
    return round(res_pts + size_pts + sharp_pts + gloss_pts + low_pen, 1)


def probe_video(vid_path):
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration:stream=codec_type,width,height",
        "-of",
        "json",
        str(vid_path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    dur, w, h, has_audio = 5.0, 1080, 1920, False
    if r.returncode == 0 and r.stdout.strip():
        try:
            data = json.loads(r.stdout)
            dur = max(1.0, float(data.get("format", {}).get("duration", 5.0)))
            for s in data.get("streams", []):
                if s.get("codec_type") == "video":
                    w = int(s.get("width", w) or w)
                    h = int(s.get("height", h) or h)
                elif s.get("codec_type") == "audio":
                    has_audio = True
        except Exception:
            pass
    return dur, w, h, has_audio


def has_ffmpeg_filter(name):
    try:
        r = subprocess.run(
            ["ffmpeg", "-hide_banner", "-filters"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        return bool(re.search(rf"\s{re.escape(name)}\s", r.stdout))
    except Exception:
        return False


def extract_best_frame(vid_path):
    dur, _, _, _ = probe_video(vid_path)
    best = None
    fdir = Path("/tmp/vid_frames")
    fdir.mkdir(parents=True, exist_ok=True)
    for i in range(10):
        ts = dur * (0.12 + 0.76 * (i / 9.0))
        fp = fdir / f"{vid_path.stem}_{i}.jpg"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-ss",
                f"{ts:.2f}",
                "-i",
                str(vid_path),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(fp),
            ],
            capture_output=True,
            timeout=25,
        )
        if fp.exists() and fp.stat().st_size > 10000:
            im = ImageOps.exif_transpose(Image.open(fp)).convert("RGB")
            sc = score_pil(im, fp.stat().st_size * 4)
            if best is None or sc > best[0]:
                best = (sc, im, round(ts, 1))
    return best


def find_sharp_segment(vid_path, max_dur=52.0):
    dur, _, _, _ = probe_video(vid_path)
    if dur <= 6.0:
        return 0.0, dur
    samples = []
    fdir = Path("/tmp/seg_frames")
    fdir.mkdir(parents=True, exist_ok=True)
    steps = 10
    for i in range(steps):
        ts = dur * (i / float(steps))
        fp = fdir / f"{vid_path.stem}_s{i}.jpg"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-ss",
                f"{ts:.2f}",
                "-i",
                str(vid_path),
                "-frames:v",
                "1",
                "-q:v",
                "5",
                str(fp),
            ],
            capture_output=True,
            timeout=20,
        )
        if fp.exists() and fp.stat().st_size > 6000:
            g = cv2.imread(str(fp), cv2.IMREAD_GRAYSCALE)
            if g is not None:
                lap = float(cv2.Laplacian(g, cv2.CV_64F).var())
                samples.append((ts, lap, float(g.mean())))
    if len(samples) < 4:
        return 0.0, min(dur, max_dur)
    # Trim blurry or pitch-black head/tail frames automatically
    median_lap = float(np.median([s[1] for s in samples]))
    min_ok = median_lap * 0.45
    start_ts = 0.0
    for ts, lap, luma in samples[:3]:
        if lap < min_ok or luma < 18:
            start_ts = min(dur - 4.0, ts + (dur / steps))
        else:
            break
    end_ts = dur
    for ts, lap, luma in reversed(samples[-2:]):
        if lap < min_ok or luma < 18:
            end_ts = max(start_ts + 4.0, ts)
        else:
            break
    seg_dur = max(3.5, min(max_dur, end_ts - start_ts))
    return round(start_ts, 2), round(seg_dur, 2)


def pro_grade(im):
    arr = np.array(im, dtype=np.float32)
    mean_rgb = arr.mean(axis=(0, 1))
    gray_mean = float(mean_rgb.mean())
    # Damped Gray-World white balance (fixes LED color cast without killing real paint tone)
    scale = np.clip(gray_mean / (mean_rgb + 1e-5), 0.88, 1.12)
    scale = 1.0 + (scale - 1.0) * 0.45
    arr = np.clip(arr * scale, 0, 255).astype(np.uint8)
    bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    luma = float(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).mean())
    # Conditional denoising strictly for dark night clips
    if luma < 95:
        bgr = cv2.fastNlMeansDenoisingColored(bgr, None, 4, 4, 7, 15)
    # LAB-space gentle CLAHE for rich clear-coat depth
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(
        clipLimit=1.8 if luma < 95 else 1.4, tileGridSize=(8, 8)
    )
    l2 = clahe.apply(l_ch)
    l_blend = cv2.addWeighted(l_ch, 0.55, l2, 0.45, 0)
    bgr = cv2.cvtColor(cv2.merge((l_blend, a_ch, b_ch)), cv2.COLOR_LAB2BGR)
    out = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
    out = ImageEnhance.Contrast(out).enhance(1.10)
    out = ImageEnhance.Color(out).enhance(1.07)
    out = out.filter(ImageFilter.UnsharpMask(radius=1.2, percent=115, threshold=3))
    return out


def find_logo():
    bp = Path("brand")
    if not bp.exists():
        return None
    return next((f for f in sorted(bp.iterdir()) if f.suffix.lower() in IMG_EXTS), None)


def load_clean_logo(target_w=320, max_h=210):
    lp = find_logo()
    if not lp:
        return None
    lg = Image.open(lp).convert("RGBA")
    orig_a = lg.split()[3]
    lum_a = lg.convert("HSV").split()[2].point(
        lambda v: 0 if v < 24 else (255 if v > 64 else int((v - 24) * 255 / 40))
    )
    rgb = ImageEnhance.Color(
        ImageEnhance.Brightness(lg.convert("RGB")).enhance(1.25)
    ).enhance(1.22)
    lg = rgb.convert("RGBA")
    lg.putalpha(ImageChops.darker(orig_a, lum_a))
    bbox = lg.getbbox()
    if bbox:
        lg = lg.crop(bbox)
    w = target_w
    h = max(1, int(lg.height * (w / lg.width)))
    if h > max_h:
        h = max_h
        w = max(1, int(lg.width * (max_h / lg.height)))
    return lg.resize((w, h), Image.Resampling.LANCZOS)


def stamp_logo(im, avoid_top=False):
    lg = load_clean_logo(320, 210)
    if lg is None:
        return im, "none"
    w, h = lg.size
    W, H = im.size
    pad = 34
    gray = im.convert("L")
    edges = gray.filter(ImageFilter.FIND_EDGES)
    cands = (
        [("bottom_left", pad, H - h - pad), ("bottom_right", W - w - pad, H - h - pad)]
        if avoid_top
        else [
            ("top_left", pad, pad),
            ("top_right", W - w - pad, pad),
            ("bottom_left", pad, H - h - pad),
            ("bottom_right", W - w - pad, H - h - pad),
        ]
    )
    best = None
    for nm, x, y in cands:
        box = (
            max(0, x - 12),
            max(0, y - 12),
            min(W, x + w + 12),
            min(H, y + h + 12),
        )
        e_st = ImageStat.Stat(edges.crop(box))
        g_st = ImageStat.Stat(gray.crop(box))
        clutter = e_st.mean[0] + e_st.stddev[0] * 0.5 + g_st.stddev[0] * 0.35
        if best is None or clutter < best[0]:
            best = (clutter, nm, x, y, g_st.mean[0])
    _, corner, lx, ly, bluma = best
    base = im.convert("RGBA")
    scrim_a = 95 if bluma < 70 else (145 if bluma < 150 else 185)
    scrim = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(scrim).rounded_rectangle(
        (max(0, lx - 16), max(0, ly - 14), min(W, lx + w + 16), min(H, ly + h + 14)),
        radius=26,
        fill=(5, 5, 8, scrim_a),
    )
    base = Image.alpha_composite(base, scrim.filter(ImageFilter.GaussianBlur(20)))
    sh = Image.new("RGBA", lg.size, (0, 0, 0, 220))
    sh.putalpha(lg.split()[3])
    base.alpha_composite(
        sh.filter(ImageFilter.GaussianBlur(4)),
        (min(W - w, lx + 2), min(H - h, ly + 3)),
    )
    base.alpha_composite(lg, (lx, ly))
    return base.convert("RGB"), corner


def load_font(size, bold=True):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                pass
    return ImageFont.load_default()


def build_endcard_png(out_png, width=1080, height=1920):
    canvas = Image.new("RGB", (width, height), (10, 10, 13))
    dr = ImageDraw.Draw(canvas)
    gold = (212, 175, 55)
    cream = (242, 240, 232)
    muted = (178, 176, 170)
    # Subtle minimalist gold borders
    dr.rectangle((64, 120, width - 64, 124), fill=gold)
    dr.rectangle((64, height - 124, width - 64, height - 120), fill=gold)
    lg = load_clean_logo(min(480, width - 180), 300)
    cy = int(height * 0.34)
    if lg is not None:
        base = canvas.convert("RGBA")
        base.alpha_composite(lg, ((width - lg.width) // 2, cy - lg.height // 2))
        canvas = base.convert("RGB")
        dr = ImageDraw.Draw(canvas)
        cy += lg.height // 2 + 70
    else:
        f_brand = load_font(68, bold=True)
        tw = dr.textlength(BRAND_NAME.upper(), font=f_brand)
        dr.text(((width - tw) / 2, cy), BRAND_NAME.upper(), fill=gold, font=f_brand)
        cy += 110
    lines = [
        ("CAR & BIKE DETAILING STUDIO", load_font(34, bold=True), gold),
        ("Mirror Gloss | Paint Correction | Interior", load_font(30, bold=False), cream),
        ("Ceramic | Graphene | Headlight | PPF", load_font(28, bold=False), muted),
        ("", load_font(20, bold=False), muted),
        (f"Call / WhatsApp: {BRAND_PHONE}", load_font(44, bold=True), cream),
        (BRAND_ADDR, load_font(24, bold=False), muted),
        ("Open Daily: 9:00 AM - 8:00 PM", load_font(28, bold=True), gold),
    ]
    for txt, font, col in lines:
        if not txt:
            cy += 24
            continue
        tw = dr.textlength(txt, font=font)
        dr.text(((width - tw) / 2, cy), txt, fill=col, font=font)
        cy += int(getattr(font, "size", 28) * 1.75)
    canvas.save(out_png, "PNG")
    return out_png


def make_split(bef_im, aft_im):
    canvas = Image.new("RGB", (1080, 1350), (14, 14, 16))
    top = ImageOps.fit(bef_im, (1080, 672), Image.Resampling.LANCZOS)
    bot = ImageOps.fit(pro_grade(aft_im), (1080, 672), Image.Resampling.LANCZOS)
    canvas.paste(top, (0, 0))
    canvas.paste(bot, (0, 678))
    dr = ImageDraw.Draw(canvas)
    dr.rectangle((0, 672, 1080, 678), fill=(212, 175, 55))
    font = load_font(30, bold=True)
    for txt, by in [("BEFORE", 30), ("AFTER", 706)]:
        dr.rounded_rectangle((30, by, 210, by + 54), radius=12, fill=(12, 12, 14))
        dr.text(
            (52, by + 10),
            txt,
            fill=(240, 210, 120) if txt == "AFTER" else (235, 235, 235),
            font=font,
        )
    return stamp_logo(canvas, avoid_top=True)


def transcode_reel(in_mp4, out_mp4):
    start_ts, seg_dur = find_sharp_segment(in_mp4, max_dur=52.0)
    _, vw, vh, has_audio = probe_video(in_mp4)
    # Handle portrait vs landscape cleanly (never slice off the car)
    if vh >= vw:
        scale_vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920"
    else:
        scale_vf = (
            "scale=1080:1920:force_original_aspect_ratio=decrease,"
            "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=#0a0a0d"
        )
    vf_parts = []
    if has_ffmpeg_filter("deshake"):
        vf_parts.append("deshake=rx=16:ry=16:edge=mirror")
    vf_parts.extend(
        [
            scale_vf,
            "hqdn3d=1.2:1.2:4:4",
            "eq=contrast=1.06:saturation=1.06",
            "unsharp=3:3:0.5:3:3:0.0",
            "fps=30",
            "format=yuv420p",
        ]
    )
    main_vf = ",".join(vf_parts)
    work_dir = Path("/tmp/reel_work")
    work_dir.mkdir(parents=True, exist_ok=True)
    main_clip = work_dir / "main_norm.mp4"

    cmd_main = ["ffmpeg", "-y", "-ss", str(start_ts), "-t", str(seg_dur), "-i", str(in_mp4)]
    if not has_audio:
        cmd_main.extend(["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"])
    cmd_main.extend(["-vf", main_vf, "-c:v", "libx264", "-crf", "23", "-preset", "veryfast"])
    cmd_main.extend(["-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2"])
    if not has_audio:
        cmd_main.append("-shortest")
    cmd_main.extend(["-movflags", "+faststart", str(main_clip)])

    r1 = subprocess.run(cmd_main, capture_output=True, text=True, timeout=240)
    if r1.returncode != 0 or not main_clip.exists():
        log(f"REEL_MAIN_ERR: {r1.stderr[-300:]}")
        return False

    # Pure ffmpeg + Pillow branded 2.5s luxury end-card (zero MoviePy bloat)
    end_png = build_endcard_png(work_dir / "endcard.png", 1080, 1920)
    end_clip = work_dir / "endcard.mp4"
    r2 = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loop",
            "1",
            "-i",
            str(end_png),
            "-f",
            "lavfi",
            "-i",
            "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-t",
            "2.5",
            "-vf",
            "fps=30,format=yuv420p,fade=t=in:st=0:d=0.4",
            "-c:v",
            "libx264",
            "-crf",
            "23",
            "-preset",
            "veryfast",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-shortest",
            str(end_clip),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if r2.returncode == 0 and end_clip.exists():
        concat_txt = work_dir / "concat.txt"
        concat_txt.write_text(f"file '{main_clip}'\nfile '{end_clip}'\n", encoding="utf-8")
        r3 = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_txt),
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                str(out_mp4),
            ],
            capture_output=True,
            text=True,
            timeout=90,
        )
        if r3.returncode == 0 and out_mp4.exists() and out_mp4.stat().st_size <= 19_000_000:
            log(f"REEL_WITH_ENDCARD_OK: trim={start_ts}s+{seg_dur}s + 2.5s endcard")
            return True
    # Safe fallback: publish normalized main clip without endcard
    main_clip.replace(out_mp4)
    return out_mp4.exists() and out_mp4.stat().st_size <= 19_000_000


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
    after_imgs = [
        (fid, nm)
        for fid, nm in after_items
        if Path(nm).suffix.lower() in IMG_EXTS and nm not in done
    ]
    after_vids = [
        (fid, nm)
        for fid, nm in after_items
        if Path(nm).suffix.lower() in VID_EXTS and nm not in done
    ]
    if not after_imgs and not after_vids:
        log("QUEUE_STATUS: EMPTY (0 unposted After files)")
        notify("After folder queue empty. Drop new After photos/videos into Drive.")
        sys.exit(0)

    day = ist_now().weekday()  # 5 = Saturday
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
    out_im = None
    out_name = ""

    if chosen == "reel" and after_vids:
        after_vids.sort(key=lambda x: x[1])
        fid, vid_name = after_vids[0]
        vp = download_item(fid, vid_name)
        out_name = "reel_latest.mp4"
        if vp and transcode_reel(vp, Path("published") / out_name):
            media_kind = "reel"
            src_name = vid_name
            log(
                f"REEL_READY: {src_name} -> published/{out_name} "
                f"({(Path('published') / out_name).stat().st_size // 1024} KB)"
            )
        else:
            log("REEL_FALLBACK: Transcode failed/oversize; falling back to video_frame.")
            chosen = "video_frame"

    if media_kind == "image":
        if chosen == "split" and before_items and after_imgs:
            bfid, bnm = before_items[0]
            afid, anm = after_imgs[0]
            bp, ap = download_item(bfid, bnm), download_item(afid, anm)
            if bp and ap:
                out_im, corner = make_split(
                    ImageOps.exif_transpose(Image.open(bp)).convert("RGB"),
                    ImageOps.exif_transpose(Image.open(ap)).convert("RGB"),
                )
                src_name = f"{anm}+SPLIT"
            else:
                chosen = "after_photo"

        if out_im is None and chosen == "video_frame" and after_vids:
            best_v = None
            for fid, nm in after_vids[:5]:
                vp = download_item(fid, nm)
                if vp:
                    res = extract_best_frame(vp)
                    if res and (best_v is None or res[0] > best_v[0]):
                        best_v = (res[0], res[1], nm, res[2])
            if best_v:
                score, raw_im, src_name, fts = best_v
                out_im, corner = stamp_logo(
                    pro_grade(ImageOps.fit(raw_im, (1080, 1350), Image.Resampling.LANCZOS))
                )
                log(f"FRAME_PICK: {src_name} @ {fts}s (score={score}) | corner={corner}")
            else:
                chosen = "after_photo"

        if out_im is None and after_imgs:
            cands = []
            for fid, nm in after_imgs[:9]:
                fp = download_item(fid, nm)
                if fp:
                    raw = ImageOps.exif_transpose(Image.open(fp)).convert("RGB")
                    cands.append((score_pil(raw, fp.stat().st_size), raw, nm))
            cands.sort(key=lambda x: x[0], reverse=True)
            if cands:
                score, raw_im, src_name = cands[0]
                out_im, corner = stamp_logo(
                    pro_grade(ImageOps.fit(raw_im, (1080, 1350), Image.Resampling.LANCZOS))
                )
                log(f"PHOTO_PICK: {src_name} (score={score}) | corner={corner}")

        if out_im is None:
            sys.exit("FAIL: Could not prepare any valid After image or video frame.")

        out_name = "preview_v5.jpg" if dry_run else f"ds_{ts}.jpg"
        out_im.save(Path("published") / out_name, "JPEG", quality=94, subsampling=0)

    rem = max(0, len(after_imgs) + len(after_vids) - (0 if dry_run else 1))
    meta = {
        "mode": chosen.upper(),
        "media_kind": media_kind,
        "source": src_name,
        "score": score,
        "corner": corner,
        "output": out_name,
        "caption": CAPTIONS[len(history) % len(CAPTIONS)],
        "remaining": rem,
        "dry_run": dry_run,
    }
    Path("pending_meta.json").write_text(json.dumps(meta), encoding="utf-8")
    log(
        f"PREPARED | {meta['mode']} | SOURCE={src_name} | "
        f"OUT=published/{out_name} | CORNER={corner} | QUEUE_LEFT={rem}"
    )


def wait_http_200(url):
    for _ in range(12):
        try:
            if requests.get(url, timeout=15).status_code == 200:
                return 200
        except Exception:
            pass
        time.sleep(5)
    return 0


def safe_err_text(payload):
    err = payload.get("error", payload) if isinstance(payload, dict) else payload
    if isinstance(err, dict):
        code = err.get("code")
        sub = err.get("error_subcode")
        msg = err.get("message", "")
        return f"code={code}, sub={sub}, msg={msg}"
    return str(err)


def publish():
    if not Path("pending_meta.json").exists():
        log("No pending_meta.json; skipping publish.")
        return
    m = json.loads(Path("pending_meta.json").read_text(encoding="utf-8"))
    url = f"https://raw.githubusercontent.com/{REPO}/main/published/{m['output']}"
    blob = f"https://github.com/{REPO}/blob/main/published/{m['output']}"
    code = wait_http_200(url)
    page_id = os.environ.get("META_PAGE_ID", "").strip()
    ig_id = os.environ.get("META_IG_USER_ID", "").strip()
    tok = os.environ.get("META_ACCESS_TOKEN", "").strip()
    env_diag = f"ENV_OK(page={bool(page_id)},ig={bool(ig_id)},tok_len={len(tok)},ver={GRAPH_VER})"
    if not (page_id and ig_id and tok):
        log(f"AUTH_FAIL: {env_diag} - missing or empty secret(s)")
        sys.exit(1)

    if m["dry_run"]:
        fb = requests.get(
            f"{API}/{page_id}", params={"fields": "id,name", "access_token": tok}, timeout=20
        ).json()
        ig = requests.get(
            f"{API}/{ig_id}",
            params={"fields": "id,username", "access_token": tok},
            timeout=20,
        ).json()
        fb_ok = "error" not in fb and "id" in fb
        ig_ok = "error" not in ig and "id" in ig
        fb_info = fb.get("name", "").strip() if fb_ok else f"ERR({safe_err_text(fb)})"
        ig_info = ig.get("username", "").strip() if ig_ok else f"ERR({safe_err_text(ig)})"
        log(
            f"DRY_RUN REPORT | {env_diag} | MODE={m['mode']} | SOURCE={m['source']} | "
            f"SCORE={m['score']} | CORNER={m['corner']} | HTTP={code} | BLOB={blob} | "
            f"FB_AUTH={fb_info} | IG_AUTH={ig_info} | QUEUE_LEFT={m['remaining']}"
        )
        if code != 200 or not fb_ok or not ig_ok:
            sys.exit(1)
        return

    if code != 200:
        notify(f"FAIL HTTP {code} on {m['output']}")
        sys.exit(f"FAIL: URL HTTP {code}")

    if m["media_kind"] == "reel":
        fb_r = requests.post(
            f"{API}/{page_id}/videos",
            data={"file_url": url, "description": m["caption"], "access_token": tok},
            timeout=60,
        ).json()
        ig_c = requests.post(
            f"{API}/{ig_id}/media",
            data={
                "media_type": "REELS",
                "video_url": url,
                "caption": m["caption"],
                "share_to_feed": "true",
                "access_token": tok,
            },
            timeout=60,
        ).json()
    else:
        fb_r = requests.post(
            f"{API}/{page_id}/photos",
            data={"url": url, "message": m["caption"], "access_token": tok},
            timeout=30,
        ).json()
        ig_c = requests.post(
            f"{API}/{ig_id}/media",
            data={"image_url": url, "caption": m["caption"], "access_token": tok},
            timeout=30,
        ).json()

    ig_p = {}
    if "id" in ig_c:
        cid = ig_c["id"]
        for _ in range(24):
            st = requests.get(
                f"{API}/{cid}",
                params={"fields": "status_code", "access_token": tok},
                timeout=20,
            ).json()
            sc = st.get("status_code")
            if sc == "FINISHED":
                break
            if sc in ("ERROR", "EXPIRED"):
                ig_p = {"error": st}
                break
            time.sleep(5)
        if "error" not in ig_p:
            ig_p = requests.post(
                f"{API}/{ig_id}/media_publish",
                data={"creation_id": cid, "access_token": tok},
                timeout=30,
            ).json()

    fb_ok = "id" in fb_r
    ig_ok = "id" in ig_p
    err_str = f"{safe_err_text(fb_r)} | {safe_err_text(ig_p)} | {safe_err_text(ig_c)}"
    if "code=190" in err_str:
        notify("TOKEN_EXPIRED (code 190): Refresh META_ACCESS_TOKEN!")

    rec = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "mode": m["mode"],
        "source": m["source"],
        "score": m["score"],
        "corner": m["corner"],
        "http": code,
        "fb_id": fb_r.get("id"),
        "fb_err": None if fb_ok else safe_err_text(fb_r),
        "ig_id": ig_p.get("id"),
        "ig_err": None if ig_ok else safe_err_text(ig_p if "error" in ig_p else ig_c),
        "status": "PASS" if (fb_ok and ig_ok) else "FAIL",
    }
    hist = load_history()
    hist.append(rec)
    save_history(hist)
    msg = (
        f"LIVE | {m['mode']} | {m['source']} | "
        f"FB={'PASS ' + str(rec['fb_id']) if fb_ok else 'FAIL ' + str(rec['fb_err'])} | "
        f"IG={'PASS ' + str(rec['ig_id']) if ig_ok else 'FAIL ' + str(rec['ig_err'])} | "
        f"LEFT={m['remaining']}"
    )
    log(msg)
    notify(msg)
    if not (fb_ok and ig_ok):
        sys.exit(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["prepare", "publish"])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument(
        "--mode",
        default="auto",
        choices=["auto", "after_photo", "video_frame", "split", "reel"],
    )
    args = ap.parse_args()
    prepare(args.dry_run, args.mode) if args.stage == "prepare" else publish()
