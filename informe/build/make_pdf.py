"""Genera informe_tecnico.pdf desde informe_tecnico.md (requiere pandoc y playwright con chromium).
Los diagramas Mermaid se reemplazan por las imágenes de figuras/, generadas con mmdc desde build/*.mmd."""
import re, pathlib, subprocess
from playwright.sync_api import sync_playwright
D=pathlib.Path(__file__).resolve().parent.parent  # carpeta informe/
s=(D/'informe_tecnico.md').read_text()
imgs=iter([('figuras/arquitectura_agente.png','Arquitectura del agente','arq'),('figuras/banco_pruebas.png','Banco de pruebas de la evaluación','banco')])
s=re.sub(r'```mermaid\n.*?```\n',lambda m:(lambda t:f'![{t[1]}]({t[0]}){{.{t[2]}}}\n')(next(imgs)),s,flags=re.S)
s=s.replace('\n## Índice','\n<div class="pb"></div>\n\n## Índice',1).replace('\n## 1. Resumen Ejecutivo','\n<div class="pb"></div>\n\n## 1. Resumen Ejecutivo',1).replace('\n## Anexos','\n<div class="pb"></div>\n\n## Anexos',1)
s=re.sub(r'\n---\n','\n',s)
(D/'build/informe_pdf.md').write_text(s)
subprocess.run(['pandoc',str(D/'build/informe_pdf.md'),'-f','markdown+pipe_tables+link_attributes','-t','html5','-s','--metadata','pagetitle=Informe técnico EPH','-c','build/estilo.css','-o',str(D/'_informe.html')],check=True)
h=(D/'_informe.html').read_text()
h=re.sub(r'<colgroup>.*?</colgroup>','',h,flags=re.S)
h=re.sub(r'<p><strong>(Figura|Tabla) ',r'<p class="cap"><strong>\1 ',h)
(D/'_informe.html').write_text(h)
with sync_playwright() as pw:
    b=pw.chromium.launch(); pg=b.new_page(); pg.goto((D/'_informe.html').as_uri()); pg.wait_for_timeout(800)
    pg.pdf(path=str(D/'informe_tecnico.pdf'),format='A4',print_background=True,display_header_footer=True,header_template='<div></div>',
      footer_template='<div style="font-size:8px;color:#666;width:100%;text-align:center;font-family:Arial">Consulta en lenguaje natural sobre la EPH · <span class="pageNumber"></span> / <span class="totalPages"></span></div>',
      margin={'top':'20mm','bottom':'18mm','left':'20mm','right':'20mm'}); b.close()
(D/'_informe.html').unlink()
