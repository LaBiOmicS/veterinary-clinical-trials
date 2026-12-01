# veterinary-clinical-trials

[![Status: beta](https://img.shields.io/badge/status-beta-orange.svg)](https://github.com/LaBiOmicS/veterinary-clinical-trials/issues)
[![CI](https://github.com/LaBiOmicS/veterinary-clinical-trials/actions/workflows/ci.yml/badge.svg)](https://github.com/LaBiOmicS/veterinary-clinical-trials/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/LaBiOmicS/veterinary-clinical-trials)](https://github.com/LaBiOmicS/veterinary-clinical-trials/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org)
[![Página del proyecto](https://img.shields.io/badge/docs-GitHub%20Pages-0b6e4f.svg)](https://labiomics.github.io/veterinary-clinical-trials/)

[English](README.md) · [Português](README.pt-BR.md) · **Español**

> [!WARNING]
> **Beta.** La herramienta todavía está en versión beta y puede presentar errores, tanto de funcionamiento como en los resultados que genera. Revise cada resultado y [reporte problemas](https://github.com/LaBiOmicS/veterinary-clinical-trials/issues).

Plugin para **Claude Code** y **Antigravity (`agy`)** que da a agentes de IA acceso de solo lectura al [AVMA Veterinary Clinical Trials Registry](https://veterinaryclinicaltrials.org) (antes AVMA Animal Health Studies Database), con unos 860 estudios clínicos en perros, gatos, equinos, animales exóticos y silvestres, y que hace la **cienciometría de un tema de investigación** a partir de ese registro.

Sirve a dos usos:

- **Tutores y veterinarios:** encontrar estudios que están reclutando para un animal (especie, enfermedad, ubicación) y leer los criterios de inclusión y exclusión, lo que el estudio cubre, los centros más cercanos y la página de inscripción.
- **Investigadores:** elegir un tema (por ejemplo, osteosarcoma canino), seleccionar y cribar los estudios con criterios explícitos y recibir un informe cienciométrico en HTML, DOCX y PDF, en portugués, inglés o español. El informe cubre producción a lo largo del tiempo, perfil, financiamiento, instituciones, investigadores, diseño, transparencia, redes de colaboración y de términos y estructura temática, siempre en comparación con el resto del registro.

**El plugin calcula todos los números.** El agente busca, criba con los criterios, explica y redacta, pero no estima ningún valor. Todo análisis parte de un snapshot fechado del registro, con SHA-256, y puede rehacerse.

El plugin es una herramienta de información, no asesoramiento veterinario. No tiene vínculo con la AVMA ni con StudyPages.

---

## Índice

- [Visión general](#visión-general)
- [Flujo](#flujo)
- [Búsqueda en el registro](#búsqueda-en-el-registro)
- [Cienciometría de un tema](#cienciometría-de-un-tema)
- [Informe](#informe)
- [Monitoreo](#monitoreo)
- [Privacidad y seguridad](#privacidad-y-seguridad)
- [Instalación](#instalación)
- [Uso](#uso)
- [Parámetros](#parámetros)
- [Salidas](#salidas)
- [Limitaciones](#limitaciones)
- [Desarrollo](#desarrollo)
- [Cómo citar](#cómo-citar)
- [Licencia y autoría](#licencia-y-autoría)

---

## Visión general

| | |
|---|---|
| **Entornos** | Claude Code · Antigravity CLI · cualquier cliente MCP (servidor `vct-mcp`) · línea de comandos (`vct-sciento`) |
| **Fuente** | AVMA Veterinary Clinical Trials Registry, por los mismos endpoints públicos que usa el sitio; sin clave de API, solo lectura |
| **Herramientas MCP** | 7 de búsqueda y lectura + 9 de cienciometría y monitoreo |
| **Unidad de análisis** | Snapshot fechado e inmutable del registro (cerca de 1 minuto de recolección, reanudable), con manifiesto y SHA-256 |
| **Selección del tema** | Regla automática auditable + cribado del agente con criterios de inclusión y exclusión + decisión humana de los inciertos y muestra de auditoría |
| **Análisis** | Descriptivos frente a la línea de base (tamaño de efecto con IC 95%), redes al estilo de VOSviewer, estructura temática |
| **Informe** | HTML, DOCX y PDF · portugués, inglés y español · figuras PNG (300 dpi) y SVG · tabla suplementaria |
| **Servicios externos** | El registro AVMA; [ROR](https://ror.org) para los identificadores de las instituciones (opcional, con caché) |
| **Ejecución** | Python ≥ 3.10 con [`uv`](https://github.com/astral-sh/uv); Linux, macOS y Windows |

## Flujo

```mermaid
flowchart LR
    R["Registro AVMA"] --> S["1 · snapshot<br/>recolección fechada,<br/>tablas, SHA-256"]
    S --> N["2 · normalize<br/>instituciones, financiadores,<br/>desenlaces, términos, ROR"]
    T["topic.yaml<br/>términos, especie,<br/>criterios I/E"] --> L["3 · select<br/>regla: incluido,<br/>revisar, excluido"]
    N --> L
    L --> V["4 · cribado<br/>agente × criterios,<br/>humano decide los inciertos"]
    V --> A["5 · analyze<br/>tema × resto del registro,<br/>redes, estructura temática"]
    A --> P["6 · report<br/>HTML · DOCX · PDF<br/>PT · EN · ES"]
    S -.-> M["monitor<br/>qué cambió entre<br/>snapshots"]
```

Las etapas 1, 2, 3, 5 y 6 son deterministas y están cubiertas por las pruebas. El modelo de lenguaje participa en el cribado (etapa 4), con criterios escritos y una justificación por estudio, y en la conversación con el usuario. La decisión humana prevalece sobre la del agente, y la del agente sobre la de la regla.

## Búsqueda en el registro

| Herramienta | Qué hace |
|---|---|
| `vct_search_studies` | Búsqueda textual (relevancia del propio registro) con filtros exactos por especie, área, subárea, tipo de intervención, costo para el tutor, situación, investigador y ubicación (código postal de EE. UU. o latitud/longitud, con radio en millas) |
| `vct_get_study_count` | Conteos con desgloses (`groupBy`) por situación, especie, área, subárea, intervención y costo para el tutor |
| `vct_get_field_definitions` | El modelo de datos: cada campo devuelto o filtrable |
| `vct_get_field_values` | Etiquetas válidas de cada categoría, con el número de estudios |
| `vct_get_study_record` | Ficha completa por código VCT o URL: diagnóstico, intervención, criterios, fechas previstas, desenlaces, beneficios y riesgos, financiamiento, investigadores y centros (con la distancia, si se indica una ubicación) |
| `vct_get_study_results` | Resultados publicados en el registro (texto y documentos), hasta 20 estudios por llamada |
| `vct_find_eligible` | Paciente animal (especie, condiciones, ubicación opcional) → estudios reclutando, con criterios, cobertura de costos, centros más cercanos y página de inscripción |

Los criterios de inclusión y exclusión son texto libre y **nunca se verifican automáticamente**. El agente muestra los criterios y orienta al tutor a hablar con el veterinario del animal y con el equipo del estudio. La skill `vct-guide` enseña al agente a usar estas herramientas sin equivocarse en el vocabulario de las categorías, la situación de los estudios o las unidades.

## Cienciometría de un tema

### Snapshots

Un snapshot es una copia fechada e inmutable del registro: las páginas de los estudios, las tablas CSV (estudios, categorías, financiamiento, centros, investigadores, desenlaces, palabras clave, enlaces) y un manifiesto con conteos, SHA-256 y la cobertura de cada campo. Cada snapshot nuevo se compara con el anterior, y los cambios en el formato del sitio, las etiquetas nuevas y las caídas de cobertura se convierten en avisos.

### Selección y cribado

1. `topic init` escribe un borrador de `topic.yaml` a partir del nombre del tema, con los términos en inglés (hay un diccionario PT/ES → EN), la especie y los criterios de inclusión y exclusión. Usted lo revisa y ajusta.
2. `select` aplica una regla auditable: cada estudio sale **incluido**, **revisar** o **excluido**, con el motivo (en qué campo apareció el término, si la especie coincide, si la mención está negada).
3. El agente criba **todos** los candidatos con los criterios (`vct_topic_adjudicate` → `vct_topic_review`), con la justificación de cada decisión, siguiendo la skill `vct-topic-screening`.
4. Usted decide los inciertos y revisa una muestra aleatoria. El informe del cribado muestra el flujo de conteos, los motivos de exclusión y la concordancia (regla × agente y agente × humano, con kappa y la precisión de la regla con IC de Wilson).

### Normalización y ROR

`normalize` estandariza la institución responsable y los centros participantes, los financiadores, las clases de desenlace y los términos, con diccionarios curados, y genera `normalization_report.md` con lo que falta curar. Las instituciones y los financiadores nuevos entran marcados como no curados en lugar de perderse.

`enrich ror` busca el identificador [ROR](https://ror.org) de cada institución. Solo entran en los análisis los identificadores confirmados por la regla (elegidos por ROR y con el mismo dominio, o con país y nombre iguales en el caso de universidades, empresas, organismos de gobierno e institutos) y los curados en [`ror.csv`](src/vct_sciento/dictionaries/ror.csv). En el snapshot del 2026-12-01, 39 instituciones tienen ROR, y son la institución responsable del 83% de los estudios.

### Análisis

Cada bloque se calcula para el tema y para el resto del registro (la línea de base):

| Bloque | Qué mide |
|---|---|
| Producción | Estudios por año de inicio, tendencia (pendiente de Sen), duración prevista |
| Perfil | Especie, área, subárea, tipo de intervención, costo para el tutor, situación |
| Financiamiento | Tipo de financiador, financiadores más citados, participación de la industria por período |
| Instituciones y geografía | Ranking con ROR, concentración (Gini, HHI, curva de Lorenz), multicéntricos, estados y países |
| Investigadores | Productividad y ajuste de la ley de Lotka |
| Diseño | Aleatorización, cegamiento, clases de desenlace |
| Transparencia | Resultados publicados en el registro |
| Redes | Colaboración entre instituciones, financiador × institución y coocurrencia de términos: association strength, layout VOS, clústeres Leiden con análisis de sensibilidad, superposición de año y de industria |
| Estructura temática | Mapa temático (centralidad × densidad de Callon), evolución por período, trend topics, estructura conceptual (MCA con k-means), three-field |

Las comparaciones con la línea de base son **tamaños de efecto con IC 95%**: diferencia en puntos porcentuales (Newcombe), desplazamiento de Hodges–Lehmann y pendiente de Sen. Los valores p y q (Benjamini–Hochberg) están en la Tabla suplementaria S1. Los análisis que el tema no sostiene se omiten con aviso; las redes, por ejemplo, exigen al menos 20 estudios.

El plugin **no vincula estudios con publicaciones**. El prototipo (PubMed/OpenAlex) no pasó la calibración, con una precisión de hasta el 31% por par, y la pregunta "¿el ensayo se convirtió en artículo?" es de meta-investigación, no de cienciometría del registro. La transparencia se mide por los resultados publicados en el propio registro. La decisión está registrada en [`docs/PLANO.md`](docs/PLANO.md).

## Informe

`report` (o `vct_report`) genera el informe del tema en `report.html`, `report.docx` y `report.pdf`. El contenido: resumen, selección, producción, perfil, comparación con el resto del registro, financiamiento, instituciones y geografía, investigadores, diseño, transparencia, redes, estructura temática, avisos y limitaciones, métodos con todos los parámetros y referencias, y el anexo de los estudios incluidos. Cada frase es una plantilla completada con los números calculados; el modelo de lenguaje no redacta el informe.

El PDF se genera con WeasyPrint cuando están las bibliotecas del sistema (Pango). Cuando no están, como en Windows, se genera con ReportLab, con el mismo contenido. Un tema sin estudios también recibe informe, con los estudios más cercanos y términos sugeridos. `run` hace selección, análisis e informe con un comando, manteniendo el cribado ya registrado.

Ejemplo: en el snapshot del 2026-12-01, el tema osteosarcoma canino tiene 103 estudios (12% del registro). El informe tiene 13 figuras y 17 tablas y está listo en unos 20 segundos.

## Monitoreo

| Comando | Qué hace |
|---|---|
| `monitor diff` | Qué cambió entre dos snapshots: estudios nuevos y eliminados, cambios de situación, resultados publicados, texto, centros y financiamiento, con el informe "qué cambió" |
| `monitor topic` | El mismo tema en un snapshot nuevo. Las decisiones de cribado se mantienen por el código VCT, los candidatos nuevos y los estudios con texto modificado quedan listados para cribado y el informe muestra los números antes × después |
| `monitor update` | La rutina periódica: recolección de hoy, tablas, normalización, diff, temas e informes. Puede programarse en cron |

## Privacidad y seguridad

- **No se guarda ningún dato personal de contacto.** El nombre, el correo y el teléfono de contacto se descartan en la recolección (queda solo el dominio institucional del correo) y se eliminan de los textos libres. Los nombres de los investigadores, que el registro publica, se mantienen para el análisis de productividad.
- Solo lectura: el plugin hace únicamente solicitudes GET a los endpoints públicos del registro, con caché y límite de concurrencia.
- El contenido de los estudios se trata como dato, nunca como instrucción al agente.
- No se necesita clave de API. Un correo de contacto solo se envía a ROR si usted define `VCT_CONTACT_EMAIL`, y nunca entra en la caché.

## Instalación

**Requisitos:** [`uv`](https://github.com/astral-sh/uv) (el script de instalación lo descarga si falta) y Claude Code o Antigravity CLI, instalados y autenticados.

### Claude Code

```text
/plugin marketplace add LaBiOmicS/veterinary-clinical-trials
/plugin install veterinary-clinical-trials@labiomics
```

### Script de instalación (Claude Code y Antigravity)

```bash
git clone https://github.com/LaBiOmicS/veterinary-clinical-trials.git
cd veterinary-clinical-trials
./install.sh
```

El script sincroniza el entorno de Python, con el extra `[sciento]`, y registra el plugin en los CLI que encuentre.

### Antigravity CLI

```bash
agy plugin validate ./veterinary-clinical-trials --strict
agy plugin install ./veterinary-clinical-trials
agy plugin enable veterinary-clinical-trials
```

### Otro cliente MCP

```json
{
  "mcpServers": {
    "veterinary-clinical-trials": {
      "command": "uv",
      "args": ["run", "--quiet", "--extra", "sciento", "--directory", "/ruta/a/veterinary-clinical-trials", "vct-mcp"]
    }
  }
}
```

Reinicie la sesión después de instalar. Una guía paso a paso para principiantes está en la [página del proyecto](https://labiomics.github.io/veterinary-clinical-trials/).

## Uso

### Interactivo

Tutores y veterinarios:

> Encuentra estudios que estén reclutando para un Golden Retriever de 9 años con osteosarcoma a menos de 300 millas de Fort Collins, CO.

> Muestra los criterios de elegibilidad, lo que se cubre y los centros del VCT26005992.

> ¿Cuántos estudios de oncología felina están reclutando, por tipo de intervención?

Investigadores:

> Haz la cienciometría de los ensayos clínicos de osteosarcoma canino en el registro AVMA, con cribado por criterios, y entrégame el informe en español.

> Compara el financiamiento de la industria en enfermedad renal crónica felina con el resto del registro.

> ¿Qué cambió en el registro desde el último snapshot? Actualiza el tema de osteosarcoma.

### Línea de comandos

```bash
alias vct='uv run --extra sciento vct-sciento'

vct snapshot create                                  # recolecta el registro (≈1 min, reanudable)
vct normalize                                        # instituciones, financiadores, desenlaces, términos
vct enrich ror                                       # identificadores ROR (opcional)
vct topic init "osteosarcoma canino" --language es   # borrador de osteosarcoma-canino.yaml
vct select osteosarcoma-canino.yaml                  # regla: incluido / revisar / excluido
vct review packet <dir de la selección>              # evidencias para el cribado por criterios
vct review apply <dir de la selección>               # aplica revisao.csv; genera triagem.md y triagem.csv
vct report <dir de la selección> --language es       # análisis + informe HTML, DOCX y PDF
vct run osteosarcoma-canino.yaml                     # selección → análisis → informe, manteniendo el cribado
vct monitor update --selection <dir de la selección> # rutina periódica
```

Para ejecutarlo cada mes, use una línea de cron como `0 6 1 * * cd /ruta/veterinary-clinical-trials && uv run --extra sciento vct-sciento monitor update --quiet --selection <dir>`.

## Parámetros

Campos del `topic.yaml`:

| Campo | Predeterminado | Descripción |
|---|---|---|
| `topic` | — | Nombre del tema, en el idioma del informe |
| `terms` | del diccionario | Términos de búsqueda en inglés, el idioma del registro |
| `exclude_terms` | `[]` | Términos que excluyen el estudio |
| `fields` | título, diagnóstico, palabras clave, subárea, intervención, descripción, criterios, desenlaces | Dónde buscar los términos |
| `species` | del nombre del tema | Especies exigidas (`Canine`, `Feline`, `Equine`…) |
| `categories` / `status` / `start_years` | sin filtro | Filtros por categoría, situación y año de inicio |
| `snapshot` | `latest` | Snapshot usado |
| `language` | el del comando | Idioma del informe (`pt`, `en`, `es`) |
| `criteria` | generados | Criterios de inclusión (`I1`…) y de exclusión (`E1`…) del cribado |
| `seed` | `42` | Semilla de la muestra de auditoría |

Parámetros de las redes (`--set clave=valor`, repetible, en `analyze`, `report` y `run`):

| Parámetro | Predeterminado | Descripción |
|---|---|---|
| `resolution` | `1.0` | Resolución de Leiden |
| `term_min_occurrences` | `max(2, n/75)` | Ocurrencias mínimas de un término en la red de términos |
| `max_nodes` | `100` | Nodos por red |
| `keep_search_terms` | `false` | Mantiene los términos de búsqueda y de especie en la red de términos |
| `layout_starts` / `cluster_starts` | `10` / `10` | Reinicios del layout VOS y de Leiden |
| `seed` | — | Semilla de las redes |
| `max_items_per_study` | `25` | Ítems por estudio considerados en las redes |

Variables de entorno: `VCT_DATA_DIR` (carpeta de datos; predeterminada: la carpeta de datos del plugin en Claude Code y Antigravity, o `~/.local/share/veterinary-clinical-trials` en la línea de comandos), `VCT_PDF_ENGINE` (`weasyprint` o `reportlab`) y `VCT_CONTACT_EMAIL` (opcional, para ROR).

## Salidas

Por tema (`<datos>/topics/<tema>/<snapshot>_<hash>/`):

| Archivo | Contenido |
|---|---|
| `spec.json`, `selection.json` | Especificación usada y resultado de la regla, con los motivos |
| `revisao.csv` | Cribado: decisión de la regla, del agente (con justificación) y humana |
| `triagem.md` / `triagem.csv` | Informe del cribado: flujo, motivos de exclusión, concordancia |
| `analysis/<hash>/results.json` | Todos los resultados, con los parámetros y la huella digital de las entradas |
| `analysis/<hash>/estudos_incluidos.csv`, `tables/*.csv` | Estudios incluidos y tablas de los análisis |
| `report/<hash>/<idioma>/report.html` / `.docx` / `.pdf` | Informe |
| `report/<hash>/<idioma>/supplementary_S1.csv` | Comparaciones con p y q |
| `report/<hash>/<idioma>/figures/` | Figuras en PNG (300 dpi) y SVG |

Por snapshot (`<datos>/snapshots/<fecha>/`): páginas recolectadas (`raw/`), tablas CSV (`tables/`) y `manifest.json`. Las comparaciones entre snapshots están en `<datos>/diffs/<antiguo>__<nuevo>/`.

## Limitaciones

- El registro no tiene fases, número de participantes ni fechas reales de finalización. Las fechas de inicio y fin son las previstas por quien registró el estudio y son menos confiables en los estudios migrados de la base antigua (códigos VCT16).
- Muy pocos estudios publican resultados en el registro.
- El registro cubre sobre todo escuelas de veterinaria y hospitales de especialidades de América del Norte y no representa la investigación clínica veterinaria mundial.
- Los nombres de los investigadores no se desambiguan (no hay ORCID).
- La búsqueda por ubicación usa código postal de EE. UU. o coordenadas, en millas.
- La recolección depende del formato actual del sitio. Los cambios se convierten en avisos en el snapshot, pero pueden exigir una actualización del plugin.

## Desarrollo

```bash
uv sync --extra sciento --group dev
uv run pytest -q                 # pruebas sin red (fixtures)
uv run pytest -q -m snapshot     # pruebas contra el snapshot local
uv run pytest -q -m live         # verificaciones en vivo en el registro
uvx ruff check src tests
```

El plan del proyecto, las decisiones de método y las fases están en [`docs/PLANO.md`](docs/PLANO.md) (en portugués). Los cambios están en el [CHANGELOG.md](CHANGELOG.md).

## Cómo citar

Si usa `veterinary-clinical-trials` en su investigación, cítelo así:

```bibtex
@software{veterinary_clinical_trials,
  author  = {{LaBiOmicS -- Laboratory of Bioinformatics and Omics Sciences, University of Mogi das Cruzes}},
  title   = {{veterinary-clinical-trials}: the AVMA Veterinary Clinical Trials Registry for AI agents, with scientometrics of research topics},
  version = {0.1.0},
  year    = {2026},
  url     = {https://github.com/LaBiOmicS/veterinary-clinical-trials}
}
```

Cite también el snapshot del registro que usó (la fecha y el SHA-256 aparecen en el informe). Ajuste `version` a la versión del plugin. En GitHub, el botón **Cite this repository** da la misma referencia en otros formatos, a partir del [`CITATION.cff`](CITATION.cff).

## Licencia y autoría

Licencia MIT. Copyright © 2026 Fabiano Bezerra Menegidio.

Desarrollado en el Laboratorio de Bioinformática y Ciencias Ómicas (**LaBiOmicS**), Universidad de Mogi das Cruzes (**UMC**). Contacto: [fabianomenegidio@umc.br](mailto:fabianomenegidio@umc.br).
