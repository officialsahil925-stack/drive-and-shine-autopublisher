import argparse
import asyncio
import html
import json
import os
import re
import subprocess
import sys
import time
import wave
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
PAGES_BASE = "https://officialsahil925-stack.github.io/drive-and-shine-autopublisher"
DRIVE_URL = "https://drive.google.com/drive/folders/1WN4bOPT_weupC-Cm8gGDmj56faKVHfKw"
GRAPH_VER = os.environ.get("META_GRAPH_VERSION", "v21.0").strip() or "v21.0"
API = f"https://graph.facebook.com/{GRAPH_VER}"
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
VID_EXTS = {".mp4", ".mov", ".m4v"}

BRAND_NAME = "Drive & Shine"
BRAND_ADDR = "Sekh para, Balitikuri, Near HP Petrol Pump, Howrah 711403"
BRAND_PHONE = "6292070697"
BRAND_SITE = PAGES_BASE

# Crisp, ultra-minimalist agency editorial title cards (2-4 words max per cut)
CINEMA_CUT_DECKS = [
    [
        ("PAINT CORRECTION", "Bosch Multi-Stage Rubbing"),
        ("SWIRL-FREE CLARITY", "3M & Waxpol Grade Compounds"),
        ("LIQUID MIRROR GLOSS", "Clear-Coat Safe Detailing"),
        ("STUDIO LIGHTING PROOF", "Balitikuri, Howrah 711403"),
        ("BOOK YOUR SLOT", "Call / WhatsApp 6292070697"),
    ],
    [
        ("DULL TO MIRROR", "Precision Machine Polishing"),
        ("DEEP GLOSS DEPTH", "Zero Shortcuts  |  Dry Detailing"),
        ("CAR & BIKE STUDIO", "Bike Polishing From Rs. 399"),
        ("HOWRAH DETAILING", "Balitikuri  |  Bankra  |  Santragachi"),
        ("DRIVE & SHINE", "Open Daily 9 AM - 8 PM"),
    ],
    [
        ("REAL REFLECTION", "Not Temporary Roadside Wax"),
        ("MICRO-SCRATCH GONE", "Factory Clear Coat Protected"),
        ("9H CERAMIC READY", "Rubbing  |  Interior  |  Headlights"),
        ("NEAR HP PETROL PUMP", "Sekh para, Balitikuri, Howrah"),
        ("WHATSAPP 6292070697", "2-Min Free Paint Inspection"),
    ],
]

# Tight 18-24s Explainer scripts (proper Devanagari for hi-IN, crisp en-IN for English)
EXPLAINER_SCRIPTS = [
    {
        "id": "EXP_EN_RUBBING",
        "lang": "en-IN",
        "voice": "en-IN-PrabhatNeural",
        "rate": "+8%",
        "beats": [
            (
                "WHY WAX FADES FAST",
                "Temporary shine only hides swirls",
                "Roadside wax only hides scratches for a week.",
            ),
            (
                "BOSCH MULTI-STAGE RUBBING",
                "3M & Waxpol grade compounds",
                "At Drive and Shine Balitikuri, Bosch machine rubbing levels swirls safely.",
            ),
            (
                "TRUE MIRROR GLOSS",
                "Factory clear coat protected",
                "Your original paint stays safe with deep showroom reflection.",
            ),
            (
                "BOOK IN BALITIKURI",
                "Call / WhatsApp 6292070697",
                "Visit near HP Petrol Pump, Balitikuri. Call 6292070697.",
            ),
        ],
    },
    {
        "id": "EXP_HI_BIKE399",
        "lang": "hi-IN",
        "voice": "hi-IN-MadhurNeural",
        "rate": "+6%",
        "beats": [
            (
                "BIKE POLISHING RS. 399",
                "Balitikuri, Howrah  |  Drive & Shine",
                "बाइक की चमक धूप और धूल से फीकी पड़ गई है?",
            ),
            (
                "BOSCH MACHINE & 3M GRADE",
                "Swirl marks safely removed",
                "ड्राइव एंड शाइन बालिटिकुरी में बॉश मशीन से सुरक्षित पॉलिशिंग होती है।",
            ),
            (
                "LASTING MIRROR GLOSS",
                "Starting at Rs. 399 only",
                "सिर्फ तीन सौ निन्यानवे रुपये से पाएं असली शोरूम जैसी चमक।",
            ),
            (
                "BOOK YOUR SLOT TODAY",
                "Call / WhatsApp 6292070697",
                "आज ही कॉल या व्हाट्सएप करें 6292070697 पर।",
            ),
        ],
    },
    {
        "id": "EXP_EN_CERAMIC",
        "lang": "en-IN",
        "voice": "en-IN-PrabhatNeural",
        "rate": "+8%",
        "beats": [
            (
                "SHIELD YOUR CAR PAINT",
                "UV, dust & water spot defense",
                "Daily sun and dust slowly dull your car paint.",
            ),
            (
                "9H CERAMIC & GRAPHENE",
                "Hydrophobic showroom finish",
                "Our 9H ceramic and graphene coating locks in deep gloss.",
            ),
            (
                "TRANSPARENT HOWRAH QUOTES",
                "Balitikuri, Bankra & Santragachi",
                "Get a clear quote after a quick two minute inspection.",
            ),
            (
                "DRIVE & SHINE STUDIO",
                "Call / WhatsApp 6292070697",
                "WhatsApp 6292070697 to book at Balitikuri, Howrah.",
            ),
        ],
    },
    {
        "id": "EXP_HI_INTERIOR",
        "lang": "hi-IN",
        "voice": "hi-IN-MadhurNeural",
        "rate": "+6%",
        "beats": [
            (
                "CAR INTERIOR DEEP CLEANING",
                "Seats, roof, carpet & dashboard",
                "गाड़ी के अंदर धूल और दाग से ड्राइव का मजा खराब होता है।",
            ),
            (
                "DEEP VACUUM DETAILING",
                "Zero greasy oil finish",
                "हम डीप वैक्यूम और सुरक्षित केबिन क्लीनिंग से नई जैसी फ्रेशनेस देते हैं।",
            ),
            (
                "CLEAN MATTE LUXURY FEEL",
                "Balitikuri, Liluah & Howrah",
                "बिना चिपचिपे पॉलिश के, साफ और हाइजीनिक शोरूम फिनिश।",
            ),
            (
                "OPEN DAILY 9 AM - 8 PM",
                "Call / WhatsApp 6292070697",
                "स्लॉट बुक करने के लिए कॉल करें 6292070697 पर।",
            ),
        ],
    },
]

CAPTIONS = [
    (
        "Mirror-deep gloss crafted at Drive & Shine, Balitikuri, Howrah. "
        "Multi-stage Bosch machine rubbing and genuine 3M & Waxpol grade compounds "
        "safely remove swirl marks and oxidation while preserving your clear coat. "
        "Serving Balitikuri, Bankra, Santragachi & Howrah. Open Mon-Sun 9 AM - 8 PM. "
        "Instant INR Quote: https://officialsahil925-stack.github.io/drive-and-shine-autopublisher/ | "
        "WhatsApp 6292070697 "
        "#CarPolishingHowrah #Balitikuri #CarDetailingHowrah #PaintCorrection #DriveAndShine"
    ),
    (
        "Showroom reflection under studio lighting at Drive & Shine, Sekh para, "
        "Near HP Petrol Pump, Balitikuri. Precision car rubbing, machine polishing, "
        "interior deep cleaning, headlight restoration, ceramic & PPF protection "
        "with transparent INR quotes. Book: https://wa.me/916292070697 "
        "#CarRubbingHowrah #Santragachi #Bankra #HowrahCars #DriveAndShine"
    ),
    (
        "Dull paint and fine scratches restored safely before you consider repainting. "
        "Visit Drive & Shine in Balitikuri, Howrah for mirror-finish car & bike polishing "
        "starting at Rs. 399 for bikes, interior vacuum detailing, and 9H ceramic protection. "
        "Call/WhatsApp 6292070697 "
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


def already_posted_recently(history, window_seconds=50400):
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
                timeout=40,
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


def probe_media_duration(path):
    r = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=20,
    )
    try:
        return max(0.0, float(r.stdout.strip()))
    except Exception:
        return 0.0


def probe_video(vid_path):
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration:stream=codec_type,width,height:stream_tags=rotate",
        "-of",
        "json",
        str(vid_path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    dur, w, h, has_audio, has_video = 0.0, 0, 0, False, False
    if r.returncode == 0 and r.stdout.strip():
        try:
            data = json.loads(r.stdout)
            dur = float(data.get("format", {}).get("duration", 0.0) or 0.0)
            for s in data.get("streams", []):
                if s.get("codec_type") == "video" and not has_video:
                    has_video = True
                    w = int(s.get("width", 0) or 0)
                    h = int(s.get("height", 0) or 0)
                    rot = str((s.get("tags") or {}).get("rotate", "0")).strip()
                    if rot in ("90", "270", "-90", "-270"):
                        w, h = h, w
                elif s.get("codec_type") == "audio":
                    has_audio = True
        except Exception:
            pass
    return dur, w, h, has_audio, has_video


def score_video_candidate(vid_path):
    dur, w, h, _, has_video = probe_video(vid_path)
    if not has_video or dur < 3.4 or w <= 0 or h <= 0:
        return -1.0, dur, w, h
    size_mb = vid_path.stat().st_size / 1_000_000.0
    res_pts = min(40.0, ((w * h) / 1_000_000.0) * 20.0)
    size_pts = min(30.0, size_mb * 4.0)
    dur_pts = 20.0 if 5.0 <= dur <= 45.0 else 10.0
    orient_pts = 10.0 if h >= w else 5.0
    return round(res_pts + size_pts + dur_pts + orient_pts, 1), dur, w, h


def find_sharp_segment(vid_path, target_dur=3.4, prefer_late=False):
    dur, _, _, _, _ = probe_video(vid_path)
    safe_dur = max(2.6, min(target_dur, dur - 0.15))
    if dur <= safe_dur + 0.4:
        return 0.0, round(safe_dur, 2)
    samples = []
    fdir = Path("/tmp/seg_frames")
    fdir.mkdir(parents=True, exist_ok=True)
    steps = 8
    lo_f, hi_f = (0.48, 0.86) if prefer_late else (0.08, 0.72)
    for i in range(steps):
        ts = dur * (lo_f + (hi_f - lo_f) * (i / float(steps - 1)))
        fp = fdir / f"{vid_path.stem}_{'L' if prefer_late else 'E'}_{i}.jpg"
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
        if fp.exists() and fp.stat().st_size > 4000:
            g = cv2.imread(str(fp), cv2.IMREAD_GRAYSCALE)
            if g is not None:
                lap = float(cv2.Laplacian(g, cv2.CV_64F).var())
                luma = float(g.mean())
                sc = lap if 20 < luma < 238 else 0.0
                samples.append((ts, sc))
    if not samples:
        start_ts = max(0.0, dur - safe_dur - 0.2) if prefer_late else 0.0
        return round(start_ts, 2), round(safe_dur, 2)
    best_ts = max(samples, key=lambda x: x[1])[0]
    start_ts = max(0.0, min(dur - safe_dur - 0.15, best_ts - (safe_dur * 0.4)))
    return round(start_ts, 2), round(safe_dur, 2)


def extract_best_frame(vid_path):
    dur, _, _, _, has_video = probe_video(vid_path)
    if not has_video or dur < 1.0:
        return None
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


def pro_grade(im):
    arr = np.array(im, dtype=np.float32)
    mean_rgb = arr.mean(axis=(0, 1))
    gray_mean = float(mean_rgb.mean())
    scale = np.clip(gray_mean / (mean_rgb + 1e-5), 0.88, 1.12)
    scale = 1.0 + (scale - 1.0) * 0.45
    arr = np.clip(arr * scale, 0, 255).astype(np.uint8)
    bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    luma = float(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).mean())
    if luma < 95:
        bgr = cv2.fastNlMeansDenoisingColored(bgr, None, 4, 4, 7, 15)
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


def wrap_text(draw, text, font, max_w):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines[:2]


def build_reel_logo_overlay_png(out_png, width=1080, height=1920):
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    scale = width / 1080.0
    lg = load_clean_logo(int(240 * scale), int(140 * scale))
    if lg is not None:
        lx, ly = int(42 * scale), int(116 * scale)
        scrim = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        ImageDraw.Draw(scrim).rounded_rectangle(
            (
                max(0, lx - int(16 * scale)),
                max(0, ly - int(12 * scale)),
                min(width, lx + lg.width + int(16 * scale)),
                min(height, ly + lg.height + int(12 * scale)),
            ),
            radius=int(24 * scale),
            fill=(6, 6, 10, 140),
        )
        canvas = Image.alpha_composite(
            canvas, scrim.filter(ImageFilter.GaussianBlur(int(14 * scale)))
        )
        canvas.alpha_composite(lg, (lx, ly))
    canvas.save(out_png, "PNG")
    return out_png


def build_editorial_card_png(
    out_png, headline, subline, width=1080, height=1920, position="lower"
):
    """Sleek ultra-minimalist dark-glass luxury agency tag positioned inside IG Reels safe zone."""
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    scale = width / 1080.0
    margin_x = int(60 * scale)
    max_text_w = width - (margin_x * 2) - int(72 * scale)
    f_head = load_font(int(40 * scale), bold=True)
    f_sub = load_font(int(24 * scale), bold=False)

    tmp_dr = ImageDraw.Draw(canvas)
    h_lines = wrap_text(tmp_dr, headline, f_head, max_text_w)
    s_lines = wrap_text(tmp_dr, subline, f_sub, max_text_w)
    line_h1 = int(48 * scale)
    line_h2 = int(34 * scale)
    card_h = int(40 * scale) + len(h_lines) * line_h1 + len(s_lines) * line_h2

    card_top = int(280 * scale) if position == "top" else (height - int(485 * scale) - card_h)
    box = (margin_x, card_top, width - margin_x, card_top + card_h)

    pill = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    pdr = ImageDraw.Draw(pill)
    pdr.rounded_rectangle(
        box,
        radius=int(20 * scale),
        fill=(7, 7, 11, 185),
        outline=(212, 175, 55, 130),
        width=max(1, int(2 * scale)),
    )
    pdr.rounded_rectangle(
        (
            margin_x + int(18 * scale),
            card_top + int(18 * scale),
            margin_x + int(25 * scale),
            card_top + card_h - int(18 * scale),
        ),
        radius=int(4 * scale),
        fill=(212, 175, 55, 255),
    )
    canvas = Image.alpha_composite(canvas, pill)
    dr = ImageDraw.Draw(canvas)
    tx = margin_x + int(44 * scale)
    cy = card_top + int(18 * scale)
    for ln in h_lines:
        dr.text((tx, cy), ln, fill=(250, 248, 240, 255), font=f_head)
        cy += line_h1
    for ln in s_lines:
        dr.text((tx, cy), ln, fill=(224, 190, 82, 255), font=f_sub)
        cy += line_h2
    canvas.save(out_png, "PNG")
    return out_png


def build_endcard_png(out_png, width=1080, height=1920):
    scale = width / 1080.0
    canvas = Image.new("RGB", (width, height), (10, 10, 13))
    dr = ImageDraw.Draw(canvas)
    gold = (212, 175, 55)
    cream = (242, 240, 232)
    muted = (178, 176, 170)
    dr.rectangle(
        (int(64 * scale), int(120 * scale), width - int(64 * scale), int(124 * scale)),
        fill=gold,
    )
    dr.rectangle(
        (
            int(64 * scale),
            height - int(124 * scale),
            width - int(64 * scale),
            height - int(120 * scale),
        ),
        fill=gold,
    )
    lg = load_clean_logo(min(int(480 * scale), width - int(180 * scale)), int(300 * scale))
    cy = int(height * 0.34)
    if lg is not None:
        base = canvas.convert("RGBA")
        base.alpha_composite(lg, ((width - lg.width) // 2, cy - lg.height // 2))
        canvas = base.convert("RGB")
        dr = ImageDraw.Draw(canvas)
        cy += lg.height // 2 + int(70 * scale)
    else:
        f_brand = load_font(int(68 * scale), bold=True)
        tw = dr.textlength(BRAND_NAME.upper(), font=f_brand)
        dr.text(((width - tw) / 2, cy), BRAND_NAME.upper(), fill=gold, font=f_brand)
        cy += int(110 * scale)
    lines = [
        ("CAR & BIKE DETAILING STUDIO", load_font(int(34 * scale), bold=True), gold),
        ("Mirror Gloss | Paint Correction | Interior", load_font(int(30 * scale), bold=False), cream),
        ("Ceramic | Graphene | Headlight | PPF", load_font(int(28 * scale), bold=False), muted),
        ("", load_font(int(20 * scale), bold=False), muted),
        (f"Call / WhatsApp: {BRAND_PHONE}", load_font(int(44 * scale), bold=True), cream),
        (BRAND_ADDR, load_font(int(24 * scale), bold=False), muted),
        ("Open Daily: 9:00 AM - 8:00 PM", load_font(int(28 * scale), bold=True), gold),
    ]
    for txt, font, col in lines:
        if not txt:
            cy += int(24 * scale)
            continue
        tw = dr.textlength(txt, font=font)
        dr.text(((width - tw) / 2, cy), txt, fill=col, font=font)
        cy += int(getattr(font, "size", int(28 * scale)) * 1.75)
    canvas.save(out_png, "PNG")
    return out_png


def generate_modern_luxury_beat_wav(out_wav, duration_sec, rhythmic=True, gain=0.30, sr=44100):
    """Modern 106 BPM dark-luxury automotive showroom pulse (deep sub-bass progression + crisp offbeat hi-hat + warm pad)."""
    n = max(sr, int(sr * duration_sec))
    t = np.linspace(0.0, n / float(sr), n, endpoint=False, dtype=np.float32)

    beat_sec = 60.0 / 106.0
    bar_idx = np.floor(t / (beat_sec * 4.0)).astype(np.int32) % 4
    # 4-bar minor cinematic progression: D2 -> Bb1 -> C2 -> A1
    bass_roots = np.array([73.42, 58.27, 65.41, 55.00], dtype=np.float32)
    f0 = bass_roots[bar_idx]
    phase_bass = np.cumsum(2.0 * np.pi * f0 / float(sr))

    # Warm lush pad following progression
    pad_l = (
        0.26 * np.sin(phase_bass)
        + 0.16 * np.sin(phase_bass * 2.0)
        + 0.10 * np.sin(phase_bass * 3.0 + 0.3)
        + 0.08 * np.sin(2.0 * np.pi * 220.0 * t)
        + 0.06 * np.sin(2.0 * np.pi * 261.63 * t)
    )
    pad_r = (
        0.26 * np.sin(phase_bass + 0.15)
        + 0.16 * np.sin(phase_bass * 2.0 + 0.4)
        + 0.10 * np.sin(phase_bass * 3.0 + 0.8)
        + 0.08 * np.sin(2.0 * np.pi * 220.6 * t + 0.5)
        + 0.06 * np.sin(2.0 * np.pi * 261.1 * t + 0.9)
    )

    if rhythmic:
        b_phase = np.mod(t, beat_sec)
        # Tight punchy kick on every beat
        kick = 0.52 * np.exp(-b_phase * 22.0) * np.sin(
            2.0 * np.pi * (46.0 + 82.0 * np.exp(-b_phase * 42.0)) * b_phase
        )
        # Sidechain pump feel on the pad
        sidechain = 0.45 + 0.55 * (1.0 - np.exp(-b_phase * 12.0))
        pad_l *= sidechain
        pad_r *= sidechain

        # Soft crisp off-beat hi-hat tick (deterministic noise burst)
        rng = np.random.default_rng(42)
        noise = rng.standard_normal(n).astype(np.float32)
        # High-pass difference for metallic hat texture
        hp = np.diff(noise, prepend=0.0)
        off_phase = np.mod(t + beat_sec * 0.5, beat_sec)
        hat = 0.09 * np.exp(-off_phase * 48.0) * hp

        # Clean rhythmic bass pluck on 8th notes
        eighth = np.mod(t, beat_sec * 0.5)
        pluck = 0.14 * np.exp(-eighth * 16.0) * np.sin(phase_bass * 2.0)

        pad_l = pad_l + kick + hat + pluck
        pad_r = pad_r + kick + (hat * 0.9) + (pluck * 0.95)

    env = np.ones(n, dtype=np.float32)
    fi = min(n // 4, int(0.35 * sr))
    fo = min(n // 3, int(1.1 * sr))
    if fi > 0:
        env[:fi] = np.linspace(0.0, 1.0, fi, dtype=np.float32)
    if fo > 0:
        env[-fo:] = np.linspace(1.0, 0.0, fo, dtype=np.float32)

    stereo = np.stack([pad_l * env, pad_r * env], axis=1)
    peak = float(np.max(np.abs(stereo))) or 1.0
    pcm = np.clip((stereo / peak) * gain * 32767.0, -32767, 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return out_wav


def synthesize_voice_edge_tts(beats, voice_name, rate_str, work_dir):
    try:
        import edge_tts
    except Exception as e:
        log(f"TTS_IMPORT_WARN: {e}")
        return None, []

    async def _gen_all():
        files = []
        for idx, (_, _, spoken) in enumerate(beats):
            out_mp3 = work_dir / f"vo_beat_{idx}.mp3"
            comm = edge_tts.Communicate(spoken, voice_name, rate=rate_str)
            await comm.save(str(out_mp3))
            files.append(out_mp3)
        return files

    try:
        mp3_files = asyncio.run(_gen_all())
    except Exception as e:
        log(f"TTS_NET_WARN: {e}")
        return None, []

    timings = []
    cur_t = 0.20
    valid_files = []
    for fp in mp3_files:
        if not fp.exists() or fp.stat().st_size < 1000:
            return None, []
        dur = probe_media_duration(fp)
        if dur < 0.8:
            return None, []
        timings.append((round(cur_t, 2), round(cur_t + dur + 0.15, 2), dur))
        cur_t += dur + 0.22
        valid_files.append(fp)

    vo_wav = work_dir / "voice_master.wav"
    cmd = ["ffmpeg", "-y"]
    fc_parts = []
    concat_in = []
    cmd.extend(["-f", "lavfi", "-t", "0.20", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"])
    concat_in.append("[0:a]")
    in_idx = 1
    for i, fp in enumerate(valid_files):
        cmd.extend(["-i", str(fp)])
        fc_parts.append(f"[{in_idx}:a]aformat=sample_rates=44100:channel_layouts=stereo[v{i}]")
        concat_in.append(f"[v{i}]")
        in_idx += 1
        cmd.extend(["-f", "lavfi", "-t", "0.22", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"])
        concat_in.append(f"[{in_idx}:a]")
        in_idx += 1
    fc = ";".join(fc_parts + [f"{''.join(concat_in)}concat=n={len(concat_in)}:v=0:a=1[aout]"])
    cmd.extend(["-filter_complex", fc, "-map", "[aout]", str(vo_wav)])
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if r.returncode != 0 or not vo_wav.exists():
        log(f"TTS_STITCH_WARN: {(r.stderr or '')[-180:]}")
        return None, []
    return vo_wav, timings


def normalize_clip_chain(inp_idx, is_portrait, width, height, dur_sec, out_label):
    if is_portrait:
        return (
            f"[{inp_idx}:v]trim=duration={dur_sec:.2f},setpts=PTS-STARTPTS,"
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,fps=30,"
            f"hqdn3d=1.2:1.2:4:4,eq=contrast=1.10:brightness=0.01:saturation=1.12,"
            f"unsharp=3:3:0.6:3:3:0.0,vignette=PI/6,format=yuv420p[{out_label}]"
        )
    return (
        f"[{inp_idx}:v]trim=duration={dur_sec:.2f},setpts=PTS-STARTPTS,split=2[bg{inp_idx}][fg{inp_idx}];"
        f"[bg{inp_idx}]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},gblur=sigma=22,eq=brightness=-0.24:saturation=0.72,"
        f"setsar=1,fps=30,format=yuv420p[bgo{inp_idx}];"
        f"[fg{inp_idx}]scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"hqdn3d=1.2:1.2:4:4,eq=contrast=1.10:brightness=0.01:saturation=1.12,"
        f"unsharp=3:3:0.6:3:3:0.0,setsar=1,fps=30,format=yuv420p[fgo{inp_idx}];"
        f"[bgo{inp_idx}][fgo{inp_idx}]overlay=(W-w)/2:(H-h)/2,vignette=PI/6,format=yuv420p[{out_label}]"
    )


def build_multiclip_filter_complex(clip_specs, card_windows, width, height, xf=0.35):
    n = len(clip_specs)
    parts = []
    for i, (is_port, dur) in enumerate(clip_specs):
        parts.append(normalize_clip_chain(i, is_port, width, height, dur, f"c{i}"))

    if n == 1:
        cur_lbl = "c0"
        total_dur = clip_specs[0][1]
    else:
        cur_lbl = "c0"
        total_dur = clip_specs[0][1]
        transitions = ["fadeblack", "smoothleft", "dissolve", "smoothright", "fade"]
        for i in range(1, n):
            eff_xf = min(xf, clip_specs[i][1] * 0.25, total_dur * 0.25)
            offset = max(0.4, round(total_dur - eff_xf, 2))
            tr = transitions[(i - 1) % len(transitions)]
            nxt_lbl = f"xf{i}"
            parts.append(
                f"[{cur_lbl}][c{i}]xfade=transition={tr}:duration={eff_xf:.2f}:offset={offset:.2f}[{nxt_lbl}]"
            )
            cur_lbl = nxt_lbl
            total_dur = round(offset + clip_specs[i][1], 2)

    logo_inp = n + 1
    parts.append(f"[{cur_lbl}][{logo_inp}:v]overlay=0:0:eof_action=repeat[v_logo]")
    cur_ov = "v_logo"

    for k, (st_t, en_t) in enumerate(card_windows):
        card_inp = n + 2 + k
        nxt_ov = f"v_card{k}"
        parts.append(
            f"[{cur_ov}][{card_inp}:v]overlay=0:0:eof_action=repeat:enable='between(t,{st_t:.2f},{en_t:.2f})'[{nxt_ov}]"
        )
        cur_ov = nxt_ov

    end_inp = n
    parts.append(f"[{cur_ov}]format=yuv420p[v_main]")
    parts.append(
        f"[{end_inp}:v]scale={width}:{height},setsar=1,fps=30,fade=t=in:st=0:d=0.30,format=yuv420p[v_end]"
    )
    parts.append("[v_main][v_end]concat=n=2:v=1:a=0[vout]")
    return ";".join(parts), round(total_dur + 2.2, 2)


def render_agency_multiclip(clip_paths, cards_meta, out_mp4, vo_wav=None, rhythmic_bgm=True):
    work_dir = Path("/tmp/agency_render")
    work_dir.mkdir(parents=True, exist_ok=True)
    clip_specs = [(is_p, seg_d) for (_, _, seg_d, is_p) in clip_paths]
    card_windows = [(st, en) for (_, _, st, en, _) in cards_meta]

    _, est_total_dur = build_multiclip_filter_complex(clip_specs, card_windows, 1080, 1920)
    bgm_wav = generate_modern_luxury_beat_wav(
        work_dir / "bgm_agency.wav",
        est_total_dur + 0.4,
        rhythmic=rhythmic_bgm,
        gain=0.14 if vo_wav else 0.30,
    )

    audio_master = bgm_wav
    if vo_wav and Path(vo_wav).exists():
        mixed_wav = work_dir / "mixed_master.wav"
        rmix = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(bgm_wav),
                "-i",
                str(vo_wav),
                "-filter_complex",
                "[0:a]volume=0.50[bg];[1:a]volume=1.35[vo];[bg][vo]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]",
                "-map",
                "[aout]",
                str(mixed_wav),
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if rmix.returncode == 0 and mixed_wav.exists():
            audio_master = mixed_wav
        else:
            log(f"AUDIO_MIX_WARN: {(rmix.stderr or '')[-160:]}")

    last_err = "unknown"
    # Keep 1080x1920 Full HD first (crf=25 fits ~18-22s cleanly under 14 MB)
    for width, height, crf in [(1080, 1920, "25"), (720, 1280, "26")]:
        end_png = build_endcard_png(work_dir / f"end_{width}.png", width, height)
        logo_png = build_reel_logo_overlay_png(work_dir / f"logo_{width}.png", width, height)
        card_pngs = []
        for idx, (head, sub, _, _, pos) in enumerate(cards_meta):
            cp = build_editorial_card_png(
                work_dir / f"card_{idx}_{width}.png", head, sub, width, height, position=pos
            )
            card_pngs.append(cp)

        fcomplex, total_dur = build_multiclip_filter_complex(
            clip_specs, card_windows, width, height
        )

        cmd = ["ffmpeg", "-y"]
        for vp, st_ts, seg_d, _ in clip_paths:
            cmd.extend(["-ss", str(st_ts), "-t", f"{seg_d + 0.15:.2f}", "-i", str(vp)])
        cmd.extend(["-loop", "1", "-t", "2.2", "-i", str(end_png)])
        cmd.extend(["-i", str(logo_png)])
        for cp in card_pngs:
            cmd.extend(["-i", str(cp)])
        audio_inp_idx = len(clip_paths) + 2 + len(card_pngs)
        cmd.extend(["-i", str(audio_master)])

        cmd.extend(
            [
                "-filter_complex",
                fcomplex,
                "-map",
                "[vout]",
                "-map",
                f"{audio_inp_idx}:a",
                "-c:v",
                "libx264",
                "-profile:v",
                "high",
                "-level",
                "4.0",
                "-pix_fmt",
                "yuv420p",
                "-r",
                "30",
                "-crf",
                crf,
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
                "-movflags",
                "+faststart",
                str(out_mp4),
            ]
        )
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if r.returncode != 0 or not out_mp4.exists():
            last_err = (r.stderr or "ffmpeg_fail").strip().splitlines()[-1][:180]
            log(f"AGENCY_RENDER_WARN ({width}x{height}): {last_err}")
            continue
        sz = out_mp4.stat().st_size
        if 50_000 < sz <= 18_500_000:
            note = f"v61_{width}x{height}_{len(clip_paths)}cuts_{total_dur:.1f}s_{sz // 1024}KB"
            log(f"AGENCY_REEL_OK: {note}")
            return True, note
        last_err = f"size_out_of_bounds_{sz}"
        log(f"AGENCY_SIZE_RETRY: {sz // 1024} KB at {width}x{height}; retrying compact preset.")
    return False, last_err


def select_fresh_video_combo(all_vids, history, count=5):
    """Picks 4-5 distinct high-quality studio clips; rotates fresh non-repeating combinations."""
    done_sources = {h.get("source", "") for h in history if h.get("status") == "PASS"}
    pool = []
    for fid, nm in all_vids[:12]:
        vp = download_item(fid, nm)
        if vp:
            sc, dur, vw, vh = score_video_candidate(vp)
            if sc > 0:
                unused_bonus = 25.0 if nm not in done_sources else 0.0
                pool.append((sc + unused_bonus, sc, vp, nm, dur, vh >= vw))
    pool.sort(key=lambda x: x[0], reverse=True)
    if len(pool) < 2:
        return pool

    k = min(count, len(pool))
    used_combos = {
        h.get("source", "")
        for h in history
        if h.get("status") == "PASS" and ("+" in str(h.get("source", "")))
    }
    n = len(pool)
    for shift in range(n):
        picked = [pool[(shift + i * 2) % n] for i in range(k)]
        seen_nm, uniq = set(), []
        for p in picked:
            if p[3] not in seen_nm:
                seen_nm.add(p[3])
                uniq.append(p)
        for p in pool:
            if len(uniq) >= k:
                break
            if p[3] not in seen_nm:
                seen_nm.add(p[3])
                uniq.append(p)
        combo_key = "+".join(sorted(p[3] for p in uniq))
        if combo_key not in used_combos and f"MONTAGE:{combo_key}" not in used_combos:
            return uniq
    return pool[:k]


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
        log("ALREADY_POSTED_TODAY: Skipping duplicate run cleanly (14h guard).")
        sys.exit(0)
    after_items, before_items = discover_vault()
    done = {h.get("source") for h in history if h.get("status") == "PASS"}
    after_imgs = [
        (fid, nm)
        for fid, nm in after_items
        if Path(nm).suffix.lower() in IMG_EXTS and nm not in done
    ]
    all_after_vids = [
        (fid, nm) for fid, nm in after_items if Path(nm).suffix.lower() in VID_EXTS
    ]
    unposted_vids = [(fid, nm) for fid, nm in all_after_vids if nm not in done]

    if not after_imgs and not all_after_vids:
        log("QUEUE_STATUS: EMPTY (0 After files)")
        notify("After folder queue empty. Drop new After photos/videos into Drive.")
        sys.exit(0)

    day = ist_now().weekday()  # 1=Tue, 3=Thu, 5=Sat
    chosen = mode_req
    if chosen == "auto":
        # Cinema-First Default: Thu & Sat -> Fast-Cut 1080p Agency Montage (zero robotic TTS)
        # Tue -> OpenCV-graded After Photo (or Montage if photo queue finishes)
        if day in (3, 5) and all_after_vids:
            chosen = "montage"
        elif after_imgs:
            chosen = "after_photo"
        elif all_after_vids:
            chosen = "montage"
        else:
            chosen = "after_photo"

    Path("published").mkdir(exist_ok=True)
    prune_published()
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    media_kind, corner, src_name, score = "image", "none", "", 0.0
    stage1_note = "ok"
    out_im = None
    out_name = ""

    if chosen in ("montage", "explainer", "reel") and all_after_vids:
        out_name = f"preview_{chosen}_v61.mp4" if dry_run else "reel_latest.mp4"
        out_mp4 = Path("published") / out_name

        if chosen == "montage":
            # Fast-cut 18-21s Full HD 1080x1920 agency showreel (5 rapid cuts across 4-5 studio clips)
            picked = select_fresh_video_combo(all_after_vids, history, count=5)
            if picked:
                deck = CINEMA_CUT_DECKS[len(history) % len(CINEMA_CUT_DECKS)]
                clip_paths = []
                cards_meta = []
                cur_t = 0.25
                for idx, (_, _, vp, nm, dur, is_p) in enumerate(picked):
                    st_ts, seg_d = find_sharp_segment(vp, target_dur=3.5, prefer_late=(idx % 2 == 1))
                    clip_paths.append((vp, st_ts, seg_d, is_p))
                    head, sub = deck[idx % len(deck)]
                    pos = "top" if idx == 0 else "lower"
                    cards_meta.append((head, sub, round(cur_t, 2), round(cur_t + seg_d - 0.55, 2), pos))
                    cur_t += seg_d - 0.35

                ok, note = render_agency_multiclip(
                    clip_paths, cards_meta, out_mp4, vo_wav=None, rhythmic_bgm=True
                )
                if ok:
                    media_kind = "reel"
                    src_name = f"MONTAGE:{'+'.join(p[3] for p in picked[:4])}"
                    score = round(sum(p[1] for p in picked) / len(picked), 1)
                    corner = "top_left_safe"
                    stage1_note = note
                else:
                    stage1_note = f"MONTAGE_FALLBACK({note})"
                    log(f"MONTAGE_FALLBACK: {note}; falling back to video_frame.")
                    chosen = "video_frame"
            else:
                chosen = "video_frame"

        elif chosen == "explainer":
            # Tight 18-24s 1080p Explainer (proper Devanagari hi-IN / crisp en-IN)
            exp_runs = sum(1 for h in history if h.get("mode") == "EXPLAINER" and h.get("status") == "PASS")
            script = EXPLAINER_SCRIPTS[exp_runs % len(EXPLAINER_SCRIPTS)]
            work_dir = Path("/tmp/explainer_tts")
            work_dir.mkdir(parents=True, exist_ok=True)
            vo_wav, timings = synthesize_voice_edge_tts(
                script["beats"], script["voice"], script["rate"], work_dir
            )
            if vo_wav and timings:
                total_vo = min(24.0, timings[-1][1] + 0.25)
                tts_tag = f"tts={script['lang']}"
            else:
                timings = [(0.2, 4.4, 4.2), (4.6, 8.8, 4.2), (9.0, 13.2, 4.2), (13.4, 17.6, 4.2)]
                total_vo = 18.0
                vo_wav = None
                tts_tag = "tts=fallback_bgm"

            picked = select_fresh_video_combo(all_after_vids, history, count=4)
            if picked:
                per_clip = max(3.6, min(6.2, (total_vo / len(picked)) + 0.45))
                clip_paths = []
                for idx, (_, _, vp, nm, dur, is_p) in enumerate(picked):
                    st_ts, seg_d = find_sharp_segment(vp, target_dur=per_clip, prefer_late=(idx % 2 == 1))
                    clip_paths.append((vp, st_ts, seg_d, is_p))

                cards_meta = []
                for (head, sub, _), (st_t, en_t, _) in zip(script["beats"], timings):
                    cards_meta.append((head, sub, st_t, en_t, "lower"))

                ok, note = render_agency_multiclip(
                    clip_paths, cards_meta, out_mp4, vo_wav=vo_wav, rhythmic_bgm=(vo_wav is None)
                )
                if ok:
                    media_kind = "reel"
                    src_name = f"{script['id']}:{'+'.join(p[3] for p in picked[:3])}"
                    score = round(sum(p[1] for p in picked) / len(picked), 1)
                    corner = "top_left_safe"
                    stage1_note = f"{note}_{tts_tag}"
                else:
                    stage1_note = f"EXPLAINER_FALLBACK({note})"
                    log(f"EXPLAINER_FALLBACK: {note}; falling back to video_frame.")
                    chosen = "video_frame"
            else:
                chosen = "video_frame"

        else:  # single "reel" mode
            picked = select_fresh_video_combo(unposted_vids or all_after_vids, history, count=1)
            if picked:
                _, vsc, vp, vnm, dur, is_p = picked[0]
                st_ts, seg_d = find_sharp_segment(vp, target_dur=14.0)
                cards_meta = [("MIRROR GLOSS FINISH", "BALITIKURI, HOWRAH  |  DRIVE & SHINE", 0.2, 3.2, "top")]
                ok, note = render_agency_multiclip(
                    [(vp, st_ts, seg_d, is_p)], cards_meta, out_mp4, vo_wav=None, rhythmic_bgm=True
                )
                if ok:
                    media_kind = "reel"
                    src_name = vnm
                    score = vsc
                    corner = "top_left_safe"
                    stage1_note = note
                else:
                    chosen = "video_frame"
            else:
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

        if out_im is None and chosen == "video_frame" and all_after_vids:
            best_v = None
            for fid, nm in (unposted_vids or all_after_vids)[:5]:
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
            sys.exit("FAIL: Could not prepare any valid After image or video.")

        out_name = "preview_v61.jpg" if dry_run else f"ds_{ts}.jpg"
        out_im.save(Path("published") / out_name, "JPEG", quality=94, subsampling=0)

    rem = max(0, len(after_imgs) + len(unposted_vids) - (0 if dry_run else 1))
    meta = {
        "mode": chosen.upper(),
        "media_kind": media_kind,
        "source": src_name,
        "score": score,
        "corner": corner,
        "output": out_name,
        "note": stage1_note,
        "caption": CAPTIONS[len(history) % len(CAPTIONS)],
        "remaining": rem,
        "dry_run": dry_run,
    }
    Path("pending_meta.json").write_text(json.dumps(meta), encoding="utf-8")
    log(
        f"PREPARED | {meta['mode']} | SOURCE={src_name} | "
        f"OUT=published/{out_name} | CORNER={corner} | NOTE={stage1_note} | QUEUE_LEFT={rem}"
    )


def resolve_public_url(output_name, is_video=False):
    raw_url = f"https://raw.githubusercontent.com/{REPO}/main/published/{output_name}"
    pages_url = f"{PAGES_BASE}/published/{output_name}"
    min_bytes = 50_000 if is_video else 8_000

    for attempt in range(12):
        candidates = (
            [pages_url]
            if (is_video and attempt < 5)
            else ([pages_url, raw_url] if is_video else [raw_url, pages_url])
        )
        for u in candidates:
            try:
                r = requests.head(u, allow_redirects=True, timeout=15)
                clen = int(r.headers.get("Content-Length", "0") or "0")
                ctype = (r.headers.get("Content-Type") or "").lower()
                if r.status_code == 200 and (clen == 0 or clen >= min_bytes):
                    if not is_video or ("video" in ctype or "octet-stream" in ctype):
                        return u, 200, ctype or "ok"
            except Exception:
                pass
        time.sleep(5)
    return raw_url, 0, "timeout"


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
    is_vid = m.get("media_kind") == "reel"
    url, code, ctype = resolve_public_url(m["output"], is_video=is_vid)
    blob = f"https://github.com/{REPO}/blob/main/published/{m['output']}"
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
            f"NOTE={m.get('note','ok')} | HTTP={code} ({ctype}) | CDN={url} | BLOB={blob} | "
            f"FB_AUTH={fb_info} | IG_AUTH={ig_info} | QUEUE_LEFT={m['remaining']}"
        )
        if code != 200 or not fb_ok or not ig_ok:
            sys.exit(1)
        return

    if code != 200:
        notify(f"FAIL HTTP {code} on {m['output']}")
        sys.exit(f"FAIL: URL HTTP {code}")

    if is_vid:
        fb_r = requests.post(
            f"{API}/{page_id}/videos",
            data={"file_url": url, "description": m["caption"], "access_token": tok},
            timeout=90,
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
            timeout=90,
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
        polls = 36 if is_vid else 24
        for _ in range(polls):
            st = requests.get(
                f"{API}/{cid}",
                params={"fields": "status_code,status", "access_token": tok},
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
        "note": m.get("note", "ok"),
        "http": code,
        "cdn": url,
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
        f"LIVE | {m['mode']} | {m['source']} | NOTE={m.get('note','ok')} | "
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
        choices=["auto", "explainer", "montage", "reel", "after_photo", "video_frame", "split"],
    )
    args = ap.parse_args()
    prepare(args.dry_run, args.mode) if args.stage == "prepare" else publish()
