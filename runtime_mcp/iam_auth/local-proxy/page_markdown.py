"""HTML → Markdown, copied from agent-skills/application/web_fetch_tools.py."""
from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup, NavigableString, Tag

_DROP_TAGS = ("script", "style", "noscript", "template", "svg", "iframe")
_PERIPHERAL_TAGS = ("header", "footer", "nav", "aside", "form")


def _soup(html: str) -> BeautifulSoup:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(list(_DROP_TAGS)):
        tag.decompose()
    return soup


# ------------------------------------------------------------ markdown conv ---
def _cell_text(cell: Tag) -> str:
    return re.sub(r"\s+", " ", cell.get_text(" ", strip=True)).replace("|", "\\|")


def _table_md(table: Tag) -> str:
    rows = table.find_all("tr")
    if not rows:
        return ""
    grid = [[_cell_text(c) for c in r.find_all(["th", "td"])] for r in rows]
    grid = [r for r in grid if r]
    if not grid:
        return ""
    width = max(len(r) for r in grid)
    grid = [r + [""] * (width - len(r)) for r in grid]
    out = ["| " + " | ".join(grid[0]) + " |", "|" + "|".join(["---"] * width) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in grid[1:]]
    return "\n" + "\n".join(out) + "\n"


def _inline(node, base_url: str) -> str:
    if isinstance(node, NavigableString):
        return re.sub(r"\s+", " ", str(node))
    if not isinstance(node, Tag):
        return ""
    name = node.name
    inner = "".join(_inline(c, base_url) for c in node.children)
    if name in ("strong", "b"):
        return f"**{inner.strip()}**" if inner.strip() else ""
    if name in ("em", "i"):
        return f"*{inner.strip()}*" if inner.strip() else ""
    if name == "code":
        return f"`{inner.strip()}`" if inner.strip() else ""
    if name == "br":
        return "\n"
    if name == "a":
        href = (node.get("href") or "").strip()
        text = inner.strip()
        if href and text and not href.startswith(("javascript:", "#")):
            return f"[{text}]({urljoin(base_url, href)})"
        return text
    if name == "img":
        src = (node.get("src") or "").strip()
        alt = (node.get("alt") or "").strip()
        return f"![{alt}]({urljoin(base_url, src)})" if src else ""
    return inner


def _block(node, base_url: str, depth: int = 0) -> str:
    if isinstance(node, NavigableString):
        text = re.sub(r"\s+", " ", str(node)).strip()
        return text + "\n\n" if text else ""
    if not isinstance(node, Tag):
        return ""
    name = node.name
    if name in ("h1", "h2", "h3", "h4", "h5", "h6"):
        text = _inline(node, base_url).strip()
        return f"{'#' * int(name[1])} {text}\n\n" if text else ""
    if name == "p":
        text = _inline(node, base_url).strip()
        return text + "\n\n" if text else ""
    if name in ("ul", "ol"):
        lines = []
        for i, li in enumerate(node.find_all("li", recursive=False), 1):
            marker = f"{i}." if name == "ol" else "-"
            sub = "".join(
                _block(c, base_url, depth + 1) for c in li.children if isinstance(c, Tag) and c.name in ("ul", "ol")
            )
            own = "".join(
                _inline(c, base_url)
                for c in li.children
                if not (isinstance(c, Tag) and c.name in ("ul", "ol"))
            ).strip()
            lines.append("  " * depth + f"{marker} {own}")
            if sub.strip():
                lines.append(sub.rstrip("\n"))
        return "\n".join(lines) + "\n\n" if lines else ""
    if name == "pre":
        return f"```\n{node.get_text()}\n```\n\n"
    if name == "blockquote":
        inner = "".join(_block(c, base_url, depth) for c in node.children).strip()
        return "\n".join("> " + ln for ln in inner.splitlines()) + "\n\n" if inner else ""
    if name == "table":
        return _table_md(node)
    if name == "dl":
        out = []
        for item in node.find_all(["dt", "dd"], recursive=False):
            text = item.get_text(" ", strip=True)
            if not text:
                continue
            out.append(f"**{text}:**" if item.name == "dt" else f" {text}")
        return "\n\n" + "".join(
            s + ("\n" if not s.startswith("**") else "") for s in out
        ) + "\n\n"
    if name == "hr":
        return "---\n\n"
    if name == "title":
        return ""
    parts = "".join(_block(c, base_url, depth) for c in node.children)
    return parts


def to_markdown(html: str, base_url: str, *, main_only: bool) -> str:
    soup = _soup(html)
    title = soup.title.get_text(strip=True) if soup.title else ""
    if main_only:
        for tag in soup(list(_PERIPHERAL_TAGS)):
            tag.decompose()
        root = soup.find("main") or soup.find("article") or soup.body or soup
    else:
        root = soup.body or soup
    md = _block(root, base_url)
    md = re.sub(r"\n{3,}", "\n\n", md).strip()
    return f"# {title}\n\n{md}".strip() if title and not md.startswith("# ") else md


