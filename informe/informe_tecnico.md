# Consulta en lenguaje natural sobre la EPH mediante un agente NL→SQL auditable

**Informe técnico — Trabajo final, Diplomatura en Inteligencia Artificial Aplicada (DIIAA)**

Integrantes: Jairo David Ordoñez · Damián Montenegro
Repositorio: [github.com/d-montenegro/eph-agente](https://github.com/d-montenegro/eph-agente) · Notebook principal: `notebooks/eph_1t2026_sqlite.ipynb`
Versión del documento: borrador del 7 de diciembre de 2026

---

## 1. Resumen ejecutivo

Consultar los microdatos de la Encuesta Permanente de Hogares (EPH) del INDEC exige conocer 234 columnas codificadas, sumar un ponderador por persona y calcular cada tasa sobre el universo que define el INDEC; sin ese conocimiento, una consulta bien escrita devuelve un número plausible pero incorrecto. Construimos un sistema que traduce preguntas en lenguaje natural a SQL sobre los microdatos del 1er trimestre de 2026 cargados en SQLite, y lo evaluamos por ejecución contra un golden set de 12 preguntas cuya respuesta publica el INDEC, exigiendo además que el SQL use la tabla, las columnas, el ponderador y el universo correctos. El baseline (Qwen 3.5 9B, solo con el esquema) aprobó 1 de 12 casos: 7 de sus 10 errores fueron de universo, no de SQL. Agregar al prompt las definiciones oficiales del INDEC llevó los casos aprobados a 9 de 12; pedirle al modelo que planifique antes de escribir el SQL corrigió dos errores de interpretación pero rompió dos consultas que antes resolvía, y los aprobados quedaron en 9. Con el mismo prompt, DeepSeek V4.1 Flash aprobó 12 de 12 en el golden set y 10 de 10 en un conjunto de reserva que no se usó para ajustar los prompts (contra 6 de 10 de las iteraciones de prompt), con una latencia de unos 11 segundos por pregunta. La conclusión principal es que, en esta tarea, el conocimiento del dominio en el prompt es necesario pero no suficiente: con un modelo de 9B sin razonamiento, los cambios de prompt redistribuyen los errores, y el salto final lo dio el modelo. El resultado se integró en un prototipo de agente con una herramienta de SQL de solo lectura; los próximos pasos son evaluar el agente completo, ampliar el golden set y llevar las definiciones de las tasas a una capa semántica de métricas curadas.

---

## 2. Introducción

### 2.1 Problema

La EPH es la principal encuesta socioeconómica de la Argentina: se releva de forma continua en los 31 principales aglomerados urbanos y sus microdatos se publican trimestralmente en dos bases (personas y hogares). Es información pública y valiosa, pero su consulta directa tiene tres barreras:

1. **Codificación.** Las variables tienen nombres y valores codificados (por ejemplo, `ESTADO = 2` es desocupado; `CH04 = 2` es mujer), documentados en el diseño de registros del INDEC.
2. **Ponderación.** La EPH es una muestra: cada fila representa a `PONDERA` personas, y toda cifra poblacional se obtiene sumando ese ponderador, no contando filas.
3. **Universos.** Cada tasa oficial se calcula sobre un denominador distinto (la tasa de actividad, sobre toda la población; la de desocupación, sobre la población económicamente activa). Un error de universo produce un número razonable y difícil de detectar.

### 2.2 Objetivo

Construir y evaluar un sistema que responda preguntas en lenguaje natural sobre los microdatos de la EPH, generando y ejecutando SQL, y que devuelva la respuesta junto con el SQL usado y sus supuestos, de modo que cualquier persona pueda auditarla. El criterio de éxito es medible: porcentaje de preguntas de un golden set con respuesta conocida que el sistema resuelve con el valor y la estructura de consulta correctos.

### 2.3 Alcance

- **Período:** 1er trimestre de 2026 (1T 2026), el último publicado al momento del trabajo.
- **Datos:** tabla de personas (`individual`); 10 de sus 234 columnas alcanzan para las preguntas evaluadas.
- **Preguntas:** mercado de trabajo, con respuesta publicada en el informe *Mercado de trabajo. Tasas e indicadores socioeconómicos (EPH)* del 1T 2026.
- **Fuera de alcance de esta etapa:** otros trimestres, la tabla de hogares, ingresos, la capa semántica (vistas y métricas curadas) y un despliegue permanente. La sección 11 contrasta este alcance con los objetivos del documento inicial del proyecto.

### 2.4 Glosario mínimo

| Término | Definición |
| --- | --- |
| Ponderador (`PONDERA`) | Cantidad de personas que representa cada encuestado |
| Ocupado / desocupado / inactivo | `ESTADO` = 1 / 2 / 3. Desocupado: no trabaja, busca y está disponible |
| PEA | Población económicamente activa: ocupados más desocupados |
| Universo | Grupo de personas sobre el que se calcula una tasa: su denominador |
| Tasa de actividad | PEA / población total (48,6% en el 1T 2026) |
| Tasa de desocupación | Desocupados / PEA (7,8%) |
| Tasa de ocupados demandantes | Ocupados que buscan otro empleo / PEA (15,8%) |
| Tasa de informalidad | Ocupados informales (`EMPLEO = 2`) / ocupados (44,2%) |
| Puntos porcentuales (p.p.) | Diferencia entre dos porcentajes |
| Aporte a una tasa | P.p. de una tasa que corresponden a un subgrupo: personas del subgrupo en el numerador / denominador completo |
| Ns/Nr | No sabe / no responde (código 9) |

---

## 3. Datos

### 3.1 Procedencia

| Atributo | Valor |
| --- | --- |
| Fuente | INDEC, microdatos de la EPH continua, [página de bases de datos](https://www.indec.gob.ar/indec/web/Institucional-Indec-BasesDeDatos) |
| Archivo | `EPH_usu_1_Trim_2026_txt.zip` (3,4 MB), con copia en `datos_indec/` del repositorio |
| Huella SHA-256 | `d9d23945d4b1d3de362e154015fd9abacc76ed641aec6f41a805b809780c0343` |
| Formato | Dos archivos de texto delimitados por `;`, con encabezado: `usu_individual_T126.txt` y `usu_hogar_T126.txt` |
| Documentación | [Diseño de registros 1T 2026](https://www.indec.gob.ar/ftp/cuadros/menusuperior/eph/EPH_registro_1T2026.pdf) |
| Respuestas de referencia | [Informe «Mercado de trabajo» 1T 2026](https://www.indec.gob.ar/uploads/informesdeprensa/mercado_trabajo_eph_1trim269E33A05E47.pdf), con copia en `datos_indec/` |
| Licencia y acceso | Datos públicos y gratuitos, sin registro |
| Volumen | `individual`: 43.739 filas × 234 columnas; `hogar`: 15.447 filas × 98 columnas. Población representada: 30,1 millones de personas |

### 3.2 Pipeline de ingesta

El notebook reconstruye la base desde cero en cada ejecución:

1. **Descarga.** Baja el ZIP del INDEC para el año y trimestre configurados (`ANIO = 2026`, `TRIMESTRE = 1`). Si la web del INDEC no responde, usa la copia del repositorio.
2. **Integridad.** Calcula la huella SHA-256 del ZIP; si no coincide con la esperada, no lo usa.
3. **Extracción y carga.** Lee los dos archivos y los carga en SQLite como tablas `individual` y `hogar`, tal como las publica el INDEC. Los números se convierten a tipo numérico sin cambiar sus valores (los códigos especiales, como 9 = Ns/Nr, se conservan) y los códigos de clasificación (`CODUSU`, columnas `*_COD`) quedan como texto. Se crea un índice por hogar (`CODUSU`, `NRO_HOGAR`).
4. **Validación.** Verifica que todas las filas sean del período configurado; si no, la carga falla.
5. **Acceso.** `consultar(sql)` abre la base en modo de solo lectura y devuelve un DataFrame.

No se filtran filas en la carga: el alcance se define por tabla y columnas en las consultas.

### 3.3 Golden set

Antes de evaluar modelos, se definió un conjunto de 12 preguntas con tres criterios: (a) la respuesta está publicada en el informe del INDEC; (b) la respuesta no depende de decimales que el informe no publica; (c) el SQL que la resuelve es variado, para evaluar si el modelo construye consultas de distinta forma y no un único patrón.

| # | Pregunta | Respuesta | Fuente | Estructura SQL |
| --- | --- | --- | --- | --- |
| 1 | ¿Cuál es la tasa de actividad? | 48,6% | Cuadro 1.1 | Agregación condicional sobre toda la población |
| 2 | ¿Cuántos puntos porcentuales más alta es la tasa de desocupación de las mujeres que la de los varones? | 0,8 p.p. | Cuadro 1.3 | Dos tasas en una consulta y resta |
| 3 | ¿Cuál es el nivel educativo más frecuente entre los desocupados? | Secundario completo | Cuadro 1.7 | `GROUP BY`, `ORDER BY` y `LIMIT` |
| 4 | ¿Cuántos puntos porcentuales de la tasa de desocupación aportan los desocupados con secundario completo? | 2,8 p.p. | Cuadro 1.6 | Subgrupo en el numerador, PEA en el denominador |
| 5 | ¿Qué proporción de los ocupados informales trabaja por cuenta propia? | 35,7% | Cuadro 1.5 | Universo definido por la formalidad |
| 6 | ¿Cuál es la tasa de ocupados demandantes de empleo? | 15,8% | Cuadro 1.1 | Condición sobre ocupados, denominador la PEA |
| 7 | ¿Cuántos aglomerados tienen una tasa de desocupación de 9% o más? | 5 | Cuadro 3.1 | `GROUP BY` + `HAVING` + `COUNT` sobre subconsulta |
| 8 | ¿Cuál es la tasa de desocupación más baja entre los aglomerados? | 0,7% | Cuadro 3.1 | `MIN` sobre tasas agrupadas |
| 9 | ¿Qué aglomerado tiene la segunda tasa de desocupación más alta? | Bahía Blanca-Cerri | Cuadro 3.1 | Función de ventana |
| 10 | ¿Cuántos aglomerados tienen una tasa de actividad mayor que la del total de los 31 aglomerados? | 8 | Cuadro 3.1 | `HAVING` contra subconsulta escalar |
| 11 | ¿Cuántos puntos porcentuales separan la tasa de actividad más alta y la más baja entre aglomerados? | 13,1 p.p. | Cuadro 3.1 | `MAX` − `MIN` sobre una CTE |
| 12 | ¿Cuántas personas viven en el aglomerado más poblado (en miles)? | 13.229 | Cuadro 3.2 | `MAX` de un `SUM` agrupado |

Las 12 respuestas se reprodujeron con SQL escrito a mano y coincidieron con el informe, lo que valida la base y fija la consulta de referencia de cada caso. Una primera versión del golden set tenía preguntas más simples y homogéneas; se reemplazó por esta para que el SQL fuera variado y las respuestas tuvieran fuente oficial.

### 3.4 Conjunto de reserva

Para medir generalización se escribieron 10 preguntas adicionales **después de fijar los prompts**, con la misma fuente y las mismas columnas, pero que combinan conceptos y patrones de forma distinta (tasa de informalidad, asalariados, elegir un aglomerado en una subconsulta y calcular algo sobre él). No se usaron para ninguna decisión.

| # | Pregunta | Respuesta | Qué la diferencia del golden set |
| --- | --- | --- | --- |
| R1 | ¿Cuál es la tasa de informalidad? | 44,2% | Tasa del prompt que el golden set no pregunta |
| R2 | ¿Qué proporción de los asalariados no tiene descuento jubilatorio? | 37,9% | Universo de asalariados |
| R3 | ¿Cuántos p.p. de la tasa de empleo aportan los asalariados informales? | 12,2 p.p. | Aporte a otra tasa |
| R4 | ¿Cuántas personas desocupadas hay (en miles)? | 1.145 | Cantidad absoluta |
| R5 | ¿Qué aglomerado tiene la tasa de actividad más baja? | Viedma-Carmen de Patagones | Orden ascendente |
| R6 | ¿Cuántos aglomerados tienen una tasa de empleo menor a 42%? | 8 | `HAVING` con otra tasa |
| R7 | ¿Cuál es la tasa de desocupación del aglomerado más poblado? | 9,7% | Grupo elegido en subconsulta |
| R8 | ¿Cuántos desocupados hay en el aglomerado con mayor tasa de desocupación (en miles)? | 9 | Grupo elegido por una tasa |
| R9 | ¿Qué proporción de los ocupados tiene nivel superior o universitario completo? | 24,8% | Otra categoría y otro universo |
| R10 | ¿Cuántos p.p. supera la tasa de actividad más alta entre aglomerados a la del total? | 4,8 p.p. | Máximo por grupo contra el total |

---

## 4. Análisis exploratorio y preparación

El EDA se hizo sobre las 10 columnas del alcance: para cada una se revisaron los valores posibles según el diseño de registros, los valores no documentados y los faltantes, y, cuando la variable aplica solo a una parte de la población, se cruzó con `ESTADO` para verificar que los faltantes coincidieran con quienes están fuera de su universo.

| Columna | Hallazgo | Decisión |
| --- | --- | --- |
| `ANO4`, `TRIMESTRE` | Todas las filas son de 2026, trimestre 1 | Las consultas no filtran por período (habrá que hacerlo al sumar trimestres) |
| `PONDERA` | Valores de 23 a 8.983, sin faltantes, ceros ni no enteros; cola larga a la derecha (figura 1) | Se usa tal cual; toda cifra se calcula con `SUM(PONDERA)`, nunca con `COUNT(*)` |
| `ESTADO` | Todos los valores documentados; 86 personas sin entrevista individual (`ESTADO = 0`) | Se cuentan en la población total; no se imputan |
| `CH04` | Solo 1 y 2; las 86 sin entrevista individual tienen sexo registrado (viene del cuestionario del hogar) | Sin cambios |
| `CAT_OCUP` | Valor 0 no documentado en 23.122 filas; el cruce con `ESTADO` muestra que son exactamente quienes están fuera del universo (figura 2) | No se imputa; filtrar con valores explícitos (`IN (1, 2, 4)`, no `<> 3`) |
| `EMPLEO` | 24.166 `NULL`, exactamente los no ocupados; 13 Ns/Nr (0,10% de los ocupados) | No se imputa; los Ns/Nr quedan en el denominador |
| `PP03J` | Mismo patrón de `NULL`; 53 Ns/Nr (0,35% de los ocupados) | No se imputa; los Ns/Nr quedan en el denominador |
| `NIVEL_ED` | Todos documentados; menores de 10 años solo en 1 o 7 (coherente) | Sin cambios; «no terminó el secundario» incluye los códigos 1, 2, 3 y 7 |
| `AGLOMERADO` | 32 códigos documentados (el Gran Buenos Aires se publica dividido en dos); muestras de unos 700 a más de 5.500 encuestados | Nombres agregados con una tabla de equivalencias, que también recibe el agente |

**Figura 1.** Distribución de `PONDERA` (cantidad de encuestados por valor del ponderador).

![Distribución de PONDERA](figuras/eda_pondera.png)

**Figura 2.** Valores de `CAT_OCUP` (cantidad de encuestados por código); el 0 no está documentado.

![Valores de CAT_OCUP](figuras/eda_cat_ocup.png)

**Sensibilidad de los Ns/Nr.** Se comparó la proporción afectada dejando los Ns/Nr en el denominador, excluyéndolos y en el peor caso de imputarlos todos en la categoría que más mueve el resultado. En `EMPLEO`, la proporción de formales pasa de 55,7% a 55,8% como máximo; en `PP03J`, la proporción de ocupados que buscan otro empleo pasa de 17,2% a 17,5%. Imputar no cambia el resultado de forma relevante, rompe la comparación con el INDEC (que los deja en el denominador) y borra la diferencia entre «respondió» y «no respondió».

**Universos de las tasas.** El cálculo manual del golden set mostró que la misma condición da tasas distintas según el denominador: la tasa de ocupados demandantes publicada (15,8%) se calcula sobre la PEA; sobre los ocupados daría 17,2%. Este hallazgo anticipó el principal tipo de error de los modelos (sección 8).

**Conclusión del EDA.** No hace falta imputar ni corregir datos: los faltantes corresponden a personas fuera del universo de cada pregunta y los Ns/Nr pesan menos de 0,5%. Lo que sí requiere el sistema es conocimiento: el ponderador, el universo de cada variable y la definición de cada tasa.

---

## 5. Registro de decisiones de diseño

| # | Decisión adoptada | Alternativa descartada | Criterio | Costo asumido |
| --- | --- | --- | --- | --- |
| 1 | SQLite local, base reconstruida en cada ejecución | Motor servidor (PostgreSQL, DuckDB en servicio) | Volumen chico (21 MB), cero infraestructura, corre en Colab | Sin concurrencia ni control de acceso; no escala a muchos trimestres sin rediseño |
| 2 | Cargar las tablas tal como las publica el INDEC | Limpiar o recodificar en la carga | EDA: no hay errores que corregir; la fidelidad permite validar contra el informe | Los códigos crudos llegan al modelo; la legibilidad queda para la capa semántica |
| 3 | No imputar faltantes ni Ns/Nr | Imputar por moda o por modelo | EDA: los `NULL` son el universo; los Ns/Nr pesan < 0,5% y el peor caso mueve ≤ 0,3 p.p. | Se arrastran códigos 9 en los denominadores, que el modelo debe tratar bien |
| 4 | Alcance: tabla `individual`, 10 columnas, 1 trimestre | Todo el dataset desde el inicio | Las 12 preguntas se responden con esas columnas; permite medir antes de ampliar | No se evalúan ingresos, hogares ni series temporales |
| 5 | Golden set con respuestas del informe del INDEC y SQL variado | Preguntas propias con respuestas calculadas por nosotros | Referencia externa e independiente; cubre distintas formas de SQL | Solo preguntas cuya respuesta se publica; 12 casos (cada uno vale 8,3 p.p.) |
| 6 | Evaluación por ejecución + estructura (tabla, columnas, ponderador, universo) | Comparar el texto del SQL con el de referencia | Hay muchas consultas válidas para una pregunta; el texto no mide corrección | Requiere un analizador de SQL (sqlglot) con falsos negativos documentados (sección 7.4) |
| 7 | Universo verificado ejecutando el filtro extraído del SQL | Buscar el texto del filtro esperado | La búsqueda de texto no detectaba filtros de más ni distinguía `WHERE` de `CASE`, y rechazaba formas equivalentes | Más código; las consultas con universo dentro de CTE pueden quedar mal clasificadas |
| 8 | Modelos vía API (Hugging Face Inference Providers, DeepSeek) | Modelo local en CPU (`deepseek-coder-1.3b`) | Local: 30–40 minutos por evaluación completa, inviable para iterar | Dependencia de proveedores externos y de claves; costo por token (centavos) |
| 9 | Proveedor fijo y temperatura 0 | Router automático entre proveedores | Con el router, la misma consulta daba SQL distinto entre ejecuciones | Si ese proveedor deja de servir el modelo, hay que volver a medir |
| 10 | Baseline Qwen 3.5 9B con razonamiento desactivado | Llama 3.2 3B, Llama 3.1 8B, Qwen 3 14B, Qwen 3.5 con razonamiento | Escribe SQL correcto para estas consultas y falla por dominio; varios proveedores; respuesta en segundos | Sin razonamiento, el modelo no se detiene a planificar (motivó la iteración 2) |
| 11 | Iteración 1: reglas genéricas del dominio y ejemplos que no son del golden set | Ejemplos tomados del golden set | Los ejemplos del golden set inflaban la exactitud (el modelo copiaba la respuesta) | Exactitud más baja pero honesta |
| 12 | Iteración 2: planificación (plan como comentarios SQL) | Reglas de SQL genérico; autocorrección con ejecución; capa semántica | El modelo ya escribía bien el SQL; los errores eran de interpretación; autocorrección y capa semántica cambian el alcance | Más tokens de salida y más latencia (12,7 s) |
| 13 | Iteración 3: cambiar solo el modelo, con el mismo prompt | Seguir ajustando el prompt | Las iteraciones 1 y 2 redistribuían errores; hipótesis de límite del modelo | Modelo cerrado vía API; razona (≈1.240 tokens de razonamiento por pregunta) |
| 14 | Reserva escrita después de fijar los prompts, sin uso para decisiones | Ajustar con todas las preguntas disponibles | Medir generalización sin sesgo de ajuste | 10 preguntas: cada una vale 10 p.p. |
| 15 | Agente con una sola herramienta (`ejecutar_sql`) e instrucciones en el prompt del sistema | Skill cargado bajo demanda; herramienta `describir_tabla` | Con un único tema, el skill se cargaba siempre y sumaba un paso (tabla 12) | Prompt de 4.500–7.000 tokens por pregunta (mitigado por el cache de contexto) |
| 16 | Interfaz Gradio con link temporal | Aplicación web desplegada | Prototipo para demostración dentro del notebook | No es un despliegue permanente; quien tenga el link usa la clave de API |

---

## 6. Arquitectura

### 6.1 Flujo por etapas

```mermaid
flowchart LR
    subgraph E1["1 · Ingesta"]
      I1["Entrada: ZIP oficial del INDEC (año, trimestre)"] --> P1["Proceso: SHA-256, extracción, tipado, validación de período"] --> O1[("Salida: eph_1t2026.sqlite<br/>tablas individual y hogar")]
    end
    subgraph E2["2 · Generación"]
      I2["Entrada: pregunta en lenguaje natural"] --> P2["Proceso: prompt (esquema + reglas del dominio + plan)<br/>LLM vía API"] --> O2["Salida: SQL (y plan como comentarios)"]
    end
    subgraph E3["3 · Ejecución"]
      I3["Entrada: SQL extraído"] --> P3["Proceso: SQLite en solo lectura"] --> O3["Salida: DataFrame"]
    end
    subgraph E4["4 · Evaluación"]
      I4["Entrada: resultado + SQL + caso del golden set"] --> P4["Proceso: normalización, chequeos de estructura (sqlglot), métricas"] --> O4["Salida: tabla de métricas por pregunta y configuración"]
    end
    O1 --> P3
    O2 --> I3
    O3 --> I4
```

### 6.2 Arquitectura del agente (prototipo)

```mermaid
flowchart TB
    U["Usuario: pregunta (chat Gradio)"] --> A["Agente: DeepSeek V4.1 Flash<br/>prompt del sistema: rol, alcance, formato,<br/>esquema, códigos, aglomerados, reglas del dominio"]
    A -- "llamada a herramienta" --> T["ejecutar_sql<br/>solo SELECT/WITH, una sentencia, hasta 50 filas"]
    T --> DB[("SQLite · solo lectura<br/>tabla individual")]
    DB --> T
    T -- "filas o mensaje de error" --> A
    A --> R["Respuesta: resultado + SQL + supuestos"]
```

El ciclo se corta a los 8 pasos. Si la consulta falla, la herramienta devuelve el error de SQLite y el modelo puede corregirla. La salida tiene siempre tres partes: **Respuesta**, **Consulta** y **Supuestos** (universo, tratamiento de Ns/Nr, ponderación).

### 6.3 Dónde se guardan los datos

- `datos_indec/`: ZIP oficial verificado e informe del INDEC (fuentes).
- `eph_1t2026.sqlite`: base generada en cada ejecución (no se versiona; en Colab, en `/content`).
- `.env` (no versionado) o *Secrets* de Colab: claves `HF_TOKEN` y `DEEPSEEK_API_KEY`.

---

## 7. Metodología de evaluación

### 7.1 Generación y extracción del SQL

En las configuraciones evaluadas, el modelo recibe un prompt y devuelve texto en una sola llamada, sin herramientas ni reintentos. Del texto se extrae el SQL: primero un bloque ` ```sql `; si no hay, desde el primer `SELECT` o `WITH` hasta el primer `;`. La extracción evita medir el cumplimiento del formato en lugar de la capacidad de responder.

### 7.2 Normalización de la respuesta

El resultado se lleva a la unidad de la respuesta esperada según el tipo de cada pregunta: porcentaje o p.p. con un decimal (se aceptan las escalas 0,078 y 7,8), miles de personas sin decimales, cantidades enteras, y códigos de nivel educativo o aglomerado traducidos a su nombre. Al elegir el valor numérico de la respuesta se ignoran las columnas de código (`AGLOMERADO`, `NIVEL_ED`, etc.), que en una primera versión se tomaban por error como la respuesta. La tolerancia numérica es 0,05.

### 7.3 Métricas

| Métrica | Definición |
| --- | --- |
| Exactitud de la respuesta | El valor normalizado coincide con el esperado |
| Tabla correcta | La consulta lee `individual` |
| Columnas correctas | Usa las columnas necesarias para la pregunta |
| Ponderador | Usa `PONDERA` |
| Universo correcto | El denominador selecciona exactamente las mismas filas que el de referencia (7.4) |
| Estructura correcta | Tabla, columnas, ponderador y universo correctos |
| Caso aprobado | Respuesta correcta **y** estructura correcta |
| Latencia | Segundos desde la generación hasta el resultado |
| Tokens | Entrada, salida y razonamiento por pregunta (costo) |

El caso aprobado es la métrica principal: un número que coincide por casualidad (por ejemplo, con un filtro inventado que no cambia el resultado) no aprueba.

### 7.4 Verificación del universo

Una primera versión buscaba el texto del filtro esperado (por ejemplo, `estado=1`) en el SQL. Tenía tres fallas: no detectaba filtros de más cuando el universo era toda la población, no distinguía un filtro en el `WHERE` (que define el universo) de uno dentro del `CASE` del numerador, y rechazaba formas equivalentes (`ESTADO = 1 OR ESTADO = 2` frente a `ESTADO IN (1, 2)`).

La versión final analiza el SQL como árbol con `sqlglot`: toma el `SELECT` que lee `individual` (en consultas con subconsultas o CTE, el primero con `WHERE`), su `WHERE` y, si hay una división, la condición del denominador (un `SUM(CASE WHEN … THEN PONDERA …)` o una subconsulta con `WHERE`). Luego compara ese filtro con el esperado **por ejecución**: son iguales si seleccionan exactamente las mismas filas. Si la condición usa una CTE, la comparación se ejecuta con las mismas CTE.

*Limitación conocida:* se analiza solo la primera división de ese `SELECT`. Consultas con varias divisiones, o que calculan numerador y denominador en una CTE y dividen afuera, pueden quedar mal clasificadas (se observó un falso negativo en la reserva, pregunta R7 de la iteración 2).

### 7.5 Reproducibilidad

- Temperatura 0 y proveedor fijo (sufijo `:deepinfra` en el router de Hugging Face). Con el proveedor fijado, dos ejecuciones del prompt base dieron el mismo SQL en las 12 preguntas; sin fijarlo, el resultado variaba entre ejecuciones.
- Las preguntas, respuestas esperadas, consultas de referencia y universos aceptados están en el notebook (`CASOS_EVALUACION`, `UNIVERSOS`).
- Las salidas guardadas del notebook corresponden a la última ejecución completa.

### 7.6 Selección del baseline

El baseline es deliberadamente mínimo: un prompt con la descripción de las columnas del alcance (nombre, significado y códigos según el EDA), sin ejemplos ni definiciones de tasas, y una sola llamada al modelo. La elección del modelo siguió tres criterios: que escriba SQL correcto para estas consultas (para que los errores medidos sean de dominio, que es lo que las iteraciones buscan mejorar), que responda en pocos segundos (para poder iterar) y que lo sirvan varios proveedores.

| Modelo probado | Resultado | Motivo de descarte o elección |
| --- | --- | --- |
| `deepseek-coder-1.3b-instruct` (local, CPU) | 30–40 minutos por evaluación completa | Inviable para iterar; ningún proveedor de API lo sirve |
| Llama 3.2 3B | SQL inválido en la mayoría de las preguntas (tablas y columnas inventadas) | No permite medir mejoras |
| Llama 3.1 8B | Fallaba todas las consultas de varios pasos | Sus errores eran de SQL; obligaba a dedicar una iteración a enseñar SQL |
| Qwen 3 14B | SQL correcto, falla por dominio; unos 24 s por pregunta | Lo sirve un solo proveedor |
| Qwen 3.5 9B con razonamiento | Unos 7.000 tokens de razonamiento: casi 5 minutos por respuesta | Imposible iterar |
| **Qwen 3.5 9B sin razonamiento** | SQL correcto, falla por dominio, segundos por pregunta | **Elegido** |

---

## 8. Experimentos y resultados

### 8.1 Configuraciones

| Id | Modelo | Prompt | Qué se cambia respecto de la anterior |
| --- | --- | --- | --- |
| B0 | Qwen 3.5 9B (DeepInfra), sin razonamiento | Esquema de las 10 columnas | — |
| I1 | Igual | + reglas del dominio y 4 ejemplos | Conocimiento del dominio |
| I2 | Igual | I1 + instrucción de planificar (universo, numerador, denominador, respuesta como comentarios SQL) | Técnica de prompting |
| I3 | DeepSeek V4.1 Flash (`deepseek-flash`, API oficial), con razonamiento | El de I2 | Solo el modelo |

**Reglas del dominio (I1).** 20 reglas en cuatro bloques: ponderación (usar `SUM(PONDERA)`, dividir sumas ponderadas, multiplicar por 1.0 para evitar la división entera), grupos de población (población total, ocupados, desocupados, inactivos, PEA, asalariados, formales e informales, ocupados demandantes, tratamiento de Ns/Nr), tasas oficiales con su numerador y su denominador (actividad, empleo, desocupación, ocupados demandantes, informalidad, tasa de un grupo) y medidas derivadas (diferencia en p.p., aporte a una tasa). Los ejemplos muestran patrones de cálculo con preguntas que no se evalúan (personas inactivas; mujeres en la población; inactivos con secundario completo; mujeres en la PEA). El prompt incluye conceptos que el golden set no pregunta y no menciona ninguna pregunta evaluada.

### 8.2 Resultados globales (golden set, 12 preguntas)

| Métrica | B0 | I1 | I2 | I3 |
| --- | --- | --- | --- | --- |
| Respuestas correctas | 2 (16,7%) | 9 (75,0%) | 10 (83,3%) | 12 (100%) |
| Estructura correcta | 1 (8,3%) | 11 (91,7%) | 9 (75,0%) | 12 (100%) |
| **Casos aprobados** | **1 (8,3%)** | **9 (75,0%)** | **9 (75,0%)** | **12 (100%)** |
| Latencia promedio (s) | 6,15 | 4,91 | 12,73 | 11,01 |
| Tokens de entrada por pregunta | 452 | 1.311 | 1.513 | 1.533 |
| Tokens de salida por pregunta | 101 | 84 | 220 | 1.436 (1.242 de razonamiento) |

**Figura 3.** Porcentaje de preguntas por métrica y configuración (golden set y reserva).

![Resultados por configuración](figuras/resultados_iteraciones.png)

### 8.3 Resultados por pregunta

R = respuesta correcta; A = caso aprobado.

| # | B0 R | B0 A | I1 R | I1 A | I2 R | I2 A | I3 R | I3 A |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | ✗ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2 | ✗ | ✗ | ✗ | ✗ | ✓ | ✓ | ✓ | ✓ |
| 3 | ✓ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 4 | ✗ | ✗ | ✗ | ✗ | ✓ | ✓ | ✓ | ✓ |
| 5 | ✓ | ✓ | ✗ | ✗ | ✗ | ✗ | ✓ | ✓ |
| 6 | ✗ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 7 | ✗ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 8 | ✗ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 9 | ✗ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 10 | ✗ | ✗ | ✓ | ✓ | ✓ | ✗ | ✓ | ✓ |
| 11 | ✗ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 12 | ✗ | ✗ | ✓ | ✓ | ✗ | ✗ | ✓ | ✓ |

### 8.4 Análisis por configuración

**B0 — Baseline.** Acierta 2 respuestas y aprueba 1 (pregunta 5). La respuesta correcta de la pregunta 3 es casual: ordena por `COUNT(*)` en lugar de sumar `PONDERA`, y el nivel más frecuente en la muestra coincide con el de la población. El modelo escribe subconsultas, `HAVING`, mínimos sobre grupos y `OFFSET`; solo un error es de escritura (pregunta 12: columna `PODERA`, la consulta no se ejecuta). Los demás son de dominio:

| Tipo de error | Preguntas | Ejemplo |
| --- | --- | --- |
| Universo equivocado | 1, 2, 7, 8, 9, 10, 11 | Pregunta 1: divide ocupados por la población con `ESTADO IN (1, 2, 3)` → 51,7% (esperado 48,6%). Pregunta 7: deja solo a los desocupados en el `WHERE`, la tasa de cada aglomerado da 100% y devuelve 1 (esperado 5) |
| Medida mal interpretada | 4, 6 | Pregunta 4: proporción de secundario completo entre los desocupados (36,0) en lugar del aporte (2,8). Pregunta 6: división invertida (581,6) |
| Escritura | 12 | Columna inexistente |

Ejemplo (pregunta 1, SQL generado por B0):

```sql
SELECT SUM(CASE WHEN ESTADO = 1 THEN PONDERA ELSE 0 END) * 100.0
     / SUM(CASE WHEN ESTADO IN (1, 2, 3) THEN PONDERA ELSE 0 END)
FROM individual
WHERE ANO4 = 2026 AND TRIMESTRE = 1
```

Conclusión: el problema es conocimiento del dominio, no SQL.

**I1 — Reglas del dominio.** Corrige 8 de los 10 errores: usa toda la población para la actividad y la PEA para la desocupación, también dentro de las consultas por aglomerado, pondera en la 3 y escribe bien la columna en la 12. La latencia no aumenta (4,9 s) aunque el prompt casi se triplica. Quedan tres errores: en la 2 calcula la composición de los desocupados por sexo en lugar de la tasa de cada sexo (−5,0); en la 4 calcula bien el aporte pero le resta la tasa total (−5,0); en la 5 pone el universo solo en el denominador (54,8% frente a 35,7%), una regresión respecto de B0:

```sql
SELECT SUM(CASE WHEN CAT_OCUP = 2 THEN PONDERA ELSE 0 END) * 1.0
     / SUM(CASE WHEN EMPLEO = 2 THEN PONDERA ELSE 0 END)
FROM individual
WHERE ESTADO = 1;
```

Las definiciones necesarias ya estaban en el prompt (tasa de un grupo, aporte, informales). Conclusión: agregar reglas no resuelve estos errores; el modelo escribe el SQL de una vez sin decidir qué calcular.

**I2 — Planificación.** Corrige los dos errores de interpretación (2 y 4), pero los casos aprobados quedan en 9 porque introduce errores de construcción en preguntas que I1 resolvía. En la 12 el plan es correcto y el SQL usa una columna inexistente (`aglo`); en la 10 la respuesta es correcta, pero agrega un filtro que excluye un aglomerado (`AGLOMERADO != 9`) y el chequeo de estructura lo detecta; en la 5 el plan mismo omite a los informales (24,2%). El plan agrega tokens de salida (de 84 a 220) y la latencia pasa a 12,7 s. Ejemplo (pregunta 12, plan abreviado):

```sql
-- Universo: toda la población (sin filtros…)
-- Respuesta: una cantidad de personas en miles, para el aglomerado más poblado.
SELECT SUM(PONDERA) * 1.0 / 1000.0
FROM (
    SELECT aglo, SUM(PONDERA) AS total_poblacion
    FROM individual
    GROUP BY aglo
    ORDER BY total_poblacion DESC
    LIMIT 1
) AS mas_poblado;
```

Conclusión e hipótesis: con este modelo, después de I1 cada cambio de prompt corrige unos errores y genera otros. En los errores nuevos el plan es correcto y el SQL no lo sigue: el límite parece estar en la capacidad del modelo, no en el prompt.

**I3 — Cambio de modelo.** Con el mismo prompt de I2, DeepSeek V4.1 Flash aprueba las 12: resuelve las de interpretación sin romper las de construcción y usa como universo a los ocupados informales en la 5. Ejemplo (pregunta 12):

```sql
SELECT SUM(PONDERA) * 1.0 / 1000.0
FROM individual
WHERE AGLOMERADO = (
    SELECT AGLOMERADO
    FROM individual
    GROUP BY AGLOMERADO
    ORDER BY SUM(PONDERA) DESC
    LIMIT 1
);
```

Razona antes de responder (unos 1.440 tokens de salida por pregunta, 1.240 de razonamiento), con una latencia similar a I2 (11,0 s) y un costo de unos pocos centavos de dólar por evaluación completa. Con un límite de 256 tokens de salida, el razonamiento agotaba el presupuesto antes de escribir el SQL; se fijó en 8.192. Conclusión: la hipótesis se confirma.

### 8.5 Generalización (reserva, 10 preguntas)

| Configuración | Respuestas correctas | Estructura correcta | Casos aprobados | Aprobados golden set | Diferencia (aprobados) |
| --- | --- | --- | --- | --- | --- |
| B0 | 50% | 40% | 30% | 8% | +22 p.p. |
| I1 | 60% | 80% | 60% | 75% | −15 p.p. |
| I2 | 70% | 80% | 60% | 75% | −15 p.p. |
| I3 | 100% | 100% | 100% | 100% | 0 p.p. |

- **B0 rinde mejor en la reserva** porque algunas preguntas son más directas (cantidad de desocupados, proporciones dentro de un solo universo, como R2 y R9).
- **Las iteraciones de prompt pierden 15 p.p.**: parte de su mejora en el golden set venía de ajustes que no se trasladan. Los errores son del mismo tipo: universo solo en el denominador (R9), conceptos no relacionados con su definición (R2: en I1 busca asalariados con `EMPLEO = 9` en lugar de informales) y errores de construcción con el plan (R3 y R7 en I2). I1 e I2 aprueban la misma cantidad pero no las mismas preguntas: la planificación corrige R6 y R8 y rompe R3 y R7.
- **El modelo grande generaliza:** aprueba las 10, incluidas las que combinan pasos de forma nueva (R7, R8, R10).

Latencia promedio en la reserva: B0 5,2 s; I1 4,6 s; I2 13,7 s; I3 8,6 s.

---

## 9. Prototipo de agente

### 9.1 Diseño

El prototipo (sección 6 del notebook) es un agente con *tool calling* sobre la API de DeepSeek: el modelo recibe el prompt del sistema y la pregunta, decide cuándo llamar a `ejecutar_sql`, recibe las filas o el error y redacta la respuesta. El prompt del sistema contiene el rol, el alcance (1T 2026, 31 aglomerados), el formato de salida y las instrucciones de SQL: esquema, códigos, los 32 aglomerados y las reglas del dominio de I1. No incluye reglas de SQL genérico. La interfaz es un chat Gradio que recibe el historial, de modo que admite preguntas de seguimiento.

### 9.2 Ejemplos

| Pregunta | Resultado | Pasos | Tokens (entrada / salida) | Tiempo |
| --- | --- | --- | --- | --- |
| ¿Cuál fue la tasa de desocupación en Gran Córdoba? | 8,8%; coincide con el cuadro 3.1 del informe | 2 | 4.467 / 442 | 3,3 s |
| Entre los ocupados, ¿la informalidad es mayor en las mujeres o en los varones? | Mujeres 45,9%, varones 42,8% (no tabulado en el informe) | 2 | 4.494 / 509 | 3,6 s |
| ¿Cuánto cambió la tasa de desocupación respecto del trimestre anterior? | Verifica los períodos disponibles y responde que no puede calcularlo | 3 | 6.992 / 747 | 5,4 s |
| ¿Qué proporción de los ocupados son formales? | 55,7%; coincide con el cuadro 1.5 | 2 | 4.437 / 382 | 3,1 s |

El segundo ejemplo muestra la ventaja y el riesgo del agente: responde combinaciones que nadie tabuló, pero esas respuestas no tienen un valor oficial con el cual validarlas.

### 9.3 Prompt del sistema frente a skill

Una primera versión empaquetaba las instrucciones como un *skill* que el agente cargaba con una herramienta. Con las mismas tres preguntas (y una versión anterior de las instrucciones, que incluía reglas genéricas de SQL):

| Variante | Pasos | Tokens de entrada | Tokens de salida | Segundos |
| --- | --- | --- | --- | --- |
| Skill bajo demanda | 3, 4 y 3 | 8.049, 12.058 y 8.153 | 466, 686 y 637 | 4,0, 5,6 y 4,8 |
| Instrucciones en el prompt del sistema | 2, 2 y 2 | 6.812, 6.767 y 6.917 | 414, 407 y 625 | 3,7, 3,5 y 4,5 |

El agente cargaba el skill siempre como primer paso, así que solo sumaba una llamada. Se eligió el prompt del sistema; el bloque `INSTRUCCIONES_SQL` queda separado para convertirse en skill cuando haya varios temas.

### 9.4 Seguridad operativa

`ejecutar_sql` acepta solo consultas que empiezan con `SELECT` o `WITH`, de una sola sentencia, sobre una conexión en modo de solo lectura, y devuelve hasta 50 filas. Las claves de API no se guardan en el notebook ni en el repositorio.

---

## 10. Stack tecnológico y artefactos

### 10.1 Stack

Versiones del entorno en que se ejecutó por última vez el notebook completo. En Colab, las versiones preinstaladas pueden diferir; `requirements.txt` fija rangos.

| Componente | Versión | Uso |
| --- | --- | --- |
| Python | 3.13.18 | Notebook |
| SQLite | 3.53.1 | Base de datos |
| pandas | 3.0.5 | Carga y resultados |
| NumPy | 2.5.3 | Cálculo |
| matplotlib | 3.11.2 | Gráficos del EDA |
| seaborn | 0.13.2 | Gráficos del EDA |
| sqlglot | 30.35.0 | Análisis del SQL generado |
| openai (cliente) | 3.60.0 | API compatible con OpenAI (Hugging Face y DeepSeek) |
| gradio | 6.33.0 | Interfaz del prototipo |
| ipykernel / nbclient | 7.4.0 / 0.11.0 | Ejecución del notebook |
| Qwen 3.5 9B | `Qwen/Qwen3.5-9B:deepinfra`, `reasoning_effort="none"` | B0, I1, I2 |
| DeepSeek V4.1 Flash | `deepseek-flash`, API oficial | I3 y agente |
| Proveedor de inferencia | Hugging Face Inference Providers (router), proveedor DeepInfra | Qwen |

### 10.2 Artefactos

| Artefacto | Ubicación | Descripción |
| --- | --- | --- |
| Notebook | `notebooks/eph_1t2026_sqlite.ipynb` | Ingesta, EDA, evaluación, iteraciones, reserva y agente, con salidas |
| ZIP de microdatos | `datos_indec/EPH_usu_1_Trim_2026_txt.zip` | Fuente verificada por SHA-256 |
| Informe del INDEC | `datos_indec/mercado_trabajo_eph_1trim269E33A05E47.pdf` | Respuestas de referencia |
| Base SQLite | `eph_1t2026.sqlite` (generada, no versionada) | 21 MB, tablas `individual` y `hogar` |
| Golden set y reserva | Notebook (`PREGUNTAS`, `ESPERADO`, `CASOS_EVALUACION`, `RESERVA`) | Preguntas, respuestas, consultas de referencia y universos |
| Tablas de evaluación | Salidas del notebook | Métricas por pregunta y configuración |
| Presentación | `presentacion/` | Fuente editable y PDF |
| Este informe | `informe/` | Markdown y figuras |

---

## 11. Cumplimiento de objetivos

| Objetivo del documento inicial del proyecto | Estado | Comentario |
| --- | --- | --- |
| Responder preguntas en lenguaje natural sobre la EPH con SQL | Cumplido en alcance acotado | 12/12 en golden set y 10/10 en reserva con I3 |
| Respuesta con valor, SQL y supuestos (auditable) | Cumplido | Formato fijo del agente |
| Criterio de éxito medible con golden set validado contra el INDEC | Cumplido | Evaluación por ejecución y estructura |
| Advertir cuando la muestra es chica | No cumplido | El agente no usa los coeficientes de variación del INDEC (sección 12) |
| Mercado laboral **e ingresos** | Parcial | Solo mercado de trabajo |
| Capa semántica (vistas legibles, metadatos, métricas curadas) | No implementada | Las definiciones viven en el prompt; decisión de alcance |
| Herramienta `describir_tabla` | No implementada | Innecesaria con un único conjunto de instrucciones en el prompt |
| Agente desplegado en la nube / integración MCP | No cumplido | Prototipo en notebook con chat Gradio temporal |
| Más trimestres | No cumplido | Solo 1T 2026 |

---

## 12. Limitaciones

1. **Evaluación de un solo paso.** Las métricas de la sección 8 miden una generación de SQL por pregunta. El agente puede corregir sus consultas y no se evaluó en modo agente sobre el golden set ni la reserva.
2. **Tamaño de los conjuntos.** 12 + 10 preguntas: cada pregunta vale 8,3 o 10 p.p. Con el modelo grande ambos conjuntos quedan saturados (100%) y ya no distinguen configuraciones.
3. **Un único informe, una tabla, un trimestre.** La reserva mide generalización a preguntas nuevas sobre conceptos conocidos, no a temas nuevos (ingresos, hogares, series).
4. **Golden set optimista para I1 e I2.** Los prompts se ajustaron mirando sus errores; la reserva lo confirma (−15 p.p.).
5. **Efecto de las reglas sobre el modelo grande no medido.** I3 usa el prompt de I2; no se midió cuánto rinde Flash con el prompt de B0 o I1.
6. **Chequeo de estructura imperfecto.** El análisis del universo puede dar falsos negativos con CTE y varias divisiones, y los chequeos de columnas y ponderador verifican presencia, no uso correcto.
7. **Confiabilidad estadística.** El INDEC advierte que estimaciones con coeficiente de variación mayor a 25% no son confiables (por ejemplo, la desocupación de Santiago del Estero-La Banda tiene 53,7%). Ni la evaluación ni el agente lo consideran.
8. **Dependencia de proveedores.** Los resultados dependen de modelos servidos por terceros, que pueden cambiar de versión o dejar de estar disponibles; la reproducibilidad exacta no está garantizada a futuro.
9. **Ambigüedad.** El agente elige una interpretación en silencio ante preguntas ambiguas («desempleo» sin grupo ni lugar) en lugar de pedir aclaración.

### Errores del proceso documentados

- Una primera versión del prompt de I1 usaba como ejemplos el SQL de preguntas del golden set, lo que inflaba la exactitud; se reemplazaron por ejemplos con preguntas no evaluadas.
- La normalización tomaba códigos de aglomerado como respuesta numérica; se corrigió excluyendo las columnas de código.
- El chequeo de universo por búsqueda de texto daba falsos positivos y negativos; se reemplazó por el análisis con sqlglot y ejecución.
- Con el router automático de Hugging Face, los resultados variaban entre ejecuciones; se fijó el proveedor.
- DeepSeek V4.1 Flash agotaba los tokens razonando con el límite inicial; se amplió a 8.192.
- Una iteración intermedia agregaba reglas de estructura SQL a un modelo que no sabía SQL (Llama 3.1 8B); se descartó al cambiar a un modelo que escribe SQL correctamente, y la iteración se reemplazó por la planificación.

---

## 13. Consideraciones éticas, datos personales y sesgos

- **Datos personales.** Los microdatos de la EPH son públicos y anonimizados por el INDEC: no contienen nombres ni domicilios, y los hogares se identifican con un código (`CODUSU`). El sistema solo produce agregados ponderados.
- **Datos enviados a terceros.** A las APIs de los modelos se envían el esquema, las reglas y la pregunta; en el agente, también los resultados agregados de las consultas. No se envían microdatos individuales completos, aunque una consulta podría devolver filas: el límite de 50 filas acota la exposición.
- **Cobertura y sesgo.** La EPH cubre 31 aglomerados urbanos; sus resultados no representan a la población rural ni a localidades chicas. Las estimaciones de aglomerados chicos tienen mayor error muestral.
- **Riesgo de respuestas plausibles e incorrectas.** El principal riesgo del sistema es devolver un número razonable con el universo equivocado. Por eso cada respuesta incluye el SQL y los supuestos, y la evaluación exige estructura correcta además del valor.
- **Respuestas sin referencia oficial.** El agente puede responder cruces que el INDEC no publica; esas cifras no tienen validación externa y deberían presentarse como estimaciones propias.
- **Acceso.** El link público de Gradio permite usar la clave de API de quien ejecuta el notebook; debe compartirse con cuidado.

---

## 14. Conclusiones

1. **El error dominante es de dominio, no de SQL.** Un modelo de 9B que escribe SQL correcto falló 10 de 12 preguntas, 7 por universo equivocado. Las definiciones oficiales en el prompt llevaron los casos aprobados de 1 a 9.
2. **Los cambios de prompt tienen un límite con modelos chicos.** Planificar corrigió la interpretación pero introdujo errores de construcción; los aprobados no se movieron de 9 y la reserva mostró que parte de la mejora era ajuste al golden set.
3. **El modelo fue el factor decisivo final.** Con el mismo prompt, DeepSeek V4.1 Flash aprobó 12/12 y 10/10 en la reserva, con latencia y costo comparables.
4. **La evaluación por ejecución con chequeo de estructura es necesaria.** Al menos un caso (I2, pregunta 10) dio el número correcto con un filtro inventado; sin el chequeo, se habría contado como acierto.
5. **El prototipo es utilizable para consultas del alcance**, con respuestas auditables en 3–5 segundos y fracciones de centavo por pregunta, pero no está evaluado como agente ni desplegado.

---

## 15. Próximos pasos

1. **Evaluar el agente completo** sobre golden set y reserva: exactitud, pasos, costo y latencia.
2. **Ampliar los conjuntos de evaluación** con preguntas más difíciles, otros temas y una reserva nueva, para que vuelvan a distinguir configuraciones.
3. **Capa semántica:** vistas legibles y métricas curadas (por ejemplo, `tasa_desocupacion(filtros, agrupar_por)`) para que el modelo use las definiciones en lugar de reconstruirlas, medida contra el baseline actual.
4. **Medir el aporte de las reglas** al modelo grande (Flash con los prompts de B0 e I1).
5. **Advertencias de confiabilidad** a partir de los coeficientes de variación del INDEC.
6. **Más trimestres y la tabla de hogares**, filtrando por período.
7. **Aplicación desplegada** (web o MCP), con límites operativos: tiempo máximo, reintentos ante errores de la API y registro de cada pregunta con su SQL.

---

## Referencias

- INDEC (2026). *Mercado de trabajo. Tasas e indicadores socioeconómicos (EPH). Primer trimestre de 2026.* Informes técnicos.
- INDEC (2026). *Encuesta Permanente de Hogares. Diseño de registros y estructura para las bases preliminares Hogar y Personas, 1er trimestre 2026.*
- Yu, T. et al. (2018). Spider: A Large-Scale Human-Labeled Dataset for Complex and Cross-Domain Semantic Parsing and Text-to-SQL Task. *EMNLP 2018.*
- Zhong, R., Yu, T. y Klein, D. (2020). Semantic Evaluation for Text-to-SQL with Distilled Test Suites. *EMNLP 2020.*
- Rajkumar, N., Li, R. y Bahdanau, D. (2022). Evaluating the Text-to-SQL Capabilities of Large Language Models. arXiv:2204.00498.
- Li, J. et al. (2023). Can LLM Already Serve as a Database Interface? A BIg Bench for Large-Scale Database Grounded Text-to-SQLs (BIRD). *NeurIPS 2023.*
- Gao, D. et al. (2024). Text-to-SQL Empowered by Large Language Models: A Benchmark Evaluation. *VLDB 2024.* arXiv:2308.15363.
- Wei, J. et al. (2022). Chain-of-Thought Prompting Elicits Reasoning in Large Language Models. *NeurIPS 2022.*
- Wang, L. et al. (2023). Plan-and-Solve Prompting: Improving Zero-Shot Chain-of-Thought Reasoning by Large Language Models. *ACL 2023.*
- Yao, S. et al. (2023). ReAct: Synergizing Reasoning and Acting in Language Models. *ICLR 2023.*
- Documentación de sqlglot: https://sqlglot.com
- Qwen Team. Qwen3.5-9B, ficha del modelo: https://huggingface.co/Qwen/Qwen3.5-9B
- DeepSeek. Documentación de la API: https://api-docs.deepseek.com
