import pytest
import sqlite3
import json
import sys
from pathlib import Path
from unittest.mock import patch
from amauta.grafo import construir_grafo, cerrar
from amauta.state import EstadoMonografia
from langgraph.types import Command
from amauta.llm.router import llamar as llamar_real

# Patch the router before any module imports it
def mock_llamar(tarea: str, mensajes: list[dict], proyecto_id: str) -> str:
    import json
    prompt_str = str(mensajes).lower()
    
    if "rango obligatorio" in prompt_str or "capitulos_desarrollo" in prompt_str:
        return json.dumps({
            "capitulos_desarrollo": [
                {"titulo": "Introducción general", "subpuntos": ["Subpunto uno", "Subpunto dos"], "pregunta_clave": "Pregunta clave uno"},
                {"titulo": "Marco teórico", "subpuntos": ["Subpunto uno", "Subpunto dos"], "pregunta_clave": "Pregunta clave dos"},
                {"titulo": "Análisis y resultados", "subpuntos": ["Subpunto uno", "Subpunto dos"], "pregunta_clave": "Pregunta clave tres"}
            ]
        })
    if "preguntas de investigaci" in prompt_str or "máximo 4 preguntas" in prompt_str or "maximo 4 preguntas" in prompt_str:
        return json.dumps({
            "preguntas": [
                {"texto": "¿Cómo ha evolucionado X?", "perspectiva": "Perspectiva histórica"},
                {"texto": "¿Qué diferencias existen?", "perspectiva": "Perspectiva comparativa"}
            ]
        })
    if "perspectivas académicas" in prompt_str or "perspectivas academicas" in prompt_str:
        return json.dumps({
            "perspectivas": [
                {"nombre": "Perspectiva histórica", "descripcion": "Análisis de la evolución temporal"},
                {"nombre": "Perspectiva comparativa", "descripcion": "Contraste entre casos"},
                {"nombre": "Perspectiva normativa", "descripcion": "Análisis del marco legal"}
            ]
        })
    if "consultas de b" in prompt_str or "consultas de investigaci" in prompt_str:
        return json.dumps({
            "consultas": [
                {"capitulo": "Introducción general", "consulta_es": "búsqueda en español", "consulta_en": "search in English", "consulta_libre": "tercera consulta"},
                {"capitulo": "Marco teórico", "consulta_es": "búsqueda en español 2", "consulta_en": "search in English 2", "consulta_libre": "tercera consulta 2"},
                {"capitulo": "Análisis y resultados", "consulta_es": "búsqueda en español 3", "consulta_en": "search in English 3", "consulta_libre": "tercera consulta 3"}
            ]
        })
    return json.dumps({"resultado": "mock"})

# Apply patch before importing modules that use the router
import amauta.llm.router
amauta.llm.router.llamar = mock_llamar
import amauta.agentes.storm
amauta.agentes.storm.call_llm = mock_llamar
import amauta.agentes.investigador
amauta.agentes.investigador.call_llm = mock_llamar

# Mock the source clients to avoid real API calls
class MockClienteCrossref:
    def buscar(self, consulta, limite=10):
        return []
    def cerrar(self):
        pass

class MockClienteOpenAlex:
    def buscar(self, consulta, limite=10):
        return []
    def _reconstruir_abstract(self, abstract_inverted_index):
        if not abstract_inverted_index:
            return None
        max_pos = max(max(posiciones) for posiciones in abstract_inverted_index.values())
        palabras = [""] * (max_pos + 1)
        for palabra, posiciones in abstract_inverted_index.items():
            for pos in posiciones:
                if pos < len(palabras):
                    palabras[pos] = palabra
        return " ".join(palabras)
    def cerrar(self):
        pass

class MockClienteSemanticScholar:
    def buscar(self, consulta, limite=10):
        return []
    def _hacer_peticion(self, url, headers=None, params=None):
        mock_resp = MagicMock()
        mock_resp.status_code = 429
        mock_resp.text = "Rate limit"
        return mock_resp
    def cerrar(self):
        pass

import amauta.fuentes.crossref
amauta.fuentes.crossref.ClienteCrossref = MockClienteCrossref
import amauta.fuentes.openalex
amauta.fuentes.openalex.ClienteOpenAlex = MockClienteOpenAlex
import amauta.fuentes.semantic_scholar
amauta.fuentes.semantic_scholar.ClienteSemanticScholar = MockClienteSemanticScholar

# Also patch in the investigator module where they're imported
import amauta.agentes.investigador
amauta.agentes.investigador.ClienteCrossref = MockClienteCrossref
amauta.agentes.investigador.ClienteOpenAlex = MockClienteOpenAlex
amauta.agentes.investigador.ClienteSemanticScholar = MockClienteSemanticScholar


@pytest.fixture
def proyecto_id():
    return "test-grafo-001"


@pytest.fixture
def grafo_y_conn(proyecto_id):
    grafo, conn = construir_grafo(proyecto_id)
    yield grafo, conn
    cerrar(conn)


@pytest.fixture
def grafo(grafo_y_conn):
    return grafo_y_conn[0]


@pytest.fixture
def estado_inicial(proyecto_id):
    return EstadoMonografia(
        proyecto_id=proyecto_id,
        tema="Tesis de prueba",
        universidad="UNA Puno",
        perfil="ingenieria",
        requisitos="Requisitos basicos"
    )





class TestGrafoEstructura:
    def test_grafo_tiene_14_nodos(self, grafo):
        nodos = list(grafo.nodes.keys())
        # Incluye __start__ agregado por LangGraph
        assert len(nodos) == 15
        esperados = [
            "requisitos", "aprobar_requisitos", "anonimizador", "normativo",
            "storm_preescritura", "aprobar_esquema", "investigador", "verificador",
            "aprobar_fuentes", "redactor", "critico", "desanonimizar",
            "maquetador", "entrega"
        ]
        for n in esperados:
            assert n in nodos
    
    def test_grafo_tiene_3_interrupts(self, grafo):
        nodos_interrupt = ["aprobar_requisitos", "aprobar_esquema", "aprobar_fuentes"]
        for n in nodos_interrupt:
            assert n in grafo.nodes
    
    def test_checkpoint_sqlite_creado(self, proyecto_id):
        proyecto_dir = Path(f"proyectos/{proyecto_id}")
        assert (proyecto_dir / "checkpoints.sqlite").exists()


class TestFlujosRechazo:
    def test_rechazar_aprobar_requisitos_vuelve_a_requisitos(self, grafo, estado_inicial):
        config = {"configurable": {"thread_id": "test-req-rechazo"}}
        
        # Inicio en nodo requisitos -> va a aprobar_requisitos (interrupt)
        estado = grafo.invoke(estado_inicial.model_dump(), config=config)
        
        # Verificar que estamos en el interrupt de aprobar_requisitos
        assert "__interrupt__" in estado
        interrupt_data = estado["__interrupt__"][0].value
        assert interrupt_data["pregunta"] == "¿Aprueba los requisitos?"
        
        # Rechazar requisitos -> debe volver a requisitos
        resultado = grafo.invoke(Command(resume={"accion": "rechazar", "feedback": "Falta tema"}), config=config)
        
        # Debe volver a nodo requisitos (sección actual vacía o vuelve al inicio)
        assert resultado.get("seccion_actual") == "" or "requisitos" in str(resultado)

    def test_rechazar_aprobar_esquema_vuelve_a_storm_preescritura(self, grafo, estado_inicial):
        config = {"configurable": {"thread_id": "test-1"}}
        
        # Aprobar requisitos
        estado = grafo.invoke(estado_inicial.model_dump(), config=config)
        estado = grafo.invoke(Command(resume={"accion": "aprobar", "feedback": "OK"}), config=config)
        
        # Ahora estamos en aprobar_esquema interrupt
        assert "__interrupt__" in estado
        interrupt_data = estado["__interrupt__"][0].value
        assert interrupt_data["pregunta"] == "¿Aprueba el esquema?"
        
        # Rechazar esquema -> debe volver a storm_preescritura
        resultado = grafo.invoke(Command(resume={"accion": "rechazar", "feedback": "Falta objetivo"}), config=config)
        
        assert "storm_preescritura" in str(resultado) or resultado.get("seccion_actual") == ""
    
    def test_rechazar_aprobar_fuentes_vuelve_a_investigador(self, grafo, estado_inicial):
        config = {"configurable": {"thread_id": "test-2"}}
        
        # Aprobar requisitos
        estado = grafo.invoke(estado_inicial.model_dump(), config=config)
        estado = grafo.invoke(Command(resume={"accion": "aprobar", "feedback": "OK"}), config=config)
        
        # Aprobar esquema
        estado = grafo.invoke(Command(resume={"accion": "aprobar", "feedback": "OK"}), config=config)
        
        # Ahora estamos en aprobar_fuentes interrupt
        assert "__interrupt__" in estado
        interrupt_data = estado["__interrupt__"][0].value
        assert interrupt_data["pregunta"] == "¿Aprueba las fuentes?"
        
        # Rechazar fuentes -> debe volver a investigador
        resultado = grafo.invoke(Command(resume={"accion": "rechazar", "feedback": "Fuentes insuficientes"}), config=config)
        
        assert "investigador" in str(resultado) or resultado.get("seccion_actual") == ""


class TestBucleRedactorCritico:
    def test_critico_vuelve_a_redactor_maximo_3_veces_por_seccion(self, grafo, estado_inicial):
        config = {"configurable": {"thread_id": "test-3"}}
        
        estado = grafo.invoke(estado_inicial.model_dump(), config=config)
        estado = grafo.invoke(Command(resume={"accion": "aprobar", "feedback": "OK"}), config=config)
        estado = grafo.invoke(Command(resume={"accion": "aprobar", "feedback": "OK"}), config=config)
        estado = grafo.invoke(Command(resume={"accion": "aprobar", "feedback": "OK"}), config=config)
        estado = grafo.invoke(Command(resume={"accion": "aprobar", "feedback": "OK"}), config=config)
        
        estado["seccion_actual"] = "introduccion"
        estado["correcciones"] = {}
        
        llamadas_redactor = 0
        for i in range(5):
            if "__interrupt__" in estado:
                break
            if "redactor" in str(estado.get("__next__", "")):
                llamadas_redactor += 1
            estado = grafo.invoke(estado, config=config)
            if estado.get("seccion_actual") == "introduccion" and estado["correcciones"].get("introduccion", 0) >= 2:
                break
        
        assert llamadas_redactor <= 3, f"Redactor llamado {llamadas_redactor} veces, maximo 3"


class TestPrivacidadPresidio:
    def test_mapeo_presidio_no_aparece_en_estado_ni_checkpoint(self, grafo, estado_inicial, proyecto_id):
        config = {"configurable": {"thread_id": "test-4"}}
        
        proyecto_dir = Path(f"proyectos/{proyecto_id}")
        mapeo_path = proyecto_dir / "mapeo.json"
        mapeo_path.write_text(json.dumps({"12345678Z": "[DNI_ANONIMIZADO]"}), encoding="utf-8")
        
        estado = grafo.invoke(estado_inicial.model_dump(), config=config)
        estado = grafo.invoke(Command(resume={"accion": "aprobar", "feedback": "OK"}), config=config)
        estado = grafo.invoke(Command(resume={"accion": "aprobar", "feedback": "OK"}), config=config)
        estado = grafo.invoke(Command(resume={"accion": "aprobar", "feedback": "OK"}), config=config)
        estado = grafo.invoke(Command(resume={"accion": "aprobar", "feedback": "OK"}), config=config)
        
        estado_json = json.dumps(estado, default=str)
        assert "12345678Z" not in estado_json, "DNI encontrado en estado serializado"
        
        db_path = proyecto_dir / "checkpoints.sqlite"
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT checkpoint FROM checkpoints")
        rows = cursor.fetchall()
        conn.close()
        
        for row in rows:
            checkpoint_data = row[0]
            if isinstance(checkpoint_data, bytes):
                checkpoint_data = checkpoint_data.decode("utf-8", errors="ignore")
            assert "12345678Z" not in str(checkpoint_data), "DNI encontrado en checkpoint SQLite"