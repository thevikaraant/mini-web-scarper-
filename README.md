# Mini Web Scraper API (Flask)

A tiny, production-friendly web scraping API that:
- Accepts a URL
- **Respects `robots.txt`** (will not fetch disallowed paths)
- Extracts **title**, **meta description**, **all headings (h1–h6)**, **all links (text + href)**, **all images (src + alt)**
- Detects **social media links** (Facebook, Instagram, Twitter/X, LinkedIn, YouTube, etc.)
- Returns a clean **JSON** response

> ⚠️ This scraper only fetches the single page you provide. It does **not** crawl additional pages or fetch linked assets.

---

## Quickstart (Local)

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Dev server
python app.py
# -> listens on http://0.0.0.0:8000
```

### Test it

**GET**
```bash
curl "http://localhost:8000/scrape?url=https://example.com"
```

**POST**
```bash
curl -X POST "http://localhost:8000/scrape" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com"}'
```

---

## JSON Response Shape

```json
{
  "url": "https://example.com",
  "final_url": "https://www.example.com/",
  "status": "ok",
  "http_status": 200,
  "robots": {
    "checked": true,
    "robots_url": "https://example.com/robots.txt",
    "allowed": true
  },
  "data": {
    "title": "Example Domain",
    "meta_description": "…",
    "headings": [{"level":"h1","text":"…"}],
    "links": [{"text":"More info","href":"https://…"}],
    "images": [{"src":"https://…/logo.png","alt":"Logo"}],
    "social_links": {
      "instagram": ["https://instagram.com/…"],
      "twitter": ["https://x.com/…"]
    },
    "content_type": "text/html; charset=utf-8"
  }
}
```

---

## Production Tips

- Use **Gunicorn** (already in `requirements.txt`):
  ```bash
  gunicorn app:app --bind 0.0.0.0:8000 --workers 2 --timeout 60
  ```
- Set a reverse proxy (Render/NGINX) in front if needed.
- Keep timeouts conservative. This app uses a 15s request timeout by default.

---

## Deploy on Render

1. Push this project to a Git repo.
2. On **Render**, create a **New Web Service** → connect your repo.
3. **Environment**: `Python 3.11+`
4. **Build Command**: `pip install -r requirements.txt`
5. **Start Command**: `gunicorn app:app --bind 0.0.0.0:8000 --workers 2 --timeout 60`
6. Expose port **8000**.

That’s it. Your API will be available at:
```
https://<your-service>.onrender.com/scrape?url=https://example.com
```

---

## Design Notes

- **Robots compliance**: We fetch and parse `robots.txt` using Python’s `RobotFileParser` and only fetch the URL if `can_fetch()` returns `True` for the user-agent (`MiniScraperBot/1.0`).
- **Single-request scrape**: We only request the page you pass in. No crawling, no extra resource fetches. This keeps it polite and fast.
- **Parser**: `BeautifulSoup` with the built-in `html.parser` to avoid C dependencies.
- **Social links**: Detected via domain matching (facebook.com, instagram.com, x.com/twitter.com, linkedin.com, youtube.com/youtu.be, pinterest.com, tiktok.com, threads.net).

---

## Endpoint Summary

- `GET /healthz` → health check
- `GET|POST /scrape` → scrape a single URL
  - GET query: `url`
  - POST JSON: `{ "url": "<website>" }`

---

## License

MIT — use freely and responsibly. Please honor target sites' Terms of Service and robots directives.
