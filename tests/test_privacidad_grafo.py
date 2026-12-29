import json
import shutil
from pathlib import Path

import httpx
import pytest
from langgraph.types import Command

from amauta.grafo import (
    _nodo_anonimizador,
    _nodo_critico,
    _nodo_desanonimizar,
    _nodo_investigador,
    _nodo_normativo,
    _nodo_redactor,
    _nodo_storm_preescritura,
    cerrar,
    construir_grafo,
)
from amauta.privacidad.anonimizador import Anonimizador
from amauta.state import EstadoMonografia, SeccionRedactada


NOMBRE = "Juan Pérez"
DNI = "12345678"


def _respuesta_llm(prompt: str) -> str:
    p = prompt.lower()
    if "perspectivas académicas" in p or "perspectivas academicas" in p:
        return json.dumps({
            "perspectivas": [
                {"nombre": "Perspectiva teórica", "descripcion": "Marco conceptual"},
                {"nombre": "Perspectiva aplicada", "descripcion": "Casos y aplicaciones"},
                {"nombre": "Perspectiva comparativa", "descripcion": "Contraste de enfoques"},
            ]
        }, ensure_ascii=False)
    if "rango obligatorio" in p:
        return json.dumps({
            "capitulos_desarrollo": [
                {"titulo": "Contexto de la lixiviación", "subpuntos": ["Antecedentes", "Proceso"], "pregunta_clave": "¿Cuál es el contexto?"},
                {"titulo": "Factores cinéticos", "subpuntos": ["Temperatura", "Concentración"], "pregunta_clave": "¿Qué factores influyen?"},
                {"titulo": "Modelos de lixiviación", "subpuntos": ["Modelo difusivo", "Modelo químico"], "pregunta_clave": "¿Qué modelos existen?"},
                {"titulo": "Aplicaciones industriales", "subpuntos": ["Minería", "Procesos"], "pregunta_clave": "¿Cómo se aplica?"},
            ]
        }, ensure_ascii=False)
    if "genera preguntas de investigación" in p:
        return json.dumps({
            "preguntas": [
                {"texto": "¿Cómo se aplica el proceso?", "perspectiva": "Perspectiva teórica"},
                {"texto": "¿Qué factores intervienen?", "perspectiva": "Perspectiva aplicada"},
            ]
        }, ensure_ascii=False)
    if "tema general de la monografía" in p:
        return json.dumps({
            "consultas": [
                "lixiviacion cobre oxidado",
                "copper oxide leaching",
                "factores cinetica lixiviacion",
                "leaching kinetic factors",
            ]
        }, ensure_ascii=False)
    if '"id"' in p and "puntaje" in p:
        import re
        ids = re.findall(r'"id":\s*"([^"]+)"', prompt)
        return json.dumps([{"id": i, "puntaje": 3} for i in ids])
    return json.dumps({"resultado": "mock"})


class _RespuestaFalsa:
    status_code = 200

    def __init__(self, contenido: str):
        self._contenido = contenido

    def json(self):
        return {
            "choices": [{"message": {"content": self._contenido}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        }


class TestPrivacidadNodos:
    def test_anonimizador_guarda_tema_y_consigna_con_un_solo_mapeo(self, monkeypatch, tmp_path):
        monkeypatch.chdir(tmp_path)
        estado = EstadoMonografia(
            proyecto_id="proj-anon",
            tema=f"Lixiviación de cobre para {NOMBRE}, DNI {DNI}",
            universidad="UNA Puno",
            perfil="una-puno-base",
            requisitos=f"Consigna para {NOMBRE} con DNI {DNI}.",
        )

        resultado = _nodo_anonimizador(estado)

        assert NOMBRE not in resultado.tema_anonimizado
        assert DNI not in resultado.tema_anonimizado
        assert NOMBRE not in resultado.consigna_anonimizada
        assert DNI not in resultado.consigna_anonimizada
        assert "<PERSON_" in resultado.tema_anonimizado
        assert "<DNI_" in resultado.tema_anonimizado
        assert "<PERSON_" in resultado.consigna_anonimizada
        assert "<DNI_" in resultado.consigna_anonimizada
        assert NOMBRE not in resultado.texto_anonimizado
        assert DNI not in resultado.texto_anonimizado

        mapa = json.loads(Path(resultado.mapeo_presidio_path).read_text(encoding="utf-8"))
        originales = [e["original"] for e in mapa]
        assert originales.count(NOMBRE) == 1
        assert originales.count(DNI) == 1

    def test_desanonimizar_revierte_secciones_y_esquema(self, monkeypatch, tmp_path):
        monkeypatch.chdir(tmp_path)
        anonimizador = Anonimizador("proj-desanon")
        tema_anon, _ = anonimizador.anonimizar(f"Tema de {NOMBRE}")
        texto_anon, _ = anonimizador.anonimizar(f"Texto escrito por {NOMBRE}")
        anonimizador._guardar_mapa()

        estado = EstadoMonografia(
            proyecto_id="proj-desanon",
            tema=f"Tema de {NOMBRE}",
            universidad="UNA Puno",
            perfil="una-puno-base",
            requisitos="Consigna",
            tema_anonimizado=tema_anon,
            consigna_anonimizada="Consigna",
            texto_anonimizado=tema_anon,
            mapeo_presidio_path=str(anonimizador.mapa_path),
            secciones={
                "introduccion": SeccionRedactada(clave="introduccion", contenido=texto_anon)
            },
            esquema={"pregunta": tema_anon},
        )

        resultado = _nodo_desanonimizar(estado)

        assert resultado.secciones["introduccion"].contenido == f"Texto escrito por {NOMBRE}"
        assert resultado.esquema["pregunta"] == f"Tema de {NOMBRE}"

    def test_nodo_normativo_carga_perfil_y_fichas_reales(self):
        estado = EstadoMonografia(
            proyecto_id="proj-norm",
            tema="Tema",
            universidad="UNA Puno",
            perfil="una-puno-base",
            requisitos="Req",
        )

        resultado = _nodo_normativo(estado)

        assert "introduccion" in resultado.fichas_ap7
        assert "capitulo_desarrollo" in resultado.fichas_ap7
        assert resultado.perfil_institucional["universidad"] == "Universidad Nacional del Altiplano de Puno"
        assert resultado.esquema["secciones"] == ["introduccion", "desarrollo", "conclusiones", "referencias"]

    def test_storm_redactor_y_critico_reciben_tema_anonimizado(self, monkeypatch):
        estado = EstadoMonografia(
            proyecto_id="proj-llm",
            tema=f"Tema de {NOMBRE}",
            universidad="UNA Puno",
            perfil="una-puno-base",
            requisitos=f"Consigna de {NOMBRE}",
        tema_anonimizado="<PERSON_1> tema",
        consigna_anonimizada="<PERSON_1> consigna",
        texto_anonimizado="<PERSON_1> tema",
        fichas_ap7={
            "introduccion": {
                "proposito": "Introducción",
                "debe_llevar": [], "no_debe_llevar": [],
                "extension": {"min": 1, "max": 2, "unidad": "paginas"},
                "errores_comunes": [], "criterios": []
            },
            "conclusiones": {
                "proposito": "Conclusiones",
                "debe_llevar": [], "no_debe_llevar": [],
                "extension": {"min": 1, "max": 2, "unidad": "paginas"},
                "errores_comunes": [], "criterios": []
            },
        },
        perfil_institucional={
            "secciones": [
                {"nombre": "introduccion", "titulo": "Introducción", "ficha_requerida": "introduccion"},
                {"nombre": "conclusiones", "titulo": "Conclusiones", "ficha_requerida": "conclusiones"},
            ]
        },
        esquema={"capitulos_desarrollo": []},
        )
        capturado = {}

        def storm_falso(estado_llm):
            capturado["storm"] = estado_llm.tema
            return {"perspectivas": [], "preguntas": [], "esquema": {"capitulos_desarrollo": []}}

        def redactor_falso(estado_llm):
            capturado["redactor"] = estado_llm.tema
            return {"secciones": {}}

        def critico_falso(estado_llm):
            capturado["critico"] = estado_llm.tema
            return {"secciones": {}, "informes_critico": {}, "necesitan_reescritura": {}, "correcciones": {}}

        monkeypatch.setattr("amauta.grafo.ejecutar_storm", storm_falso)
        monkeypatch.setattr("amauta.grafo.nodo_redactor_real", redactor_falso)
        monkeypatch.setattr("amauta.grafo.nodo_critico_real", critico_falso)

        _nodo_storm_preescritura(estado)
        _nodo_redactor(estado)
        _nodo_critico(estado)

        assert capturado["storm"] == "<PERSON_1> tema"
        assert capturado["redactor"] == "<PERSON_1> tema"
        assert capturado["critico"] == "<PERSON_1> tema"

    def test_nodo_investigador_propaga_contadores_y_cobertura_baja(self, monkeypatch):
        estado = EstadoMonografia(
            proyecto_id="proj-inv",
            tema=f"Tema de {NOMBRE}",
            universidad="UNA Puno",
            perfil="una-puno-base",
            requisitos="Req",
            tema_anonimizado="<PERSON_1> tema",
            consigna_anonimizada="consigna",
            texto_anonimizado="<PERSON_1> tema",
            api_calls_usadas={"busqueda": 4, "verificacion": 2},
        )

        def investigador_falso(estado_llm):
            assert estado_llm.tema == "<PERSON_1> tema"
            assert estado_llm.requisitos == "consigna"
            return {
                "fuentes_candidatas": [],
                "fuentes_por_capitulo": {},
                "api_calls_usadas": {"busqueda": 9, "verificacion": 2},
                "tope_alcanzado": False,
                "capitulos_cobertura_baja": ["Capítulo 1"],
            }

        monkeypatch.setattr("amauta.grafo.ejecutar_investigador", investigador_falso)

        resultado = _nodo_investigador(estado)

        assert resultado.api_calls_usadas == {"busqueda": 9, "verificacion": 2}
        assert resultado.capitulos_cobertura_baja == ["Capítulo 1"]


class TestFugaEndToEnd:
    def test_ningun_cuerpo_llm_contiene_nombre_ni_dni(self, monkeypatch, mock_fuentes):
        proyecto_id = "test-fuga-llm-001"
        proyecto_dir = Path("proyectos") / proyecto_id
        shutil.rmtree(proyecto_dir, ignore_errors=True)
        monkeypatch.setenv("NVIDIA_API_KEY", "dummy-test-key")

        cuerpos = []

        def fake_post(self, url, **kwargs):
            payload = kwargs.get("json")
            cuerpos.append(json.dumps(payload, ensure_ascii=False))
            prompt = payload["messages"][0]["content"]
            return _RespuestaFalsa(_respuesta_llm(prompt))

        monkeypatch.setattr(httpx.Client, "post", fake_post)

        estado_inicial = EstadoMonografia(
            proyecto_id=proyecto_id,
            tema=f"Lixiviación de cobre para {NOMBRE}, DNI {DNI}",
            universidad="Universidad Nacional del Altiplano de Puno",
            perfil="una-puno-base",
            requisitos=f"Consigna: elaborar monografía para {NOMBRE} con DNI {DNI}.",
        )

        grafo, conn = construir_grafo(proyecto_id)
        config = {"configurable": {"thread_id": proyecto_id}}
        try:
            estado = grafo.invoke(estado_inicial.model_dump(), config=config)
            assert "__interrupt__" in estado

            estado = grafo.invoke(
                Command(resume={"accion": "aprobar", "feedback": f"Aprobado para {NOMBRE}, DNI {DNI}"}),
                config=config,
            )
            assert "__interrupt__" in estado
            assert estado["__interrupt__"][0].value["pregunta"] == "¿Aprueba el esquema?"

            assert NOMBRE not in estado["tema_anonimizado"]
            assert DNI not in estado["tema_anonimizado"]
            assert NOMBRE not in estado["consigna_anonimizada"]
            assert DNI not in estado["consigna_anonimizada"]
            assert NOMBRE not in estado["texto_anonimizado"]
            assert DNI not in estado["texto_anonimizado"]
            assert NOMBRE not in estado.get("feedback_requisitos", "")
            assert DNI not in estado.get("feedback_requisitos", "")

            mapa_path = proyecto_dir / "mapeo_anonimizado.json"
            assert mapa_path.exists()
            mapa = json.loads(mapa_path.read_text(encoding="utf-8"))
            originales = [e["original"] for e in mapa]
            assert NOMBRE in originales
            assert DNI in originales

            estado = grafo.invoke(
                Command(resume={"accion": "rechazar", "feedback": f"{NOMBRE} DNI {DNI}: ampliar el enfoque"}),
                config=config,
            )
            assert "__interrupt__" in estado
            assert NOMBRE not in estado.get("feedback_esquema", "")
            assert DNI not in estado.get("feedback_esquema", "")

            estado = grafo.invoke(
                Command(resume={"accion": "aprobar", "feedback": f"Aprobado para {NOMBRE}, DNI {DNI}"}),
                config=config,
            )
            assert "__interrupt__" in estado
            assert estado["__interrupt__"][0].value["pregunta"] == "¿Aprueba las fuentes?"
            assert "api_calls_usadas" in estado
            assert "capitulos_cobertura_baja" in estado

            estado = grafo.invoke(
                Command(resume={"accion": "rechazar", "feedback": f"Fuentes de {NOMBRE} DNI {DNI} insuficientes"}),
                config=config,
            )
            assert "__interrupt__" in estado
            assert NOMBRE not in estado.get("feedback_fuentes", "")
            assert DNI not in estado.get("feedback_fuentes", "")
            assert estado.get("feedback_fuentes", "") != ""

            assert cuerpos, "Debe haberse llamado al LLM al menos una vez"
            for cuerpo in cuerpos:
                assert NOMBRE not in cuerpo
                assert DNI not in cuerpo
        finally:
            cerrar(conn)
            shutil.rmtree(proyecto_dir, ignore_errors=True)
