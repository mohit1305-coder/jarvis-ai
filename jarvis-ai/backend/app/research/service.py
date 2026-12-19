import html
import re
from pathlib import Path
from typing import List, Tuple
from urllib.parse import parse_qs, unquote, urlparse
import httpx
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.services.provider_store import resolve_provider_credentials
from app.services.llm_providers import generate_complete


async def _search_tavily(api_key: str, query: str, max_results: int) -> List[dict]:
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.post(
            "https://api.tavily.com/search",
            json={"api_key": api_key, "query": query, "max_results": max_results, "include_answer": False},
        )
        r.raise_for_status()
        results = []
        for item in r.json().get("results", [])[:max_results]:
            results.append(
                {
                    "title": item.get("title", ""),
                    "url": item.get("url", ""),
                    "snippet": item.get("content", "")[:400],
                    "source": "tavily",
                }
            )
        return results


async def _search_serper(api_key: str, query: str, max_results: int) -> List[dict]:
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
            json={"q": query, "num": max_results},
        )
        r.raise_for_status()
        results = []
        for item in r.json().get("organic", [])[:max_results]:
            results.append(
                {
                    "title": item.get("title", ""),
                    "url": item.get("link", ""),
                    "snippet": item.get("snippet", "")[:400],
                    "source": "serper",
                }
            )
        return results


def _unwrap_ddg_url(href: str) -> str:
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        qs = parse_qs(parsed.query)
        if qs.get("uddg"):
            return unquote(qs["uddg"][0])
    return href


async def _search_duckduckgo(query: str, max_results: int) -> List[dict]:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    }
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        r = await client.post("https://html.duckduckgo.com/html/", data={"q": query}, headers=headers)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        results = []
        for block in soup.select(".result")[: max_results * 2]:
            link_el = block.select_one("a.result__a")
            snip_el = block.select_one(".result__snippet")
            if not link_el:
                continue
            url = _unwrap_ddg_url(link_el.get("href", ""))
            if not url.startswith("http"):
                continue
            results.append(
                {
                    "title": link_el.get_text(" ", strip=True),
                    "url": url,
                    "snippet": html.unescape(snip_el.get_text(" ", strip=True))[:400] if snip_el else "",
                    "source": "duckduckgo",
                }
            )
            if len(results) >= max_results:
                break
        return results


async def web_search(db: Session, user_id: str, query: str, max_results: int = 6) -> Tuple[List[dict], str]:
    tavily = resolve_provider_credentials(db, user_id, "tavily")
    if tavily.get("api_key"):
        try:
            return await _search_tavily(tavily["api_key"], query, max_results), "tavily"
        except Exception:
            pass
    serper = resolve_provider_credentials(db, user_id, "serper")
    if serper.get("api_key"):
        try:
            return await _search_serper(serper["api_key"], query, max_results), "serper"
        except Exception:
            pass
    try:
        return await _search_duckduckgo(query, max_results), "duckduckgo"
    except Exception as exc:
        raise RuntimeError(f"Web search failed: {exc}. Configure Tavily or Serper in Settings for reliable search.")


async def fetch_webpage_text(url: str, max_chars: int = 6000) -> dict:
    if not url.startswith(("http://", "https://")):
        raise ValueError("Only http/https URLs are permitted.")
    headers = {"User-Agent": "Mozilla/5.0 (compatible; JarvisAI/1.0)"}
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        r = await client.get(url, headers=headers)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        for tag in soup(["script", "style", "noscript", "nav", "footer", "header"]):
            tag.decompose()
        title = soup.title.get_text(strip=True) if soup.title else url
        text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
        return {"url": url, "title": title, "content": text[:max_chars]}


async def run_deep_research(
    db: Session,
    user_id: str,
    query: str,
    mode: str = "deep",
    provider: str = "",
    model: str = "",
) -> dict:
    subtasks = [query]
    if mode == "deep":
        plan_resp = await generate_complete(
            db,
            user_id,
            provider or None,
            model or None,
            [
                {
                    "role": "system",
                    "content": "Break the user's research question into 3 concise web search queries. Return ONLY 3 lines, one query per line, no numbering.",
                },
                {"role": "user", "content": query},
            ],
            temperature=0.3,
        )
        if plan_resp["content"]:
            lines = [re.sub(r"^[\d\-\.\)\*\s]+", "", ln).strip() for ln in plan_resp["content"].splitlines()]
            parsed = [ln for ln in lines if len(ln) > 6][:3]
            if parsed:
                subtasks = parsed

    seen_urls = set()
    sources: List[dict] = []
    used_engine = "duckduckgo"
    for sq in subtasks:
        hits, engine = await web_search(db, user_id, sq, max_results=4)
        used_engine = engine
        for h in hits:
            if h["url"] not in seen_urls:
                seen_urls.add(h["url"])
                h["index"] = len(sources) + 1
                h["subtask"] = sq
                sources.append(h)

    source_block = "\n\n".join(
        f"[{s['index']}] {s['title']}\nURL: {s['url']}\nSnippet: {s['snippet']}" for s in sources[:12]
    )
    synthesis_messages = [
        {
            "role": "system",
            "content": (
                "You are JARVIS Deep Research Analyst. Produce a structured Markdown research report with:\n"
                "1. Executive Summary\n2. Key Findings (with inline citations like [1], [2])\n"
                "3. Source Comparison & Nuances\n4. Open Questions / Limitations\n"
                "Only cite the provided sources. Never invent URLs or facts."
            ),
        },
        {
            "role": "user",
            "content": f"Research Question: {query}\n\nSearch Subtasks: {', '.join(subtasks)}\n\nSources:\n{source_block}",
        },
    ]
    report_resp = await generate_complete(db, user_id, provider or None, model or None, synthesis_messages, temperature=0.3)
    report_md = report_resp["content"] or (
        f"## Research Sources for: {query}\n\n"
        + (report_resp["error"] and f"> Note: LLM synthesis unavailable ({report_resp['error']}). Showing verified search results.\n\n" or "")
        + "\n".join(f"- **[{s['index']}] [{s['title']}]({s['url']})** — {s['snippet']}" for s in sources)
    )
    return {
        "query": query,
        "mode": mode,
        "search_engine": used_engine,
        "subtasks": subtasks,
        "sources": sources,
        "report_markdown": report_md,
        "provider": report_resp["provider"],
        "model": report_resp["model"],
    }


def export_report_to_pdf(title: str, markdown_text: str, sources: List[dict], report_id: str) -> Path:
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    out_path = get_settings().reports_dir / f"research_{report_id}.pdf"
    doc = SimpleDocTemplate(str(out_path), pagesize=letter, leftMargin=48, rightMargin=48, topMargin=48, bottomMargin=48)
    styles = getSampleStyleSheet()
    story = [
        Paragraph(html.escape(f"JARVIS AI Research Report: {title}"), styles["Title"]),
        Spacer(1, 14),
    ]
    for raw_line in markdown_text.splitlines():
        line = raw_line.strip()
        if not line:
            story.append(Spacer(1, 6))
            continue
        safe = html.escape(re.sub(r"\*\*(.*?)\*\*", r"\1", line))
        if line.startswith("# "):
            story.append(Paragraph(safe[2:].strip(), styles["Heading1"]))
        elif line.startswith("## "):
            story.append(Paragraph(safe[3:].strip(), styles["Heading2"]))
        elif line.startswith("### "):
            story.append(Paragraph(safe[4:].strip(), styles["Heading3"]))
        else:
            story.append(Paragraph(safe, styles["BodyText"]))
    if sources:
        story.append(Spacer(1, 14))
        story.append(Paragraph("Sources", styles["Heading2"]))
        for s in sources:
            story.append(
                Paragraph(
                    html.escape(f"[{s.get('index', '?')}] {s.get('title', '')} — {s.get('url', '')}"),
                    styles["BodyText"],
                )
            )
    doc.build(story)
    return out_path
