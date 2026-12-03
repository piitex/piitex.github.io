#!/usr/bin/env python3
"""
Turns the RenGL engine's Markdown documentation into the static pages in docs/.

    python tools/build_docs.py v0.2.0                      # a tag, branch or commit of the engine
    python tools/build_docs.py v0.2.0 --source ../RenGL    # where the engine's repository is

The files are read from git at that ref, so work that is only in the engine's working copy is never
published. Everything in docs/ is generated: change the Markdown in the engine, then run this again.

Needs markdown-it-py (pip install markdown-it-py).
"""
import argparse
import html
import json
import posixpath
import re
import shutil
import subprocess
import sys
from pathlib import Path

from markdown_it import MarkdownIt

SITE = Path(__file__).resolve().parent.parent
OUT = SITE / "docs"
GITHUB = "https://github.com/piitex/RenGL"
INDEX_FILE = "search-index.js"

md = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])


def git(source, *args):
    result = subprocess.run(["git", "-C", str(source), *args], capture_output=True)
    if result.returncode:
        sys.exit(result.stderr.decode("utf-8", "replace").strip())
    return result.stdout


def esc(text):
    return html.escape(text, quote=True)


def out_name(path):
    """'core/engine.md' -> 'core/engine.html', and a folder's README.md becomes its index.html."""
    folder, name = posixpath.split(path)
    name = "index.html" if name == "README.md" else name[:-3] + ".html"
    return posixpath.join(folder, name)


def slugify(text, used):
    """The same anchors GitHub makes, so links written for GitHub keep working."""
    base = re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")
    slug, n = base, 0
    while slug in used:
        n += 1
        slug = f"{base}-{n}"
    used.add(slug)
    return slug


def plain(inline):
    """The visible text of an inline token."""
    parts = []
    for child in inline.children or []:
        if child.type in ("text", "code_inline"):
            parts.append(child.content)
        elif child.type in ("softbreak", "hardbreak"):
            parts.append(" ")
    return "".join(parts)


# ---------------------------------------------------------------- Navigation

LINK = re.compile(r"\[((?:[^\[\]]|\[[^\]]*\])+)\]\(([^)\s]+)\)")


def build_nav(pages):
    """
    The sidebar follows the table in docs/README.md: a bold row starts a section, a row whose first cell
    has links adds pages, and a row whose first cell is a plain word ("Controls") is a group of pages.
    A page the table doesn't mention is added to its folder's section, so nothing goes missing.
    """
    sections = [{"title": "Introduction", "folder": "", "groups": [{"title": None, "items": [("Overview", "README.md")]}]}]
    seen = {"README.md"}

    def add(group, label, target):
        if target in pages and target not in seen:
            seen.add(target)
            group["items"].append((label.replace("`", ""), target))

    for line in pages["README.md"].splitlines():
        if not line.startswith("|") or set(line) <= set("|-: "):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        first, rest = cells[0], "|".join(cells[1:])
        links = LINK.findall(first)
        if first.startswith("**") and links:
            label, target = links[0]
            section = {"title": label, "folder": posixpath.dirname(target), "groups": [{"title": None, "items": []}]}
            sections.append(section)
            if not target.endswith("README.md"):
                label = re.search(r"^# (.+)$", pages[target], re.M).group(1)
            add(section["groups"][0], "Overview" if target.endswith("README.md") else label, target)
        elif links:
            for label, target in links:
                add(sections[-1]["groups"][-1], label, target)
        elif LINK.search(rest) and first != "Section":
            group = {"title": first, "items": []}
            sections[-1]["groups"].append(group)
            for label, target in LINK.findall(rest):
                add(group, label, target)

    for path in sorted(pages):
        if path in seen:
            continue
        folder = posixpath.dirname(path)
        section = next((s for s in sections if s["folder"] == folder), sections[0])
        title = re.search(r"^# (.+)$", pages[path], re.M)
        add(section["groups"][-1], title.group(1) if title else path, path)
    return sections


def sidebar(sections, current, rel):
    out = []
    for section in sections:
        here = any(t == current for g in section["groups"] for _, t in g["items"])
        opened = " open" if here or section["title"] == "Introduction" else ""
        out.append(f'<details class="nav-sec"{opened}><summary>{esc(section["title"])}</summary>')
        for group in section["groups"]:
            if not group["items"]:
                continue
            if group["title"]:
                out.append(f'<p class="nav-group">{esc(group["title"])}</p>')
            out.append("<ul>")
            for label, target in group["items"]:
                mark = ' aria-current="page"' if target == current else ""
                out.append(f'<li><a href="{rel(out_name(target))}"{mark}>{esc(label)}</a></li>')
            out.append("</ul>")
        out.append("</details>")
    return "".join(out)


# ---------------------------------------------------------------- Pages

class Builder:
    def __init__(self, pages, tracked, ref_label):
        self.pages = pages          # path under docs/ -> markdown
        self.tracked = tracked      # every file under docs/
        self.ref_label = ref_label  # the tag used in links to GitHub
        self.images = set()
        self.anchors = {}           # page -> set of ids
        self.wanted = []            # (from, to, anchor) to check at the end
        self.search = []

    def rewrite(self, page, url, rel):
        """A link as written in the Markdown -> (href, is it external)."""
        if re.match(r"^[a-z][a-z0-9+.-]*:", url):
            return url, True
        target, _, anchor = url.partition("#")
        if not target:
            self.wanted.append((page, page, anchor))
            return url, False
        path = posixpath.normpath(posixpath.join(posixpath.dirname(page), target))
        suffix = "#" + anchor if anchor else ""
        if path in self.pages:
            if anchor:
                self.wanted.append((page, path, anchor))
            return rel(out_name(path)) + suffix, False
        if path in self.tracked:
            self.images.add(path)
            return rel(path), False
        # Outside docs/: the file lives only in the repository
        repo_path = posixpath.normpath(posixpath.join("docs", path))
        return f"{GITHUB}/blob/{self.ref_label}/{repo_path}{suffix}", True

    def render(self, page, rel):
        source = self.pages[page]
        # The "Documentation › Section" line is replaced by the page's own breadcrumbs
        source = re.sub(r"^\[Documentation\]\([^)]*\).*\n", "", source, count=1, flags=re.M)
        tokens = md.parse(source)
        used, toc, chunks = set(), [], []
        title, heading = None, None

        for i, token in enumerate(tokens):
            if token.type == "heading_open":
                inline = tokens[i + 1]
                text = plain(inline)
                level = int(token.tag[1])
                anchor = slugify(text, used)
                token.attrSet("id", anchor)
                if level == 1 and title is None:
                    title = text
                    chunks.append(["", "", []])
                else:
                    if level in (2, 3):
                        toc.append((level, anchor, text))
                    heading = text
                    chunks.append([anchor, heading, []])
            elif token.type == "inline":
                if i and tokens[i - 1].type == "heading_open":
                    continue
                if chunks:
                    chunks[-1][2].append(plain(token))
            elif token.type == "fence" and chunks:
                chunks[-1][2].append(token.content)

            for child in token.children or []:
                for attr in ("href", "src"):
                    url = child.attrGet(attr)
                    if url is None:
                        continue
                    new, external = self.rewrite(page, url, rel)
                    child.attrSet(attr, new)
                    if external and attr == "href":
                        child.attrSet("target", "_blank")
                        child.attrSet("rel", "noopener")
                        child.attrSet("class", "ext")
                    if child.type == "image":
                        child.attrSet("loading", "lazy")

        self.anchors[page] = used
        return tokens, title or page, toc, chunks


def code_block(renderer, tokens, idx, options, env):
    token = tokens[idx]
    lang = (token.info.split() or [""])[0]
    env["code"] = env.get("code", 0) + 1
    cid = f"c{env['code']}"
    cls = f' class="language-{esc(lang)}"' if lang else ""
    return (f'<div class="code"><div class="code-bar"><span>{esc(lang or "text")}</span>'
            f'<button class="copy" type="button" data-copy="#{cid}">Copy</button></div>'
            f'<pre><code id="{cid}"{cls}>{esc(token.content.rstrip(chr(10)))}</code></pre></div>\n')


md.add_render_rule("fence", code_block)
md.add_render_rule("code_block", code_block)
md.add_render_rule("table_open", lambda *a: '<div class="table"><table>\n')
md.add_render_rule("table_close", lambda *a: "</table></div>\n")

PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title} – RenGL docs</title>
  <meta name="description" content="{description}">
  <meta name="theme-color" content="#0b0a16">
  <link rel="icon" href="{site}assets/favicon.svg" type="image/svg+xml">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Space+Grotesk:wght@500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="{site}css/style.css">
  <link rel="stylesheet" href="{site}css/docs.css">
</head>
<body class="docs" data-docs-root="{docs}">
  <script src="{site}js/layout.js" data-root="{site}"></script>
  <noscript><nav class="wrap noscript-nav"><a href="{site}index.html">Home</a><a href="{docs}index.html">Docs</a></nav></noscript>

  <div class="docs-bar">
    <button class="docs-menu" type="button" aria-expanded="false" aria-controls="docs-side">☰ Contents</button>
    <button class="search-open" type="button">Search docs</button>
  </div>

  <div class="docs-shell">
    <aside class="docs-side" id="docs-side">
      <button class="search-open" type="button"><span>Search docs</span><kbd>Ctrl K</kbd></button>
      <p class="docs-version">RenGL {version}</p>
      <nav aria-label="Documentation">{sidebar}</nav>
    </aside>

    <main class="docs-main">
      <nav class="crumbs" aria-label="Breadcrumb">{crumbs}</nav>
      {toc_inline}
      <article class="prose">
{body}
      </article>
      <nav class="pager" aria-label="Previous and next page">{pager}</nav>
      <p class="edit"><a href="{source_url}" target="_blank" rel="noopener">View this page on GitHub ↗</a></p>
    </main>

    <aside class="docs-toc">{toc}</aside>
  </div>

  <script src="{site}js/main.js"></script>
  <script src="{site}js/docs.js"></script>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ref", help="tag, branch or commit of the engine, for example v0.2.0")
    parser.add_argument("--source", default=str(SITE.parent / "RenGL"), help="the engine's repository")
    args = parser.parse_args()

    pom = git(args.source, "show", f"{args.ref}:pom.xml").decode("utf-8")
    version = re.search(r"<version>([^<]+)</version>", pom).group(1)
    tracked = set()
    for name in git(args.source, "ls-tree", "-r", "-z", "--name-only", args.ref, "docs").decode("utf-8").split("\0"):
        if name:
            tracked.add(name[len("docs/"):])
    pages = {p: git(args.source, "show", f"{args.ref}:docs/{p}").decode("utf-8").replace("\r\n", "\n")
             for p in sorted(tracked) if p.endswith(".md")}

    if OUT.exists():
        if not (OUT / INDEX_FILE).exists() and any(OUT.iterdir()):
            sys.exit(f"{OUT} has files this script did not make; not touching it.")
        shutil.rmtree(OUT)
    OUT.mkdir()

    ref_label = f"v{version}"
    builder = Builder(pages, tracked, ref_label)
    sections = build_nav(pages)
    order = [(s, label, target) for s in sections for g in s["groups"] for label, target in g["items"]]

    for n, (section, label, page) in enumerate(order):
        name = out_name(page)
        here = posixpath.dirname(name) or "."
        rel = lambda to, here=here: posixpath.relpath(to, here)
        docs = "../" * name.count("/")
        site = docs + "../"
        tokens, title, toc, chunks = builder.render(page, rel)
        body = md.renderer.render(tokens, md.options, {})

        crumbs = [f'<a href="{rel("index.html")}">Docs</a>']
        if section["title"] != "Introduction":
            first = next(t for g in section["groups"] for _, t in g["items"])
            crumbs.append(f'<a href="{rel(out_name(first))}">{esc(section["title"])}</a>')
        if page != "README.md":
            crumbs.append(f"<span>{esc(label)}</span>")

        pager = []
        for step, cls, word in ((-1, "prev", "← Previous"), (1, "next", "Next →")):
            if 0 <= n + step < len(order):
                s, other, target = order[n + step]
                if other == "Overview":
                    other = "Documentation" if s["title"] == "Introduction" else s["title"]
                pager.append(f'<a class="{cls}" href="{rel(out_name(target))}"><small>{word}</small>{esc(other)}</a>')

        toc_html, toc_inline = "", ""
        if toc:
            items = "".join(f'<li class="l{lv}"><a href="#{a}">{esc(t)}</a></li>' for lv, a, t in toc)
            toc_html = f'<p>On this page</p><ul>{items}</ul>'
            toc_inline = f'<details class="toc-inline"><summary>On this page</summary><ul>{items}</ul></details>'

        intro = next((" ".join(c[2]).strip() for c in chunks if c[2]), "")
        description = " ".join(intro.split())
        if len(description) > 155:
            description = description[:155].rsplit(" ", 1)[0] + "…"

        target = OUT / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(PAGE.format(
            title=esc(title), description=esc(description), site=site, docs=docs, version=esc(version),
            sidebar=sidebar(sections, page, rel), crumbs='<i aria-hidden="true">›</i>'.join(crumbs),
            toc=toc_html, toc_inline=toc_inline, body=body, pager="".join(pager),
            source_url=f"{GITHUB}/blob/{ref_label}/docs/{page}",
        ), encoding="utf-8", newline="\n")

        where = "Documentation" if section["title"] == "Introduction" else section["title"]
        for anchor, heading, text in chunks:
            builder.search.append({
                "u": name + ("#" + anchor if anchor else ""), "p": title, "s": where, "h": heading,
                "t": " ".join(" ".join(text).split()),
            })

    for image in sorted(builder.images):
        target = OUT / image
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(git(args.source, "show", f"{args.ref}:docs/{image}"))

    data = json.dumps(builder.search, ensure_ascii=False, separators=(",", ":"))
    (OUT / INDEX_FILE).write_text("window.DOCS_INDEX=" + data + ";\n", encoding="utf-8", newline="\n")

    broken = [(f, t, a) for f, t, a in builder.wanted if a not in builder.anchors[t]]
    for source, target, anchor in broken:
        print(f"warning: {source} links to {target}#{anchor}, which has no such heading")
    print(f"{len(order)} pages, {len(builder.images)} images, {len(builder.search)} search entries, "
          f"{len(broken)} broken anchors (RenGL {version})")


if __name__ == "__main__":
    main()
