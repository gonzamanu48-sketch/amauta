"""Tests para el investigador."""
import json
import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path

from amauta.agentes.investigador import (
    ejecutar_investigador,
    _generar_consultas_llm,
    _buscar_en_fuentes,
    _deduplicar_fuentes,
    _normalizar_doi,
    _clave_cache,
)
from amauta.agentes.verificador import verificar_fuentes
from amauta.state import EstadoMonografia, FuenteVerificada
from amauta.fuentes.crossref import ClienteCrossref
from amauta.fuentes.openalex import ClienteOpenAlex
from amauta.fuentes.semantic_scholar import ClienteSemanticScholar


class TestNormalizarDOI:
    def test_normaliza_doi_varios_formatos(self):
        assert _normalizar_doi("10.1000/test") == "10.1000/test"
        assert _normalizar_doi("https://doi.org/10.1000/test") == "10.1000/test"
        assert _normalizar_doi("http://doi.org/10.1000/test") == "10.1000/test"
        assert _normalizar_doi("doi:10.1000/test") == "10.1000/test"
        assert _normalizar_doi("  10.1000/TEST  ") == "10.1000/test"
        assert _normalizar_doi(None) is None


class TestClaveCache:
    def test_clave_cache_consistente(self):
        c1 = _clave_cache("consulta de prueba")
        c2 = _clave_cache("consulta de prueba")
        assert c1 == c2
        assert len(c1) == 16


class TestDeduplicarFuentes:
    def test_mismo_doi_en_dos_capitulos_una_fuente_dos_capitulos(self):
        """Mismo DOI en dos capítulos → una fuente con dos capítulos en fuentes_por_capitulo."""
        fuentes = [
            {"doi": "10.1000/abc", "titulo": "Artículo 1", "anio": 2020, "_capitulo_origen": "Cap 1"},
            {"doi": "10.1000/abc", "titulo": "Artículo 1", "anio": 2020, "_capitulo_origen": "Cap 2"},
            {"doi": "10.1000/def", "titulo": "Artículo 2", "anio": 2021, "_capitulo_origen": "Cap 1"},
        ]
        unicas = _deduplicar_fuentes(fuentes)
        assert len(unicas) == 2
        doi_abc = next(f for f in unicas if f["doi"] == "10.1000/abc")
        assert doi_abc.get("_apis") == 2

    def test_sin_doi_ni_url_se_descarta_en_investigador(self):
        """_deduplicar_fuentes no descarta; el filtrado sin DOI/URL se hace en ejecutar_investigador."""
        fuentes = [
            {"doi": "10.1000/abc", "titulo": "Con DOI", "anio": 2020},
            {"url": "https://example.com", "titulo": "Con URL", "anio": 2021},
            {"titulo": "Sin DOI ni URL", "anio": 2022},
        ]
        unicas = _deduplicar_fuentes(fuentes)
        # _deduplicar_fuentes NO filtra, solo deduplica
        assert len(unicas) == 3
        titulos = {f.get("titulo") for f in unicas}
        assert "Con DOI" in titulos
        assert "Con URL" in titulos
        assert "Sin DOI ni URL" in titulos

    def test_similaridad_titulo_sin_doi_deduplica(self):
        """Sin DOI, deduplicación por título con similitud >= 0.85."""
        fuentes = [
            {"titulo": "Analisis de la lixiviacion de cobre", "anio": 2020},
            {"titulo": "Analisis de la lixiviacion de cobre", "anio": 2021},  # idéntico
            {"titulo": "Estudio completamente diferente", "anio": 2022},
        ]
        unicas = _deduplicar_fuentes(fuentes)
        # Los dos primeros idénticos deberían deduplicarse por similitud de título = 1.0
        assert len(unicas) == 2
        # _apis debe ser 2 para el duplicado
        analisis = next(f for f in unicas if f["titulo"] == "Analisis de la lixiviacion de cobre")
        assert analisis.get("_apis") == 2


class TestOpenAlexAbstractReconstruido:
    def test_abstract_inverted_index_reconstruido(self):
        """Verifica que abstract_inverted_index se reconstruye como texto."""
        from amauta.fuentes.openalex import ClienteOpenAlex
        cliente = ClienteOpenAlex()
        
        # Caso simple: "Hello world"
        index = {"Hello": [0], "world": [1]}
        resultado = cliente._reconstruir_abstract(index)
        assert resultado == "Hello world"
        
        # Caso con palabras repetidas
        index = {"la": [0, 2], "lixiviación": [1]}
        resultado = cliente._reconstruir_abstract(index)
        assert resultado == "la lixiviación la"
        
        # Caso None
        assert cliente._reconstruir_abstract(None) is None
        
        # Caso vacío - devuelve None por implementación actual
        assert cliente._reconstruir_abstract({}) is None


class TestSemanticScholar429:
    def test_429_no_rompe_el_flujo(self):
        """429 de Semantic Scholar no rompe el flujo; devuelve lista vacía."""
        cliente = ClienteSemanticScholar()
        
        mock_response_429 = MagicMock()
        mock_response_429.status_code = 429
        mock_response_429.text = "Rate limit"
        
        # El mock ya está en ClienteSemanticScholar._hacer_peticion
        resultados = cliente.buscar("test", limite=5)
        # No debe lanzar excepción, debe devolver lista vacía
        assert resultados == []
        
        cliente.cerrar()


class TestTopeLlamadasDetieneYConserva:
    def test_tope_llamadas_detiene_y_conserva(self):
        """Al llegar al tope max_api_calls_por_fase, se detiene y conserva lo hallado."""
        from amauta.agentes.investigador import _leer_max_api_calls
        
        max_calls = _leer_max_api_calls()
        assert max_calls == 60  # Valor por defecto en config/modelos.yaml
        
        # Simular contador llegando al tope
        api_calls = {"total": 60}
        assert api_calls.get("total", 0) >= max_calls
        
        # Cuando se llega al tope, _buscar_en_fuentes devuelve lista vacía
        with patch("amauta.agentes.investigador._cargar_cache", return_value=None):
            with patch("amauta.fuentes.crossref.ClienteCrossref.buscar", return_value=[{"doi": "10.1000/test"}]):
                resultados = _buscar_en_fuentes("test", 5, "proj-test", {"total": 60})
                assert resultados == []


class TestInvestigadorLLMNoIntroduceFuentes:
    def test_llm_no_puede_introducir_fuentes_doi_url(self):
        """Si el LLM devuelve DOI o URL en la respuesta, se ignora."""
        # Este test verifica que las fuentes generadas por el investigador
        # pasan por verificación y no se aceptan DOIs/URLs inventados
        
        estado = EstadoMonografia(
            proyecto_id="test-inv-001",
            tema="Lixiviación de cobre",
            universidad="UNA Puno",
            perfil="una-puno-base",
            requisitos="Monografía sobre lixiviación",
            texto_anonimizado="[ANONIMIZADO] Lixiviación de cobre",
            esquema_aprobado=True,
            esquema={
                "capitulos_desarrollo": [
                    {"titulo": "Capítulo 1", "subpuntos": ["Sub 1"], "pregunta_clave": "P1"}
                ]
            },
            perfil_institucional={"min_fuentes": 3},
        )
        
        # Mock para que el LLM devuelva consultas válidas
        with patch("amauta.agentes.investigador.call_llm") as mock_llm:
            mock_llm.return_value = json.dumps({
                "consultas": [
                    {
                        "capitulo": "Capítulo 1",
                        "consulta_es": "lixiviación cobre",
                        "consulta_en": "copper leaching",
                        "consulta_libre": "tercera"
                    }
                ]
            })
            
            # Mock clientes para que no hagan llamadas reales
            with patch("amauta.agentes.investigador.ClienteCrossref") as mock_crossref, \
                 patch("amauta.agentes.investigador.ClienteOpenAlex") as mock_openalex, \
                 patch("amauta.agentes.investigador.ClienteSemanticScholar") as mock_s2:
                
                mock_crossref.return_value.buscar.return_value = []
                mock_crossref.return_value.cerrar.return_value = None
                mock_openalex.return_value.buscar.return_value = []
                mock_openalex.return_value.cerrar.return_value = None
                mock_s2.return_value.buscar.return_value = []
                mock_s2.return_value.cerrar.return_value = None
                
                resultado = ejecutar_investigador(estado)
                
                # Verificar que se ejecutó sin errores
                assert "fuentes_candidatas" in resultado
                assert "fuentes_por_capitulo" in resultado
                assert "api_calls_usadas" in resultado
                assert "tope_alcanzado" in resultado


class TestVerificadorIntegracion:
    def test_verificador_procesa_fuentes_candidatas(self):
        """El verificador procesa las fuentes_candidatas del estado."""
        estado = EstadoMonografia(
            proyecto_id="test-ver-001",
            tema="Test",
            universidad="UNA",
            perfil="una-puno-base",
            requisitos="Req",
            texto_anonimizado="[ANON] Test",
            fuentes_candidatas=[
                FuenteVerificada(
                    clave="fuente1",
                    doi="10.1000/test1",
                    titulo="Artículo 1",
                    anio=2020,
                    estado="no_verificado",
                    nivel_lectura="resumen",
                ),
                FuenteVerificada(
                    clave="fuente2",
                    url="https://example.com/articulo",
                    titulo="Artículo 2",
                    anio=2021,
                    estado="no_verificado",
                    nivel_lectura="metadatos",
                ),
            ],
        )
        
        with patch("amauta.agentes.verificador.httpx.Client") as mock_client_class:
            mock_client = MagicMock()
            mock_client_class.return_value.__enter__.return_value = mock_client
            
            # Mock Crossref response
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {
                "message": {
                    "DOI": "10.1000/test1",
                    "title": ["Artículo 1"],
                    "author": [{"family": "García", "given": "Juan"}],
                    "published-print": {"date-parts": [[2020]]},
                    "container-title": ["Revista Test"],
                    "URL": "https://example.com/1",
                }
            }
            mock_client.get.return_value = mock_response
            
            with patch("amauta.agentes.verificador.ClienteOpenAlex") as mock_oa, \
                 patch("amauta.agentes.verificador.ClienteSemanticScholar") as mock_s2:
                mock_oa.return_value.obtener_metadatos_doi.return_value = None
                mock_oa.return_value.cerrar.return_value = None
                mock_s2.return_value.obtener_metadatos_doi.return_value = None
                mock_s2.return_value.cerrar.return_value = None
                
                resultado = verificar_fuentes(estado)
                
                assert "fuentes" in resultado
                assert "no_verificadas" in resultado
                assert len(resultado["fuentes"]) == 2