"""Configuración global de pytest: bloqueo de red y fixtures compartidos."""
import sys
import socket
import pytest
from unittest.mock import patch, MagicMock


# Registrar marca personalizada
def pytest_configure(config):
    config.addinivalue_line("markers", "red: test que requiere conexión de red real")


# ============================================================
# Fixture autouse: bloquea conexiones salientes
# ============================================================
_original_connect = socket.socket.connect

def _blocked_connect(self, address):
    host, port = address[0], address[1]
    # Permitir localhost para servicios locales (sqlite, etc.)
    if host in ("127.0.0.1", "::1", "localhost"):
        return _original_connect(self, address)
    # Permitir si el test tiene la marca @pytest.mark.red
    if getattr(sys, "_pytest_red_allowed", False):
        return _original_connect(self, address)
    raise RuntimeError(
        f"Conexión de red bloqueada en tests: {host}:{port}. "
        "Usa @pytest.mark.red para permitir conexiones reales."
    )

@pytest.fixture(autouse=True)
def _block_network(request):
    """Bloquea todas las conexiones de red salientes por defecto."""
    # Verificar si el test tiene la marca @pytest.mark.red
    if request.node.get_closest_marker("red"):
        sys._pytest_red_allowed = True
    else:
        sys._pytest_red_allowed = False
    
    socket.socket.connect = _blocked_connect
    yield
    socket.socket.connect = _original_connect
    sys._pytest_red_allowed = False


# ============================================================
# Mocks de clientes de fuentes (sin red) - NO autouse, usar explícitamente
# ============================================================
class MockClienteCrossref:
    def __init__(self, *args, **kwargs):
        pass
    def buscar(self, consulta, limite=10):
        return []
    def obtener_metadatos_doi(self, doi):
        return None
    def cerrar(self):
        pass

class MockClienteOpenAlex:
    def __init__(self, *args, **kwargs):
        pass
    def buscar(self, consulta, limite=10):
        return []
    def obtener_metadatos_doi(self, doi):
        return None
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
    def __init__(self, *args, **kwargs):
        pass
    def buscar(self, consulta, limite=10):
        return []
    def obtener_metadatos_doi(self, doi):
        return None
    def _hacer_peticion(self, url, headers=None, params=None):
        mock_resp = MagicMock()
        mock_resp.status_code = 429
        mock_resp.text = "Rate limit"
        return mock_resp
    def cerrar(self):
        pass


@pytest.fixture
def mock_fuentes():
    """Parchea los clientes de fuentes para que no hagan llamadas reales."""
    with patch("amauta.fuentes.crossref.ClienteCrossref", MockClienteCrossref), \
         patch("amauta.fuentes.openalex.ClienteOpenAlex", MockClienteOpenAlex), \
         patch("amauta.fuentes.semantic_scholar.ClienteSemanticScholar", MockClienteSemanticScholar), \
         patch("amauta.agentes.investigador.ClienteCrossref", MockClienteCrossref), \
         patch("amauta.agentes.investigador.ClienteOpenAlex", MockClienteOpenAlex), \
         patch("amauta.agentes.investigador.ClienteSemanticScholar", MockClienteSemanticScholar), \
         patch("amauta.agentes.verificador.ClienteCrossref", MockClienteCrossref), \
         patch("amauta.agentes.verificador.ClienteOpenAlex", MockClienteOpenAlex), \
         patch("amauta.agentes.verificador.ClienteSemanticScholar", MockClienteSemanticScholar):
        yield


# ============================================================
# Fixtures de mocking para tests sin red - NO autouse
# ============================================================
@pytest.fixture
def mock_llm_router():
    """Mock del router LLM para tests sin red."""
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
        if "consulta" in prompt_str and ("tema" in prompt_str or "capítulo" in prompt_str or "capitulo" in prompt_str):
            # Generación de consultas para investigador
            return json.dumps({
                "consultas": [
                    "búsqueda en español",
                    "search in English",
                    "búsqueda en español 2",
                    "search in English 2"
                ]
            })
        # Prompt de puntuación de relevancia (nuevo formato) - detectar por presencia de IDs
        if ("fuentes candidatas" in prompt_str or "fuentas candidatas" in prompt_str or 
            "tema general" in prompt_str or "capítulo" in prompt_str or "capitulo" in prompt_str or
            "puntaje" in prompt_str or "relevancia" in prompt_str or '"id":' in prompt_str or
            "fuente" in prompt_str):
            # Devolver puntuaciones altas para que pasen el filtro
            import re
            # Extraer IDs del prompt (formato: "id": "src_...")
            ids = re.findall(r'"id":\s*"([^"]+)"', prompt_str)
            if ids:
                return json.dumps([{"id": id_, "puntaje": 3} for id_ in ids])
            return json.dumps([{"id": "src_001", "puntaje": 3}])
        if tarea == "critica":
            # El crítico simulado evalúa sin tocar el texto; las capas reales se prueban en test_critico.py
            return json.dumps([])
        if tarea == "redaccion":
            if "claves_a_usar" in prompt_str or "plan de redacci" in prompt_str:
                return json.dumps({"puntos": ["Punto 1", "Punto 2"], "claves_a_usar": []})
            return "Texto de la sección con contenido suficiente para la sección y citas de fuentes verificadas cuando correspondan."
        return json.dumps({"resultado": "mock"})
    
    with patch("amauta.llm.router.llamar", side_effect=mock_llamar):
        with patch("amauta.agentes.storm.call_llm", side_effect=mock_llamar):
            with patch("amauta.agentes.investigador.call_llm", side_effect=mock_llamar):
                with patch("amauta.agentes.redactor.call_llm", side_effect=mock_llamar):
                    with patch("amauta.agentes.critico.call_llm", side_effect=mock_llamar):
                        yield


# ============================================================
# Fixtures de proyecto y estado
# ============================================================
@pytest.fixture
def proyecto_id():
    return "test-grafo-001"


@pytest.fixture
def estado_inicial(proyecto_id):
    from amauta.state import EstadoMonografia
    return EstadoMonografia(
        proyecto_id=proyecto_id,
        tema="Tesis de prueba",
        universidad="UNA Puno",
        perfil="una-puno-base",
        requisitos="Requisitos basicos"
    )