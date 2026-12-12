import pytest
import httpx
from unittest.mock import patch, MagicMock
from amauta.fuentes import ClienteCrossref, ClienteOpenAlex, ClienteSemanticScholar, ErrorFuente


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