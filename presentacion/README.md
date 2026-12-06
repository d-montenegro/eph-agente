# Presentación del trabajo final

Presentación de ~10 minutos del proyecto «Consulta en lenguaje natural sobre la EPH mediante un agente NL→SQL auditable».

- **`presentacion.pdf`**: la versión para entregar o proyectar (16:9).
- **`deck/`**: la fuente editable. Son los mismos archivos que usa el deck de Claude Slides:
  - `deck.json`: título, orden de las diapositivas y tipografías;
  - `deck.css`: estilos compartidos;
  - `slides/<id>.html`: una diapositiva por archivo, con las notas del orador en `<aside>`;
  - `assets/`: imágenes (gráficos del EDA y tapa del informe del INDEC).
- **`build_pdf.py`**: regenera `presentacion.pdf` a partir de `deck/` (requisitos en el propio archivo).

Deck online, editable y exportable a PowerPoint o PDF: https://claude.ai/artifact/LPmt3q3GjKKWB15Rv1tdkh (privado de Damián hasta que se comparta).

Las cifras salen de `notebooks/eph_1t2026_sqlite.ipynb`. El PDF se genera con un render propio: puede diferir levemente del deck online (saltos de línea, espaciados).
