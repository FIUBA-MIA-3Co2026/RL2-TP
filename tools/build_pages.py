#!/usr/bin/env python3
"""Arma el sitio de GitHub Pages a partir de informe/reporte_final.html.

Uso:
    python3 tools/build_pages.py [--out _site] [--base-url https://.../RL2-TP/]

Qué hace:
  * copia el informe como index.html y reescribe las rutas ``../x`` a ``x``;
  * copia solo los archivos que el informe referencia (figuras, GIF, notebook);
  * agrega al <head> lo que hace falta para buscadores y para compartir el
    enlace (descripción, canonical, Open Graph, Twitter, JSON-LD, favicon);
  * pone width/height a cada <img> para que la página no salte al cargar;
  * escribe .nojekyll, 404.html y sitemap.xml.

Solo usa la biblioteca estándar. Falla si falta algún archivo referenciado.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import shutil
import struct
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FUENTE = RAIZ / "informe" / "reporte_final.html"
URL_POR_DEFECTO = "https://fiuba-mia-3co2026.github.io/RL2-TP/"

TITULO = ("Robot diferencial con PPO y máscara de acciones: del simulador a la "
          "arena | Informe final, Aprendizaje por Refuerzo II (FIUBA)")
TITULO_CORTO = "Un robot diferencial que navega con PPO y máscara de acciones"
DESCRIPCION = ("Informe final de Aprendizaje por Refuerzo II (MIA, FIUBA): un robot "
               "diferencial entrenado con PPO y máscara de acciones en un simulador "
               "propio y probado sin reentrenar en una arena real. 30 llegadas en 33 "
               "episodios.")
FECHA_PUBLICACION = "2026-12-10"
IMAGEN_SOCIAL = "plan_robot_img/Robot_HW.jpeg"
FAVICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
           "%3Crect width='32' height='32' rx='7' fill='%232563eb'/%3E"
           "%3Ccircle cx='16' cy='16' r='7' fill='%23ea580c'/%3E"
           "%3Cpath d='M16 16L26 16' stroke='%23fff' stroke-width='3' stroke-linecap='round'/%3E%3C/svg%3E")

REF = re.compile(r'\b(src|href)="\.\./([^"#?]+)([#?][^"]*)?"')
IMG = re.compile(r'<img\b[^>]*>')


def dimensiones(ruta: Path) -> tuple[int, int] | None:
    """Ancho y alto en píxeles de un GIF, PNG, JPEG o SVG; None si no se puede."""
    ext = ruta.suffix.lower()
    datos = ruta.read_bytes()
    if ext == ".gif" and datos[:3] == b"GIF":
        return struct.unpack("<HH", datos[6:10])
    if ext == ".png" and datos[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", datos[16:24])
    if ext in (".jpg", ".jpeg") and datos[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(datos):
            if datos[i] != 0xFF:
                i += 1
                continue
            marca = datos[i + 1]
            if marca in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                alto, ancho = struct.unpack(">HH", datos[i + 5:i + 9])
                return ancho, alto
            if marca in (0xD8, 0x01) or 0xD0 <= marca <= 0xD7 or marca == 0xFF:
                i += 2 if marca != 0xFF else 1
                continue
            i += 2 + struct.unpack(">H", datos[i + 2:i + 4])[0]
        return None
    if ext == ".svg":
        m = re.search(r"<svg\b[^>]*>", datos[:4096].decode("utf-8", "replace"), re.S)
        if m:
            vb = re.search(r"""viewBox=["']\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)""", m.group(0))
            if vb:
                return round(float(vb.group(1))), round(float(vb.group(2)))
    return None


def cabecera(base: str, imagen: tuple[int, int] | None) -> str:
    e = lambda s: html.escape(s, quote=True)  # noqa: E731
    url_img = base + IMAGEN_SOCIAL
    ld = {
        "@context": "https://schema.org",
        "@type": "Report",
        "headline": TITULO_CORTO,
        "description": DESCRIPCION,
        "inLanguage": "es",
        "datePublished": FECHA_PUBLICACION,
        "url": base,
        "image": url_img,
        "about": ["Aprendizaje por refuerzo", "PPO", "Máscara de acciones", "Sim2real", "Robot diferencial"],
        "isPartOf": {"@type": "WebSite", "name": "RL2-TP", "url": base},
    }
    lineas = [
        f'<meta name="description" content="{e(DESCRIPCION)}">',
        '<meta name="robots" content="index,follow,max-image-preview:large">',
        f'<link rel="canonical" href="{e(base)}">',
        '<meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)">',
        '<meta name="theme-color" content="#0e1318" media="(prefers-color-scheme: dark)">',
        f'<link rel="icon" type="image/svg+xml" href="{FAVICON}">',
        '<meta property="og:type" content="article">',
        '<meta property="og:locale" content="es_AR">',
        '<meta property="og:site_name" content="RL2-TP · MIA FIUBA">',
        f'<meta property="og:title" content="{e(TITULO_CORTO)}">',
        f'<meta property="og:description" content="{e(DESCRIPCION)}">',
        f'<meta property="og:url" content="{e(base)}">',
        f'<meta property="og:image" content="{e(url_img)}">',
        '<meta property="og:image:alt" content="Foto del robot armado: chasis azul, dos ruedas, sonar al frente">',
        f'<meta property="article:published_time" content="{FECHA_PUBLICACION}">',
        '<meta name="twitter:card" content="summary">',
        f'<meta name="twitter:title" content="{e(TITULO_CORTO)}">',
        f'<meta name="twitter:description" content="{e(DESCRIPCION)}">',
        f'<meta name="twitter:image" content="{e(url_img)}">',
        '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace("</", "<\\/") + "</script>",
    ]
    if imagen:
        lineas.insert(13, f'<meta property="og:image:width" content="{imagen[0]}">')
        lineas.insert(14, f'<meta property="og:image:height" content="{imagen[1]}">')
    return "\n".join(lineas) + "\n"


def construir(salida: Path, base: str) -> int:
    base = base.rstrip("/") + "/"
    texto = FUENTE.read_text(encoding="utf-8")

    # 1. Archivos referenciados con ../ : se copian con la misma ruta relativa a la raíz.
    refs = sorted({m.group(2) for m in REF.finditer(texto)})
    faltan = [r for r in refs if not (RAIZ / r).is_file()]
    if faltan:
        print("Faltan archivos referenciados por el informe:", *faltan, sep="\n  ", file=sys.stderr)
        return 1
    fuera = [r for r in refs if RAIZ not in (RAIZ / r).resolve().parents]
    if fuera:
        print("Referencias fuera del repositorio:", *fuera, sep="\n  ", file=sys.stderr)
        return 1

    if salida.exists():
        shutil.rmtree(salida)
    salida.mkdir(parents=True)
    total = 0
    for r in refs:
        destino = salida / r
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(RAIZ / r, destino)
        total += destino.stat().st_size

    texto = REF.sub(lambda m: f'{m.group(1)}="{m.group(2)}{m.group(3) or ""}"', texto)

    # 2. width/height en cada imagen (evita saltos de diseño) y decodificación asíncrona.
    def con_medidas(m: re.Match) -> str:
        etiqueta = m.group(0)
        src = re.search(r'\bsrc="([^"]+)"', etiqueta)
        if not src or "://" in src.group(1) or src.group(1).startswith("data:"):
            return etiqueta
        extra = ""
        if " width=" not in etiqueta:
            d = dimensiones(salida / src.group(1))
            if d:
                extra += f' width="{d[0]}" height="{d[1]}"'
        if "decoding=" not in etiqueta:
            extra += ' decoding="async"'
        return etiqueta[:-1].rstrip("/").rstrip() + extra + ">"

    texto = IMG.sub(con_medidas, texto)

    # 3. <head>: título descriptivo y metadatos.
    texto, n = re.subn(r"<title>.*?</title>", f"<title>{html.escape(TITULO)}</title>", texto, count=1, flags=re.S)
    if n != 1 or "</head>" not in texto:
        print("El informe no tiene <title> o </head>", file=sys.stderr)
        return 1
    img_social = salida / IMAGEN_SOCIAL
    texto = texto.replace("</head>", cabecera(base, dimensiones(img_social) if img_social.is_file() else None) + "</head>", 1)

    (salida / "index.html").write_text(texto, encoding="utf-8")
    (salida / ".nojekyll").write_text("", encoding="utf-8")
    (salida / "404.html").write_text(
        '<!DOCTYPE html>\n<html lang="es"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="robots" content="noindex"><title>Página no encontrada</title>'
        '<style>body{font:17px/1.6 system-ui,sans-serif;margin:0;padding:15vh 24px;text-align:center;'
        'color-scheme:light dark}a{color:#2563eb}</style></head>'
        f'<body><h1>Página no encontrada</h1><p><a href="{html.escape(base, quote=True)}">Ir al informe final</a></p></body></html>\n',
        encoding="utf-8")
    hoy = dt.datetime.now(dt.timezone.utc).date().isoformat()
    (salida / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url><loc>{html.escape(base)}</loc><lastmod>{hoy}</lastmod></url>\n"
        "</urlset>\n", encoding="utf-8")

    quedan = re.findall(r'(?:src|href)="\.\./[^"]*"', texto)
    if quedan:
        print("Quedaron rutas ../ sin reescribir:", *quedan, sep="\n  ", file=sys.stderr)
        return 1
    print(f"Sitio en {salida}: index.html + {len(refs)} archivos, {total / 1e6:.1f} MB. URL: {base}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="_site", help="carpeta de salida (se borra y se vuelve a crear)")
    ap.add_argument("--base-url", default=URL_POR_DEFECTO, help="URL pública del sitio")
    a = ap.parse_args()
    salida = Path(a.out)
    if not salida.is_absolute():
        salida = RAIZ / salida
    if salida.resolve() in (RAIZ, *RAIZ.parents):
        print("La carpeta de salida no puede ser la raíz del repositorio", file=sys.stderr)
        return 1
    return construir(salida, a.base_url or URL_POR_DEFECTO)


if __name__ == "__main__":
    sys.exit(main())
