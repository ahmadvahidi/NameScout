# NameScout 🔍

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://opensource.org/licenses/MIT)

> **Search people across social platforms by name or username.**  
> Give it a name, it finds their profiles on Instagram, TikTok, GitHub, YouTube, Twitch, Pinterest, and Linktree — all in parallel.

Built on top of [Scout](https://github.com/kiryano/Scout) by [kiryano](https://github.com/kiryano).

---

## What It Does

NameScout takes a person's **full name** (or exact username) and searches across 7+ platforms simultaneously:

- **By name** — generates likely username variants (`firstlast`, `first_last`, `first.last`, etc.) and tries them all, plus uses search APIs for GitHub, YouTube, and Twitch
- **By username** — searches that exact handle across all platforms in parallel
- **Export** — saves results to CSV
- **Enrichment** — verifies emails via SMTP (optional)

---

## Install

```bash
git clone https://github.com/ahmadvahidi/NameScout.git
cd NameScout
pip install -r requirements.txt
cp .env.example .env
```

Or install as a package:

```bash
pip install -e .
```

---

## Usage

### Search by name

```bash
python -m namescout "Elon Musk"
```

Generates username variants (`elonmusk`, `elon_musk`, `elon.musk`, ...) and searches all platforms.

### Search by exact username

```bash
python -m namescout --username elonmusk
```

Searches `@elonmusk` on all platforms in parallel.

### Filter platforms

```bash
python -m namescout "Ahmad Vahidi" --platform instagram,github,youtube
```

Aliases: `ig`, `tt`, `gh`, `yt`, `tw`, `pin`, `lt`

### Export to CSV

```bash
python -m namescout "John Doe" --export results.csv
```

### With email enrichment

```bash
python -m namescout "Jane Smith" --enrich
```

Verifies found emails via SMTP and scores confidence.

### Verbose mode

```bash
python -m namescout "Mark Zuckerberg" --verbose
```

---

## Supported Platforms

| Platform  | Search by Name | Search by Username | Auth Required |
|-----------|:---:|:---:|:---:|
| Instagram | ✅ (variants) | ✅ | None |
| TikTok    | ✅ (variants) | ✅ | None |
| GitHub    | ✅ (API search) | ✅ | None (60 req/h) |
| YouTube   | ✅ (search scrape) | ✅ | None |
| Twitch    | ✅ (search scrape) | ✅ | None |
| Pinterest | ✅ (variants) | ✅ | None |
| Linktree  | ✅ (variants) | ✅ | None |
| LinkedIn  | ❌ | ✅ | Cookie required |

---

## How It Works

### Name Search (2 phases)

**Phase 1 — Search APIs:**  
GitHub, YouTube, and Twitch are searched by the person's full name using their native search. Top results are scraped for profile details.

**Phase 2 — Username Variants:**  
For Instagram, TikTok, Pinterest, and Linktree, NameScout generates 15+ username variants from the name and tries each one. The first match with meaningful data is kept.

### Username Search

All 7 platforms are queried in parallel with the exact username. Results appear as they come in.

---

## Configuration (.env)

```env
# LinkedIn cookie (for LinkedIn scraping)
# LINKEDIN_COOKIE=your_li_at_cookie_value

# Hunter.io API key (optional, for email enrichment)
# HUNTER_API_KEY=your_hunter_api_key

# Proxy (optional)
# SCOUT_PROXY=http://user:pass@host:port
# SCOUT_FREE_PROXY=true
```

---

## Example Output

```
============================================================
  NameScout v1.0.0 — Name: "Ahmad Vahidi"
  Trying 14 username variants + search APIs
  Platforms: instagram, tiktok, github, youtube, twitch, pinterest, linktree
============================================================

  [Phase 1] Searching by name...

  GitHub search: no results
  YouTube search: found 5 channels
    → @AhmadVahidi-f8h
    → @ahmadvahidi5025
  Twitch search: no results

  [Phase 2] Trying username variants...

============================================================
  RESULTS for "Ahmad Vahidi"
============================================================

  ✅ Instagram
      Name: Ahmad Vahidi
      @ahmad_vahidi
      Followers: 135

  ✅ TikTok
      Name: Ahmad Vahidi
      @ahmad.vahidi
      Followers: 59

  ✅ Pinterest
      Name: Ahmad Vahidi
      @ahmad_vahidi

============================================================
  Found 3 profile(s) across all platforms.
============================================================
```

---

## Limitations

- **Instagram/TikTok** may require retries or serve CAPTCHAs depending on region/IP
- **GitHub API** is limited to 60 requests/hour without a token
- **YouTube/Twitch search** uses page scraping — may break if they change their HTML
- **LinkedIn** requires a session cookie and is not included in name search
- **Free proxies** are unreliable; use without proxy for best results

---

## Credits

- **Scrapers** adapted from [Scout](https://github.com/kiryano/Scout) by [kiryano](https://github.com/kiryano)
- **NameScout** by [Ahmad Vahidi](https://github.com/ahmadvahidi)

---

## License

MIT — see [LICENSE](LICENSE)
