#!/usr/bin/env python3
"""
Mini Web Scraper API (Flask)

- Accepts a website URL
- Respects robots.txt
- Scrapes title, meta description, headings, links, images
- Detects social media links
- Returns structured JSON

Production-friendly:
- Timeouts, error handling, small dependency set
- Works behind Gunicorn on Render or locally with `python app.py`
"""
from __future__ import annotations

import logging
import re
from typing import Dict, List, Any, Optional
from urllib.parse import urlparse, urljoin

import requests
from bs4 import BeautifulSoup
from flask import Flask, request, jsonify
from urllib.robotparser import RobotFileParser


# --- App setup ---
app = Flask(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s :: %(message)s",
)
logger = logging.getLogger("mini-scraper")

# Identify yourself politely. (Feel free to change the contact string.)
USER_AGENT = "MiniScraperBot/1.0 (+https://example.com/bot-contact)"
DEFAULT_TIMEOUT = 15  # seconds


def ensure_url(url: str) -> str:
    """
    Normalize a URL to include a scheme. Default to HTTPS if missing.
    """
    url = url.strip()
    parsed = urlparse(url)
    if not parsed.scheme:
        url = "https://" + url  # prefer https by default
    return url


def robots_url_for(url: str) -> str:
    p = urlparse(url)
    scheme = p.scheme or "https"
    netloc = p.netloc
    return f"{scheme}://{netloc}/robots.txt"


def get_robot_parser(robots_url: str) -> RobotFileParser:
    """
    Fetch and parse robots.txt with a short timeout.
    If robots.txt is missing/unreachable, default to 'allow all'.
    """
    rp = RobotFileParser()
    rp.set_url(robots_url)
    try:
        headers = {"User-Agent": USER_AGENT}
        resp = requests.get(robots_url, headers=headers, timeout=DEFAULT_TIMEOUT)
        if resp.status_code == 200 and resp.text:
            rp.parse(resp.text.splitlines())
        else:
            # Empty parse => allow all
            rp.parse([])
    except requests.RequestException:
        rp.parse([])  # allow all on network failure
    return rp


def extract_meta_description(soup: BeautifulSoup) -> Optional[str]:
    """
    Try common ways to get a 'meta description'. Fallback to og:description / twitter:description.
    """
    # name="description" (case-insensitive)
    for tag in soup.find_all("meta"):
        name = (tag.get("name") or "").strip().lower()
        if name == "description":
            content = (tag.get("content") or "").strip()
            if content:
                return content

    # property="og:description"
    og = soup.find("meta", attrs={"property": "og:description"})
    if og and og.get("content"):
        return og.get("content").strip()

    # name="twitter:description"
    tw = soup.find("meta", attrs={"name": "twitter:description"})
    if tw and tw.get("content"):
        return tw.get("content").strip()

    return None


def extract_headings(soup: BeautifulSoup) -> List[Dict[str, str]]:
    results: List[Dict[str, str]] = []
    for tag in soup.find_all(re.compile("^h[1-6]$", re.I)):
        text = tag.get_text(" ", strip=True)
        level = tag.name.lower()
        if text:
            results.append({"level": level, "text": text})
    return results


def extract_links(soup: BeautifulSoup, base_url: str) -> List[Dict[str, str]]:
    links: List[Dict[str, str]] = []
    for a in soup.find_all("a", href=True):
        href_raw = (a.get("href") or "").strip()
        if not href_raw:
            continue

        # Ignore pure JS links
        if href_raw.lower().startswith("javascript:"):
            continue

        href = urljoin(base_url, href_raw)
        text = a.get_text(" ", strip=True)
        links.append({"text": text, "href": href})
    return links


def extract_images(soup: BeautifulSoup, base_url: str) -> List[Dict[str, str]]:
    imgs: List[Dict[str, str]] = []
    src_attrs = ["src", "data-src", "data-original", "data-lazy-src", "data-srcset"]
    for img in soup.find_all("img"):
        src_val = None
        for attr in src_attrs:
            if img.get(attr):
                src_val = img.get(attr)
                break
        if not src_val:
            continue

        # Handle srcset (take first URL if provided via data-srcset)
        if " " in src_val and "," in src_val and ("data-srcset" in img.attrs or "srcset" in img.attrs):
            # naive parse: take first candidate before comma
            first_candidate = src_val.split(",")[0].strip().split(" ")[0]
            src_val = first_candidate

        src = urljoin(base_url, (src_val or "").strip())
        alt = (img.get("alt") or "").strip()
        imgs.append({"src": src, "alt": alt})
    return imgs


SOCIAL_DOMAINS = {
    "facebook": ["facebook.com", "fb.com"],
    "instagram": ["instagram.com"],
    "twitter": ["twitter.com", "x.com"],
    "linkedin": ["linkedin.com"],
    "youtube": ["youtube.com", "youtu.be"],
    "pinterest": ["pinterest.com"],
    "tiktok": ["tiktok.com"],
    "threads": ["threads.net"],
}


def detect_social_links(links: List[Dict[str, str]]) -> Dict[str, List[str]]:
    social: Dict[str, List[str]] = {k: [] for k in SOCIAL_DOMAINS.keys()}
    for l in links:
        href = (l.get("href") or "").lower()
        for platform, domains in SOCIAL_DOMAINS.items():
            if any(d in href for d in domains):
                if href not in social[platform]:
                    social[platform].append(href)
    # Remove empty entries to keep JSON lean
    social = {k: v for k, v in social.items() if v}
    return social


def scrape_url(url: str) -> Dict[str, Any]:
    """
    Core scrape function: validates robots, fetches HTML, parses and extracts.
    """
    normalized_url = ensure_url(url)
    r_url = robots_url_for(normalized_url)
    rp = get_robot_parser(r_url)
    allowed = rp.can_fetch(USER_AGENT, normalized_url)

    robots_info = {
        "checked": True,
        "robots_url": r_url,
        "allowed": bool(allowed),
    }

    if not allowed:
        return {
            "url": normalized_url,
            "status": "blocked_by_robots",
            "robots": robots_info,
            "data": None,
            "message": "Scraping this path is disallowed by robots.txt.",
        }

    # Fetch the HTML
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        resp = requests.get(
            normalized_url,
            headers=headers,
            timeout=DEFAULT_TIMEOUT,
            allow_redirects=True,
        )
    except requests.RequestException as e:
        return {
            "url": normalized_url,
            "status": "fetch_error",
            "robots": robots_info,
            "data": None,
            "message": str(e),
        }

    content_type = resp.headers.get("content-type", "")
    html_text = resp.text or ""

    soup = BeautifulSoup(html_text, "html.parser")

    # Extract fields
    title = (soup.title.get_text(strip=True) if soup.title else None)
    meta_description = extract_meta_description(soup)
    headings = extract_headings(soup)
    links = extract_links(soup, resp.url)
    images = extract_images(soup, resp.url)
    social_links = detect_social_links(links)

    data = {
        "title": title,
        "meta_description": meta_description,
        "headings": headings,
        "links": links,
        "images": images,
        "social_links": social_links,
        "content_type": content_type,
    }

    return {
        "url": normalized_url,
        "final_url": resp.url,
        "status": "ok",
        "http_status": resp.status_code,
        "robots": robots_info,
        "data": data,
    }


@app.get("/healthz")
def healthz():
    return jsonify({"ok": True}), 200


@app.route("/scrape", methods=["GET", "POST"])
def scrape():
    """
    POST JSON: { "url": "<website>" }
    GET: /scrape?url=<website>
    """
    url = None
    if request.method == "POST":
        try:
            payload = request.get_json(silent=True) or {}
        except Exception:
            payload = {}
        url = (payload.get("url") or "").strip() if isinstance(payload, dict) else ""
    else:
        url = (request.args.get("url") or "").strip()

    if not url:
        return jsonify({"error": "Missing 'url'."}), 400

    try:
        result = scrape_url(url)
    except Exception as e:
        logger.exception("Unexpected error while scraping")
        return jsonify({
            "url": url,
            "status": "internal_error",
            "message": str(e),
        }), 500

    status = result.get("status")
    if status == "blocked_by_robots":
        return jsonify(result), 403
    elif status == "fetch_error":
        return jsonify(result), 502
    elif status == "ok":
        return jsonify(result), 200
    else:
        return jsonify(result), 200


if __name__ == "__main__":
    # Dev server (use Gunicorn for production)
    app.run(host="0.0.0.0", port=8000, debug=False)
