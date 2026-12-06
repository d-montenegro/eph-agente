"""Genera presentacion.pdf a partir de deck/ (los mismos archivos que usa el deck de Claude Slides).

Requisitos (una vez, dentro de esta carpeta):
    npm i lucide-static@1.88.0 @fontsource-variable/space-grotesk@5.2.8 @fontsource/inter@5.2.8
    pip install playwright && playwright install chromium

Uso:
    python build_pdf.py
"""
import json
import pathlib
import re

from playwright.sync_api import sync_playwright

AQUI = pathlib.Path(__file__).resolve().parent
DECK = AQUI / "deck"
NM = AQUI / "node_modules"

# En el deck online las imágenes son assets (/_blob/<id>); acá, archivos locales.
BLOBS = {
    "922a8da2198f8d23f754b642ac87276f": DECK / "assets/pondera.png",
    "95a2cd2f8cf6b09ce24de45e91f81790": DECK / "assets/catocup.png",
    "573057bbb8da92c78f227fd39adcd4eb": DECK / "assets/informe_tapa.png",
}
# <x-icon> del deck -> ícono de lucide-static.
ICONOS = {"Globe": "globe", "Book": "book", "Users": "users", "Cloud": "cloud",
          "Verified": "badge-check", "Database": "database", "CheckCircle": "circle-check", "Check": "check"}


def icono(m):
    svg = (NM / "lucide-static/icons" / f"{ICONOS[m.group(1)]}.svg").read_text()
    svg = re.sub(r"<!--.*?-->", "", svg, flags=re.S).strip()
    return svg.replace("<svg", f'<svg style="{m.group(2)};display:block"', 1)


def main():
    deck = json.loads((DECK / "deck.json").read_text())
    css = (DECK / "deck.css").read_text()
    slides = []
    for sid in deck["order"]:
        h = (DECK / "slides" / f"{sid}.html").read_text()
        h = re.sub(r"<aside>.*?</aside>", "", h, flags=re.S)  # notas del orador
        h = re.sub(r'<x-icon name="([A-Za-z]+)" style="([^"]*)"></x-icon>', icono, h)
        for k, v in BLOBS.items():
            h = h.replace(f"/_blob/{k}", v.as_uri())
        slides.append(h)
    sg = NM / "@fontsource-variable/space-grotesk/files"
    fuentes = "".join(
        f"@font-face{{font-family:'Space Grotesk';src:url({(sg / f'space-grotesk-{s}-wght-normal.woff2').as_uri()});font-weight:300 700}}"
        for s in ("latin", "latin-ext"))
    fuentes += "".join(
        f"@font-face{{font-family:'Inter';src:url({(NM / f'@fontsource/inter/files/inter-{s}-{w}-normal.woff2').as_uri()});font-weight:{w}}}"
        for w in (400, 600, 700) for s in ("latin", "latin-ext"))
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{fuentes}
@page{{size:1920px 1080px;margin:0}} html,body{{margin:0;padding:0}}
section{{width:1920px;height:1080px;box-sizing:border-box;position:relative;overflow:hidden;break-after:page}}
ul{{margin-top:0}}
{css}
*{{animation:none!important}} .rise{{opacity:1!important;transform:none!important}}
</style></head><body>{''.join(slides)}</body></html>"""
    tmp = AQUI / "_deck.html"
    tmp.write_text(html)
    with sync_playwright() as pw:
        navegador = pw.chromium.launch()
        pagina = navegador.new_page(viewport={"width": 1920, "height": 1080})
        pagina.goto(tmp.as_uri())
        pagina.evaluate("document.fonts.ready")
        pagina.wait_for_timeout(1000)
        pagina.pdf(path=str(AQUI / "presentacion.pdf"), width="1920px", height="1080px", print_background=True)
        navegador.close()
    tmp.unlink()
    print(f"presentacion.pdf: {len(slides)} diapositivas")


if __name__ == "__main__":
    main()
