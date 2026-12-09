"""Turn a model brief into HTML. The model's text is escaped before tags are added."""
import html
import re


def render_markdown(src: str) -> str:
    text = (src or "").replace("\r\n", "\n")
    # Only break inline "1. 2. 3." lists. A sentence like "score of 85. These"
    # must stay one paragraph; the number is a fact, not a list marker.
    text = re.sub(r"[ \t]+((?:[1-9]|1\d|20)\.\s)", r"\n\1", text)
    text = (
        text.replace("\u2014", " - ")
        .replace("\u2013", "-")
        .replace("\u2212", "-")
    )
    out: list[str] = []
    list_tag: str | None = None

    def close() -> None:
        nonlocal list_tag
        if list_tag:
            out.append(f"</{list_tag}>")
            list_tag = None

    def inline(value: str) -> str:
        escaped = html.escape(value)
        escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
        escaped = re.sub(r"(?<!\*)\*(.+?)\*(?!\*)", r"<em>\1</em>", escaped)
        escaped = re.sub(r"`(.+?)`", r"<code>\1</code>", escaped)
        return escaped

    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            close()
            continue
        heading = re.match(r"^##+\s*(.*)$", line)
        if heading:
            close()
            out.append(f"<h3>{inline(heading.group(1))}</h3>")
            continue
        bullet = re.match(r"^[-*]\s+(.*)$", line)
        if bullet:
            if list_tag != "ul":
                close()
                out.append("<ul>")
                list_tag = "ul"
            out.append(f"<li>{inline(bullet.group(1))}</li>")
            continue
        numbered = re.match(r"^\d+[.)]\s+(.*)$", line)
        if numbered:
            if list_tag != "ol":
                close()
                out.append("<ol>")
                list_tag = "ol"
            out.append(f"<li>{inline(numbered.group(1))}</li>")
            continue
        close()
        out.append(f"<p>{inline(line)}</p>")
    close()
    return "".join(out)
