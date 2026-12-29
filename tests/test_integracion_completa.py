"""End-to-end real: solo se simulan LLM y HTTP; el resto del pipeline es real."""
import json
import re
import shutil
import urllib.parse
import uuid
from pathlib import Path

import httpx
import pytest
from docx import Document
from langgraph.types import Command

from amauta.agentes.citas import contar_palabras, extraer_claves
from amauta.grafo import cerrar, construir_grafo
from amauta.state import EstadoMonografia


NOMBRE = "Juan Pérez"
DNI = "12345678"
DOCENTE = "Dra. Rosa Quispe"
CURSO = "Metodología de la Investigación"
FECHA = "2026-12-15"
TEMA = f"Lixiviación de cobre en minerales oxidados para {NOMBRE}, DNI {DNI}"

FUENTES = [
    {
        "doi": "10.1000/leach2020",
        "titulo": "Cinética de lixiviación de cobre en minerales oxidados",
        "autores": [{"family": "García", "given": "Juan"}],
        "anio": 2020,
        "revista": "Hydrometallurgy",
    },
    {
        "doi": "10.1000/leach2021",
        "titulo": "Modelos cinéticos de lixiviación ácida de cobre",
        "autores": [{"family": "López", "given": "María"}],
        "anio": 2021,
        "revista": "Minerals Engineering",
    },
    {
        "doi": "10.1000/leach2022",
        "titulo": "Factores térmicos en la extracción de cobre por lixiviación",
        "autores": [{"family": "Smith", "given": "John"}],
        "anio": 2022,
        "revista": "Hydrometallurgy",
    },
]

CLAVES = [f"doi:{f['doi']}" for f in FUENTES]
POR_DOI = {f["doi"]: f for f in FUENTES}


class _RespuestaFalsa:
    def __init__(self, data=None, status_code=200, contenido=None):
        self.status_code = status_code
        self._data = data
        self.text = contenido if contenido is not None else json.dumps(data or {}, ensure_ascii=False)
        self.content = self.text.encode("utf-8")
        self.headers = {"content-type": "application/json"}

    def json(self):
        return self._data


def _item_crossref(fuente):
    return {
        "DOI": fuente["doi"],
        "title": [fuente["titulo"]],
        "author": fuente["autores"],
        "published-print": {"date-parts": [[fuente["anio"]]]},
        "container-title": [fuente["revista"]],
        "URL": f"https://doi.org/{fuente['doi']}",
    }


def _obra_openalex(fuente):
    return {
        "doi": f"https://doi.org/{fuente['doi']}",
        "title": fuente["titulo"],
        "authorships": [
            {"author": {"display_name": f"{a['given']} {a['family']}"}}
            for a in fuente["autores"]
        ],
        "publication_year": fuente["anio"],
        "primary_location": {"source": {"display_name": fuente["revista"]}},
        "open_access": {"oa_url": f"https://doi.org/{fuente['doi']}"},
    }


def _paper_s2(fuente):
    return {
        "title": fuente["titulo"],
        "authors": [{"name": f"{a['given']} {a['family']}"} for a in fuente["autores"]],
        "year": fuente["anio"],
        "venue": fuente["revista"],
        "externalIds": {"DOI": fuente["doi"]},
        "url": f"https://doi.org/{fuente['doi']}",
    }


def _get_falso(self, url, headers=None, params=None, **kwargs):
    parsed = urllib.parse.urlparse(url)
    host = parsed.netloc
    path = parsed.path

    if host == "api.crossref.org":
        if path == "/works":
            return _RespuestaFalsa({"message": {"items": [_item_crossref(f) for f in FUENTES]}})
        if path.startswith("/works/"):
            doi = urllib.parse.unquote(path[len("/works/"):]).lower()
            fuente = POR_DOI.get(doi)
            if not fuente:
                return _RespuestaFalsa(status_code=404, contenido="{}")
            return _RespuestaFalsa({"message": _item_crossref(fuente)})

    if host == "api.openalex.org":
        if path == "/works":
            return _RespuestaFalsa({"results": []})
        if path.startswith("/works/doi:"):
            doi = urllib.parse.unquote(path.split("/works/doi:", 1)[1]).lower()
            fuente = POR_DOI.get(doi)
            if not fuente:
                return _RespuestaFalsa(status_code=404, contenido="{}")
            return _RespuestaFalsa(_obra_openalex(fuente))

    if host == "api.semanticscholar.org":
        if path.endswith("/paper/search"):
            return _RespuestaFalsa({"data": []})
        if "/paper/DOI:" in path:
            doi = urllib.parse.unquote(path.split("/paper/DOI:", 1)[1]).lower()
            fuente = POR_DOI.get(doi)
            if not fuente:
                return _RespuestaFalsa(status_code=404, contenido="{}")
            return _RespuestaFalsa(_paper_s2(fuente))

    raise AssertionError(f"URL HTTP inesperada en el E2E: {url}")


_ORACIONES = [
    "El análisis de los procesos hidrometalúrgicos exige examinar de manera sistemática las variables que intervienen en la disolución de los minerales oxidados.",
    "La revisión de la literatura permite identificar coincidencias y diferencias entre los enfoques teóricos disponibles para interpretar el fenómeno.",
    "La temperatura modifica la velocidad de las reacciones químicas y la difusión de las especies disueltas en la interfaz sólido líquido.",
    "La concentración del reactivo influye en el gradiente químico que impulsa la transferencia de masa hacia la superficie del mineral.",
    "El tamaño de partícula condiciona el área disponible para el contacto entre la fase sólida y la solución lixiviante.",
    "Los modelos de núcleo decreciente describen la progresión de la reacción desde la capa externa hacia el interior de la partícula.",
    "La difusión a través de la capa de productos controla la velocidad cuando la resistencia externa resulta despreciable.",
    "La comparación entre distintos estudios exige considerar las condiciones experimentales y los criterios utilizados para medir la extracción.",
    "La consistencia entre los resultados reportados permite construir una interpretación integrada de los factores que regulan el proceso.",
    "Los hallazgos revisados sirven de base para plantear nuevas preguntas y para orientar la discusión de los resultados.",
    "La selección de las condiciones de operación requiere relacionar el comportamiento cinético con la viabilidad técnica del proceso.",
    "El análisis crítico de las fuentes permite reconocer los alcances y las limitaciones de cada propuesta metodológica.",
]


def _texto_seccion(prompt):
    p = prompt.lower()
    if "sintetizar lo que mostr" in p:
        tipo = "conclusiones"
        n_parrafos = 3
    elif "presentar el tema, delimitar" in p:
        tipo = "introduccion"
        n_parrafos = 3
    else:
        tipo = "capitulo"
        n_parrafos = 6

    match = re.search(r"Tema de la monografía\*\*:\s*([^\n]+)", prompt)
    tema = match.group(1).strip() if match else TEMA

    parrafos = []
    for i in range(n_parrafos):
        frases = []
        if i == 0 and tipo == "introduccion":
            frases.append(
                f"La presente monografía analiza el tema {tema} y sus implicancias para la formación profesional."
            )
        for j in range(6):
            frases.append(_ORACIONES[(i * 6 + j) % len(_ORACIONES)])
        clave = CLAVES[i % len(CLAVES)]
        parrafos.append(" ".join(frases) + f" [@{clave}]")
    return "\n\n".join(parrafos)


def _respuesta_llm(prompt):
    p = prompt.lower()

    if "perspectivas académicas" in p or "perspectivas academicas" in p:
        return json.dumps({
            "perspectivas": [
                {"nombre": "Perspectiva cinética", "descripcion": "Estudio de la velocidad de reacción"},
                {"nombre": "Perspectiva difusional", "descripcion": "Análisis de la transferencia de masa"},
                {"nombre": "Perspectiva aplicada", "descripcion": "Relación con la operación industrial"},
            ]
        }, ensure_ascii=False)

    if "rango obligatorio" in p:
        return json.dumps({
            "capitulos_desarrollo": [
                {
                    "titulo": "Fundamentos de la lixiviación oxidada",
                    "subpuntos": ["Disolución de minerales", "Interfaz sólido líquido"],
                    "pregunta_clave": "¿Cuáles son los fundamentos del proceso?",
                },
                {
                    "titulo": "Factores que regulan la cinética",
                    "subpuntos": ["Temperatura", "Concentración del reactivo"],
                    "pregunta_clave": "¿Qué factores regulan la velocidad?",
                },
            ]
        }, ensure_ascii=False)

    if "preguntas de investigación" in p or "preguntas de investigaci" in p:
        return json.dumps({
            "preguntas": [
                {"texto": "¿Cuáles son los fundamentos del proceso?", "perspectiva": "Perspectiva cinética"},
                {"texto": "¿Qué factores regulan la velocidad?", "perspectiva": "Perspectiva difusional"},
            ]
        }, ensure_ascii=False)

    if "título del capítulo" in p and "consultas" in p:
        return json.dumps({
            "consultas": [
                "lixiviacion cobre temperatura",
                "copper leaching temperature",
                "cinetica lixiviacion acida",
                "acid leaching kinetics",
            ]
        }, ensure_ascii=False)

    if "evaluador de relevancia" in p and '"id"' in p:
        ids = re.findall(r'"id":\s*"([^"]+)"', prompt)
        return json.dumps([{"id": i, "puntaje": 3} for i in ids], ensure_ascii=False)

    if "plan de redacci" in p or "claves_a_usar" in p:
        return json.dumps({
            "puntos": [
                "Presentar el proceso y sus fundamentos",
                "Analizar los factores que regulan la velocidad",
                "Integrar los hallazgos de las fuentes verificadas",
            ],
            "claves_a_usar": CLAVES,
        }, ensure_ascii=False)

    if "redactar una sección" in p or "redacta solo el texto" in p:
        return _texto_seccion(prompt)

    if "evaluar el texto" in p or "evalúa cada criterio" in p:
        return json.dumps([
            {"criterio_id": str(i), "cumple": True, "falla": "", "regla": "APA 7", "correccion": ""}
            for i in range(1, 6)
        ], ensure_ascii=False)

    raise AssertionError(f"Prompt LLM no reconocido en el E2E: {prompt[:160]}")


@pytest.mark.usefixtures("_block_network")
def test_pipeline_completo_real_solo_llm_y_http_simulados(monkeypatch):
    proyecto_id = f"test-e2e-tanda-d-{uuid.uuid4().hex[:8]}"
    proyecto_dir = Path("proyectos") / proyecto_id
    shutil.rmtree(proyecto_dir, ignore_errors=True)

    monkeypatch.setenv("NVIDIA_API_KEY", "test-nvidia")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    prompts_llm = []

    def post_falso(self, url, **kwargs):
        payload = kwargs.get("json") or {}
        mensajes = payload.get("messages") or []
        prompt = "\n".join(m.get("content", "") for m in mensajes)
        prompts_llm.append(prompt)
        return _RespuestaFalsa({
            "choices": [{"message": {"content": _respuesta_llm(prompt)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
        })

    monkeypatch.setattr(httpx.Client, "post", post_falso)
    monkeypatch.setattr(httpx.Client, "get", _get_falso)

    estado_inicial = EstadoMonografia(
        proyecto_id=proyecto_id,
        tema=TEMA,
        universidad="Universidad Nacional del Altiplano de Puno",
        perfil="una-puno-base",
        requisitos=f"Elaborar una monografía sobre lixiviación de cobre para {NOMBRE}, DNI {DNI}.",
        permite_ia="si",
    )

    proyecto_dir.mkdir(parents=True, exist_ok=True)
    (proyecto_dir / "requisitos.json").write_text(json.dumps({
        "autor": NOMBRE,
        "curso": CURSO,
        "docente": DOCENTE,
        "fecha_entrega": FECHA,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    grafo, conn = construir_grafo(proyecto_id)
    config = {"configurable": {"thread_id": proyecto_id}}
    try:
        estado = grafo.invoke(estado_inicial.model_dump(), config=config)
        pausas = []
        assert "__interrupt__" in estado
        pausas.append(estado["__interrupt__"][0].value["pregunta"])

        estado = grafo.invoke(Command(resume={"accion": "aprobar", "feedback": "OK"}), config=config)
        assert "__interrupt__" in estado
        pausas.append(estado["__interrupt__"][0].value["pregunta"])
        assert NOMBRE not in estado["tema_anonimizado"]
        assert DNI not in estado["tema_anonimizado"]
        assert "<PERSON_1>" in estado["tema_anonimizado"]
        assert "<DNI_1>" in estado["tema_anonimizado"]

        estado = grafo.invoke(Command(resume={"accion": "aprobar", "feedback": "OK"}), config=config)
        assert "__interrupt__" in estado
        pausas.append(estado["__interrupt__"][0].value["pregunta"])
        assert len(estado["esquema"]["capitulos_desarrollo"]) == 2
        assert estado["fuentes"]
        assert all(f["estado"] == "verificada" for f in estado["fuentes"].values())
        assert len(estado["fuentes"]) == 3

        estado = grafo.invoke(Command(resume={"accion": "aprobar", "feedback": "OK"}), config=config)
        assert "__interrupt__" not in estado

        assert pausas == [
            "¿Aprueba los requisitos?",
            "¿Aprueba el esquema?",
            "¿Aprueba las fuentes?",
        ]

        estado_final = EstadoMonografia(**grafo.get_state(config).values)
        assert len(estado_final.esquema["capitulos_desarrollo"]) == 2
        assert len(estado_final.orden_secciones) == 4

        assert prompts_llm
        for prompt in prompts_llm:
            assert NOMBRE not in prompt
            assert DNI not in prompt
            assert DOCENTE not in prompt

        assert estado_final.bib_path and Path(estado_final.bib_path).exists()
        assert estado_final.ris_path and Path(estado_final.ris_path).exists()
        assert estado_final.informe_path and Path(estado_final.informe_path).exists()
        assert estado_final.docx_path and Path(estado_final.docx_path).exists()
        assert estado_final.pdf_path and Path(estado_final.pdf_path).exists()
        assert Path(estado_final.docx_path).parent.name == "entrega"

        bib_text = Path(estado_final.bib_path).read_text(encoding="utf-8")
        claves_bib = set(re.findall(r"@\w+\{([^,]+),", bib_text))
        assert set(CLAVES) <= claves_bib

        claves_citadas = set()
        secciones_capitulo = [
            s for sid, s in estado_final.secciones.items() if sid.startswith("capitulo_")
        ]
        assert len(secciones_capitulo) == 2
        for seccion in estado_final.secciones.values():
            assert "<" not in seccion.contenido or not re.search(r"<[A-Z][A-Z0-9_]*_\d+>", seccion.contenido)
            assert "SIN FUENTES VERIFICADAS" not in seccion.contenido.upper()
            assert seccion.aprobada is True
            claves_citadas |= extraer_claves(seccion.contenido)
        assert claves_citadas
        for seccion in secciones_capitulo:
            assert extraer_claves(seccion.contenido), "Capítulo redactado sin citas"
            assert 600 <= contar_palabras(seccion.contenido) <= 1200
            assert "SIN FUENTES VERIFICADAS" not in seccion.contenido.upper()
        for clave in claves_citadas:
            assert clave in claves_bib, f"{clave} citada pero ausente del .bib"
            assert clave in estado_final.fuentes, f"{clave} citada pero ausente de fuentes"
            assert estado_final.fuentes[clave].estado == "verificada"

        seccion_intro = estado_final.secciones["introduccion"].contenido
        assert NOMBRE in seccion_intro
        assert DNI in seccion_intro
        for seccion in estado_final.secciones.values():
            assert not re.search(r"<[A-Z][A-Z0-9_]*_\d+>", seccion.contenido)

        doc = Document(estado_final.docx_path)
        texto_docx = "\n".join(p.text for p in doc.paragraphs)
        assert "Universidad Nacional del Altiplano de Puno" in texto_docx
        assert "Facultad de Ingeniería de Minas" in texto_docx
        assert NOMBRE in texto_docx
        assert CURSO in texto_docx
        assert DOCENTE in texto_docx
        assert FECHA in texto_docx
        assert DNI in texto_docx
        assert not re.search(r"<[A-Z][A-Z0-9_]*_\d+>", texto_docx)

        assert "Introducción" in texto_docx
        assert "Conclusiones" in texto_docx
        assert "Referencias" in texto_docx
        for capitulo in estado_final.esquema["capitulos_desarrollo"]:
            assert capitulo["titulo"] in texto_docx
        for fuente in FUENTES:
            assert fuente["titulo"] in texto_docx

        with open(estado_final.pdf_path, "rb") as f:
            assert f.read(4) == b"%PDF"

        informe = Path(estado_final.informe_path).read_text(encoding="utf-8")
        assert "Informe" in informe
        assert "Todas las fuentes fueron verificadas" in informe
    finally:
        cerrar(conn)
        shutil.rmtree(proyecto_dir, ignore_errors=True)
