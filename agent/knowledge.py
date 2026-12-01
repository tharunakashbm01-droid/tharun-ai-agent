"""Local news and knowledge library built from public, source-backed feeds.

The agent does not become sentient or learn "everything". It collects public
articles and encyclopedia summaries, stores them locally, and retrieves them as
untrusted evidence to ground research and chat answers.
"""
from __future__ import annotations

import hashlib
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote, urlparse

import requests

from . import db
from .config import Config
from .safety import sanitize_source, strip_invisible

WIKIPEDIA_TOPICS = (
    "Technology", "Science", "History", "Geography", "Medicine", "Economics",
    "Space", "Artificial intelligence", "Climate change", "Renewable energy",
)

_TOPIC_LABELS = {
    "WORLD": "World", "TECHNOLOGY": "Technology", "SCIENCE": "Science",
    "BUSINESS": "Business", "HEALTH": "Health", "ENVIRONMENT": "Environment",
    "SPORTS": "Sports", "ENTERTAINMENT": "Entertainment",
}


def _child_text(node: Any, tag: str) -> str:
    for child in node:
        if child.tag.split("}")[-1].lower() == tag.lower():
            return "".join(child.itertext()).strip()
    return ""


def _child_link(node: Any) -> str:
    for child in node:
        if child.tag.split("}")[-1].lower() == "link":
            href = (child.attrib.get("href") or "").strip()
            return href or "".join(child.itertext()).strip()
    return ""


def _feed_topic(url: str) -> str:
    match = re.search(r"/topic/([A-Za-z]+)", url)
    if match:
        return _TOPIC_LABELS.get(match.group(1).upper(), match.group(1).title())
    host = urlparse(url).netloc.lower()
    return host.split(".")[-2].title() if "." in host else (host.title() or "General")


def clean_item(raw: dict[str, str], source: str, topic: str) -> dict[str, str] | None:
    """Sanitize external text and drop items that cannot be used as evidence."""
    title = strip_invisible(raw.get("title") or "")[:200] or "Untitled"
    url = strip_invisible(raw.get("url") or "").strip()[:500]
    text = strip_invisible(raw.get("content") or raw.get("summary") or "")
    clean = sanitize_source(title, url, text)
    if not clean:
        return None
    published = strip_invisible(raw.get("published") or "")[:50]
    return {
        "id": hashlib.sha1(url.encode("utf-8")).hexdigest()[:16],
        "title": clean["title"],
        "url": clean["url"],
        "source": source[:100],
        "topic": topic[:100],
        "published": published,
        "summary": clean["content"][:300],
        "content": clean["content"],
    }


def parse_feed(xml_text: str, source: str, topic: str, limit: int = 8) -> list[dict[str, str]]:
    """Parse RSS 2.0 or Atom XML into sanitized knowledge items."""
    import xml.etree.ElementTree as ET

    try:
        root = ET.fromstring(xml_text or "")
    except Exception:
        return []
    nodes = root.findall(".//item")
    if not nodes:
        nodes = [n for n in root.iter() if n.tag.split("}")[-1].lower() == "entry"]
    items: list[dict[str, str]] = []
    for node in nodes[:limit]:
        title = _child_text(node, "title")
        url = _child_link(node)
        summary = (
            _child_text(node, "description")
            or _child_text(node, "summary")
            or _child_text(node, "content")
        )
        published = (
            _child_text(node, "pubDate")
            or _child_text(node, "published")
            or _child_text(node, "updated")
        )
        clean = clean_item(
            {"title": title, "url": url, "summary": summary, "published": published},
            source, topic,
        )
        if clean:
            items.append(clean)
    return items


def fetch_feed(url: str, source: str, topic: str, timeout: int = 8) -> list[dict[str, str]]:
    resp = requests.get(
        url, headers={"User-Agent": "THARUN AI local research agent/1.0"}, timeout=timeout
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"HTTP {resp.status_code}")
    return parse_feed(resp.text, source, topic)


def fetch_wikipedia(topic: str, timeout: int = 8) -> list[dict[str, str]]:
    url = (
        "https://en.wikipedia.org/api/rest_v1/page/summary/"
        + quote(topic.replace(" ", "_"), safe="")
    )
    resp = requests.get(
        url, headers={"User-Agent": "THARUN AI local research agent/1.0"}, timeout=timeout
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"HTTP {resp.status_code}")
    payload = resp.json()
    page_url = (
        payload.get("content_urls", {}).get("desktop", {}).get("page")
        or payload.get("canonicalurl") or url
    )
    clean = clean_item(
        {
            "title": payload.get("title") or topic,
            "url": page_url,
            "content": payload.get("extract") or "",
            "published": "encyclopedia",
        },
        "Wikipedia", "Knowledge",
    )
    return [clean] if clean else []


def refresh(config: Config, force: bool = False) -> dict[str, Any]:
    """Fetch configured feeds concurrently and store sanitized items."""
    last_raw = db.get_knowledge_meta(config.db_path, "knowledge_last_refresh")
    if not force and last_raw:
        try:
            last = datetime.strptime(last_raw, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
            age_hours = (datetime.now(timezone.utc) - last).total_seconds() / 3600
            if age_hours < config.knowledge_refresh_hours:
                return {
                    "skipped": True, "added": 0, "failed": 0,
                    "total": db.get_knowledge_meta(config.db_path, "knowledge_count", "0"),
                    "last_refresh": last_raw,
                }
        except ValueError:
            pass

    jobs: list[tuple[Any, ...]] = []
    for url in config.knowledge_feeds:
        jobs.append((fetch_feed, (url, "Google News", _feed_topic(url))))
    for topic in WIKIPEDIA_TOPICS:
        jobs.append((fetch_wikipedia, (topic,)))

    added = 0
    failed = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(fn, *args) for fn, args in jobs]
        for future in as_completed(futures):
            try:
                for item in future.result():
                    db.upsert_knowledge(config.db_path, item)
                    added += 1
            except Exception:
                failed += 1

    db.prune_knowledge(config.db_path, config.knowledge_max_items)
    ts = db.now()
    count = db.get_knowledge_meta(config.db_path, "knowledge_count", "0")
    with db.connection(config.db_path) as conn:
        total = str(conn.execute("SELECT COUNT(*) FROM knowledge").fetchone()[0])
    db.set_knowledge_meta(config.db_path, "knowledge_last_refresh", ts)
    db.set_knowledge_meta(config.db_path, "knowledge_count", total)
    return {
        "skipped": False, "added": added, "failed": failed,
        "total": total, "last_refresh": ts, "previous_count": count,
    }


def refresh_if_stale(config: Config) -> dict[str, Any]:
    if not config.knowledge_auto_refresh:
        return {"skipped": True, "reason": "disabled", "added": 0, "failed": 0}
    return refresh(config, force=False)


def context_block(items: list[dict[str, Any]]) -> str:
    lines = []
    for i, item in enumerate(items, 1):
        lines.append(
            f"[K{i}] title: {item.get('title', '')}\n"
            f"url: {item.get('url', '')}\n"
            f"text: {item.get('summary') or item.get('content', '')}"
        )
    return "\n\n".join(lines)


def context_for_query(config: Config, query: str, limit: int = 4) -> str:
    return context_block(db.search_knowledge(config.db_path, query, limit=limit))


def topics(config: Config) -> list[str]:
    with db.connection(config.db_path) as conn:
        rows = conn.execute("SELECT DISTINCT topic FROM knowledge ORDER BY topic").fetchall()
    return ["All"] + [r["topic"] for r in rows]
