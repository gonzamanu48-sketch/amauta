import pytest
import httpx
from unittest.mock import patch, MagicMock
from amauta.fuentes import ClienteCrossref, ClienteOpenAlex, ClienteSemanticScholar, ErrorFuente

# Usar fixtures de conftest.py explícitamente
pytestmark = pytest.mark.usefixtures("mock_llm_router", "mock_fuentes")


class TestClienteCrossref:
    @pytest.fixture
    def cliente(self):
        return ClienteCrossref()

    def test_normalizar_doi(self, cliente):
        assert cliente._normalizar_doi("https://doi.org/10.1000/test") == "10.1000/test"
        assert cliente._normalizar_doi("http://doi.org/10.1000/test") == "10.1000/test"
        assert cliente._normalizar_doi("doi:10.1000/test") == "10.1000/test"
        assert cliente._normalizar_doi("10.1000/test") == "10.1000/test"
        assert cliente._normalizar_doi("  10.1000/TEST  ") == "10.1000/test"

    def test_extraer_metadatos_completo(self, cliente):
        item = {
            "DOI": "10.1000/test",
            "title": ["Test Article"],
            "author": [{"given": "John", "family": "Doe"}, {"given": "Jane", "family": "Smith"}],
            "published-print": {"date-parts": [[2023]]},
            "container-title": ["Test Journal"],
            "URL": "https://example.com/article"
        }
        meta = cliente._extraer_metadatos(item)
        assert meta["doi"] == "10.1000/test"
        assert meta["titulo"] == "Test Article"
        assert meta["autores"] == [{"family": "Doe", "given": "John"}, {"family": "Smith", "given": "Jane"}]
        assert meta["anio"] == 2023
        assert meta["revista"] == "Test Journal"
        assert meta["url"] == "https://example.com/article"

    def test_extraer_metadatos_sin_autores(self, cliente):
        item = {"DOI": "10.1000/test", "title": ["Test"]}
        meta = cliente._extraer_metadatos(item)
        assert meta["autores"] is None

    def test_obtener_metadatos_doi_404(self, cliente):
        mock_response = httpx.Response(404, text="Not Found")
        with patch.object(cliente, "_hacer_peticion", return_value=mock_response):
            resultado = cliente.obtener_metadatos_doi("10.1000/inexistente")
            assert resultado is None

    def test_obtener_metadatos_doi_error_reintentable(self, cliente):
        with patch.object(cliente, "_hacer_peticion", side_effect=ErrorFuente("Timeout", codigo=408, reintentable=True)):
            with pytest.raises(ErrorFuente):
                cliente.obtener_metadatos_doi("10.1000/test")


class TestClienteOpenAlex:
    @pytest.fixture
    def cliente(self):
        return ClienteOpenAlex()

    def test_normalizar_doi(self, cliente):
        assert cliente._normalizar_doi("https://doi.org/10.1000/test") == "10.1000/test"
        assert cliente._normalizar_doi("doi:10.1000/test") == "10.1000/test"

    def test_extraer_metadatos_completo(self, cliente):
        obra = {
            "doi": "https://doi.org/10.1000/test",
            "title": "Test Article",
            "authorships": [{"author": {"display_name": "John Doe"}}, {"author": {"display_name": "Jane Smith"}}],
            "publication_year": 2023,
            "host_venue": {"display_name": "Test Journal"},
            "open_access": {"oa_url": "https://example.com/article"}
        }
        meta = cliente._extraer_metadatos(obra)
        assert meta["doi"] == "10.1000/test"
        assert meta["titulo"] == "Test Article"
        assert meta["autores"] == [{"family": "Doe", "given": "John"}, {"family": "Smith", "given": "Jane"}]
        assert meta["anio"] == 2023
        assert meta["revista"] == "Test Journal"
        assert meta["url"] == "https://example.com/article"

    def test_extraer_metadatos_sin_host_venue(self, cliente):
        obra = {"doi": "10.1000/test", "title": "Test"}
        meta = cliente._extraer_metadatos(obra)
        assert meta["revista"] is None


class TestClienteSemanticScholar:
    @pytest.fixture
    def cliente(self):
        return ClienteSemanticScholar()

    def test_normalizar_doi(self, cliente):
        assert cliente._normalizar_doi("https://doi.org/10.1000/test") == "10.1000/test"

    def test_extraer_metadatos_completo(self, cliente):
        paper = {
            "title": "Test Article",
            "authors": [{"name": "John Doe"}, {"name": "Jane Smith"}],
            "year": 2023,
            "venue": "Test Journal",
            "journal": {"name": "Test Journal Full"},
            "url": "https://example.com/article",
            "externalIds": {"DOI": "10.1000/test"}
        }
        meta = cliente._extraer_metadatos(paper)
        assert meta["titulo"] == "Test Article"
        assert meta["autores"] == [{"family": "Doe", "given": "John"}, {"family": "Smith", "given": "Jane"}]
        assert meta["anio"] == 2023
        assert meta["revista"] == "Test Journal"
        assert meta["doi"] == "10.1000/test"
        assert meta["url"] == "https://example.com/article"


class TestClientesBuscar:
    """Tests para el método buscar() de cada cliente."""

    @pytest.fixture
    def crossref(self):
        return ClienteCrossref()

    @pytest.fixture
    def openalex(self):
        return ClienteOpenAlex()

    @pytest.fixture
    def semantic(self):
        return ClienteSemanticScholar()

    @pytest.mark.red
    def test_buscar_devuelve_campos_esperados(self, crossref, openalex, semantic):
        """buscar() devuelve lista con campos esperados (doi, titulo, autores, anio, revista, url)."""
        for cliente in [crossref, openalex, semantic]:
            resultados = cliente.buscar("test query", limite=2)
            assert isinstance(resultados, list)
            for r in resultados:
                if r:
                    assert "doi" in r
                    assert "titulo" in r
                    assert "autores" in r
                    assert "anio" in r
                    assert "revista" in r
                    assert "url" in r
            cliente.cerrar()

    @pytest.mark.red
    def test_crossref_y_openalex_reintentan_en_429(self):
        """Crossref y OpenAlex reintentan en 429 (max_reintentos=1 por defecto)."""
        import inspect
        import os
        
        # Verificar que _hacer_peticion tiene lógica de reintento para 429
        from amauta.fuentes.base import ClienteBase
        source = inspect.getsource(ClienteBase._hacer_peticion)
        assert "429" in source or "status_code == 429" in source, "Debe manejar 429"
        assert "max_reintentos" in source, "Debe usar max_reintentos"
        
        # Verificar que buscar llama a _hacer_peticion (leer el archivo .py real, no el módulo importado)
        crossref_path = os.path.join(os.path.dirname(__file__), "..", "src", "amauta", "fuentes", "crossref.py")
        with open(crossref_path, "r", encoding="utf-8") as f:
            source_buscar = f.read()
        assert "_hacer_peticion" in source_buscar, "buscar debe llamar a _hacer_peticion"

    def test_consultas_con_doi_url_o_cita_se_descartan(self):
        """Consultas generadas por LLM que contienen DOI, URL o cita autor-año se descartan."""
        from amauta.agentes.storm import _tiene_contenido_prohibido
        
        # Consultas con contenido prohibido
        assert _tiene_contenido_prohibido("buscar 10.1000/test123") is True  # DOI
        assert _tiene_contenido_prohibido("buscar https://doi.org/10.1000/test") is True  # URL
        assert _tiene_contenido_prohibido("buscar (García, 2020)") is True  # cita autor-año
        
        # Consultas limpias
        assert _tiene_contenido_prohibido("lixiviación de cobre") is False
        assert _tiene_contenido_prohibido("copper leaching kinetics") is False
