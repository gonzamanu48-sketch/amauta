# AGENTS.md — Amauta

Bot que genera monografías universitarias APA 7 completas (DOCX editable + PDF) con investigación real y citas verificadas.
Lee este archivo y `ESTADO.md` al iniciar cada sesión. Al terminar, actualiza `ESTADO.md`.

## Roles
- **Claude (chat aparte):** líder. Decide arquitectura y revisa. No escribe código.
- **OpenCode (tú):** implementas. Si una decisión no está aquí ni en ESTADO.md, **anótala como duda en ESTADO.md y continúa con la opción más simple y reversible**; solo detente si afecta una regla no negociable. No inventes arquitectura.

## Alcance actual
Solo **monografía universitaria, APA 7**. Otros tipos de documento: solo cuando ESTADO.md lo diga.

## Reglas no negociables
1. **Nunca inventar fuentes.** Toda cita lleva DOI o URL comprobada por el Verificador; si no, `[NO VERIFICADO]` en texto y referencias. Prohibido que un LLM complete autores, años, páginas o DOIs.
2. **Datos personales nunca salen a una API.** Viven solo en `plantillas/` y `proyectos/` (en `.gitignore`). Texto con personas pasa por Presidio antes de cualquier LLM y se revierte al final.
3. **Sin claves en el código.** Todo en `.env`.
4. **Costo cero.** Solo APIs gratuitas. Sin modelos locales pesados (laptop ≤8 GB RAM).
5. **Reutilizar antes de escribir.** Si un proyecto de la lista de abajo ya resuelve algo, se usa o se adapta; no se reimplementa.
6. **Formato nunca en el código.** Fuente, tamaño, colores, márgenes, sangrías y posición de logos salen de la plantilla + perfil institucional (`normas/perfiles/*.yaml`). El código solo los aplica.
7. **Pasos pequeños.** Un módulo por tarea, con su test. No reescribir lo que funciona sin que se pida.

## Proyectos de GitHub que usamos (no reinventar)
| Repo | Para qué |
|---|---|
| langchain-ai/langgraph | Orquestación del grafo, checkpoints SQLite |
| assafelovic/gpt-researcher | Motor de investigación (como librería, con retrievers académicos propios) |
| stanford-oval/storm | Referencia del método y prompts de pre-escritura (se reimplementa como nodos; no instalar el paquete) |
| wjschne/apaquarto | Extensión Quarto APA 7 para DOCX (base de estilos, tablas y figuras) |
| citation-style-language/styles | `apa.csl` oficial |
| sckott/habanero · J535D165/pyalex · danielnsilva/semanticscholar · urschrei/pyzotero | Clientes Crossref, OpenAlex, Semantic Scholar, Zotero |
| microsoft/presidio | Anonimización reversible |
| elapouya/python-docx-template · 4teamwork/docxcompose · AlJohri/docx2pdf | Carátula desde plantilla, unir DOCX, PDF con Word |
| Evaluar en su fase: Future-House/paper-qa (RAG sobre PDFs), 54yyyu/zotero-mcp | Solo si la fase lo justifica |

## Stack
Python 3.11 · `uv` · Pydantic · pytest. LLMs vía `llm/router.py`: NVIDIA NIM principal; Groq y Gemini Flash-Lite respaldo (reintento y cambio de proveedor ante 429/timeout). Modelos solo en `config/modelos.yaml`.

## Pensar como experto (obligatorio)
El bot no redacta "de memoria"; razona con reglas escritas.
- Cada sección tiene una **ficha** en `normas/apa7/secciones/<seccion>.yaml` con: `proposito`, `debe_llevar`, `no_debe_llevar`, `extension`, `errores_comunes`, `criterios` (cada criterio con su fuente: manual APA 7 o perfil institucional).
- **Redactor**: antes de escribir, genera un plan corto: qué necesita esta sección *para este tema* según la ficha. Luego redacta solo con fuentes verificadas.
- **Crítico**: evalúa criterio por criterio, dice **qué falla, por qué (qué regla) y cómo corregirlo**. Ej.: "La introducción no plantea objetivos → la ficha exige objetivos → agregar 1 general y 2–3 específicos".
- Las fichas las redacta/revisa Claude; OpenCode solo las carga.

## Flujo (grafo)
```
entrada → requisitos ⏸1 → anonimizador → normativo → storm_preescritura ⏸2 → investigador
→ verificador ⏸3 → redactor (por sección) ⇄ critico (máx. 2 vueltas)
→ desanonimizar → maquetador → entrega (DOCX + PDF + .bib/.ris + informe)
```

## Sub-agentes (`src/amauta/agentes/`, uno por archivo, prompts en `agentes/prompts/*.md`)
| Agente | Hace | No hace |
|---|---|---|
| Requisitos | Entrevista inicial: tema, curso, docente, consigna, extensión, normas; guarda perfil y consigna | No investiga ni redacta |
| Normativo | Carga fichas APA 7 y perfil institucional; define secciones y extensión | No redacta |
| Investigador | Esquema STORM propio + búsqueda en Crossref/OpenAlex/S2; el LLM solo crea consultas y puntúa relevancia | No cita sin metadatos reales; no usa GPT Researcher en 4b |
| Verificador | DOI/URL contra Crossref/OpenAlex/S2; marca NO VERIFICADO | No corrige datos "a ojo" |
| Redactor | Plan + redacción por sección; citas `[@clave]` | No escribe referencias a mano |
| Crítico | Evalúa con la ficha + similitud contra fuentes | No reescribe todo |
| Maquetador | `.qmd` → DOCX con apaquarto + perfil; carátula institucional; índice; PDF | No toca contenido |
| Anonimizador | Presidio ida y vuelta (spaCy `es_core_news_sm`) | No guarda el mapeo fuera de `proyectos/` |

## Decisiones de producto
- **3 pausas de aprobación del usuario:** (1) requisitos, (2) esquema, (3) fuentes verificadas. Nada pasa a redacción sin la pausa 3.
- **Idioma del documento:** español por defecto; consultas de búsqueda en español e inglés.
- **Fuentes:** solo las verificadas llegan al Redactor. El usuario puede quitar fuentes o agregar otras desde Zotero en la pausa 3.
- **Investigador (Fase 4b):** el LLM nunca produce datos bibliográficos; todo `FuenteCandidata` nace de una respuesta de API. Sin autor, año o título → se descarta. Parámetros en `config/investigacion.yaml` (min_por_capitulo, max_rondas, resultados_por_consulta).
- **Perfil UNA Puno y fichas:** provisionales hasta que Manuel entregue consignas, rúbricas y carátula real.
- **Interfaz:** línea de comandos por ahora; web local es v2.
- **Fuera de alcance hasta que ESTADO.md lo habilite:** imágenes buscadas/generadas, reimportar Word editado, trabajo de campo, otros tipos de documento.

## Imágenes
Solo logos/fotos que da el usuario, en la posición que diga el perfil. Búsqueda o generación de imágenes: **fuera de alcance** hasta que ESTADO.md lo habilite.

## Carpetas
```
amauta/
  AGENTS.md ESTADO.md pyproject.toml .env.example instalar.ps1 verificar_conexion.py
  config/modelos.yaml
  src/amauta/  grafo.py state.py llm/ agentes/ fuentes/ render/ privacidad/
  normas/apa7/secciones/   normas/perfiles/
  plantillas/ (caratulas/*.docx, logos/)  ← local, gitignore
  csl/apa.csl   _extensions/ (apaquarto)
  proyectos/<id>/  ← local, gitignore
  tests/
```

## Convenciones
Código y comentarios en español sencillo. Cada llamada a LLM se registra en `proyectos/<id>/log.jsonl` (proveedor, modelo, tokens). Antes de dar algo por terminado: `uv run pytest` en verde.

## Fin de sesión
Actualiza `ESTADO.md`: qué se hizo, qué falla, siguiente paso exacto. Máximo 15 líneas nuevas.
