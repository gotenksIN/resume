import hashlib
import html as html_lib
from html.parser import HTMLParser
import io
import os
from pathlib import Path
import re
import shutil
from urllib.parse import urlsplit
import urllib.request
import zipfile

import typst

ROOT = Path(__file__).parent
WEB_DIR = ROOT / "web"
DIST_DIR = ROOT / "dist"
FONT_CACHE_DIR = (
    Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    / "omkar-resume"
    / "fonts"
)

FONT_ARCHIVES = [
    (
        "https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip",
        {
            "InterVariable.ttf": "InterVariable.ttf",
            "InterVariable-Italic.ttf": "InterVariable-Italic.ttf",
        },
    ),
    (
        "https://github.com/JetBrains/JetBrainsMono/releases/download/v2.304/JetBrainsMono-2.304.zip",
        {
            "fonts/variable/JetBrainsMono[wght].ttf": "JetBrainsMono[wght].ttf",
            "fonts/variable/JetBrainsMono-Italic[wght].ttf": "JetBrainsMono-Italic[wght].ttf",
        },
    ),
]


def ensure_fonts() -> Path:
    FONT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    for url, members in FONT_ARCHIVES:
        missing = [
            (src, FONT_CACHE_DIR / dest)
            for src, dest in members.items()
            if not (FONT_CACHE_DIR / dest).exists()
        ]
        if not missing:
            continue
        print(f"Fetching external fonts from {url}...")
        with urllib.request.urlopen(url, timeout=120) as resp:
            archive_bytes = resp.read()
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as zf:
            for src, dest_path in missing:
                dest_path.write_bytes(zf.read(src))
    return FONT_CACHE_DIR


REQUIRED_PAGES = {Path("index.html"), Path("projects/index.html")}
NO_SCRIPT_PAGES = {Path("projects/index.html")}
ASSET_SPECS = (
    ("link", "href", "styles.css"),
    ("script", "src", "app.js"),
)


class _AssetTagParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, list[tuple[str, str | None]], tuple[int, int], str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        raw = self.get_starttag_text()
        if raw is not None and tag in ("link", "script"):
            self.tags.append((tag, attrs, self.getpos(), raw))


ATTR_PATTERN = re.compile(
    r"""([^\s=/>"'<]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?"""
)


def _rewrite_tag_attr(raw_tag: str, tag: str, attr: str, old_val: str, new_val: str) -> str:
    matches = [
        m
        for m in ATTR_PATTERN.finditer(raw_tag, 1 + len(tag))
        if m.group(1).lower() == attr.lower()
    ]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one {attr} attribute in {raw_tag!r}, found {len(matches)}")
    match = matches[0]
    raw_val = next((g for g in match.groups()[1:] if g is not None), None)
    if raw_val is None or html_lib.unescape(raw_val) != old_val:
        raise RuntimeError(f"Expected {attr}={old_val!r} in {raw_tag!r}, found {raw_val!r}")
    quote = "'" if match.group(3) is not None else '"'
    return f"{raw_tag[:match.start()]}{match.group(1)}={quote}{new_val}{quote}{raw_tag[match.end():]}"


def bust_asset_cache() -> None:
    digests = {
        name: hashlib.sha256((DIST_DIR / name).read_bytes()).hexdigest()[:8]
        for _, _, name in ASSET_SPECS
    }
    html_files = sorted(DIST_DIR.rglob("*.html"))
    rel_pages = {p.relative_to(DIST_DIR) for p in html_files}
    missing_pages = sorted(p.as_posix() for p in (REQUIRED_PAGES - rel_pages))
    if missing_pages:
        raise RuntimeError(f"Missing required HTML pages in {DIST_DIR}: {missing_pages}")

    for html_path in html_files:
        rel_page = html_path.relative_to(DIST_DIR)
        html = html_path.read_text(encoding="utf-8")
        parser = _AssetTagParser()
        parser.feed(html)

        for tag, attrs, _, raw in parser.tags:
            seen_attrs: set[str] = set()
            for key, _ in attrs:
                if key in seen_attrs:
                    raise RuntimeError(f"Duplicate {key!r} attribute on <{tag}> in {html_path}: {raw!r}")
                seen_attrs.add(key)

        line_offsets = [0]
        for line in html.splitlines(keepends=True):
            line_offsets.append(line_offsets[-1] + len(line))

        replacements: list[tuple[int, int, str]] = []
        for expected_tag, attr, name in ASSET_SPECS:
            rel_asset = Path(os.path.relpath(DIST_DIR / name, html_path.parent)).as_posix()
            expected_count = 0 if (name == "app.js" and rel_page in NO_SCRIPT_PAGES) else 1

            matched: list[tuple[list[tuple[str, str | None]], str, tuple[int, int], str]] = []
            for tag, attrs, pos, raw in parser.tags:
                if tag != expected_tag:
                    continue
                for key, val in attrs:
                    if key == attr and val is not None:
                        basename = urlsplit(val).path.rsplit("/", 1)[-1]
                        if basename == name:
                            matched.append((attrs, val, pos, raw))

            if len(matched) != expected_count:
                raise RuntimeError(
                    f"Expected {expected_count} {name} <{expected_tag}> in {html_path}, found {len(matched)}"
                )
            if expected_count == 0:
                continue

            attrs, val, (lineno, col), raw = matched[0]
            if val != rel_asset:
                raise RuntimeError(
                    f"Expected {attr}={rel_asset!r} in {html_path}, found {val!r}"
                )
            if expected_tag == "link":
                rels = [
                    token
                    for key, rel_val in attrs
                    if key == "rel" and rel_val is not None
                    for token in rel_val.lower().split()
                ]
                if "stylesheet" not in rels:
                    raise RuntimeError(f"Stylesheet link for {name} in {html_path} missing rel='stylesheet'")

            start = line_offsets[lineno - 1] + col
            end = start + len(raw)
            if html[start:end] != raw:
                raise RuntimeError(f"Failed to locate parsed <{expected_tag}> tag in {html_path}")
            replacements.append(
                (
                    start,
                    end,
                    _rewrite_tag_attr(raw, expected_tag, attr, rel_asset, f"{rel_asset}?v={digests[name]}"),
                )
            )

        for start, end, new_tag in sorted(replacements, key=lambda item: item[0], reverse=True):
            html = f"{html[:start]}{new_tag}{html[end:]}"
        html_path.write_text(html, encoding="utf-8")


def build() -> None:
    font_dir = ensure_fonts()
    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    shutil.copytree(WEB_DIR, DIST_DIR)
    bust_asset_cache()

    typst.compile(
        ROOT / "resume.typ",
        output=DIST_DIR / "Omkar_Chandorkar.pdf",
        root=ROOT,
        font_paths=[font_dir],
        ignore_system_fonts=True,
        timestamp=0,
    )
    print(f"Build complete: {DIST_DIR} generated successfully.")


if __name__ == "__main__":
    build()
