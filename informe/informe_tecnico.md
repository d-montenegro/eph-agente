# Consulta en lenguaje natural sobre la EPH mediante un agente NL→SQL auditable

**Generación de SQL con LLM y evaluación por ejecución sobre los microdatos de la Encuesta Permanente de Hogares (INDEC)**

Universidad de Buenos Aires — Facultad de Ingeniería\
Diplomatura en Inteligencia Artificial\
Taller de Proyecto Final

**Integrantes:** Jairo David Ordoñez · Damián Montenegro

**Track:** A — RAG/Chatbot (variante NL→SQL: la recuperación es una consulta SQL sobre datos estructurados)

**Fecha:** 12/2026 · **Repositorio:** https://github.com/d-montenegro/eph-agente

---

## Índice

1. Resumen Ejecutivo
2. Justificación de la Solución
3. EDA y Descubrimientos
4. Arquitectura Propuesta
5. Evaluación de Resultados
6. Conclusiones
7. Referencias

Anexos

---

## 1. Resumen Ejecutivo

Los microdatos de la Encuesta Permanente de Hogares (EPH) son públicos, pero consultarlos exige conocer 234 columnas codificadas, sumar un ponderador por persona y calcular cada tasa sobre el universo que define el INDEC; un error de universo produce un número plausible e incorrecto. Implementamos un sistema que traduce preguntas en lenguaje natural a SQL sobre los microdatos del 1er trimestre de 2026 cargados en SQLite, y lo evaluamos por ejecución contra 12 preguntas cuya respuesta publica el INDEC, exigiendo además que la consulta use la tabla, el ponderador y el universo correctos.

El baseline (Qwen 3.5 9B, solo con el esquema) aprobó 1 de 12 casos; 7 de sus 10 errores fueron de universo, no de SQL. Incorporar al prompt las definiciones oficiales llevó los aprobados a 9 de 12; pedir un plan antes del SQL corrigió dos errores de interpretación pero rompió dos consultas, y los aprobados quedaron en 9. Con el mismo prompt y también sin razonamiento, DeepSeek V4.1 Flash aprobó 11 de 12 con 1,2 s de latencia media; activar su razonamiento corrigió el error restante, de interpretación, y llevó los aprobados a 12 de 12 con 6,9 s. En un conjunto de reserva no usado para ajustar prompts, las dos configuraciones de Flash aprobaron 10 de 10 y las iteraciones de prompt, 6 de 10; evaluar todas las preguntas cuesta unos pocos centavos de dólar.

El trabajo muestra que el conocimiento del dominio en el prompt es necesario pero, con un modelo de 9B, insuficiente: los cambios de prompt redistribuyen errores, el cambio a un modelo más capaz explica la mayor parte del salto final y el razonamiento aporta la última pregunta. La principal limitación es que la evaluación mide una sola generación de SQL por pregunta sobre 22 preguntas de un único informe; el prototipo de agente con herramienta de SQL no fue evaluado como agente. Los próximos pasos son esa evaluación, un golden set más amplio y una capa semántica de métricas curadas.

---

## 2. Justificación de la Solución

### 2.1. Contexto y problema

La EPH es la principal encuesta socioeconómica de la Argentina: se releva de forma continua en 31 aglomerados urbanos y sus microdatos se publican trimestralmente en dos bases, de personas y de hogares [1, 2]. Responder una pregunta simple como «¿cuál es la tasa de desocupación?» requiere tres conocimientos que no están en los datos: el código de cada categoría (`ESTADO = 2` es desocupado), que cada fila representa `PONDERA` personas y se suma en lugar de contarse, y que la tasa se calcula sobre la población económicamente activa (PEA) y no sobre toda la población. La consulta que omite el universo es sintácticamente correcta y devuelve un número razonable; por eso el error es difícil de detectar.

El objetivo fue construir un sistema que responda preguntas en lenguaje natural sobre la EPH, devolviendo el resultado, el SQL ejecutado y los supuestos, y medir su exactitud contra cifras oficiales. El alcance de esta etapa es el 1T 2026, la tabla de personas y preguntas de mercado de trabajo.

### 2.2. Decisiones de diseño

La Tabla 1 registra las decisiones principales. Las decisiones de modelo se respaldan con las mediciones de la Sección 5 y de la Tabla 11.

**Tabla 1.** Decisiones de diseño.

| Decisión | Alternativas | Criterio | Trade-off asumido |
| --- | --- | --- | --- |
| SQLite local, reconstruida en cada ejecución | PostgreSQL o DuckDB como servicio | 21 MB de datos; cero infraestructura; corre en Colab | El modelo debe generar SQL del dialecto de SQLite; la división entre enteros es entera (`PONDERA` es entero), lo que obliga a una regla en el prompt (multiplicar por 1.0) |
| Tablas cargadas tal como las publica el INDEC; la recodificación (etiquetas, 0 → `NULL`) se deja para una capa semántica de vistas | Recodificar en la carga | El EDA no encontró errores que corregir (Sección 3); las tablas crudas permiten validar contra el informe del INDEC | Como la capa semántica no se implementó, el modelo trabaja con los códigos crudos y su significado tiene que ir en el prompt |
| No imputar faltantes ni Ns/Nr | Imputación por moda o por modelo | Los `NULL` son el universo de la pregunta; dejar los Ns/Nr (código 9) en el denominador es lo que hace el INDEC en su informe, y así se reproducen las respuestas del golden set; además pesan < 0,5% y el peor caso mueve < 0,4 p.p. (Tabla 4) | El modelo debe tratar los códigos 9 en los denominadores |
| Alcance de 10 columnas de `individual` y un trimestre | Todo el dataset | Las preguntas evaluadas se responden con esas columnas | No se evalúan ingresos, hogares ni series |
| Golden set con respuestas del informe del INDEC y SQL variado | Preguntas propias con respuestas calculadas por el equipo | Referencia externa e independiente; cubre distintas formas de SQL | Solo preguntas con respuesta publicada; 12 casos |
| Evaluación por ejecución y estructura | Comparar el texto del SQL con el de referencia | Hay muchas consultas válidas por pregunta | Requiere analizar el SQL; falsos negativos documentados (Sección 5.1) |
| Proveedor fijo y temperatura 0 | Router automático de proveedores | Con el router, el mismo prompt daba SQL distinto entre ejecuciones | Si el proveedor deja de servir el modelo, hay que volver a medir |
| Baseline Qwen 3.5 9B sin razonamiento | Llama 3.2 3B, Llama 3.1 8B, Qwen 3 14B, Qwen 3.5 9B con razonamiento | Escribe SQL correcto y falla por dominio; varios proveedores; segundos por pregunta (Tabla 11) | Sin razonamiento, no planifica antes de responder |
| I1: reglas genéricas del dominio con ejemplos ajenos al golden set | Ejemplos tomados del golden set | Los ejemplos del golden set inflaban la exactitud | Exactitud medida más baja pero no sesgada |
| I2: planificación del cálculo como comentarios SQL | Reglas de SQL genérico; autocorrección por ejecución; capa semántica | Los errores restantes eran de interpretación; las otras dos alternativas cambiaban el alcance | Más tokens de salida y latencia (12,7 s) |
| I3: cambiar solo el modelo (DeepSeek V4.1 Flash), con el prompt de I2 y sin razonamiento | Seguir iterando el prompt | I1 e I2 redistribuían errores (Sección 5.2); con el resto igual, la diferencia se atribuye al modelo | Modelo abierto pero de 552B parámetros: en la práctica, uso por API, con costo por token y dependencia del proveedor |
| I4: activar el razonamiento, con el mismo modelo y el mismo prompt | Quedarse con I3 | El error restante de I3 era de interpretación; el razonamiento se activa solo si su costo operativo es comparable al de las configuraciones anteriores: 6,9 s por pregunta frente a 12,7 s de I2 (en Qwen implicaba unos 5 min por pregunta, Tabla 11); es la configuración del agente | Casi nueve veces más tokens de salida (≈1.260 de razonamiento por pregunta) y de 1,2 a 6,9 s; su aporte se mide en una sola pregunta |
| Reserva escrita después de fijar los prompts y no usada para decisiones | Ajustar con todas las preguntas | Medir generalización sin sesgo de ajuste | 10 casos: cada uno vale 10 p.p. |
| Agente con una herramienta (`ejecutar_sql`) e instrucciones en el prompt del sistema | Skill cargado bajo demanda; herramienta de descripción de columnas | Con un único tema, el skill se cargaba siempre y agregaba un paso (Tabla 13) | 4.500–7.000 tokens de entrada por pregunta |
| Interfaz Gradio con link temporal | Aplicación web desplegada | Prueba de concepto | No es un despliegue; quien tiene el link usa la clave de API |

---

## 3. EDA y Descubrimientos

### 3.1. Descripción del corpus

**Tabla 2.** Dataset.

| Atributo | Valor |
| --- | --- |
| Origen | INDEC, microdatos de la EPH continua, 1er trimestre de 2026 [1] |
| Archivo | `EPH_usu_1_Trim_2026_txt.zip`, 3,4 MB, SHA-256 `d9d23945…c0343` |
| Formato | Dos archivos de texto delimitados por `;`, con encabezado, documentados en el diseño de registros [2] |
| Tamaño | `individual`: 43.739 filas × 234 columnas (30,1 millones de personas representadas); `hogar`: 15.447 × 98 |
| Acceso | Público y gratuito; copia en `datos_indec/` del repositorio |
| Referencia de respuestas | Informe *Mercado de trabajo. Tasas e indicadores socioeconómicos (EPH)*, 1T 2026 [1] |

El análisis se concentró en las 10 columnas que alcanzan para las preguntas evaluadas: `ANO4`, `TRIMESTRE`, `PONDERA`, `ESTADO`, `CH04`, `CAT_OCUP`, `EMPLEO`, `PP03J`, `NIVEL_ED` y `AGLOMERADO`. Para cada una se contrastaron los valores con el diseño de registros y, en las variables que aplican a una parte de la población, se cruzaron los faltantes con `ESTADO`.

### 3.2. Hallazgos y decisiones derivadas

**Ponderador.** `PONDERA` va de 23 a 8.983, sin faltantes, ceros ni valores no enteros, con una cola larga a la derecha (Figura 1): cada encuestado representa a un número muy distinto de personas, y contar filas no estima personas. El valor más frecuente en la muestra puede no ser el más frecuente en la población (Sección 5.3, caso 2). *Por eso decidimos* que toda cantidad y toda proporción se calcula con sumas de `PONDERA`, y lo incluimos como primera regla del prompt.

**Figura 1.** Histograma de `PONDERA` (eje x: valor del ponderador; eje y: cantidad de encuestados).

![Distribución de PONDERA](figuras/eda_pondera.png)

**Valores no documentados.** `CAT_OCUP` presenta el valor 0, ausente del diseño de registros, en 23.122 filas (Figura 2). El cruce con `ESTADO` muestra que son exactamente las personas fuera del universo de la variable (inactivos, menores de 10 años, sin entrevista individual y desocupados sin ocupación anterior). *Por eso decidimos* no imputarlo y exigir filtros con valores explícitos (`CAT_OCUP IN (1, 2, 4)` en lugar de `CAT_OCUP <> 3`), que de otro modo incluirían esos ceros.

**Figura 2.** Cantidad de encuestados por código de `CAT_OCUP` (eje x: código; eje y: encuestados). En naranja, el valor no documentado.

![Valores de CAT_OCUP](figuras/eda_cat_ocup.png)

**Faltantes como universo.** `EMPLEO` y `PP03J` tienen 24.166 `NULL` cada una, que coinciden exactamente con los no ocupados (Tabla 3). No son datos perdidos: son personas a quienes no se les hace la pregunta. *Por eso decidimos* no imputarlos y hacer explícito el universo de cada tasa, que se convirtió en el criterio central de evaluación (Sección 5.1).

**Tabla 3.** Faltantes de `EMPLEO` por condición de actividad (encuestados).

| `ESTADO` | Formal (1) | Informal (2) | Ns/Nr (9) | `NULL` |
| --- | --- | --- | --- | --- |
| Ocupado | 10.762 | 8.798 | 13 | 0 |
| Desocupado | 0 | 0 | 0 | 1.423 |
| Inactivo | 0 | 0 | 0 | 17.983 |
| Menor de 10 años | 0 | 0 | 0 | 4.674 |
| Sin entrevista individual | 0 | 0 | 0 | 86 |

**Sensibilidad de los Ns/Nr.** La Tabla 4 compara tres tratamientos de los Ns/Nr, incluido el peor caso de imputarlos todos en la categoría que más mueve el resultado. *Por eso decidimos* dejarlos en el denominador, como el INDEC: el efecto es menor que el error muestral y es la única opción que reproduce las cifras publicadas.

**Tabla 4.** Proporción ponderada afectada según el tratamiento de los Ns/Nr (dos decimales para mostrar la diferencia).

| Variable | Ns/Nr | Ns/Nr en el denominador | Excluidos | Peor caso |
| --- | --- | --- | --- | --- |
| `EMPLEO` (formales / ocupados) | 13 (0,10% de los ocupados) | 55,70% | 55,75% | 55,80% |
| `PP03J` (buscan otro empleo / ocupados) | 53 (0,35%) | 17,19% | 17,26% | 17,55% |

**Universo de las tasas.** Al reproducir a mano las 12 respuestas del golden set, la tasa de ocupados demandantes coincidió con el informe (15,8%) solo al dividir por la PEA; dividida por los ocupados da 17,2%. La misma condición produce tasas distintas según el denominador, y el informe no siempre lo explicita en el nombre de la tasa. *Por eso decidimos* que el conocimiento a transferir al modelo son las definiciones oficiales de cada tasa con su numerador y su denominador, no reglas de SQL; este hallazgo anticipó el principal tipo de error del baseline (Tabla 8).

**Aglomerados.** La base trae solo el código del aglomerado: 32 códigos, porque el Gran Buenos Aires se publica dividido en dos, todos documentados. Las muestras van de unos 700 a más de 5.500 encuestados, por lo que las estimaciones por aglomerado tienen mayor error que las del total. *Por eso decidimos* agregar los nombres con una tabla de equivalencias, que también recibe el agente, y registrar como limitación la falta de advertencias por baja confiabilidad (Sección 6).

**Período y resto de las columnas.** Todas las filas son de 2026, trimestre 1; `ESTADO`, `CH04` y `NIVEL_ED` no presentan valores fuera de lo documentado (86 personas con `ESTADO = 0`, sin entrevista individual, se cuentan en la población total). *Por eso decidimos* no filtrar por período en las consultas de esta etapa, y validarlo en la carga.

**Conclusión del EDA.** No hace falta corregir ni imputar datos; lo que el sistema necesita es conocimiento sobre ponderación, universos y definiciones. El preprocesamiento se limita a tipar los números sin alterar valores y a conservar los códigos de clasificación como texto.

---

## 4. Arquitectura Propuesta

### 4.1. Visión general

El sistema propuesto es un agente: un modelo de lenguaje con una herramienta para ejecutar consultas SQL de solo lectura sobre los microdatos (Figura 3). La generación de SQL de una sola llamada que se usó para comparar modelos y prompts es el banco de pruebas de la evaluación y se describe en la Sección 5.1.

**Figura 3.** Arquitectura del agente.

```mermaid
flowchart TB
    Z["ZIP oficial del INDEC"] --> I["Ingesta: SHA-256, carga, validación de período"]
    I --> DB[("eph_1t2026.sqlite<br/>solo lectura")]
    U["Pregunta + historial (chat Gradio)"] --> A["DeepSeek V4.1 Flash<br/>prompt del sistema: rol, alcance, formato,<br/>esquema, códigos, aglomerados, reglas del dominio"]
    A -- "llamada a la herramienta" --> T["ejecutar_sql: solo SELECT/WITH,<br/>una sentencia, hasta 50 filas"]
    T --> DB
    DB --> T
    T -- "filas o mensaje de error" --> A
    A --> R["Respuesta + consulta + supuestos"]
```

### 4.2. Etapas

**Tabla 5.** Etapas del agente.

| Etapa | Qué hace | Resultado | Dónde queda | Sección del notebook |
| --- | --- | --- | --- | --- |
| Ingesta | Descarga el ZIP del INDEC para el año y trimestre configurados, verifica su SHA-256, carga los dos archivos con los números tipados sin alterar valores y valida que todas las filas sean del período | Tablas `individual` y `hogar` | `eph_1t2026.sqlite` (21 MB, se regenera en cada ejecución); ZIP en `datos_indec/` | 3 (`obtener_zip`, `construir_base`) |
| Prompt del sistema | Define el rol, el alcance (1T 2026, 31 aglomerados), la forma de trabajar (no inventar datos; decir cuando una pregunta no se puede responder con la base), el formato de la respuesta y las instrucciones para escribir SQL: esquema de las 10 columnas con códigos y universos, los 32 códigos de aglomerado con su nombre y las reglas del dominio de I1 | Instrucciones que se envían al comienzo de cada pregunta | Notebook (`PROMPT_AGENTE`, `INSTRUCCIONES_SQL`) | 6.1 y 6.3 |
| Razonamiento y decisión | DeepSeek V4.1 Flash, temperatura 0, con razonamiento, recibe el prompt del sistema, el historial y la pregunta, y decide si ejecutar una consulta o responder | Llamada a la herramienta o respuesta final | — | 6.3 (`preguntar_al_agente`) |
| Ejecución de consultas | `ejecutar_sql` acepta solo una sentencia que empiece con `SELECT` o `WITH`, la ejecuta sobre una conexión en modo de solo lectura y devuelve columnas y hasta 50 filas, o el mensaje de error de SQLite para que el modelo corrija | Resultado en JSON | — | 6.2 (`ejecutar_sql`) |
| Ciclo | Repite decisión y ejecución hasta que el modelo responde o se alcanzan 8 pasos | Respuesta final | — | 6.3 |
| Respuesta | Tres partes: respuesta en una o dos oraciones, la consulta usada y los supuestos (universo, tratamiento de Ns/Nr, ponderación) | Texto para el usuario, con pasos, tokens y tiempo | Sesión del notebook | 6.3 (`mostrar_respuesta`); ejemplos en 6.5 |
| Interfaz | Chat de Gradio dentro del notebook y con un link público temporal; el historial permite preguntas de seguimiento | — | No se persiste | 6.4 |

### 4.3. Stack tecnológico

Versiones del entorno de la última ejecución completa del notebook (Tabla 6). En Colab las versiones preinstaladas pueden diferir.

**Tabla 6.** Stack tecnológico.

| Componente | Tecnología | Versión | Rol |
| --- | --- | --- | --- |
| Lenguaje | Python | 3.13.18 | Notebook |
| Base de datos | SQLite | 3.53.1 | Almacenamiento y ejecución de consultas |
| Datos | pandas / NumPy | 3.0.5 / 2.5.3 | Carga y resultados |
| Gráficos | matplotlib / seaborn | 3.11.2 / 0.13.2 | EDA |
| Análisis de SQL | sqlglot | 30.35.0 | Evaluación: extracción del universo de las consultas generadas |
| Cliente de LLM | openai | 3.60.0 | API compatible con OpenAI para Hugging Face y DeepSeek |
| Interfaz | Gradio | 6.33.0 | Chat del prototipo |
| LLM baseline e I1–I2 | `Qwen/Qwen3.5-9B` vía Hugging Face Inference Providers, proveedor DeepInfra | — | Generación de SQL sin razonamiento |
| LLM I3, I4 y agente | DeepSeek V4.1 Flash (`deepseek-flash`), API oficial | — | Generación sin razonamiento (I3) y con razonamiento (I4 y agente); *tool calling* |
| Ejecución | ipykernel / nbclient | 7.4.0 / 0.11.0 | Ejecución del notebook |

**Artefactos.** El repositorio contiene el notebook con todas sus salidas (`notebooks/eph_1t2026_sqlite.ipynb`), el ZIP de microdatos y el informe del INDEC (`datos_indec/`), la presentación (`presentacion/`) y este informe (`informe/`). La base SQLite se genera en cada ejecución. Las preguntas, respuestas esperadas, consultas de referencia y universos aceptados del golden set y de la reserva están definidos en el notebook (`PREGUNTAS`, `ESPERADO`, `CASOS_EVALUACION`, `UNIVERSOS`, `RESERVA`). Las claves de API se leen de los *Secrets* de Colab, de variables de entorno o de un `.env` no versionado.

---

## 5. Evaluación de Resultados

### 5.1. Protocolo de evaluación

**Golden set.** 12 preguntas de mercado de trabajo con respuesta publicada en el informe del INDEC (Anexo A). Se eligieron para que la respuesta no dependa de decimales no publicados y para que el SQL que las resuelve sea variado: agregaciones condicionales, `GROUP BY` con `HAVING`, `MIN` y `MAX` sobre grupos, subconsultas, funciones de ventana y CTE. Cada respuesta se reprodujo con una consulta de referencia escrita a mano; las 12 coincidieron con el informe.

**Reserva.** 10 preguntas adicionales (Anexo A), escritas después de fijar los prompts, con la misma fuente y las mismas columnas pero con combinaciones nuevas de conceptos y patrones. No se usaron para ninguna decisión. No hay otro split: no hay entrenamiento.

**Baseline.** No existe una práctica previa automatizada; la alternativa actual es escribir el SQL a mano. El baseline es una solución naíf propia: el modelo recibe la descripción de las 10 columnas (nombre, significado, códigos y universo) y la pregunta, sin ejemplos ni definiciones de tasas, y responde en una sola llamada. La elección del modelo se detalla en el Anexo B (Tabla 11).

**Banco de pruebas.** Para comparar modelos y prompts, cada pregunta pasa por una sola generación de SQL, sin herramientas ni reintentos (Figura 4): se arma el prompt de la configuración (la descripción de las 10 columnas; desde I1, las 20 reglas del dominio y 4 ejemplos; desde I2, la instrucción de planificar; I3 e I4 usan el prompt de I2), se llama al modelo con temperatura 0, se extrae el SQL del texto (bloque de código o desde el primer `SELECT`/`WITH`), se ejecuta en modo de solo lectura y se calculan las métricas. Así se mide la capacidad del modelo de traducir una pregunta en un intento, sin el efecto de un ciclo de corrección.

**Figura 4.** Banco de pruebas de la evaluación.

```mermaid
flowchart LR
    subgraph E1["1 · Ingesta"]
      A1["ZIP oficial INDEC"] --> B1["SHA-256 · extracción · tipado · validación de período"] --> C1[("eph_1t2026.sqlite")]
    end
    subgraph E2["2 · Generación"]
      A2["Pregunta"] --> B2["Prompt: esquema + reglas del dominio + plan<br/>LLM vía API"] --> C2["SQL"]
    end
    subgraph E3["3 · Ejecución"]
      B3["Extracción del SQL · SQLite solo lectura"] --> C3["Resultado"]
    end
    subgraph E4["4 · Evaluación"]
      B4["Normalización · chequeos de estructura (sqlglot) · métricas"] --> C4["Métricas por pregunta y configuración"]
    end
    C1 --> B3
    C2 --> B3
    C3 --> B4
```

**Métricas.** No se compara el texto del SQL con el de referencia, porque hay muchas formas válidas de escribir la misma consulta: se ejecuta la consulta generada y se compara su resultado con la respuesta publicada. Pero una coincidencia de resultado puede ser casual: en la evaluación hubo una respuesta correcta sin ponderar (Sección 5.3, caso 2) y otra con un filtro inventado (caso 5). Por eso se agregan chequeos de estructura y se define como métrica principal el caso aprobado (Tabla 7).

**Tabla 7.** Métricas.

| Métrica | Definición |
| --- | --- |
| Respuesta correcta | Resultado normalizado igual al esperado (tolerancia 0,05): porcentajes con un decimal, aceptando escalas 0–1 y 0–100; miles sin decimales; cantidades enteras; códigos traducidos a su nombre |
| Estructura correcta | La consulta lee `individual`, usa las columnas necesarias, suma `PONDERA` y su universo es el esperado |
| **Caso aprobado** | Respuesta correcta y estructura correcta |
| Latencia | Segundos desde la llamada al modelo hasta el resultado de la consulta |
| Tokens | Entrada, salida y razonamiento por pregunta |

**Verificación del universo.** El SQL se analiza como árbol con sqlglot: se toma el `SELECT` que lee `individual` (el primero con `WHERE` si hay subconsultas o CTE), su `WHERE` y, si hay una división, la condición del denominador (`SUM(CASE WHEN … THEN PONDERA …)` o subconsulta con `WHERE`). El filtro resultante se compara con el esperado **por ejecución**: son iguales si seleccionan las mismas filas. Así se aceptan formas equivalentes (`ESTADO = 1 OR ESTADO = 2` frente a `ESTADO IN (1, 2)`) y se detectan filtros faltantes o de más. Solo se analiza la primera división del `SELECT`; las consultas que calculan numerador y denominador dentro de una CTE pueden dar falsos negativos (se observó uno en la reserva, R7 de I2).

**Reproducibilidad.** Temperatura 0 y proveedor fijo. Con el proveedor fijado, dos ejecuciones del baseline dieron el mismo SQL en las 12 preguntas.

### 5.2. Resultados comparativos

La Tabla 8 compara las configuraciones con las mismas métricas; la Figura 5 muestra la progresión. Cada variante cambia una sola cosa respecto de la anterior: I1 e I2 cambian el prompt, I3 el modelo e I4 activa el razonamiento.

**Tabla 8.** Resultados en el golden set (12 preguntas).

| Configuración | Respuesta correcta | Estructura correcta | Casos aprobados | Latencia media | Tokens entrada / salida |
| --- | --- | --- | --- | --- | --- |
| Baseline B0: Qwen 3.5 9B, solo esquema | 16,7% (2) | 8,3% (1) | **8,3% (1)** | 6,15 s | 452 / 101 |
| Variante I1: + reglas del dominio | 75,0% (9) | 91,7% (11) | **75,0% (9)** | 4,91 s | 1.311 / 84 |
| Variante I2: + planificación | 83,3% (10) | 75,0% (9) | **75,0% (9)** | 12,73 s | 1.513 / 220 |
| Variante I3: DeepSeek V4.1 Flash sin razonamiento, prompt de I2 | 91,7% (11) | 100% (12) | **91,7% (11)** | 1,19 s | 1.507 / 169 |
| Sistema final I4: + razonamiento | 100% (12) | 100% (12) | **100% (12)** | 6,91 s | 1.533 / 1.469 (1.258 de razonamiento) |

**Figura 5.** Porcentaje de preguntas por métrica y configuración (eje x: configuración; eje y: porcentaje de preguntas). Las barras marrones corresponden a la reserva (Tabla 10).

![Resultados por configuración](figuras/resultados_iteraciones.png)

**Tabla 9.** Casos aprobados por pregunta (✓ aprobado; ✗ no aprobado; entre paréntesis, respuesta correcta sin estructura correcta).

| Configuración | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B0 | ✗ | ✗ | (✓) | ✗ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| I1 | ✓ | ✗ | ✓ | ✗ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| I2 | ✓ | ✓ | ✓ | ✓ | ✗ | ✓ | ✓ | ✓ | ✓ | (✓) | ✓ | ✗ |
| I3 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ | ✓ | ✓ | ✓ | ✓ |
| I4 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |

**Interpretación.**

- **B0.** El modelo escribe subconsultas, `HAVING`, mínimos sobre grupos y `OFFSET`; un solo error es de escritura (pregunta 12). Los demás son de dominio: 7 de universo y 2 de medida mal interpretada (aporte a una tasa; división invertida). El error dominante coincide con el hallazgo del EDA sobre universos.
- **I1.** Las definiciones corrigen 8 de los 10 errores sin aumentar la latencia, aunque el prompt casi se triplica. Quedan tres errores (2, 4 y 5), cuyas definiciones ya estaban en el prompt; la 5 es una regresión respecto de B0.
- **I2.** El plan corrige las preguntas 2 y 4, pero introduce errores de construcción en la 10 y la 12, que I1 resolvía, y los aprobados no cambian. En esos errores el plan es correcto y el SQL no lo sigue. Hipótesis: con un modelo de este tamaño, el límite ya no es el prompt sino la capacidad de aplicar todas las instrucciones a la vez.
- **I3.** Con el mismo prompt y el razonamiento desactivado, el cambio de modelo aprueba 11 de 12, en 1,2 s por pregunta: resuelve las de interpretación (2 y 4) sin romper las de construcción (10 y 12) y usa el universo correcto en la 5. Como solo cambia el modelo, la mejora se le atribuye a él, y la hipótesis se confirma: el límite no estaba en el prompt. El único error es la pregunta 8, de interpretación de la forma de la respuesta (Sección 5.3, caso 6).
- **I4.** Con el mismo modelo y el mismo prompt, el razonamiento corrige la pregunta 8 y aprueba las 12. Multiplica casi por nueve los tokens de salida y lleva la latencia a 6,9 s, todavía por debajo de I2; evaluar las 12 preguntas sigue costando unos pocos centavos de dólar. Su aporte se apoya en una sola pregunta.

**Tabla 10.** Generalización: casos aprobados en el golden set y en la reserva.

| Configuración | Respuesta correcta (reserva) | Estructura correcta (reserva) | Aprobados reserva | Aprobados golden set | Diferencia | Latencia reserva |
| --- | --- | --- | --- | --- | --- | --- |
| B0 | 50% | 40% | 30% | 8% | +22 p.p. | 5,2 s |
| I1 | 60% | 80% | 60% | 75% | −15 p.p. | 4,6 s |
| I2 | 70% | 80% | 60% | 75% | −15 p.p. | 13,7 s |
| I3 | 100% | 100% | 100% | 92% | +8 p.p. | 1,8 s |
| I4 | 100% | 100% | 100% | 100% | 0 p.p. | 5,9 s |

Las iteraciones de prompt pierden 15 p.p. en la reserva: parte de su mejora en el golden set era ajuste a esas preguntas. Los errores de la reserva son del mismo tipo (universo solo en el denominador en R9; concepto no asociado a su definición en R2; errores de construcción con el plan en R3 y R7). I1 e I2 aprueban la misma cantidad pero no las mismas preguntas. B0 rinde mejor en la reserva porque varias preguntas son directas (una cantidad absoluta, proporciones dentro de un solo universo). Las dos configuraciones de Flash aprueban las 10, incluidas las que combinan pasos de forma nueva (R7, R8, R10): en la reserva, el razonamiento no agrega casos aprobados.

**Prototipo de agente.** No se evaluó con el golden set en modo agente (Sección 6). Sobre cuatro preguntas de prueba respondió en 2 o 3 pasos, entre 3,1 y 5,4 s y entre 4.437 y 6.992 tokens de entrada, con valores que coinciden con el informe cuando la cifra está publicada (Anexo C).

### 5.3. Análisis de errores

**Caso 1 — Universo equivocado (B0, pregunta 1).** Entrada: «¿Cuál es la tasa de actividad?». Salida: 51,7% (esperado 48,6%), con la consulta

```sql
SELECT SUM(CASE WHEN ESTADO = 1 THEN PONDERA ELSE 0 END) * 100.0
     / SUM(CASE WHEN ESTADO IN (1, 2, 3) THEN PONDERA ELSE 0 END)
FROM individual
WHERE ANO4 = 2026 AND TRIMESTRE = 1
```

Causa raíz: el modelo no conoce la definición del INDEC; usa ocupados en lugar de la PEA en el numerador y la población de 10 años y más con entrevista en lugar de toda la población en el denominador. La consulta es válida y el número es plausible. Corrección: reglas del dominio en el prompt (I1), que incluyen cada tasa oficial con su numerador y su denominador. Resultado: corregida en todas las configuraciones siguientes.

**Caso 2 — Acierto casual sin ponderar (B0, pregunta 3).** Entrada: «¿Cuál es el nivel educativo más frecuente entre los desocupados?». Salida: «Secundario completo», correcta, pero la consulta ordena por `COUNT(*)`:

```sql
SELECT NIVEL_ED
FROM individual
WHERE ESTADO = 2
GROUP BY NIVEL_ED
ORDER BY COUNT(*) DESC
LIMIT 1
```

Causa raíz: el modelo cuenta filas; el resultado coincide porque el nivel más frecuente en la muestra es también el de la población. Corrección: la regla de ponderación de I1; además, el chequeo de ponderador evita contar este caso como aprobado. Resultado: aprobada desde I1.

**Caso 3 — Universo solo en el denominador (I1, pregunta 5).** Entrada: «¿Qué proporción de los ocupados informales trabaja por cuenta propia?». Salida: 54,8% (esperado 35,7%):

```sql
SELECT SUM(CASE WHEN CAT_OCUP = 2 THEN PONDERA ELSE 0 END) * 1.0
     / SUM(CASE WHEN EMPLEO = 2 THEN PONDERA ELSE 0 END)
FROM individual
WHERE ESTADO = 1;
```

Causa raíz: la condición de informalidad se aplica al denominador pero no al numerador, que cuenta a todos los cuentapropistas ocupados. La definición de informales y la regla de la tasa de un grupo estaban en el prompt. Corrección intentada: planificación (I2), sin éxito: el plan definió como universo «los ocupados» y omitió a los informales (24,2%). Resultado: corregida solo con el cambio de modelo (I3 e I4), que usa `ESTADO = 1 AND EMPLEO = 2` como universo. Es la misma falla que se repite en la reserva (R9).

**Caso 4 — Plan correcto, SQL inválido (I2, pregunta 12).** Entrada: «¿Cuántas personas viven en el aglomerado más poblado (en miles)?». El plan es correcto (toda la población, cantidad en miles para el aglomerado más poblado), pero la subconsulta agrupa por una columna inexistente (`aglo`) y la ejecución falla:

```sql
SELECT SUM(PONDERA) * 1.0 / 1000.0 AS personas_en_miles
FROM (
    SELECT aglo, SUM(PONDERA) AS total_poblacion
    FROM individual
    GROUP BY aglo
    ORDER BY total_poblacion DESC
    LIMIT 1
) AS mas_poblado
```

Causa raíz: el modelo no traduce de forma confiable un plan correcto a SQL cuando el prompt crece. Corrección: cambio de modelo. I3 agrupa por aglomerado, ordena por población y se queda con el primero; I4 lo resuelve con `WHERE AGLOMERADO = (SELECT AGLOMERADO … ORDER BY SUM(PONDERA) DESC LIMIT 1)`.

**Caso 5 — Respuesta correcta con filtro inventado (I2, pregunta 10).** Entrada: «¿Cuántos aglomerados tienen una tasa de actividad mayor que la del total?». Salida: 8, correcta, pero la consulta agrega por su cuenta un filtro que excluye al aglomerado 9 (Comodoro Rivadavia-Rada Tilly); el resultado coincide porque ese aglomerado no cambia la cuenta. Causa raíz: el modelo agrega una condición que no está en la pregunta ni en el plan. Corrección: el chequeo de universo lo detecta y el caso no se aprueba; con I3 e I4 desaparece. Sin el chequeo de estructura, la exactitud de I2 se habría reportado como 10 de 12 aprobadas.

**Caso 6 — Cálculo correcto, respuesta con otra forma (I3, pregunta 8).** Entrada: «¿Cuál es la tasa de desocupación más baja entre los aglomerados?». Salida: el código 18 (Santiago del Estero-La Banda), en lugar de 0,7%:

```sql
SELECT AGLOMERADO
FROM individual
WHERE ESTADO IN (1, 2)
GROUP BY AGLOMERADO
ORDER BY SUM(CASE WHEN ESTADO = 2 THEN PONDERA ELSE 0 END) * 1.0
         / SUM(PONDERA) ASC
LIMIT 1
```

Causa raíz: el universo, la tasa y el orden son correctos, pero la consulta devuelve el aglomerado que tiene la tasa más baja y no la tasa; la estructura es correcta y la respuesta no. Es un error de interpretación de la forma de la respuesta, no de dominio ni de SQL. Corrección: activar el razonamiento (I4), que con el mismo cálculo devuelve el aglomerado junto con su tasa.

**Errores del propio pipeline de evaluación.** (a) La primera versión del chequeo de universo buscaba texto y aprobaba consultas que dividían por toda la población; se reemplazó por el análisis con sqlglot. (b) La normalización tomaba el código de aglomerado como respuesta numérica; se excluyeron las columnas de código. (c) Una primera versión del prompt de I1 usaba como ejemplos el SQL de preguntas evaluadas, lo que inflaba la exactitud; se reemplazaron por ejemplos de preguntas no evaluadas. (d) DeepSeek V4.1 Flash con razonamiento agotaba el límite inicial de tokens razonando, sin llegar a escribir el SQL; se fijó `max_tokens = 8192`.

---

## 6. Conclusiones

**Logros.** El objetivo central se cumplió dentro del alcance acotado: el sistema final responde las 12 preguntas del golden set y las 10 de la reserva con el valor publicado por el INDEC y la estructura correcta, frente a 1 de 12 del baseline. Las respuestas son auditables: el prototipo devuelve el resultado, el SQL y los supuestos. La evaluación por ejecución con verificación del universo resultó necesaria: detectó al menos un acierto numérico con un filtro inventado (caso 5) y uno sin ponderar (caso 2).

**Hallazgos.** (1) El error dominante de un modelo general en este dominio es de universo, no de SQL. (2) Las definiciones del dominio en el prompt explican la mayor parte de la mejora (de 1 a 9 aprobados). (3) Con un modelo de 9B, las técnicas de prompting adicionales redistribuyen los errores en lugar de eliminarlos, y parte de la mejora no generaliza (−15 p.p. en la reserva). (4) El cambio a un modelo más capaz, con el mismo prompt y sin razonamiento, explica la mayor parte del salto final (de 9 a 11 aprobados en el golden set y de 6 a 10 en la reserva); activar el razonamiento corrigió el último error, de interpretación (de 11 a 12).

**Limitaciones.**

1. **Evaluación de un solo paso.** Las métricas miden una generación de SQL por pregunta; el agente, que puede corregir sus consultas, no se evaluó con el golden set ni la reserva. Sus resultados (Anexo C) son una muestra de cuatro preguntas, sin métricas sistemáticas.
2. **Conjuntos chicos y saturados.** 22 preguntas de un único informe; con el sistema final ambos conjuntos dan 100% y ya no permiten comparar mejoras: I3 e I4 difieren en una sola pregunta. Cada pregunta vale 8,3 o 10 p.p.
3. **Generalización limitada.** La reserva mide preguntas nuevas sobre conceptos y columnas conocidos, no temas nuevos (ingresos, hogares, series de varios trimestres).
4. **Aporte de las reglas al modelo final no medido.** I3 e I4 usan el prompt de I2; no se midió el desempeño de DeepSeek V4.1 Flash con el prompt del baseline.
5. **Poca evidencia sobre el razonamiento.** I4 se diferencia de I3 en una sola pregunta del golden set y en ninguna de la reserva, con una corrida por configuración; no alcanza para afirmar que el razonamiento mejore el resultado en general.
6. **Chequeo de estructura imperfecto.** El análisis del universo da falsos negativos con CTE, y los chequeos de columnas y ponderador verifican presencia, no uso.
7. **Confiabilidad estadística.** El INDEC advierte que estimaciones con coeficiente de variación mayor a 25% no son confiables (por ejemplo, la desocupación de Santiago del Estero-La Banda: 53,7%) [1]. Ni la evaluación ni el agente lo contemplan.
8. **Ambigüedad.** El agente elige una interpretación sin pedir aclaración ante preguntas ambiguas.
9. **Dependencia de terceros.** Los modelos se consumen por API; un cambio de versión o de proveedor puede alterar los resultados.
10. **Sin evaluación cualitativa.** No se evaluó la redacción de las respuestas del agente (claridad, pertinencia de los supuestos) con juicio humano.

**Aprendizajes del equipo.** Reproducir a mano las respuestas del INDEC antes de evaluar modelos mostró que lo crítico es el universo de cada tasa; por eso la evaluación verifica el universo además del número, y así detectó aciertos casuales que la exactitud sola no mostraba. Elegir el baseline con un modelo que ya escribe SQL fue necesario para que las iteraciones midieran conocimiento del dominio y no sintaxis; un primer intento con Llama 3.1 8B obligaba a dedicar iteraciones a enseñar SQL. Tomar decisiones con el golden set y dejar la reserva intacta mostró que parte de la mejora de las iteraciones de prompt era ajuste. Haríamos distinto dos cosas: escribir la reserva al inicio, junto con el golden set, porque la escribimos recién cuando el golden set ya estaba saturado y hasta el final no supimos cuánto de la mejora de I1 e I2 era ajuste; y fijar el proveedor de inferencia desde la primera medición, porque con el router el mismo prompt daba SQL distinto entre ejecuciones y los resultados no eran comparables.

**Trabajo futuro.** A corto plazo: evaluar el agente completo (exactitud, pasos, costo, latencia) sobre ambos conjuntos; medir el modelo final con los prompts de B0 e I1, para separar el aporte del prompt del del modelo; repetir cada configuración varias veces para estimar la variabilidad y el aporte del razonamiento; ampliar el golden set con preguntas más difíciles y una reserva nueva; incorporar advertencias de confiabilidad a partir de los coeficientes de variación. A mediano plazo: una capa semántica con métricas curadas (por ejemplo, `tasa_desocupacion(filtros, agrupar_por)`) que el agente invoque en lugar de reconstruir cada definición; sumar trimestres y la tabla de hogares. Para pasar de la prueba de concepto a un MVP: separar la ingesta en un proceso programado por trimestre, servir la base en un motor con control de acceso, exponer el agente como servicio (API o servidor MCP) con límites de tiempo, reintentos y registro de cada pregunta con su SQL para auditoría.

**Consideraciones éticas.** Los microdatos son públicos y anonimizados por el INDEC (los hogares se identifican con un código) y el sistema produce solo agregados ponderados. A las APIs de los modelos se envían el esquema, las reglas, la pregunta y, en el agente, resultados de consultas acotados a 50 filas. La EPH cubre 31 aglomerados urbanos: sus resultados no representan a la población rural. El principal riesgo es una cifra plausible con un universo equivocado; por eso cada respuesta expone el SQL y los supuestos, y las cifras que el INDEC no publica deben presentarse como estimaciones propias, no oficiales. El sistema no reemplaza las publicaciones oficiales ni constituye asesoramiento para decisiones económicas o de política pública; ante una pregunta fuera de alcance o una estimación de baja confiabilidad debería derivar a las fuentes del INDEC o a un analista. El link público de Gradio permite usar la clave de API de quien ejecuta el notebook y debe compartirse con cuidado.

---

## 7. Referencias

[1] INDEC (2026). *Mercado de trabajo. Tasas e indicadores socioeconómicos (EPH). Primer trimestre de 2026.* Instituto Nacional de Estadística y Censos.

[2] INDEC (2026). *Encuesta Permanente de Hogares. Diseño de registros y estructura para las bases preliminares Hogar y Personas. Primer trimestre de 2026.*

---

## Anexos

### Anexo A — Golden set y reserva

**Tabla A1.** Golden set.

| # | Pregunta | Respuesta | Fuente [1] | Estructura SQL |
| --- | --- | --- | --- | --- |
| 1 | ¿Cuál es la tasa de actividad? | 48,6% | Cuadro 1.1 | Agregación condicional sobre toda la población |
| 2 | ¿Cuántos puntos porcentuales más alta es la tasa de desocupación de las mujeres que la de los varones? | 0,8 p.p. | Cuadro 1.3 | Dos tasas en una consulta y resta |
| 3 | ¿Cuál es el nivel educativo más frecuente entre los desocupados? | Secundario completo | Cuadro 1.7 | `GROUP BY`, `ORDER BY`, `LIMIT` |
| 4 | ¿Cuántos puntos porcentuales de la tasa de desocupación aportan los desocupados con secundario completo? | 2,8 p.p. | Cuadro 1.6 | Subgrupo en el numerador, PEA en el denominador |
| 5 | ¿Qué proporción de los ocupados informales trabaja por cuenta propia? | 35,7% | Cuadro 1.5 | Universo definido por la formalidad |
| 6 | ¿Cuál es la tasa de ocupados demandantes de empleo? | 15,8% | Cuadro 1.1 | Condición sobre ocupados, denominador la PEA |
| 7 | ¿Cuántos aglomerados tienen una tasa de desocupación de 9% o más? | 5 | Cuadro 3.1 | `GROUP BY` + `HAVING` + `COUNT` sobre subconsulta |
| 8 | ¿Cuál es la tasa de desocupación más baja entre los aglomerados? | 0,7% | Cuadro 3.1 | `MIN` sobre tasas agrupadas |
| 9 | ¿Qué aglomerado tiene la segunda tasa de desocupación más alta? | Bahía Blanca-Cerri | Cuadro 3.1 | Función de ventana |
| 10 | ¿Cuántos aglomerados tienen una tasa de actividad mayor que la del total de los 31 aglomerados? | 8 | Cuadro 3.1 | `HAVING` contra subconsulta escalar |
| 11 | ¿Cuántos puntos porcentuales separan la tasa de actividad más alta y la más baja entre aglomerados? | 13,1 p.p. | Cuadro 3.1 | `MAX` − `MIN` sobre una CTE |
| 12 | ¿Cuántas personas viven en el aglomerado más poblado (en miles)? | 13.229 | Cuadro 3.2 | `MAX` de un `SUM` agrupado |

**Tabla A2.** Reserva.

| # | Pregunta | Respuesta | Fuente [1] | Diferencia con el golden set |
| --- | --- | --- | --- | --- |
| R1 | ¿Cuál es la tasa de informalidad? | 44,2% | Cuadro 1.3 | Tasa definida en el prompt y no preguntada en el golden set |
| R2 | ¿Qué proporción de los asalariados no tiene descuento jubilatorio? | 37,9% | Cuadro 1.5 | Universo de asalariados |
| R3 | ¿Cuántos puntos porcentuales de la tasa de empleo aportan los asalariados informales? | 12,2 p.p. | Cuadro 1.4 | Aporte a otra tasa |
| R4 | ¿Cuántas personas desocupadas hay (en miles)? | 1.145 | Cuadro 1.3 | Cantidad absoluta |
| R5 | ¿Qué aglomerado tiene la tasa de actividad más baja? | Viedma-Carmen de Patagones | Cuadro 3.1 | Orden ascendente sobre otra tasa |
| R6 | ¿Cuántos aglomerados tienen una tasa de empleo menor a 42%? | 8 | Cuadro 3.1 | `HAVING` con otra tasa |
| R7 | ¿Cuál es la tasa de desocupación del aglomerado más poblado? | 9,7% | Cuadros 3.1 y 3.2 | Grupo elegido en una subconsulta |
| R8 | ¿Cuántos desocupados hay en el aglomerado con mayor tasa de desocupación (en miles)? | 9 | Cuadros 3.1 y 3.2 | Grupo elegido por una tasa |
| R9 | ¿Qué proporción de los ocupados tiene nivel superior o universitario completo? | 24,8% | Cuadro 1.5 | Otra categoría y otro universo |
| R10 | ¿Cuántos puntos porcentuales supera la tasa de actividad más alta entre aglomerados a la del total? | 4,8 p.p. | Cuadro 3.1 | Máximo por grupo contra el total |

### Anexo B — Selección del modelo del baseline

**Tabla 11.** Modelos probados con el prompt del baseline.

| Modelo | Resultado | Decisión |
| --- | --- | --- |
| `deepseek-coder-1.3b-instruct`, local en CPU | 30–40 min por evaluación completa; ningún proveedor de API lo sirve | Descartado |
| Llama 3.2 3B | SQL inválido en la mayoría de las preguntas (tablas y columnas inventadas) | Descartado |
| Llama 3.1 8B | Falla todas las consultas de varios pasos; sus errores son de SQL | Descartado |
| Qwen 3 14B | SQL correcto, falla por dominio; unos 24 s por pregunta; un solo proveedor | Descartado |
| Qwen 3.5 9B con razonamiento | ≈7.000 tokens de razonamiento, casi 5 min por respuesta | Descartado |
| Qwen 3.5 9B sin razonamiento | SQL correcto, falla por dominio, segundos por pregunta, varios proveedores | **Elegido** |

### Anexo C — Prompts de las iteraciones y prototipo de agente

Los prompts se arman en el notebook con `armar_prompt` (B0, sección 5.2), `armar_prompt_iteracion_1` (I1, sección 5.7.1) y `armar_prompt_iteracion_2` (I2, sección 5.8.1). Como ejemplo se usa la pregunta 5 del golden set.

**Prompt del baseline (B0).** El esquema de las 10 columnas, la instrucción y la pregunta:

```{.text .prompt}
Tabla `individual`: una fila por persona encuestada en la Encuesta Permanente de Hogares (EPH)
del INDEC, 1er trimestre de 2026. Columnas:
- ANO4: año (siempre 2026).
- TRIMESTRE: trimestre (siempre 1).
- PONDERA: ponderador; cantidad de personas de la población que representa la fila.
- ESTADO: condición de actividad. 0 = sin entrevista individual, 1 = ocupado, 2 = desocupado,
  3 = inactivo, 4 = menor de 10 años.
- CH04: sexo. 1 = varón, 2 = mujer.
- CAT_OCUP: categoría ocupacional. 0 = no corresponde, 1 = patrón, 2 = cuenta propia,
  3 = obrero o empleado (asalariado), 4 = trabajador familiar sin remuneración, 9 = Ns/Nr.
- EMPLEO: formalidad del empleo (solo ocupados). 1 = formal, 2 = informal, 9 = Ns/Nr.
- PP03J: además de su trabajo, ¿estuvo buscando otro empleo? (solo ocupados). 1 = sí, 2 = no, 9 = Ns/Nr.
- NIVEL_ED: máximo nivel educativo. 1 = primario incompleto, 2 = primario completo,
  3 = secundario incompleto, 4 = secundario completo, 5 = superior o universitario incompleto,
  6 = superior o universitario completo, 7 = sin instrucción, 9 = Ns/Nr.
- AGLOMERADO: código del aglomerado urbano (número entero).

Escribí una consulta SQL para SQLite que responda la siguiente pregunta. Respondé solo con la consulta SQL, sin explicaciones.

Pregunta: ¿Qué proporción de los ocupados informales trabaja por cuenta propia?
```

**Prompt de I1.** El mismo esquema, seguido de las reglas del dominio y los ejemplos (`REGLAS_DOMINIO`, `EJEMPLOS_DOMINIO`); la pregunta va al final, con la instrucción «Respondé únicamente con la consulta SQL.». Bloque agregado después del esquema:

```{.text .prompt}
Reglas obligatorias para trabajar con la EPH:

Ponderación

1. La tabla individual contiene una fila por persona encuestada.
2. PONDERA es el ponderador estadístico. Cada fila representa
   PONDERA personas de la población.
3. Para estimar cantidades de personas se debe usar SUM(PONDERA),
   nunca COUNT(*).
4. Para calcular proporciones se debe dividir una suma ponderada
   por otra suma ponderada.
5. En SQLite se debe multiplicar el numerador por 1.0 para evitar
   la división entera.

Grupos de población

6. Población total: todas las filas de la tabla, sin filtrar por
   ESTADO. Incluye a los menores de 10 años y a quienes no tuvieron
   entrevista individual.
7. Ocupados: ESTADO = 1. Desocupados: ESTADO = 2. Inactivos: ESTADO = 3.
8. Población económicamente activa (PEA): ESTADO IN (1, 2).
9. Asalariados: ocupados con CAT_OCUP = 3. No asalariados: ocupados
   con CAT_OCUP IN (1, 2, 4) (patrones, cuenta propia y trabajadores
   familiares sin remuneración).
10. Ocupados formales: ocupados con EMPLEO = 1. Ocupados informales:
    ocupados con EMPLEO = 2.
11. Ocupados demandantes de empleo: ocupados que buscan otro empleo
    (PP03J = 1).
12. Los códigos 9 (Ns/Nr) quedan en el denominador: no se excluyen
    ni se imputan.

Tasas oficiales del INDEC (cada una con su numerador y su denominador)

13. Tasa de actividad = PEA / población total.
14. Tasa de empleo = ocupados / población total.
15. Tasa de desocupación = desocupados / PEA.
16. Tasa de ocupados demandantes de empleo = ocupados demandantes / PEA.
17. Tasa de informalidad = ocupados informales / ocupados.
18. La tasa de un grupo (por ejemplo, de un sexo o de un aglomerado)
    usa el mismo numerador y el mismo denominador, restringidos a las
    personas de ese grupo.

Medidas derivadas

19. La diferencia entre dos tasas o porcentajes se expresa en puntos
    porcentuales: se calcula cada tasa por separado y se restan.
20. El aporte de un grupo a una tasa son las personas del grupo que
    están en el numerador de la tasa, divididas por el denominador
    completo de la tasa (no solo el del grupo). La suma de los aportes
    de todos los grupos da la tasa total.

Ejemplos:

Cantidad de personas inactivas:

SELECT SUM(PONDERA)
FROM individual
WHERE ESTADO = 3;

Proporción de mujeres en la población:

SELECT
    SUM(CASE WHEN CH04 = 2 THEN PONDERA ELSE 0 END) * 1.0
    / SUM(PONDERA)
FROM individual;

Proporción de inactivos con secundario completo:

SELECT
    SUM(CASE WHEN NIVEL_ED = 4 THEN PONDERA ELSE 0 END) * 1.0
    / SUM(PONDERA)
FROM individual
WHERE ESTADO = 3;

Proporción de mujeres dentro de la PEA:

SELECT
    SUM(CASE WHEN CH04 = 2 THEN PONDERA ELSE 0 END) * 1.0
    / SUM(PONDERA)
FROM individual
WHERE ESTADO IN (1, 2);

La consulta debe responder exactamente la pregunta planteada.
Debe utilizar la tabla y las columnas necesarias.
Debe devolver únicamente SQL, sin explicaciones ni texto adicional.
```

**Prompt de I2.** El prompt de I1 sin la línea «Debe devolver únicamente SQL, sin explicaciones ni texto adicional.», con la instrucción de planificar (`PLAN`) antes de la pregunta, y con la instrucción final cambiada por «Respondé únicamente con el plan, como comentarios SQL, y la consulta SQL.». Bloque agregado:

```{.text .prompt}
Antes de escribir la consulta, planificala. Escribí el plan como comentarios SQL
(líneas que empiezan con --), con estas cuatro líneas:

-- Universo: el grupo de personas sobre el que se calcula (el denominador) y su
--   condición. Si es toda la población, escribí "toda la población".
-- Numerador: la condición que se mide dentro del universo.
-- Denominador: qué personas se suman en el denominador.
-- Respuesta: la forma del resultado (un porcentaje, una diferencia en puntos
--   porcentuales, una cantidad de personas, una cantidad de grupos o una
--   categoría) y si se calcula por grupo.

Después del plan, escribí la consulta SQL que lo implementa. El universo va en el
WHERE, para que se aplique al numerador y al denominador, y el resultado tiene
que tener la forma indicada en la línea Respuesta.
```

**Prompt de I3 e I4.** El mismo prompt de I2, sin cambios. Solo cambian el modelo (DeepSeek V4.1 Flash) y el razonamiento: desactivado en I3 (`reasoning_effort="none"`) y activado en I4.

**Agente.** Ciclo de *tool calling* con `ejecutar_sql`, hasta 8 pasos; la respuesta tiene tres partes: respuesta, consulta y supuestos.

**Tabla 12.** Ejemplos del agente.

| Pregunta | Resultado | Pasos | Tokens entrada / salida | Tiempo |
| --- | --- | --- | --- | --- |
| ¿Cuál fue la tasa de desocupación en Gran Córdoba? | 8,8%, igual al cuadro 3.1 | 2 | 4.467 / 442 | 3,3 s |
| Entre los ocupados, ¿la informalidad es mayor en las mujeres o en los varones? | Mujeres 45,9%, varones 42,8% (no publicado) | 2 | 4.494 / 509 | 3,6 s |
| ¿Cuánto cambió la tasa de desocupación respecto del trimestre anterior? | Verifica los períodos y responde que no puede calcularlo | 3 | 6.992 / 747 | 5,4 s |
| ¿Qué proporción de los ocupados son formales? | 55,7%, igual al cuadro 1.5 | 2 | 4.437 / 382 | 3,1 s |

**Tabla 13.** Instrucciones como skill frente al prompt del sistema (mismas tres primeras preguntas de la Tabla 12, con una versión anterior de las instrucciones).

| Variante | Pasos | Tokens de entrada | Tokens de salida | Segundos |
| --- | --- | --- | --- | --- |
| Skill cargado bajo demanda | 3, 4 y 3 | 8.049, 12.058 y 8.153 | 466, 686 y 637 | 4,0, 5,6 y 4,8 |
| Prompt del sistema | 2, 2 y 2 | 6.812, 6.767 y 6.917 | 414, 407 y 625 | 3,7, 3,5 y 4,5 |

### Anexo D — Glosario

| Término | Definición |
| --- | --- |
| `PONDERA` | Cantidad de personas que representa cada encuestado |
| Ocupado / desocupado / inactivo | `ESTADO` = 1 / 2 / 3 |
| PEA | Ocupados más desocupados |
| Universo | Grupo de personas sobre el que se calcula una tasa (su denominador) |
| Tasa de actividad | PEA / población total (48,6% en el 1T 2026) |
| Tasa de desocupación | Desocupados / PEA (7,8%) |
| Tasa de ocupados demandantes | Ocupados que buscan otro empleo / PEA (15,8%) |
| Tasa de informalidad | Ocupados informales / ocupados (44,2%) |
| Puntos porcentuales | Diferencia entre dos porcentajes |
| Aporte a una tasa | Personas del subgrupo en el numerador / denominador completo de la tasa |
| Ns/Nr | No sabe / no responde (código 9) |
