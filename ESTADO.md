# ESTADO.md — Amauta

> Pega este archivo al inicio de cada chat con Claude. OpenCode lo actualiza al final de cada sesión.

**Última actualización:** 2026-12-16
**Fase actual:** 7 — Anonimizador + CLI + Integración ✓
**Alcance:** solo monografía universitaria APA 7

## Resumen de relevo
- **Líder:** Claude (arquitectura, fichas APA 7, revisión) | **Constructor:** OpenCode (implementación, tests)
- **Bloqueos:** Ninguno técnico. Pendiente inputs de Manuel (ver abajo).
- **Siguiente paso:** Fase 8 — Prueba real (1 monografía completa revisada por Manuel y Claude).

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
- [x] **5. Redactor + Crítico:** plan → redacción → evaluación por criterios → similitud (config/redaccion.yaml, prompts, citas.py, redactor.py, critico.py, tests, grafo integrado, 230 tests pasan)
- [x] **6. Maquetador:** apaquarto en español, carátula institucional con docxtpl, índice, logos, PDF via Word (qmd.py, caratula.py, maquetar.py, tests, 269 tests totales)
- [x] **7. Anonimizador + CLI:** Presidio + spaCy ida y vuelta + test de fuga (anonimizador.py, tests, 18 tests), CLI Typer (nueva, continuar, estado, demo, verificar), integración completa con mocks
- [ ] **8. Prueba real:** 1 monografía completa revisada por Manuel y Claude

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
- Fase 5 completa: config/redaccion.yaml, src/amauta/agentes/prompts/redactor_plan.md, redactor_texto.md, critico_criterios.md, src/amauta/agentes/citas.py (extraer_claves, validar_claves, contar_palabras, similitud, citas_por_parrafo), src/amauta/agentes/redactor.py (preparar_fuentes, plan, redactar, redactar_seccion, nodo_redactor), src/amauta/agentes/critico.py (capa_codigo, capa_llm, evaluar, nodo_critico), tests/test_citas.py (28 tests), tests/test_redactor.py (11 tests), tests/test_critico.py (14 tests), grafo.py nodos redactor/critico integrados, 230 tests totales pasan
- Fase 6 completa: src/amauta/render/qmd.py (construir_qmd, guardar_qmd), src/amauta/render/caratula.py (generar_caratula con docxtpl + provisional), src/amauta/render/maquetar.py (renderizar_cuerpo, unir_caratula_cuerpo, a_pdf, maquetar_completo), tests/test_render_qmd.py (8 tests), tests/test_render_caratula.py (4 tests), tests/test_render_maquetar.py (2 tests), 246 tests totales pasan
- Fase 7 completa: src/amauta/privacidad/anonimizador.py (Presidio + spaCy es_core_news_sm, regex DNI/código estudiante, instituciones protegidas), tests/test_anonimizador.py (18 tests), CLI Typer en __main__.py (nueva, continuar, estado, demo, verificar), tests/test_cli.py (5 tests), test_integracion_completa.py (1 test skip en Windows), 269 tests totales pasan

## Problemas abiertos
- (ninguno)

## Siguiente paso exacto
Fase 8. Prueba real (1 monografía completa con tema real, revisada por Manuel y Claude).