"""Genera la página del artefacto a partir del md del plan. Uso: construir_artefacto.py <plan.md> <carpeta svg> <salida.html>"""
import html, re, subprocess, sys
from pathlib import Path
md_path, svg_dir, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
md = md_path.read_text(encoding="utf-8")
a = md.index("## Revisión ")
b = md.index("## Índice")
c = md.index("## 1. ")
cuerpo = md[a:b] + md[c:]
cuerpo = re.sub(r"^---\n", "", cuerpo, flags=re.M)
h = subprocess.run(["pandoc", "-f", "gfm+tex_math_dollars", "-t", "html", "--mathml", "--no-highlight", "--wrap=none"],
                   input=cuerpo, capture_output=True, text=True, check=True).stdout

def fig(m):
    src, alt = m.group(1), m.group(2)
    svg = (svg_dir / Path(src).name).read_text(encoding="utf-8")
    svg = re.sub(r'(<svg[^>]*?) width="\d+" height="\d+"', r"\1", svg, count=1)
    svg = svg.replace('role="img"', f'role="img" aria-label="{alt}"', 1)
    return f'<figure class="fig"><div class="fig-scroll">{svg}</div></figure>'
h, n = re.subn(r'<p><img src="([^"]+)" alt="([^"]*)"\s*/?></p>', fig, h)
assert n == 11, n
assert "<img" not in h

def tabla(m):
    t = m.group(0)
    cols = t[:t.index("</tr>")].count("<th")
    cls = "ancha" if cols >= 5 else ("media" if cols == 4 else "")
    return f'<div class="tabla {cls}">{t}</div>'
h = re.sub(r"<table>.*?</table>", tabla, h, flags=re.S)
h = re.sub(r"<colgroup>.*?</colgroup>", "", h, flags=re.S)
h = h.replace("</figure>", '</figure>\n<div id="demo-hueco"></div>', 1)

toc = []
for m in re.finditer(r'<h2 id="([^"]+)">(.*?)</h2>', h):
    toc.append(f'      <li><a href="#{m.group(1)}">{re.sub("<[^>]+>", "", m.group(2))}</a></li>')
assert len(toc) == 20, len(toc)
ids = set(re.findall(r' id="([^"]+)"', h))
for href in re.findall(r'href="#([^"]+)"', h):
    assert href in ids, href
tpl = Path(__file__).with_name("plantilla.html").read_text(encoding="utf-8")
out.write_text(tpl.replace("{{TOC}}", "\n".join(toc)).replace("{{BODY}}", h), encoding="utf-8")
print("ok", out, len(out.read_bytes()) // 1024, "KB;", n, "figuras;", h.count('<div class="tabla'), "tablas")
