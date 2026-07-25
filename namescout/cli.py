"""
NameScout CLI — Search people across social platforms by name or username.

Usage:
    python -m namescout "First Last"              # Search by name
    python -m namescout --username handle         # Search by exact username
    python -m namescout "First Last" -p ig,gh     # Filter platforms
    python -m namescout "First Last" --export out.csv  # Export to CSV
"""

import sys
import os
import re
import csv
import json
import logging
import concurrent.futures
from pathlib import Path
from datetime import datetime

# Load .env if present
_env_file = Path(__file__).parent.parent / ".env"
if _env_file.exists():
    with open(_env_file) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip())

import requests

from namescout import __version__
from namescout.scrapers.instagram import scrape_profile_no_login
from namescout.scrapers.tiktok import scrape_tiktok_profile
from namescout.scrapers.github import scrape_profile as scrape_github
from namescout.scrapers.youtube import scrape_channel
from namescout.scrapers.twitch import scrape_profile as scrape_twitch
from namescout.scrapers.pinterest import scrape_profile as scrape_pinterest
from namescout.scrapers.linktree import scrape_all as scrape_linktree
from namescout.scrapers.stealth import random_user_agent

logging.basicConfig(level=logging.WARNING, format="%(name)s: %(message)s")
logger = logging.getLogger("namescout")

# ── Platform registry ──────────────────────────────────────────────

PLATFORMS = {
    "instagram":  {"func": scrape_profile_no_login, "label": "Instagram",  "arg_type": "username"},
    "tiktok":     {"func": scrape_tiktok_profile,   "label": "TikTok",     "arg_type": "username"},
    "github":     {"func": scrape_github,           "label": "GitHub",     "arg_type": "username"},
    "youtube":    {"func": lambda u: scrape_channel(f"@{u}"), "label": "YouTube", "arg_type": "username"},
    "twitch":     {"func": scrape_twitch,           "label": "Twitch",     "arg_type": "username"},
    "pinterest":  {"func": scrape_pinterest,        "label": "Pinterest",  "arg_type": "username"},
    "linktree":   {"func": scrape_linktree,         "label": "Linktree",   "arg_type": "username"},
}

PLATFORM_ALIASES = {
    "ig": "instagram", "insta": "instagram",
    "tt": "tiktok", "tk": "tiktok",
    "gh": "github",
    "yt": "youtube",
    "tw": "twitch",
    "pin": "pinterest",
    "lt": "linktree", "link": "linktree",
}

# ── Username generation ────────────────────────────────────────────

def generate_usernames(name: str) -> list:
    """Generate likely usernames from a full name."""
    parts = name.lower().split()
    if len(parts) < 2:
        return [parts[0]]

    first, last = parts[0], parts[-1]
    middle = "".join(parts[1:-1]) if len(parts) > 2 else ""

    variants = [
        f"{first}{last}",
        f"{first}_{last}",
        f"{first}.{last}",
        f"{first}{last[0]}",
        f"{first}_{last[0]}",
        f"{last}{first}",
        f"{last}_{first}",
        f"{first}",
        f"{first}{middle}{last}",
        f"{first[0]}{last}",
        f"{first[0]}_{last}",
        f"{first}-{last}",
        f"its{first}{last}",
        f"real{first}{last}",
        f"the{first}{last}",
    ]
    seen = set()
    unique = []
    for v in variants:
        v = re.sub(r"[^a-z0-9_.-]", "", v)
        if v and v not in seen:
            seen.add(v)
            unique.append(v)
    return unique


# ── Search APIs ────────────────────────────────────────────────────

def search_github(name: str) -> list:
    """Search GitHub users by name."""
    try:
        url = f"https://api.github.com/search/users?q={requests.utils.quote(name)}+type:user&per_page=10"
        r = requests.get(url, headers={
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": random_user_agent(),
        }, timeout=10)
        if r.status_code == 200:
            return [(item["login"], item.get("html_url", "")) for item in r.json().get("items", [])]
    except Exception:
        pass
    return []


def search_youtube(name: str) -> list:
    """Search YouTube channels by name."""
    try:
        url = f"https://www.youtube.com/results?search_query={requests.utils.quote(name)}&sp=EgIQAg%253D%253D"
        r = requests.get(url, headers={
            "User-Agent": random_user_agent(),
            "Accept-Language": "en-US,en;q=0.9",
        }, cookies={"CONSENT": "PENDING+999"}, timeout=15)
        handles = []
        for m in re.finditer(r'"/@([a-zA-Z0-9_.-]+)"', r.text):
            h = m.group(1)
            if h not in handles:
                handles.append(h)
        return handles[:10]
    except Exception:
        return []


def search_twitch(name: str) -> list:
    """Search Twitch channels by name."""
    try:
        url = f"https://www.twitch.tv/search?term={requests.utils.quote(name)}&type=channels"
        r = requests.get(url, headers={
            "User-Agent": random_user_agent(),
            "Accept": "text/html",
        }, timeout=15)
        channels = []
        for m in re.finditer(r'href="/([^"]+)"[^>]*>.*?(?:Live|Offline)', r.text, re.DOTALL):
            ch = m.group(1)
            if ch not in channels and "/" not in ch:
                channels.append(ch)
        return channels[:10]
    except Exception:
        return []


# ── Scrape helpers ─────────────────────────────────────────────────

def safe_scrape(platform_key, func, arg):
    try:
        result = func(arg)
        return (platform_key, result if result is not None else {})
    except Exception as e:
        return (platform_key, {"error": str(e)[:100]})


def profile_has_data(profile: dict) -> bool:
    """Check if a profile has meaningful data."""
    if not profile or profile.get("error"):
        return False
    return bool(
        profile.get("full_name") or
        profile.get("bio") or
        profile.get("email") or
        profile.get("follower_count") or
        profile.get("website")
    )


def format_profile(platform_key: str, profile: dict) -> str:
    """Format a profile for display."""
    label = PLATFORMS[platform_key]["label"]
    lines = [f"  ✅ {label}"]
    if profile.get("full_name"):
        lines.append(f"      Name: {profile['full_name'][:50]}")
    if profile.get("username"):
        lines.append(f"      @{profile['username']}")
    if profile.get("follower_count"):
        lines.append(f"      Followers: {profile['follower_count']:,}")
    if profile.get("email"):
        lines.append(f"      Email: {profile['email']}")
    if profile.get("bio"):
        bio = profile["bio"].replace("\n", " ")[:80]
        lines.append(f'      Bio: "{bio}..."')
    if profile.get("website"):
        lines.append(f"      Web: {profile['website']}")
    if profile.get("profile_url"):
        lines.append(f"      URL: {profile['profile_url']}")
    return "\n".join(lines)


# ── Main logic ─────────────────────────────────────────────────────

def search_by_username(username: str, platforms: list, verbose: bool = False):
    """Search a single username across specified platforms."""
    if verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    print(f"\n{'='*60}")
    print(f"  NameScout v{__version__} — Username: @{username}")
    print(f"  Platforms: {', '.join(p for p in platforms)}")
    print(f"{'='*60}\n")

    results = {}
    tasks = [(p, PLATFORMS[p]["func"], username) for p in platforms]

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(tasks)) as ex:
        futures = {ex.submit(safe_scrape, p, f, a): p for p, f, a in tasks}
        for future in concurrent.futures.as_completed(futures):
            p, result = future.result()
            if profile_has_data(result):
                results[p] = result
                print(format_profile(p, result))
                print()
            else:
                print(f"  ❌ {PLATFORMS[p]['label']} — not found")
                print()

    return results


def search_by_name(name: str, platforms: list, verbose: bool = False):
    """Search by full name — generate usernames + use search APIs."""
    if verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    usernames = generate_usernames(name)

    print(f"\n{'='*60}")
    print(f"  NameScout v{__version__} — Name: \"{name}\"")
    print(f"  Trying {len(usernames)} username variants + search APIs")
    print(f"  Platforms: {', '.join(p for p in platforms)}")
    print(f"{'='*60}\n")

    results = {}

    # Phase 1: Search APIs for platforms that support it
    search_platforms = [p for p in platforms if p in ("github", "youtube", "twitch")]
    if search_platforms:
        print("  [Phase 1] Searching by name...\n")
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
            f_gh = ex.submit(search_github, name) if "github" in search_platforms else None
            f_yt = ex.submit(search_youtube, name) if "youtube" in search_platforms else None
            f_tw = ex.submit(search_twitch, name) if "twitch" in search_platforms else None

            if f_gh:
                gh_users = f_gh.result()
                if gh_users:
                    print(f"  GitHub search: found {len(gh_users)} users")
                    for u, url in gh_users[:5]:
                        print(f"    → @{u}  {url}")
                    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex2:
                        futs = {ex2.submit(safe_scrape, "github", scrape_github, u): u for u, _ in gh_users[:3]}
                        for f in concurrent.futures.as_completed(futs):
                            p, r = f.result()
                            if profile_has_data(r):
                                results[p] = r
                else:
                    print("  GitHub search: no results")

            if f_yt:
                yt_handles = f_yt.result()
                if yt_handles:
                    print(f"  YouTube search: found {len(yt_handles)} channels")
                    for h in yt_handles[:5]:
                        print(f"    → @{h}")
                    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex2:
                        futs = {ex2.submit(safe_scrape, "youtube", lambda u: scrape_channel(f"@{u}"), h): h for h in yt_handles[:3]}
                        for f in concurrent.futures.as_completed(futs):
                            p, r = f.result()
                            if profile_has_data(r):
                                results[p] = r
                else:
                    print("  YouTube search: no results")

            if f_tw:
                tw_channels = f_tw.result()
                if tw_channels:
                    print(f"  Twitch search: found {len(tw_channels)} channels")
                    for c in tw_channels[:5]:
                        print(f"    → {c}")
                    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex2:
                        futs = {ex2.submit(safe_scrape, "twitch", scrape_twitch, c): c for c in tw_channels[:3]}
                        for f in concurrent.futures.as_completed(futs):
                            p, r = f.result()
                            if profile_has_data(r):
                                results[p] = r
                else:
                    print("  Twitch search: no results")

    # Phase 2: Try username variants on remaining platforms
    variant_platforms = [p for p in platforms if p not in ("github", "youtube", "twitch")]
    if variant_platforms:
        print(f"\n  [Phase 2] Trying username variants...\n")
        top_usernames = usernames[:5]

        all_tasks = []
        for u in top_usernames:
            for p in variant_platforms:
                all_tasks.append((p, PLATFORMS[p]["func"], u))

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            futs = {ex.submit(safe_scrape, p, f, a): (p, a) for p, f, a in all_tasks}
            for f in concurrent.futures.as_completed(futs):
                p, r = f.result()
                if profile_has_data(r):
                    results[p] = r

    # Print results
    print(f"\n{'='*60}")
    print(f"  RESULTS for \"{name}\"")
    print(f"{'='*60}\n")

    if not results:
        print("  No profiles found on any platform.\n")
        return results

    for p in sorted(results.keys()):
        print(format_profile(p, results[p]))
        print()

    print(f"{'='*60}")
    print(f"  Found {len(results)} profile(s) across all platforms.")
    print(f"{'='*60}\n")

    return results


def export_csv(results: dict, name: str, filepath: str):
    """Export results to CSV."""
    rows = []
    for platform_key, profile in results.items():
        rows.append({
            "platform": PLATFORMS[platform_key]["label"],
            "username": profile.get("username", ""),
            "full_name": profile.get("full_name", ""),
            "bio": (profile.get("bio", "") or "").replace("\n", " ")[:200],
            "email": profile.get("email", ""),
            "phone": profile.get("phone", ""),
            "website": profile.get("website", ""),
            "follower_count": profile.get("follower_count", 0),
            "profile_url": profile.get("profile_url", ""),
        })

    if not rows:
        print("No data to export.")
        return

    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    print(f"  Exported {len(rows)} profile(s) to {filepath}")


def parse_args(argv: list) -> dict:
    """Parse CLI arguments. Returns dict with mode, name, username, platforms, export, verbose, enrich."""
    args = {
        "mode": "name",       # "name" or "username"
        "name": None,
        "username": None,
        "platforms": list(PLATFORMS.keys()),
        "export": None,
        "verbose": False,
        "enrich": False,
    }

    i = 1
    positional = []
    while i < len(argv):
        a = argv[i]
        if a in ("--username", "-u"):
            args["mode"] = "username"
            i += 1
            if i < len(argv):
                args["username"] = argv[i]
        elif a in ("--platform", "-p"):
            i += 1
            if i < len(argv):
                selected = []
                for p in argv[i].split(","):
                    p = p.strip().lower()
                    p = PLATFORM_ALIASES.get(p, p)
                    if p in PLATFORMS:
                        selected.append(p)
                if selected:
                    args["platforms"] = selected
        elif a in ("--export", "-e"):
            i += 1
            if i < len(argv):
                args["export"] = argv[i]
        elif a in ("--verbose", "-v"):
            args["verbose"] = True
        elif a in ("--enrich", "-E"):
            args["enrich"] = True
        elif a in ("--version", "-V"):
            print(f"NameScout v{__version__}")
            sys.exit(0)
        elif a in ("--help", "-h"):
            print_help()
            sys.exit(0)
        elif not a.startswith("-"):
            positional.append(a)
        i += 1

    if args["mode"] == "username" and not args["username"]:
        print("Error: --username requires a value")
        sys.exit(1)

    if args["mode"] == "name" and positional:
        args["name"] = " ".join(positional)

    return args


def print_help():
    print(f"""
NameScout v{__version__} — Search people across social platforms

USAGE:
    python -m namescout "First Last"              Search by name
    python -m namescout --username handle         Search by exact username
    python -m namescout "First Last" -p ig,gh     Filter platforms
    python -m namescout "First Last" -e out.csv   Export to CSV

OPTIONS:
    -u, --username HANDLE    Search by exact username
    -p, --platform LIST      Comma-separated platforms (ig,tt,gh,yt,tw,pin,lt)
    -e, --export FILE         Export results to CSV
    -E, --enrich              Run email enrichment (slower)
    -v, --verbose             Show debug output
    -V, --version             Show version
    -h, --help                Show this help

PLATFORMS:
    instagram (ig)    TikTok (tt)      GitHub (gh)      YouTube (yt)
    Twitch (tw)       Pinterest (pin)   Linktree (lt)

EXAMPLES:
    python -m namescout "Elon Musk"
    python -m namescout --username elonmusk
    python -m namescout "Ahmad Vahidi" -p ig,gh,yt
    python -m namescout "John Doe" -e results.csv
""")


def main():
    args = parse_args(sys.argv)

    if args["mode"] == "username" and args["username"]:
        results = search_by_username(args["username"], args["platforms"], args["verbose"])
    elif args["mode"] == "name" and args["name"]:
        results = search_by_name(args["name"], args["platforms"], args["verbose"])
    else:
        print("Error: Provide a name or use --username")
        print("Try: python -m namescout --help")
        sys.exit(1)

    if args["enrich"] and results:
        print("\n  [Enrichment] Verifying emails...")
        from namescout.scrapers.enrichment import LeadEnricher
        hunter_key = os.environ.get("HUNTER_API_KEY", "").strip() or None
        enricher = LeadEnricher(hunter_api_key=hunter_key)
        for p, profile in results.items():
            enriched = enricher.enrich_lead(profile)
            if enriched.get("email") and not profile.get("email"):
                results[p] = enriched
                print(f"  ✅ {PLATFORMS[p]['label']} — found email: {enriched['email']}")

    if args["export"] and results:
        export_csv(results, args.get("name") or args.get("username", "results"), args["export"])

    return results


if __name__ == "__main__":
    main()
