# ESTADO.md — Amauta

> Pega este archivo al inicio de cada chat con Claude. OpenCode lo actualiza al final de cada sesión.

**Última actualización:** 2026-12-29
**Fase actual:** Integración en curso — Tandas A, B, C y D ✓; pendiente Fase 8 (prueba real)
**Alcance:** solo monografía universitaria APA 7

## Resumen de relevo
- **Líder:** Claude (arquitectura, fichas APA 7, revisión) | **Constructor:** OpenCode (implementación, tests)
- **Bloqueos:** `config/modelos.yaml` usa temporalmente `nvidia/nemotron-3.5-lightning-30b-a3b` en todas las tareas NVIDIA; Groq y Gemini se conservan como respaldo. Router ahora convierte 404/error HTTP/respuesta sin choices en `LLMError` y pasa al siguiente proveedor. Pendiente inputs de Manuel.
- **Siguiente paso:** Fase 8 — revisar la muestra local `proyectos/muestra/entrega/` y ejecutar una prueba real con Manuel y Claude.

## Decisiones cerradas (no reabrir sin motivo)
- LangGraph · GPT Researcher + STORM (como nodos) · Quarto + apaquarto + CSL APA 7 · carátula institucional con docxtpl
- NVIDIA NIM principal; Groq y Gemini Flash-Lite respaldo
- Citas: Crossref, OpenAlex, Semantic Scholar, Zotero; sin verificación → NO VERIFICADO
- Datos personales solo en local; Presidio reversible
- **8 sub-agentes (con Requisitos) · 3 pausas de aprobación (requisitos, esquema, fuentes) · detalles en AGENTS.md → Decisiones de producto**
- "pensar como experto" con fichas por sección · formato solo desde plantilla/perfil

## Plan por fases
- [x] **0. Instalación:** `instalar.ps1` + claves en `.env` + `verificar_conexion.py` todo en OK
- [x] **1a. Esqueleto:** `state.py`, grafo 14 nodos + 3 interrupts + checkpoint SQLite, tests
- [x] **1b. LLM router:** `llm/router.py` con fallback NVIDIA/Groq/Gemini, log JSONL, retry/fallback
- [x] **2a. Clientes + Verificador:** clientes Crossref/OpenAlex/S2 síncronos, verificador DOI/URL con 9 tests
- [x] **2b. Export + Zotero:** export CSL/JSON/RIS/BibTeX (claves estables, no_verificadas excluidas, informe), Zotero READ (paginación, DOI en extra, filtra adjuntos/notas, collection_key obligatorio)
- [x] **3a. Normativo:** `normas/ficha.py`, `normas/perfil.py`, `agentes/normativo.py` con cargador que valida perfil + fichas, error claro si faltan, devuelve modelos Pydantic
- [x] **3b. Fichas de sección y perfil UNA Puno (provisionales):** fichas y perfil cargados desde normas/, tests/test_normas_reales.py verifican carga, orden y criterios
- [x] **3c. Agente Requisitos:** entrevista inicial para recoger requisitos del usuario (cargar_normativo, entrevistar, guardar_perfil/consigna, normalizar_curso_semestre, 17 tests)
- [x] **4a. Esquema STORM propio:** 3 llamadas LLM (perspectivas, preguntas, esquema), validación JSON + rango capítulos, mock router para tests, 126 tests totales
- [x] **4b. Investigador:** búsqueda por palabras clave (Crossref, OpenAlex, S2), consultas LLM, deduplicación DOI/título, filtro completitud, relevancia por lotes, 2 rondas máx., 175 tests totales pasan
- [x] **5. Redactor + Crítico:** `agentes/secciones.py` con `armar_orden_secciones` (introducción, un capítulo por esquema, conclusiones) usado por redactor, crítico y QMD; capítulos primero; crítico pide reescritura con feedback, redactor reescribe con ese feedback, máximo 2 vueltas y sin bucles; redactor recibe tema anonimizado.
- [x] **6. Maquetador:** QMD, carátula, exportación y maquetación conectados al nodo maquetador (Tanda D)
- [x] **7. Anonimizador + CLI:** CLI/requisitos/router corregidos (Tanda A) y Presidio conectado al grafo (Tanda B)
- [ ] **8. Prueba real:** 1 monografía completa revisada por Manuel y Claude

## Integración pendiente (auditoría 2026-12-28)
- [x] Tanda A: `.gitignore`, contrato `nueva↔requisitos` (un ID, perfil sin `.yaml`, datos de carátula solo en `proyectos/<id>/requisitos.json`), `Command(resume=...)` con `continuar` interactivo, `demo` eliminado, fallback del router ante timeout/red, test CLI con SQLite real.
- [x] Tanda B: anonimizador Presidio reversible con mapeo único, normativo real estricto, desanonimización de secciones/esquema y copia saneada (`_estado_para_llm`) para storm/investigador/redactor/crítico; 283 tests verdes, 1 skipped.
- [x] Tanda C: capítulos/esquema alineados entre perfiles, investigador y redactor; crítico corregido (fuentes por sección, feedback, tope 2 vueltas).
- [x] Tanda D: `_nodo_maquetador` conectado a QMD/carátula/exportación/`maquetar_completo`; E2E real con solo LLM y HTTP simulados; `290 passed, 2 deselected`; muestra en `proyectos/muestra/entrega/`.

## Por discutir más adelante (no implementar)
- Imágenes buscadas o generadas por IA (se decide al llegar a la Fase 6, con otra IA)
- Web local v2 y acceso de otros usuarios
- Reimportar Word editado
- Trabajo de campo

## Pendientes de Manuel
- [ ] Manuel no tiene monografías con nota; los ejemplos disponibles son 2, sin nota verificada
- [ ] Entregar una **carátula real vacía** (plantilla .docx)
- [ ] Proveer **consignas/rúbricas/reglamento UNA Puno**
- [ ] Averiguar qué docentes permiten IA y si usan detector

## Hecho
- AGENTS.md, ESTADO.md, instalador y verificador creados
- Fase 1a completa: state.py (Pydantic), grafo.py (LangGraph 14 nodos, 3 interrupts, SQLite checkpoint), tests/test_state.py, tests/test_grafo.py
- Fase 1b completa: config/modelos.yaml, src/amauta/llm/router.py (síncrono, httpx, fallback NVIDIA→Groq→Gemini, 429/timeout retry, 400/401 sin reintento, log JSONL sin prompt/respuesta), tests/test_router.py (5 tests)
- Fase 2a completa: config/fuentes_permitidas.yaml, src/amauta/fuentes/ (Crossref, OpenAlex, Semantic Scholar síncronos), src/amauta/agentes/verificador.py (DOI/URL con 9 tests)
- Fase 2b completa: src/amauta/fuentes/exportar.py (asignar_claves, CSL/RIS/BibTeX, informe), src/amauta/fuentes/zotero.py (READ only, paginación, DOI en extra), tests/test_exportar.py, tests/test_zotero.py, scripts/prueba_real_fuentes.py
- Fase 3a completa: src/amauta/normas/ficha.py (FichaSeccion, Criterio con fuente+referencia), src/amauta/normas/perfil.py (PerfilInstitucional, SeccionPerfil, FormatoPerfil, Margenes, Extension), src/amauta/agentes/normativo.py (cargar_normativo con validación completa), tests/test_ficha.py, tests/test_perfil.py, tests/test_normativo.py (12 tests)
- Fase 3b completa: fichas y perfil UNA Puno (provisionales) en normas/, tests/test_normas_reales.py (6 tests), 104 tests totales pasan
- Fase 3c completa: src/amauta/agentes/requisitos.py (cargar_normativo, entrevistar, guardar_perfil/consigna, normalizar_curso_semestre), tests/test_requisitos.py (17 tests), grafo.py nodos requisitos/aprobar_requisitos funcionales, 126 tests totales pasan
- Fase 4a completa: src/amauta/agentes/storm.py (perspectivas, preguntas, esquema 3 llamadas LLM, validación JSON, rango capítulos, mock router), config/modelos.yaml (límites 3 llamadas/intento, 2 intentos), grafo.py nodo storm_preescritura funcional, 126 tests totales pasan
- Fase 4b completa: config/investigacion.yaml, src/amauta/agentes/prompts/investigador_consultas.md, src/amauta/agentes/prompts/investigador_relevancia.md, src/amauta/agentes/investigador.py (generar_consultas, buscar, deduplicar, filtrar_completas, puntuar_relevancia, investigar_capitulo, nodo_investigador), tests/test_investigador.py (23 tests), 175 tests totales pasan
- Fase 5 completa: config/redaccion.yaml, prompts redactor/critico, citas.py, redactor.py, critico.py y tests; nodos redactor/crítico integrados en Tanda C.
- Fase 6 completa: render/qmd.py, caratula.py, maquetar.py conectados al nodo maquetador (Tanda D).
- Fase 7 completa: privacidad/anonimizador.py y tests; CLI Typer (nueva, continuar, estado, verificar); Tandas A y B conectaron contrato, resume y Presidio al grafo.
- Tanda B: `tests/test_privacidad_grafo.py` (mapeo único, desanonimización, normativo real, sanitización de wrappers y fuga E2E sin datos personales hacia LLM); fix `.replace("{FUENTES_JSON}")`; `config/modelos.yaml` con 3 modelos NVIDIA por tarea.
- Tanda D: `render/qmd.py` con rutas absolutas y `citeproc: true`; `render/maquetar.py` con limpieza de portada/intermedios y verificación de PDF; `grafo._nodo_maquetador` real (exportación, QMD, carátula, DOCX/PDF, rutas solo si existen); `redactor.py` corregido para que capítulos reciban fuentes por `clave_capitulo`; `tests/test_integracion_completa.py` reemplazado por E2E real con LLM/HTTP simulados.
- Muestra ficticia local en `proyectos/muestra/entrega/` (`monografia.docx`, `monografia.pdf`, `referencias.bib`, `referencias.ris`, `referencias.csl.json`, `informe.md`); `test_patch.py` y `test_patch2.py` movidos a `D:\amauta_fuera_repo\`.

## Problemas abiertos
- Test de nivel de lectura corregido en Tanda B.
- Router: 404/error HTTP/respuesta sin choices ahora son `LLMError` y pasan al siguiente proveedor (tests en `tests/test_router.py`).
- `config/modelos.yaml` temporal: NVIDIA `nemotron-3.5-lightning-30b-a3b` en todas las tareas; Groq y Gemini respaldo.
- Cuajone/Moquegua: Presidio no borra lugares ni términos técnicos (`<PERSON_1>` y `<DNI_1>` sí se ocultan); prueba en `tests/test_anonimizador.py::TestCuajoneNoAnonimizado`.
- Tanda C: `agentes/secciones.py`, redactor/critico integrados, `test_grafo.py` sin mocks del crítico; `289 passed, 1 skipped, 2 deselected`.
- Tanda D: E2E real y suite completa en verde (`290 passed, 2 deselected`); `docx2pdf`/Word COM imprime avisos `0x800706be`/`0x800706ba` durante la conversión, sin hacer fallar la prueba.

## Siguiente paso exacto
Revisar la muestra local `proyectos/muestra/entrega/` y ejecutar la Fase 8 (monografía real) con Manuel y Claude; revisar además la disponibilidad real de los 3 modelos NVIDIA.