#!/usr/bin/env python3
"""Build the whole site in one step.

    python3 build/build.py

1. src/*_template.html  ->  guides/*.html  and  index.html   (fills in the date, code, counts)
2. guides/*.html        ->  pdf/*.pdf                         (Google Chrome, headless)

Then commit and push: GitHub Pages updates the site and the PDFs.
"""
import datetime
import html
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ (it would hold local paths)

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
          "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
AR = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def ar(n):
    return str(n).translate(AR)


def today_ar():
    d = datetime.date.today()
    return f"{ar(d.day)} {MONTHS[d.month - 1]} {ar(d.year)}"


# ---------------------------------------------------------------- code blocks
KW = {"class", "object", "fun", "val", "var", "override", "private", "if", "return",
      "for", "in", "const", "true", "false", "null", "this", "super", "or", "final", "await"}
MAXW = 92  # widest code line that fits the A4 page


def split_comment(line, lang):
    in_str = False
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == "\\" and in_str:
            i += 2
            continue
        if ch == '"':
            in_str = not in_str
        elif not in_str:
            if lang == "kt" and line.startswith("//", i):
                return line[:i], line[i:]
            if lang == "sh" and ch == "#" and (i == 0 or line[i - 1] == " "):
                return line[:i], line[i:]
        i += 1
    return line, ""


def hl_code(code, lang):
    out = []
    for part in re.split(r'("(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\')', code):
        if len(part) >= 2 and part[0] == part[-1] and part[0] in "\"'":
            out.append(f'<span class="s">{html.escape(part)}</span>')
            continue
        esc = html.escape(part)
        if lang == "kt":
            esc = re.sub(r"\b(" + "|".join(sorted(KW)) + r")\b", r'<span class="k">\1</span>', esc)
        elif lang == "xml":
            esc = re.sub(r"(&lt;/?)([\w-]+)", r'\1<span class="k">\2</span>', esc)
        out.append(esc)
    return "".join(out)


def render_code(text, lang, name):
    lines = text.strip("\n").split("\n")
    parts = [split_comment(l, lang) for l in lines]
    trailing = [k for k, (c, m) in enumerate(parts) if m and c.strip()]
    col = max((len(parts[k][0].rstrip()) for k in trailing), default=0) + 2
    out, widest = [], 0
    for code, com in parts:
        if com and code.strip():
            c = code.rstrip()
            pad = col if col + len(com) <= MAXW else len(c) + 2
            out.append(hl_code(c, lang) + " " * (pad - len(c)) + f'<span class="c">{html.escape(com)}</span>')
            widest = max(widest, pad + len(com))
        elif com:
            out.append(html.escape(code) + f'<span class="c">{html.escape(com)}</span>')
            widest = max(widest, len(code) + len(com))
        elif lang == "xml" and code.strip().startswith("<!--"):
            out.append(f'<span class="c">{html.escape(code)}</span>')
            widest = max(widest, len(code))
        else:
            out.append(hl_code(code, lang))
            widest = max(widest, len(code))
    if widest > MAXW:
        sys.exit(f"code block '{name}' has a line of {widest} chars (max {MAXW}): split it")
    return "\n".join(out)


def load_alarm_code():
    spec = importlib.util.spec_from_file_location("alarm_code", SRC / "alarm_code.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.CODE


ALARM_LANG = {"gradle": "kt", "manifest": "xml", "scheduler": "kt", "receiver": "kt",
              "activity": "kt", "boot": "kt", "main": "kt", "adb": "sh", "flutter": "kt"}


# ---------------------------------------------------------------- build steps
def fill(text, values):
    for k, v in values.items():
        text = text.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{\w+\}\}", text)
    if left:
        sys.exit(f"unfilled placeholders: {left}")
    return text


def print_pdf(html_path, pdf_path):
    subprocess.run(
        [CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
         "--print-to-pdf-no-header", f"--print-to-pdf={pdf_path}", html_path.as_uri()],
        check=True, capture_output=True)
    return len(re.findall(rb"/Type\s*/Page[^s]", pdf_path.read_bytes()))


def count_questions(text):
    return len(re.findall(r'class="tag">س', text))


def main():
    updated = today_ar()
    (ROOT / "guides").mkdir(exist_ok=True)
    (ROOT / "pdf").mkdir(exist_ok=True)

    code = load_alarm_code()
    blocks = {name: render_code(code[name], lang, name) for name, lang in ALARM_LANG.items()}

    guides = {
        "rings": (SRC / "rings_template.html", "fajr-rings-guide.pdf", {}),
        "alarm": (SRC / "alarm_template.html", "fajr-alarm-guide.pdf", blocks),
    }
    stats = {}
    for key, (tpl, pdf_name, extra) in guides.items():
        text = fill(tpl.read_text(encoding="utf-8"), {"UPDATED": updated, **extra})
        out_html = ROOT / "guides" / f"{key}.html"
        out_html.write_text(text, encoding="utf-8")
        pages = print_pdf(out_html, ROOT / "pdf" / pdf_name)
        stats[key] = (count_questions(text), pages)
        print(f"{key:6s} {stats[key][0]} questions, {pages} pages -> pdf/{pdf_name}")

    index = fill((SRC / "index_template.html").read_text(encoding="utf-8"), {
        "UPDATED": updated,
        "RINGS_Q": ar(stats["rings"][0]), "RINGS_P": ar(stats["rings"][1]),
        "ALARM_Q": ar(stats["alarm"][0]), "ALARM_P": ar(stats["alarm"][1]),
    })
    (ROOT / "index.html").write_text(index, encoding="utf-8")
    print("index.html updated:", updated)


if __name__ == "__main__":
    main()
