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

MONTAGE_SCENES = [
    [
        ("STAGE 01  |  SWIRL & OXIDATION REMOVAL", "Bosch Precision Machine Rubbing"),
        ("STAGE 02  |  MIRROR GLOSS POLISHING", "Genuine 3M & Waxpol Grade Compounds"),
        ("STAGE 03  |  DEEP SHOWROOM REFLECTION", "Clear-Coat Safe Detailing Finish"),
        ("DRIVE & SHINE  |  BALITIKURI, HOWRAH", "Open Daily 9 AM - 8 PM  |  6292070697"),
    ],
    [
        ("DULL PAINT TO LIQUID MIRROR", "Multi-Stage Paint Correction Studio"),
        ("NO SHORTCUTS  |  REAL CLARITY", "Swirl Marks & Haze Safely Removed"),
        ("CAR & BIKE DETAILING EXPERTS", "Balitikuri, Bankra, Santragachi & Howrah"),
        ("BOOK YOUR INSPECTION TODAY", "Call / WhatsApp 6292070697"),
    ],
]

# Alternating Indian English (en-IN) & Natural Hindi/Hinglish (hi-IN) Product/Service Explainers
EXPLAINER_SCRIPTS = [
    {
        "id": "EXP_EN_RUBBING",
        "lang": "en-IN",
        "voice": "en-IN-PrabhatNeural",
        "rate": "+4%",
        "beats": [
            (
                "WHY ROADSIDE WAX FADES IN 7 DAYS",
                "Temporary shine only hides swirl marks",
                "Does your car lose its shine just days after a regular polish? Roadside wax only fills scratches temporarily.",
            ),
            (
                "MULTI-STAGE BOSCH MACHINE CORRECTION",
                "Genuine 3M & Waxpol grade compounds",
                "At Drive and Shine in Balitikuri, Howrah, we use multi-stage Bosch machine rubbing with genuine 3M and Waxpol grade compounds.",
            ),
            (
                "TRUE CLEAR-COAT SAFE MIRROR GLOSS",
                "Swirl marks and oxidation permanently leveled",
                "We safely remove oxidation, haze, and fine scratches while protecting your factory clear coat for a true mirror reflection.",
            ),
            (
                "VISIT DRIVE & SHINE, BALITIKURI",
                "Near HP Petrol Pump  |  Call 6292070697",
                "Bring your car or bike to Sekh para, near HP Petrol Pump, Balitikuri. Call or WhatsApp 6292070697 to book your inspection.",
            ),
        ],
    },
    {
        "id": "EXP_HI_BIKE399",
        "lang": "hi-IN",
        "voice": "hi-IN-MadhurNeural",
        "rate": "+4%",
        "beats": [
            (
                "BIKE POLISHING STARTING AT RS. 399",
                "Balitikuri, Howrah  |  Drive & Shine",
                "Kya aapki bike ka tank aur body dhoop aur dhool se dull pad gaya hai? Ab showroom gloss paayein sirf 399 rupaye se shuru.",
            ),
            (
                "BOSCH MACHINE & 3M WAXPOL GRADE",
                "Zero shortcuts, clear-coat safe finish",
                "Drive and Shine Balitikuri mein hum Bosch machine aur genuine 3M aur Waxpol grade compounds se swirl marks aur halke scratches safely remove karte hain.",
            ),
            (
                "MIRROR REFLECTION THAT LASTS",
                "Serving Balitikuri, Bankra & Santragachi",
                "Result milta hai deep mirror gloss jo normal polish ki tarah ek hafte mein utarta nahi, balki aapki bike ko brand new look deta hai.",
            ),
            (
                "BOOK YOUR SLOT TODAY",
                "Call / WhatsApp: 6292070697",
                "Aaj hi aayein Sekh para, near HP Petrol Pump, Balitikuri, Howrah. Slot book karne ke liye WhatsApp ya call karein 6292070697 par.",
            ),
        ],
    },
    {
        "id": "EXP_EN_CERAMIC",
        "lang": "en-IN",
        "voice": "en-IN-PrabhatNeural",
        "rate": "+4%",
        "beats": [
            (
                "PROTECT YOUR PAINT BEFORE IT FADES",
                "9H Ceramic & Graphene Coating Studio",
                "Harsh sunlight, hard water spots, and daily dust slowly eat into your car paint every single week.",
            ),
            (
                "9H CERAMIC & GRAPHENE SHIELD",
                "Deep hydrophobic mirror-gloss barrier",
                "Our 9H Ceramic and Graphene coatings bond tightly to your clear coat after full paint prep, creating a slick hydrophobic barrier.",
            ),
            (
                "EFFORTLESS CLEANING & UV DEFENSE",
                "Transparent INR quotes in Howrah",
                "Water beads right off, mud washes away effortlessly, and your paint holds a rich showroom gloss month after month.",
            ),
            (
                "BOOK A FREE PAINT INSPECTION",
                "Drive & Shine  |  Call 6292070697",
                "Serving Balitikuri, Santragachi, Liluah, and Howrah. WhatsApp 6292070697 for a transparent quote on your exact car model.",
            ),
        ],
    },
    {
        "id": "EXP_HI_INTERIOR",
        "lang": "hi-IN",
        "voice": "hi-IN-MadhurNeural",
        "rate": "+4%",
        "beats": [
            (
                "CAR INTERIOR DEEP CLEANING",
                "Cabin dust, stains & odour removal",
                "Bahar se gaadi chamak rahi ho, par andar seats, carpet aur dashboard par dhool aur daag ho toh drive ka maza khatam ho jaata hai.",
            ),
            (
                "COMPLETE CABIN DETAILING PROCESS",
                "Deep vacuum, seats, roof & dashboard",
                "Drive and Shine Balitikuri mein hum deep vacuum extraction, seat aur carpet detailing, aur dashboard conditioning karte hain bilkul fresh finish ke saath.",
            ),
            (
                "HYGIENIC, NON-GREASY SHOWROOM FEEL",
                "Balitikuri, Bankra, Liluah & Howrah",
                "Koi chip-chipa oil polish nahi — sirf clean matte luxury cabin look jo aapki family aur daily drives ko comfortable banata hai.",
            ),
            (
                "OPEN DAILY 9 AM TO 8 PM",
                "WhatsApp / Call: 6292070697",
                "Aaj hi appointment book karein Drive and Shine, near HP Petrol Pump, Balitikuri. Number hai 6292070697.",
            ),
        ],
    },
    {
        "id": "EXP_EN_HEADLIGHT",
        "lang": "en-IN",
        "voice": "en-IN-PrabhatNeural",
        "rate": "+4%",
        "beats": [
            (
                "YELLOW FOGGY HEADLIGHTS? FIX THEM",
                "Headlight Restoration  |  Howrah",
                "Cloudy, yellow headlights cut down your night visibility and make even a well-maintained car look years older.",
            ),
            (
                "MULTI-STAGE RESTORATION, NOT REPLACEMENT",
                "Save thousands with crystal clarity",
                "Before spending thousands on brand-new assemblies, our multi-stage sanding and machine polishing restores crystal-clear lens transparency.",
            ),
            (
                "SHARPER NIGHT BEAM & FRESH LOOK",
                "Fast turnaround at Balitikuri studio",
                "Get brighter road illumination, safer highway drives, and an instant front-end refresh in one quick visit.",
            ),
            (
                "DRIVE & SHINE, BALITIKURI",
                "Call / WhatsApp 6292070697",
                "Visit us at Sekh para, near HP Petrol Pump, Balitikuri, Howrah. Call or WhatsApp 6292070697 today.",
            ),
        ],
    },
    {
        "id": "EXP_HI_SCRATCH",
        "lang": "hi-IN",
        "voice": "hi-IN-MadhurNeural",
        "rate": "+4%",
        "beats": [
            (
                "CAR SCRATCH REMOVAL WITHOUT REPAINTING",
                "Save original factory paint",
                "Gaadi par light scratches ya parking scuffs aate hi log seedha repaint karwa lete hain, jisse original factory paint aur resale value gir jaati hai.",
            ),
            (
                "SAFE MACHINE RUBBING & PAINT CORRECTION",
                "Bosch tools + 3M & Waxpol grade",
                "Drive and Shine Balitikuri mein hum pehle clear coat inspect karte hain, phir controlled Bosch machine rubbing se scratches aur swirl marks safely blend karte hain.",
            ),
            (
                "ORIGINAL PAINT INTACT, MIRROR SHINE BACK",
                "Trusted across Howrah & Santragachi",
                "Original factory paint bacha rehta hai aur poori gaadi mein deep liquid gloss wapas aa jaata hai.",
            ),
            (
                "GET A 2-MINUTE INSPECTION QUOTE",
                "Call / WhatsApp: 6292070697",
                "Apni gaadi lekar aayein Drive and Shine, near HP Petrol Pump, Balitikuri, Howrah. Call ya WhatsApp karein 6292070697.",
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
    dur_pts = 20.0 if 5.5 <= dur <= 45.0 else 10.0
    orient_pts = 10.0 if h >= w else 5.0
    return round(res_pts + size_pts + dur_pts + orient_pts, 1), dur, w, h


def find_sharp_segment(vid_path, target_dur=6.0):
    dur, _, _, _, _ = probe_video(vid_path)
    if dur <= target_dur + 0.5:
        return 0.0, round(max(3.2, dur), 2)
    samples = []
    fdir = Path("/tmp/seg_frames")
    fdir.mkdir(parents=True, exist_ok=True)
    steps = 8
    for i in range(steps):
        ts = dur * (0.08 + 0.80 * (i / float(steps - 1)))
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
        if fp.exists() and fp.stat().st_size > 4000:
            g = cv2.imread(str(fp), cv2.IMREAD_GRAYSCALE)
            if g is not None:
                lap = float(cv2.Laplacian(g, cv2.CV_64F).var())
                luma = float(g.mean())
                sc = lap if 20 < luma < 238 else 0.0
                samples.append((ts, sc))
    if not samples:
        return 0.0, round(min(dur, target_dur), 2)
    best_ts = max(samples, key=lambda x: x[1])[0]
    start_ts = max(0.0, min(dur - target_dur, best_ts - (target_dur * 0.4)))
    return round(start_ts, 2), round(min(target_dur, dur - start_ts), 2)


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
    return lines[:3]


def build_reel_logo_overlay_png(out_png, width=1080, height=1920):
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    scale = width / 1080.0
    lg = load_clean_logo(int(250 * scale), int(145 * scale))
    if lg is not None:
        lx, ly = int(42 * scale), int(118 * scale)
        scrim = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        ImageDraw.Draw(scrim).rounded_rectangle(
            (
                max(0, lx - int(16 * scale)),
                max(0, ly - int(12 * scale)),
                min(width, lx + lg.width + int(16 * scale)),
                min(height, ly + lg.height + int(12 * scale)),
            ),
            radius=int(24 * scale),
            fill=(6, 6, 10, 145),
        )
        canvas = Image.alpha_composite(
            canvas, scrim.filter(ImageFilter.GaussianBlur(int(14 * scale)))
        )
        canvas.alpha_composite(lg, (lx, ly))
    canvas.save(out_png, "PNG")
    return out_png


def build_scene_card_png(
    out_png, headline, subline, width=1080, height=1920, position="lower"
):
    """Agency-grade dark-glass lower-third or top hook card positioned inside IG Reels safe zone."""
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    scale = width / 1080.0
    margin_x = int(56 * scale)
    max_text_w = width - (margin_x * 2) - int(74 * scale)
    f_head = load_font(int(36 * scale), bold=True)
    f_sub = load_font(int(24 * scale), bold=False)

    tmp_dr = ImageDraw.Draw(canvas)
    h_lines = wrap_text(tmp_dr, headline, f_head, max_text_w)
    s_lines = wrap_text(tmp_dr, subline, f_sub, max_text_w)
    line_h1 = int(46 * scale)
    line_h2 = int(34 * scale)
    card_h = int(48 * scale) + len(h_lines) * line_h1 + len(s_lines) * line_h2

    if position == "top":
        card_top = int(295 * scale)
    else:
        # Strictly above IG bottom caption/username area (bottom ~420px unsafe)
        card_top = height - int(490 * scale) - card_h

    box = (margin_x, card_top, width - margin_x, card_top + card_h)
    pill = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    pdr = ImageDraw.Draw(pill)
    pdr.rounded_rectangle(
        box, radius=int(22 * scale), fill=(8, 8, 12, 195), outline=(212, 175, 55, 110), width=max(1, int(2 * scale))
    )
    pdr.rounded_rectangle(
        (
            margin_x + int(18 * scale),
            card_top + int(22 * scale),
            margin_x + int(26 * scale),
            card_top + card_h - int(22 * scale),
        ),
        radius=int(4 * scale),
        fill=(212, 175, 55, 255),
    )
    canvas = Image.alpha_composite(canvas, pill)
    dr = ImageDraw.Draw(canvas)
    tx = margin_x + int(46 * scale)
    cy = card_top + int(22 * scale)
    for ln in h_lines:
        dr.text((tx, cy), ln, fill=(248, 245, 236, 255), font=f_head)
        cy += line_h1
    cy += int(4 * scale)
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


def generate_cinematic_bgm_wav(out_wav, duration_sec, rhythmic=True, gain=0.28, sr=44100):
    """Royalty-free procedural luxury showroom underscore (rhythmic 94 BPM pulse for montages; warm ambient for explainers)."""
    n = max(sr, int(sr * duration_sec))
    t = np.linspace(0.0, n / float(sr), n, endpoint=False, dtype=np.float32)

    # Warm D minor 9 dark-luxury cinema harmony
    breath = 0.72 + 0.28 * np.sin(2.0 * np.pi * 0.16 * t)
    sub = 0.34 * np.sin(2.0 * np.pi * 73.42 * t) + 0.16 * np.sin(2.0 * np.pi * 110.00 * t)
    pad_l = (
        sub
        + 0.18 * np.sin(2.0 * np.pi * 146.83 * t)
        + 0.13 * np.sin(2.0 * np.pi * 174.61 * t)
        + 0.11 * np.sin(2.0 * np.pi * 220.00 * t)
        + 0.08 * np.sin(2.0 * np.pi * 261.63 * t)
        + 0.05 * np.sin(2.0 * np.pi * 329.63 * t)
    ) * breath
    pad_r = (
        sub
        + 0.18 * np.sin(2.0 * np.pi * 147.25 * t + 0.4)
        + 0.13 * np.sin(2.0 * np.pi * 174.15 * t + 0.9)
        + 0.11 * np.sin(2.0 * np.pi * 220.45 * t + 0.3)
        + 0.08 * np.sin(2.0 * np.pi * 261.20 * t + 0.7)
        + 0.05 * np.sin(2.0 * np.pi * 330.15 * t + 1.1)
    ) * breath

    if rhythmic:
        # Subtle 94 BPM deep kick heartbeat + soft eighth-note bass pulse (agency reel energy)
        beat_sec = 60.0 / 94.0
        phase = np.mod(t, beat_sec)
        kick_env = np.exp(-phase * 18.0)
        kick_freq = 48.0 + 75.0 * np.exp(-phase * 38.0)
        kick = 0.42 * kick_env * np.sin(2.0 * np.pi * kick_freq * phase)
        # Subtle off-beat shimmer pluck
        half_phase = np.mod(t + (beat_sec * 0.5), beat_sec)
        pluck = 0.09 * np.exp(-half_phase * 14.0) * np.sin(2.0 * np.pi * 440.0 * half_phase)
        pad_l = pad_l + kick + pluck
        pad_r = pad_r + kick + (pluck * 0.85)

    env = np.ones(n, dtype=np.float32)
    fi = min(n // 3, int(0.5 * sr))
    fo = min(n // 3, int(1.2 * sr))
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
    """Generates per-beat neural voiceovers via edge-tts and returns exact beat timings + combined MP3."""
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
    cur_t = 0.25  # brief 0.25s visual breath before narrator starts
    valid_files = []
    for idx, fp in enumerate(mp3_files):
        if not fp.exists() or fp.stat().st_size < 1000:
            return None, []
        dur = probe_media_duration(fp)
        if dur < 1.0:
            return None, []
        timings.append((round(cur_t, 2), round(cur_t + dur + 0.2, 2), dur))
        cur_t += dur + 0.30
        valid_files.append(fp)

    # Stitch beats with crisp 0.30s breaths into one clean 44.1kHz stereo voice track
    vo_wav = work_dir / "voice_master.wav"
    cmd = ["ffmpeg", "-y"]
    fc_parts = []
    concat_in = []
    # Leading 0.25s silence
    cmd.extend(["-f", "lavfi", "-t", "0.25", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"])
    concat_in.append("[0:a]")
    in_idx = 1
    for i, fp in enumerate(valid_files):
        cmd.extend(["-i", str(fp)])
        fc_parts.append(f"[{in_idx}:a]aformat=sample_rates=44100:channel_layouts=stereo[v{i}]")
        concat_in.append(f"[v{i}]")
        in_idx += 1
        cmd.extend(["-f", "lavfi", "-t", "0.30", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"])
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
            f"hqdn3d=1.2:1.2:4:4,eq=contrast=1.08:brightness=0.02:saturation=1.10,"
            f"unsharp=3:3:0.5:3:3:0.0,format=yuv420p[{out_label}]"
        )
    return (
        f"[{inp_idx}:v]trim=duration={dur_sec:.2f},setpts=PTS-STARTPTS,split=2[bg{inp_idx}][fg{inp_idx}];"
        f"[bg{inp_idx}]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},gblur=sigma=22,eq=brightness=-0.22:saturation=0.75,"
        f"setsar=1,fps=30,format=yuv420p[bgo{inp_idx}];"
        f"[fg{inp_idx}]scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"hqdn3d=1.2:1.2:4:4,eq=contrast=1.08:brightness=0.02:saturation=1.10,"
        f"unsharp=3:3:0.5:3:3:0.0,setsar=1,fps=30,format=yuv420p[fgo{inp_idx}];"
        f"[bgo{inp_idx}][fgo{inp_idx}]overlay=(W-w)/2:(H-h)/2,format=yuv420p[{out_label}]"
    )


def build_multiclip_filter_complex(clip_specs, card_windows, width, height, xf=0.45):
    """
    clip_specs: list of (is_portrait, dur_sec) for inputs 0..N-1
    Input N = endcard PNG (2.5s)
    Input N+1 = persistent top-left logo PNG
    Inputs N+2 .. N+2+K-1 = timed scene/caption card PNGs matching card_windows [(start, end), ...]
    """
    n = len(clip_specs)
    parts = []
    for i, (is_port, dur) in enumerate(clip_specs):
        parts.append(normalize_clip_chain(i, is_port, width, height, dur, f"c{i}"))

    # Chain smooth cinematic crossfades across all video clips
    if n == 1:
        cur_lbl = "c0"
        total_dur = clip_specs[0][1]
    else:
        cur_lbl = "c0"
        total_dur = clip_specs[0][1]
        transitions = ["fade", "smoothleft", "dissolve", "smoothright"]
        for i in range(1, n):
            eff_xf = min(xf, clip_specs[i][1] * 0.3, total_dur * 0.3)
            offset = max(0.5, round(total_dur - eff_xf, 2))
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
        f"[{end_inp}:v]scale={width}:{height},setsar=1,fps=30,fade=t=in:st=0:d=0.35,format=yuv420p[v_end]"
    )
    parts.append("[v_main][v_end]concat=n=2:v=1:a=0[vout]")
    return ";".join(parts), round(total_dur + 2.5, 2)


def render_agency_multiclip(clip_paths, cards_meta, out_mp4, vo_wav=None, rhythmic_bgm=True):
    """
    clip_paths: list of (Path, start_ts, seg_dur, is_portrait)
    cards_meta: list of (headline, subline, start_t, end_t, pos)
    """
    work_dir = Path("/tmp/agency_render")
    work_dir.mkdir(parents=True, exist_ok=True)
    clip_specs = [(is_p, seg_d) for (_, _, seg_d, is_p) in clip_paths]
    card_windows = [(st, en) for (_, _, st, en, _) in cards_meta]

    _, est_total_dur = build_multiclip_filter_complex(clip_specs, card_windows, 1080, 1920)
    bgm_wav = generate_cinematic_bgm_wav(
        work_dir / "bgm_agency.wav",
        est_total_dur + 0.4,
        rhythmic=rhythmic_bgm,
        gain=0.14 if vo_wav else 0.28,
    )

    # Mix voiceover + ducked luxury BGM if narrator is present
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
                "[0:a]volume=0.55[bg];[1:a]volume=1.35[vo];[bg][vo]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]",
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
    for width, height, crf in [(1080, 1920, "24"), (720, 1280, "27")]:
        end_png = build_endcard_png(work_dir / f"end_{width}.png", width, height)
        logo_png = build_reel_logo_overlay_png(work_dir / f"logo_{width}.png", width, height)
        card_pngs = []
        for idx, (head, sub, _, _, pos) in enumerate(cards_meta):
            cp = build_scene_card_png(
                work_dir / f"card_{idx}_{width}.png", head, sub, width, height, position=pos
            )
            card_pngs.append(cp)

        fcomplex, total_dur = build_multiclip_filter_complex(
            clip_specs, card_windows, width, height
        )

        cmd = ["ffmpeg", "-y"]
        for vp, st_ts, seg_d, _ in clip_paths:
            cmd.extend(["-ss", str(st_ts), "-t", f"{seg_d + 0.15:.2f}", "-i", str(vp)])
        cmd.extend(["-loop", "1", "-t", "2.5", "-i", str(end_png)])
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
            note = f"v6_{width}x{height}_{len(clip_paths)}clips_{total_dur:.1f}s_{sz // 1024}KB"
            log(f"AGENCY_REEL_OK: {note}")
            return True, note
        last_err = f"size_out_of_bounds_{sz}"
        log(f"AGENCY_SIZE_RETRY: {sz // 1024} KB at {width}x{height}; retrying compact preset.")
    return False, last_err


def select_fresh_video_combo(all_vids, history, count=3):
    """Picks 3-4 distinct high-quality videos; remixes fresh non-repeating combos once all singles are used."""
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
    # Rotate starting window across pool so consecutive runs always remix fresh combos
    used_combos = {
        h.get("source", "")
        for h in history
        if h.get("status") == "PASS" and ("+" in str(h.get("source", "")))
    }
    n = len(pool)
    for shift in range(n):
        picked = [pool[(shift + i * 2) % n] for i in range(k)]
        # Deduplicate while preserving order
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
        # Thu -> AI Narrated Product/Service Explainer | Sat -> 3-4 Clip Mashup | Tue -> Pro Photo (or Montage if photos done)
        if day == 3 and all_after_vids:
            chosen = "explainer"
        elif day == 5 and all_after_vids:
            chosen = "montage"
        elif after_imgs:
            chosen = "after_photo"
        elif all_after_vids:
            chosen = "montage" if (len(history) % 2 == 0) else "explainer"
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
        out_name = f"preview_{chosen}_v6.mp4" if dry_run else "reel_latest.mp4"
        out_mp4 = Path("published") / out_name

        if chosen == "explainer":
            # Pick next rotating script (alternates EN-IN & HI-IN automatically)
            exp_runs = sum(1 for h in history if h.get("mode") == "EXPLAINER" and h.get("status") == "PASS")
            script = EXPLAINER_SCRIPTS[exp_runs % len(EXPLAINER_SCRIPTS)]
            work_dir = Path("/tmp/explainer_tts")
            work_dir.mkdir(parents=True, exist_ok=True)
            vo_wav, timings = synthesize_voice_edge_tts(
                script["beats"], script["voice"], script["rate"], work_dir
            )
            if vo_wav and timings:
                total_vo = timings[-1][1] + 0.3
                tts_tag = f"tts={script['lang']}"
            else:
                # Self-healing fallback: crisp timed spec-cards + luxury beat
                timings = [(0.3, 5.2, 4.9), (5.5, 10.6, 5.1), (10.9, 16.0, 5.1), (16.3, 21.2, 4.9)]
                total_vo = 21.6
                vo_wav = None
                tts_tag = "tts=fallback_bgm"

            # Gather 3-4 real detailing studio clips to cover full narrator duration
            picked = select_fresh_video_combo(all_after_vids, history, count=4)
            if picked:
                per_clip = max(4.5, (total_vo / len(picked)) + 0.55)
                clip_paths = []
                for _, _, vp, nm, dur, is_p in picked:
                    st_ts, seg_d = find_sharp_segment(vp, target_dur=min(per_clip, max(3.6, dur - 0.1)))
                    clip_paths.append((vp, st_ts, seg_d, is_p))
                # If total clip duration is shorter than voiceover, loop first clip cleanly at end
                while sum(c[2] for c in clip_paths) - (0.45 * max(0, len(clip_paths) - 1)) < total_vo and len(clip_paths) < 6:
                    vp, _, _, is_p = clip_paths[len(clip_paths) % len(picked)]
                    _, dur, _, _, _ = probe_video(vp)
                    clip_paths.append((vp, 0.0, min(6.0, max(3.6, dur - 0.1)), is_p))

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

        elif chosen == "montage":
            picked = select_fresh_video_combo(all_after_vids, history, count=4)
            if picked:
                scene_pack = MONTAGE_SCENES[len(history) % len(MONTAGE_SCENES)]
                clip_paths = []
                cards_meta = []
                cur_t = 0.2
                for idx, (_, _, vp, nm, dur, is_p) in enumerate(picked):
                    st_ts, seg_d = find_sharp_segment(vp, target_dur=min(6.0, max(3.6, dur - 0.1)))
                    clip_paths.append((vp, st_ts, seg_d, is_p))
                    head, sub = scene_pack[idx % len(scene_pack)]
                    pos = "top" if idx == 0 else "lower"
                    cards_meta.append((head, sub, round(cur_t, 2), round(cur_t + seg_d - 0.65, 2), pos))
                    cur_t += seg_d - 0.45

                ok, note = render_agency_multiclip(
                    clip_paths, cards_meta, out_mp4, vo_wav=None, rhythmic_bgm=True
                )
                if ok:
                    media_kind = "reel"
                    src_name = f"MONTAGE:{'+'.join(p[3] for p in picked)}"
                    score = round(sum(p[1] for p in picked) / len(picked), 1)
                    corner = "top_left_safe"
                    stage1_note = note
                else:
                    stage1_note = f"MONTAGE_FALLBACK({note})"
                    log(f"MONTAGE_FALLBACK: {note}; falling back to video_frame.")
                    chosen = "video_frame"
            else:
                chosen = "video_frame"

        else:  # single "reel" mode
            picked = select_fresh_video_combo(unposted_vids or all_after_vids, history, count=1)
            if picked:
                _, vsc, vp, vnm, dur, is_p = picked[0]
                st_ts, seg_d = find_sharp_segment(vp, target_dur=min(16.0, max(3.6, dur - 0.1)))
                cards_meta = [("MIRROR GLOSS FINISH", "BALITIKURI, HOWRAH  |  DRIVE & SHINE", 0.2, 3.4, "top")]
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

        out_name = "preview_v6.jpg" if dry_run else f"ds_{ts}.jpg"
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

    # For videos, prefer GitHub Pages (proper video/mp4 Content-Type) for first 25s, then fall back to raw
    for attempt in range(12):
        candidates = [pages_url] if (is_video and attempt < 5) else ([pages_url, raw_url] if is_video else [raw_url, pages_url])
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
