# Amauta — Generador de Monografías Universitarias APA 7

> Bot que genera monografías universitarias APA 7 completas (DOCX editable + PDF) con investigación real y citas verificadas.

## 🚀 Instalación rápida

```powershell
# 1. Clonar e ingresar
cd amauta

# 2. Instalar dependencias (crea .venv, instala Python 3.11+, dependencias)
.\instalar.ps1

# 3. Configurar claves API
copy .env.example .env
# Edita .env y pega tus claves:
#   NVIDIA_API_KEY=...   (obligatorio)
#   GROQ_API_KEY=...     (opcional, fallback)
#   GEMINI_API_KEY=...   (opcional, fallback)
#   SEMANTIC_SCHOLAR_API_KEY=...  (opcional)
#   ZOTERO_API_KEY=...   (opcional, para importar de Zotero)
#   ZOTERO_USER_ID=...   (obligatorio si usas Zotero)

# 4. Verificar conexiones
uv run python verificar_conexion.py
# Debe salir TODO LISTO para la Fase 1
```

## 🎯 Uso básico

### Modo interactivo (recomendado)

```powershell
# 1. Crear proyecto nuevo (lanza entrevista de requisitos)
uv run python -m amauta nueva

# 2. Cuando pida aprobación de requisitos, edita o confirma
# 3. Cuando pida aprobación de esquema, edita o confirma
# 4. Cuando pida aprobación de fuentes, revisa y confirma
# 5. El bot genera el DOCX + PDF en proyectos/<id>/entrega/
```

### Modo demo (pipeline completo sin red, con mocks)

```powershell
uv run python -m amauta demo --tema "Lixiviación de cobre" --id demo-001
# Genera monografía completa en proyectos/demo-001/entrega/
```

### Consultar estado

```powershell
uv run python -m amauta estado <proyecto_id>
```

### Verificar configuración

```powershell
uv run python -m amauta verificar
```

## 📂 Estructura de un proyecto

```
proyectos/
└── <proyecto_id>/
    ├── checkpoints.sqlite          # Checkpoints LangGraph
    ├── mapeo_anonimizado.json      # Mapa reversible de anonimización (solo local)
    ├── cache/                      # Caché de búsquedas API
    ├── mapeo.json                  # (legacy)
    └── entrega/
        ├── monografia.docx         # DOCX editable (apaquarto + plantilla institucional)
        ├── monografia.pdf          # PDF (Word via docx2pdf)
        ├── referencias.bib         # Bibliografía BibTeX
        ├── referencias.ris         # Bibliografía RIS
        └── informe.md              # Informe de fuentes, cobertura, observaciones
```

## ⚙️ Flujo de trabajo (3 pausas de aprobación)

```
entrada → requisitos ⏸ → anonimizador → normativo → storm_preescritura ⏸ → investigador
→ verificador ⏸ → redactor ⇄ critico (máx. 2 vueltas) → desanonimizar → maquetador → entrega
```

1. **Requisitos**: Entrevista inicial (tema, curso, docente, extensión, normas, permite IA).
2. **Esquema**: STORM propio genera perspectivas, preguntas y capítulos (3 llamadas LLM).
3. **Fuentes**: Investigador busca en Crossref/OpenAlex/Semantic Scholar → Verificador valida DOI/URL → Usuario aprueba fuentes verificadas.
3. **Redacción + Crítica**: Por sección (cuerpo → introducción/conclusiones), máx. 2 vueltas de corrección automática.
4. **Entrega**: DOCX (apaquarto + plantilla institucional) + PDF (Word) + bibliografías + informe.

## 🔐 Privacidad

- **Datos personales nunca salen a APIs**: Anonimizador (Presidio + spaCy `es_core_news_sm`) reemplaza nombres, emails, teléfonos, DNI, códigos de estudiante por marcadores reversibles (`<PERSON_1>`, `<EMAIL_1>`, etc.).
- **Mapa de anonimización** vive solo en `proyectos/<id>/mapeo_anonimizado.json` (en `.gitignore`).
- **Router LLM** rechaza prompts que contengan valores originales del mapa.

## 📚 Fuentes y citas

- **Solo fuentes verificadas**: Crossref (DOI), OpenAlex (DOI), Semantic Scholar (DOI), Zotero (colección usuario).
- **Nunca se inventan datos**: Si no hay DOI/URL verificable → `[NO VERIFICADO]` en texto y referencias.
- **Citas en texto**: `[@clave]` (clave estable = `doi:10.xxxx/...` o `title:hash...`).
- **Referencias**: Generadas por `citeproc` + `apa.csl` oficial al compilar con Quarto.

## 🛠 Requisitos del sistema

- Python 3.11+
- Quarto 1.4+ (con extensión `wjschne/apaquarto`)
- Microsoft Word (para `docx2pdf` → PDF)
- 8 GB RAM mínimo (modelos corren en API gratuita: NVIDIA NIM / Groq / Gemini)
- Windows / Linux / macOS

## 🧪 Tests

```powershell
# Todos los tests (269 passed)
uv run pytest tests/ -q

# Solo tests de un módulo
uv run pytest tests/test_investigador.py -v
uv run pytest tests/test_redactor.py -v
uv run pytest tests/test_critico.py -v
uv run pytest tests/test_anonimizador.py -v
```

## 📁 Estructura del código

```
src/amauta/
├── __main__.py           # CLI (nueva, continuar, estado, demo, verificar)
├── grafo.py              # LangGraph 14 nodos + 3 interrupts + SQLite checkpoint
├── state.py              # Pydantic models (EstadoMonografia, FuenteVerificada, SeccionRedactada)
├── llm/
│   └── router.py         # Multi-proveedor (NVIDIA→Groq→Gemini), retry/fallback, log JSONL
├── agentes/
│   ├── requisitos.py     # Entrevista + normalización + guardado
│   ├── normativo.py      # Carga fichas APA 7 + perfil institucional (validado Pydantic)
│   ├── storm.py          # STORM propio (3 llamadas LLM: perspectivas, preguntas, esquema)
│   ├── investigador.py   # Consultas LLM → búsqueda API → deduplicación → relevancia LLM
│   ├── verificador.py    # DOI/URL contra Crossref/OpenAlex/S2 → estado verificado
│   ├── redactor.py       # Plan + redacción por sección (citas [@clave] solo verificadas)
│   ├── critico.py        # Capa código (extensión, claves, párrafos, similitud) + Capa LLM (criterios ficha)
│   └── privacidad/
│       └── anonimizador.py  # Presidio + spaCy es_core_news_sm + regex DNI/código estudiante
├── fuentes/
│   ├── crossref.py, openalex.py, semantic_scholar.py, zotero.py
│   ├── exportar.py       # CSL/JSON/RIS/BibTeX + claves estables
│   └── zotero.py         # READ only (paginación, DOI en extra)
├── normas/
│   ├── ficha.py, perfil.py          # Modelos Pydantic (validación estricta)
│   ├── apa7/secciones/*.yaml        # Fichas APA 7 por sección
│   └── perfiles/*.yaml              # Perfiles institucionales (UNA Puno base provisional)
├── render/
│   ├── qmd.py            # Construye .qmd (YAML header + cuerpo con [@clave])
│   ├── caratula.py       # docxtpl → carátula institucional (provisional si no hay plantilla)
│   └── maquetar.py       # Quarto/apaquarto → DOCX → docxcompose (carátula) → docx2pdf
├── render/                # (alias)
└── verificar_conexion.py  # Script de verificación de servicios
```

## 📝 Licencia

Uso académico / investigación. Ver `LICENSE`.

---

> **Nota**: Fase 8 (prueba real con monografía completa revisada por docente) pendiente. Ver `ESTADO.md`.