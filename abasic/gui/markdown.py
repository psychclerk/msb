"""Minimal dependency-free Markdown to HTML converter for wMarkdown."""

import html as _html
import re as _re


def _inline(text):
    text = _html.escape(text)
    text = _re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = _re.sub(r"(?<!\*)\*([^*]+?)\*(?!\*)", r"<i>\1</i>", text)
    text = _re.sub(r"`([^`]+?)`", r"<code>\1</code>", text)
    text = _re.sub(r"\[(.+?)\]\((.+?)\)", r'<a href="\2">\1</a>', text)
    return text


def _close_list(out, state):
    if state["list"] == "ul":
        out.append("</ul>")
    elif state["list"] == "ol":
        out.append("</ol>")
    state["list"] = None


def markdown_to_html(text):
    lines = str(text).replace("\r\n", "\n").split("\n")
    out = ["<html><body>"]
    state = {"list": None, "code": False}
    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("```"):
            if state["code"]:
                out.append("</code></pre>")
                state["code"] = False
            else:
                _close_list(out, state)
                out.append("<pre><code>")
                state["code"] = True
            continue
        if state["code"]:
            out.append(_html.escape(raw))
            continue
        heading = _re.match(r"(#{1,6})\s+(.*)", stripped)
        if heading is not None:
            _close_list(out, state)
            level = len(heading.group(1))
            out.append(f"<h{level}>{_inline(heading.group(2))}</h{level}>")
            continue
        bullet = _re.match(r"[-*+]\s+(.*)", stripped)
        if bullet is not None:
            if state["list"] != "ul":
                _close_list(out, state)
                out.append("<ul>")
                state["list"] = "ul"
            out.append(f"<li>{_inline(bullet.group(1))}</li>")
            continue
        numbered = _re.match(r"\d+\.\s+(.*)", stripped)
        if numbered is not None:
            if state["list"] != "ol":
                _close_list(out, state)
                out.append("<ol>")
                state["list"] = "ol"
            out.append(f"<li>{_inline(numbered.group(1))}</li>")
            continue
        _close_list(out, state)
        if not stripped:
            continue
        out.append(f"<p>{_inline(stripped)}</p>")
    _close_list(out, state)
    if state["code"]:
        out.append("</code></pre>")
    out.append("</body></html>")
    return "\n".join(out)
