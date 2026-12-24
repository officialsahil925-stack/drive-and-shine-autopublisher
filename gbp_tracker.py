import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

BUSINESS_NAME = "Drive & Shine"
BUSINESS_PHONE_LAST10 = "6292070697"
SERPER_MAPS_URL = "https://google.serper.dev/maps"
STATE_DIR = Path("state")
HISTORY_FILE = STATE_DIR / "gbp-rank-history.json"
REPORT_FILE = STATE_DIR / "gbp-rank-report.md"

KEYWORDS = [
    ("car polishing Balitikuri Howrah", "Balitikuri"),
    ("car detailing Balitikuri Howrah", "Balitikuri"),
    ("bike polishing Balitikuri Howrah", "Balitikuri"),
    ("car polishing Bankra Howrah", "Bankra"),
    ("car rubbing polish Howrah", "Howrah"),
    ("car detailing Howrah", "Howrah"),
    ("car interior cleaning Howrah", "Howrah"),
    ("headlight restoration Howrah", "Howrah"),
    ("car scratch removal Howrah", "Howrah"),
    ("car detailing Santragachi Howrah", "Santragachi"),
    ("car polishing Liluah Howrah", "Liluah"),
    ("ceramic coating Howrah", "Howrah"),
]


def ist_now():
    return datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)


def load_history():
    try:
        return json.loads(HISTORY_FILE.read_text(encoding="utf-8")) if HISTORY_FILE.exists() else []
    except Exception:
        return []


def save_history(items):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(items, indent=2), encoding="utf-8")


def notify_telegram(text):
    tok = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    cid = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if tok and cid:
        try:
            requests.post(
                f"https://api.telegram.org/bot{tok}/sendMessage",
                data={"chat_id": cid, "text": f"{BUSINESS_NAME} GBP: {text}"},
                timeout=12,
            )
        except Exception as e:
            print(f"TG_WARN: {e}", flush=True)


def digits_only(val):
    return re.sub(r"\D", "", str(val or ""))


def is_our_listing(place):
    title = str(place.get("title", "")).lower()
    phone = digits_only(place.get("phoneNumber", ""))
    if phone.endswith(BUSINESS_PHONE_LAST10):
        return True
    if "drive & shine" in title or "drive and shine" in title:
        addr = str(place.get("address", "")).lower()
        if any(tok in addr for tok in ("balitikuri", "bankra", "howrah", "711403", "sekh")):
            return True
    return False


def format_competitor(p):
    title = str(p.get("title", "Unknown")).replace("|", "/")
    rating = p.get("rating", "-")
    reviews = p.get("ratingCount", p.get("reviews", "-"))
    return f"{title} ({rating}★, {reviews})"


def query_serper_maps(api_key, query):
    headers = {"X-API-KEY": api_key, "Content-Type": "application/json"}
    payload = {"q": query, "gl": "in", "hl": "en"}
    r = requests.post(SERPER_MAPS_URL, headers=headers, json=payload, timeout=25)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
    return r.json().get("places", []) or []


def build_action_note(rank, top3):
    if rank is None:
        return "Add keyword in GBP post/review reply + geo photo"
    if rank <= 3:
        return "Defend Top 3: keep weekly GPS photo + review reply"
    if rank <= 10:
        return "Close gap: target 2-3 keyword reviews + Q&A/update"
    return "Build prominence: citations + local area mentions"


def run_tracker(dry_run=False):
    api_key = os.environ.get("SERPER_API_KEY", "").strip()
    now_ist = ist_now()
    ts_utc = datetime.now(timezone.utc).isoformat()
    date_label = now_ist.strftime("%Y-%m-%d %H:%M IST")

    if not api_key and not dry_run:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        msg = (
            f"# {BUSINESS_NAME} — GBP Rank Tracker Status\n\n"
            f"- Checked: {date_label}\n"
            f"- Status: `SECRET_MISSING` (`SERPER_API_KEY` not configured in GitHub Secrets)\n"
            f"- Next step: Add free `SERPER_API_KEY` from `serper.dev` to Repository Secrets and re-run.\n"
        )
        REPORT_FILE.write_text(msg, encoding="utf-8")
        print("SECRET_MISSING: SERPER_API_KEY not found. Wrote status note and exited cleanly.", flush=True)
        return

    history = load_history()
    prev_ranks = {}
    if history:
        for row in history[-1].get("results", []):
            prev_ranks[row["keyword"]] = row.get("rank")

    results = []
    errors = 0
    for query, area in KEYWORDS:
        try:
            if dry_run:
                places = [
                    {"title": "Sample Detailing Studio", "rating": 4.7, "ratingCount": 42, "position": 1},
                    {"title": "Drive & Shine", "address": "Balitikuri, Howrah 711403", "phoneNumber": "+91 62920 70697", "rating": 5.0, "ratingCount": 3, "position": 2},
                ]
            else:
                places = query_serper_maps(api_key, query)
        except Exception as e:
            print(f"QUERY_ERR [{query}]: {e}", flush=True)
            errors += 1
            results.append(
                {
                    "keyword": query,
                    "area": area,
                    "rank": None,
                    "delta": "ERR",
                    "our_rating": None,
                    "our_reviews": None,
                    "top3": [],
                    "note": f"API error: {str(e)[:80]}",
                }
            )
            continue

        our_rank = None
        our_rating = None
        our_reviews = None
        for idx, p in enumerate(places):
            pos = p.get("position") or (idx + 1)
            if is_our_listing(p):
                our_rank = int(pos)
                our_rating = p.get("rating")
                our_reviews = p.get("ratingCount", p.get("reviews"))
                break

        prev = prev_ranks.get(query)
        if our_rank is None:
            delta = "NF"
        elif prev is None:
            delta = "NEW"
        else:
            diff = prev - our_rank
            delta = f"+{diff}" if diff > 0 else (str(diff) if diff < 0 else "0")

        top3 = [format_competitor(p) for p in places[:3]]
        note = build_action_note(our_rank, top3)
        results.append(
            {
                "keyword": query,
                "area": area,
                "rank": our_rank,
                "delta": delta,
                "our_rating": our_rating,
                "our_reviews": our_reviews,
                "top3": top3,
                "note": note,
            }
        )

    snapshot = {
        "ts": ts_utc,
        "date_ist": date_label,
        "queries": len(KEYWORDS),
        "errors": errors,
        "results": results,
    }

    if not dry_run:
        history.append(snapshot)
        save_history(history)

    top3_count = sum(1 for r in results if r["rank"] is not None and r["rank"] <= 3)
    top10_count = sum(1 for r in results if r["rank"] is not None and r["rank"] <= 10)
    found_count = sum(1 for r in results if r["rank"] is not None)

    lines = [
        f"# {BUSINESS_NAME} — Weekly GBP Rank Report",
        "",
        f"- **Run Date:** {date_label}",
        f"- **Location Basis:** Locality-explicit Google Maps queries (`gl=in`, Howrah/Balitikuri belt)",
        f"- **Summary:** Found in Top 20: **{found_count}/{len(KEYWORDS)}** | Top 10: **{top10_count}** | Top 3 Pack: **{top3_count}** | API Errors: **{errors}**",
        "",
        "| Keyword | Area | Rank | Delta | Top 3 Competitors (Rating, Reviews) | Action |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        rank_txt = str(r["rank"]) if r["rank"] is not None else "Not in Top 20"
        comp_txt = "<br>".join(r["top3"]) if r["top3"] else "-"
        lines.append(
            f"| {r['keyword']} | {r['area']} | {rank_txt} | {r['delta']} | {comp_txt} | {r['note']} |"
        )
    lines.extend(
        [
            "",
            "## Weekly Reminder",
            "- Upload raw uncompressed GPS smartphone photos via native Google Maps app (avoid synthetic/AI exterior images).",
            "- Reply to every new Google review within 24 hours with natural service + locality terms.",
            "- Rankings vary by searcher proximity inside Howrah.",
        ]
    )

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if not dry_run:
        REPORT_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")

    summary_line = (
        f"GBP_REPORT | FOUND={found_count}/{len(KEYWORDS)} | TOP10={top10_count} | "
        f"TOP3={top3_count} | ERRORS={errors}"
    )
    print(summary_line, flush=True)
    if not dry_run:
        notify_telegram(summary_line)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    run_tracker(dry_run=args.dry_run)
