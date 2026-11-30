"""Extract short, source-grounded encyclopedia fields from the snapshot.

This is a conservative extractive fallback for revisions without a corresponding
CirrusSearch lead. MediaWiki's parser handles more markup than this extractor,
so unrenderable pieces are dropped and the original revision stays accessible.
See https://www.mediawiki.org/wiki/Help:Formatting and /Help:Links.
"""

from __future__ import annotations

import html
import re


HEADING = re.compile(r"(?m)^\s*(={2,6})\s*(.+?)\s*\1\s*$")
WIKILINK = re.compile(r"\[\[([^\[\]\n|]+)(?:\|([^\[\]\n]*))?\]\]")
TEMPLATE = re.compile(r"\{\{[^{}]*\}\}")
BLOCKS = re.compile(r"<!--.*?(?:-->|$)|<ref\b[^>]*?/>|<(ref|gallery|table|math|timeline|syntaxhighlight|source|nowiki|score)\b[^>]*>.*?(?:</\1\s*>|$)|\{\|.*?(?:\|\}|$)", re.I | re.S)
TAGS = re.compile(r"<[^>]+>")
SPACE = re.compile(r"\s+")
TRAILING = re.compile(r"(?im)^\s*={2,6}\s*(?:see also|notes|footnotes|references|bibliography|further reading|external links|sources|citations|works cited)\s*={2,6}\s*$")
META = frozenset(("file", "image", "category", "talk", "template", "wikipedia", "help", "portal", "module", "user", "media", "special", "draft", "commons", "wiktionary", "wikidata", "wikt", "s", "w", "v", "book", "timedtext", "mediawiki", "wikisource"))
SENSITIVE = re.compile(
    r"\b(?:weapons?|ammunition|warheads?|projectiles?|munitions?|rifles?|shotguns?|"
    r"firearms?|pistols?|grenades?|explosives?|explosive devices?|detonators?|"
    r"land ?mines?|bomb[- ]?making|bombs?|bombings?|rocket launchers?|missiles?|"
    r"assassinations?|terrorist attacks?|military tactics|attack planning|mass shootings?|"
    r"malware|ransomware|rootkits?|zero[- ]day|exploits?|exploit development|"
    r"shellcode|code injection|SQL injection|cross[- ]site scripting|buffer overflows?|"
    r"privilege escalation|cyberattacks?|software vulnerabilities|computer vulnerabilities|"
    r"computer worms?|command and control|CVE[- ]\d+|bioweapons?|biological warfare|"
    r"virulence factors?|reverse genetics|synthetic virology|viral vectors?|"
    r"gain[- ]of[- ]function|pathogen engineering|bioterrorism|viral rescue|toxin production|"
    r"DNA synthesis screening)\b", re.I)
REFERENCE_LEAD = "This reference entry provides a high-level starting point. Its cited Wikipedia revision identifies the subject and its encyclopedic context."
AMBIGUOUS = re.compile(r"\{\{\s*(?:disambig(?:uation)?|dab|geodis|hndis|number disambiguation|place name disambiguation|human name disambiguation)(?:\s*[|}])", re.I)


def canonical_title(title: str, *, target: bool = True) -> str:
    """MediaWiki interlinks use first-letter case, underscores, and optional fragments."""
    title = html.unescape(title).replace("_", " ").strip().lstrip(":")
    if target:
        title = title.split("#", 1)[0].strip()
    return title[:1].upper() + title[1:]


def article_link(target: str) -> str:
    """A colon can occur in article titles; reject only known namespaces and interwikis."""
    title = canonical_title(target)
    if not title:
        return ""
    if ":" in title:
        prefix = title.partition(":")[0].lower()
        if prefix in META or re.fullmatch(r"[a-z]{2,3}(?:-[a-z]+)?", prefix):
            return ""
    return title


def clear_markup(text: str) -> str:
    """Drop markup which would need template expansion and transcluded information."""
    text = BLOCKS.sub(" ", text)
    for _ in range(8):
        text, changes = TEMPLATE.subn(" ", text)
        if not changes:
            break
    # An unclosed template in the bounded excerpt should not become reader-facing markup.
    if "{{" in text:
        text = text[:text.index("{{")]
    return text


def plain(text: str) -> str:
    """Use the visible wikilink label, remove emphasis, and normalize whitespace."""
    text = WIKILINK.sub(lambda m: (m[2] or m[1]).split("#", 1)[0] if article_link(m[1]) else " ", text)
    text = re.sub(r"\[(?:https?:)?//[^\s\]]+(?:\s+([^\]]+))?\]", lambda m: m[1] or "", text)
    return SPACE.sub(" ", html.unescape(TAGS.sub(" ", text).replace("'''", "").replace("''", ""))).strip()


def clip(text: str, limit: int = 420) -> str:
    """Retain whole sentences when possible and mark truncation at a word boundary."""
    text = SPACE.sub(" ", text).strip()
    if len(text) <= limit:
        return text
    prefix = text[:limit]
    boundaries = list(re.finditer(r"[.!?](?=\s|$)", prefix))
    if boundaries and boundaries[-1].end() >= 75:
        return prefix[:boundaries[-1].end()]
    return prefix.rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def unique_titles(text: str, limit: int | None = None) -> list[str]:
    """Preserve first occurrence of each substantive article link in source order."""
    values: dict[str, None] = {}
    for link in WIKILINK.finditer(text):
        target = article_link(link[1])
        if target:
            values[target] = None
            if limit and len(values) >= limit:
                break
    return list(values)


def wiki_fields(raw: str) -> tuple[str, list[str], list[str]]:
    """Read the lead and in-body hyperlinks, limiting work on very large articles."""
    # Section titles can be late in an article. Prose links are deliberately bounded
    # and ignore reference lists, which often associate unrelated sources and topics.
    content = TRAILING.split(raw, maxsplit=1)[0]
    headings = [plain(m[2]) for m in HEADING.finditer(content) if "{{" not in m[2]]
    excerpt = clear_markup(content[:24576])
    lead = HEADING.split(excerpt, maxsplit=1)[0]
    paragraphs = (line.strip() for line in lead.splitlines())
    answer = ""
    for line in paragraphs:
        if not line or line.startswith(("*", "#", ":", "|", "!", ";", "[[File:", "[[Image:", "[[Category:", "}}", "__")):
            continue
        phrase = plain(line)
        if len(phrase) >= 12:
            answer = clip(phrase)
            break
    # MediaWiki disambiguates repeated section fragments with numeric suffixes.
    return answer, [heading for heading in headings if heading], unique_titles(excerpt, 24)


def display_fields(title: str, lead: str, sections: list[str], links: list[str], context: list[str]) -> tuple[str, list[str], list[str]]:
    """Keep the atlas at encyclopedia-overview detail for operationally sensitive topics."""
    if SENSITIVE.search(title) or SENSITIVE.search(lead) or any(SENSITIVE.search(tag) for tag in context):
        return REFERENCE_LEAD, [], []
    return clip(lead), sections, [link for link in links if not SENSITIVE.search(link)]
