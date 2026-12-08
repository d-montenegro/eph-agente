"""Genera figuras/resultados_iteraciones.png (Figura 5 del informe).

Los valores salen de las evaluaciones del notebook (secciones 5.6.2 a 5.11).
Uso: python figura_resultados.py   (desde informe/build/)
"""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

plt.rcParams["font.family"] = "Inter"

CONFIG = [
    "B0\nQwen 3.5 9B\nsolo esquema",
    "I1\n+ reglas\ndel dominio",
    "I2\n+ planificación",
    "I3\nDeepSeek V4.1 Flash\nprompt de I2",
    "I4\n+ razonamiento",
]
SERIES = [
    ("Respuesta correcta (golden set)", "#A0B5D1", [2 / 12, 9 / 12, 10 / 12, 11 / 12, 12 / 12]),
    ("Estructura correcta (golden set)", "#2F7FC1", [1 / 12, 11 / 12, 9 / 12, 12 / 12, 12 / 12]),
    ("Caso aprobado (golden set)", "#E07B30", [1 / 12, 9 / 12, 9 / 12, 11 / 12, 12 / 12]),
    ("Caso aprobado (reserva)", "#7A4A1E", [3 / 10, 6 / 10, 6 / 10, 10 / 10, 10 / 10]),
]

fig, ax = plt.subplots(figsize=(15, 7.5), dpi=100)
x = np.arange(len(CONFIG))
ancho = 0.2
for i, (nombre, color, valores) in enumerate(SERIES):
    pos = x + (i - 1.5) * ancho
    barras = ax.bar(pos, [v * 100 for v in valores], ancho, label=nombre, color=color)
    for b, v in zip(barras, valores):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.5, f"{v * 100:.0f}%",
                ha="center", va="bottom", fontsize=10.5)
ax.set_xticks(x, CONFIG, fontsize=11.5)
ax.set_ylim(0, 112)
ax.set_yticks(range(0, 101, 20))
ax.set_ylabel("Porcentaje de preguntas (%)", fontsize=12.5)
ax.set_xlabel("Configuración evaluada", fontsize=12.5)
ax.set_title("Resultados por configuración: golden set (12 preguntas) y reserva (10 preguntas)", fontsize=15)
ax.spines[["top", "right"]].set_visible(False)
ax.legend(ncol=2, frameon=False, loc="upper left", fontsize=10.5)
fig.tight_layout()
fig.savefig(Path(__file__).resolve().parent.parent / "figuras" / "resultados_iteraciones.png")
