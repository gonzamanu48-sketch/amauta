import pytest
import httpx
from unittest.mock import patch, MagicMock
from amauta.agentes.verificador import VerificadorFuentes
from amauta.state import FuenteCandidata, FuenteVerificada
from amauta.fuentes import ErrorFuente


class TestVerificadorDOI:
    @pytest.fixture
    def verificador(self):
        v = VerificadorFuentes()
        yield v
        v.cerrar()

    def test_doi_valido_titulo_correcto(self, verificador):
        candidata = FuenteCandidata(clave="ref1", doi="10.1000/test", titulo_citado="Test Article")
        
        mock_meta = {
            "doi": "10.1000/test",
            "titulo": "Test Article",
            "autores": ["John Doe"],
            "anio": 2023,
            "revista": "Test Journal",
            "url": "https://example.com/article"
        }
        
        with patch.object(verificador.crossref, "obtener_metadatos_doi", return_value=mock_meta):
            resultado = verificador.verificar_fuente(candidata)
        
        assert resultado.estado == "verificada"
        assert resultado.motivo is None
        assert resultado.titulo == "Test Article"
        assert resultado.metodo_verificacion == "doi_api"

    def test_doi_valido_titulo_distinto(self, verificador):
        candidata = FuenteCandidata(clave="ref1", doi="10.1000/test", titulo_citado="Completely Different Title")
        
        mock_meta = {
            "doi": "10.1000/test",
            "titulo": "Test Article About Something Else",
            "autores": ["John Doe"],
            "anio": 2023,
            "revista": "Test Journal",
            "url": "https://example.com/article"
        }
        
        with patch.object(verificador.crossref, "obtener_metadatos_doi", return_value=mock_meta):
            resultado = verificador.verificar_fuente(candidata)
        
        assert resultado.estado == "no_verificado"
        assert resultado.motivo == "titulo_no_coincide"
        assert resultado.metodo_verificacion == "doi_api"

    def test_doi_inexistente_todas_apis_404(self, verificador):
        candidata = FuenteCandidata(clave="ref1", doi="10.1000/inexistente", titulo_citado="Test")
        
        with patch.object(verificador.crossref, "obtener_metadatos_doi", return_value=None):
            with patch.object(verificador.openalex, "obtener_metadatos_doi", return_value=None):
                with patch.object(verificador.semantic_scholar, "obtener_metadatos_doi", return_value=None):
                    resultado = verificador.verificar_fuente(candidata)
        
        assert resultado.estado == "no_verificado"
        assert resultado.motivo == "doi_inexistente"
        assert resultado.metodo_verificacion == "doi_api"

    def test_doi_crossref_404_otras_caidas_sin_respuesta(self, verificador):
        candidata = FuenteCandidata(clave="ref1", doi="10.1000/test", titulo_citado="Test")
        
        with patch.object(verificador.crossref, "obtener_metadatos_doi", return_value=None):
            with patch.object(verificador.openalex, "obtener_metadatos_doi", side_effect=Exception("Timeout")):
                with patch.object(verificador.semantic_scholar, "obtener_metadatos_doi", side_effect=Exception("Error")):
                    resultado = verificador.verificar_fuente(candidata)
        
        assert resultado.estado == "no_verificado"
        assert resultado.motivo == "sin_respuesta"
        assert resultado.metodo_verificacion == "doi_api"


class TestVerificadorURL:
    @pytest.fixture
    def verificador(self):
        v = VerificadorFuentes()
        yield v
        v.cerrar()

    def test_url_dominio_no_permitido(self, verificador):
        candidata = FuenteCandidata(clave="ref1", url="https://evil.com/article", titulo_citado="Test")
        
        resultado = verificador.verificar_fuente(candidata)
        
        assert resultado.estado == "no_verificado"
        assert resultado.motivo == "url_invalida"
        assert resultado.metodo_verificacion == "url"

    def test_url_dominio_engannoso_gob_pe_evil_com(self, verificador):
        candidata = FuenteCandidata(clave="ref1", url="https://gob.pe.evil.com/article", titulo_citado="Test")
        
        resultado = verificador.verificar_fuente(candidata)
        
        assert resultado.estado == "no_verificado"
        assert resultado.motivo == "url_invalida"
        assert resultado.metodo_verificacion == "url"

    def test_url_redireccion_a_dominio_no_permitido(self, verificador):
        candidata = FuenteCandidata(clave="ref1", url="https://repositorio.unap.edu.pe/redirect", titulo_citado="Test")
        
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.url = httpx.URL("https://evil.com/final")
        mock_response.content = b"<html><title>Test</title></html>"
        mock_response.headers = {"content-type": "text/html"}
        mock_client.get.return_value = mock_response
        
        resultado = verificador.verificar_fuente(candidata, client=mock_client)
        
        assert resultado.estado == "no_verificado"
        assert resultado.motivo == "url_invalida"
        assert resultado.metodo_verificacion == "url"

    def test_url_html_titulo_correcto(self, verificador):
        candidata = FuenteCandidata(clave="ref1", url="https://repositorio.unap.edu.pe/tesis/123", titulo_citado="Mi Tesis de Prueba")
        
        html = '<html><head><title>Mi Tesis de Prueba</title></head><body>Contenido</body></html>'
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.url = httpx.URL("https://repositorio.unap.edu.pe/tesis/123")
        mock_response.content = b'<html><head><title>Mi Tesis de Prueba</title></head><body>Contenido</body></html>'
        mock_response.headers = {"content-type": "text/html"}
        mock_client.get.return_value = mock_response
        
        resultado = verificador.verificar_fuente(candidata, client=mock_client)
        
        assert resultado.estado == "verificada"
        assert resultado.motivo is None
        assert resultado.metodo_verificacion == "url"

    def test_url_html_titulo_distinto(self, verificador):
        candidata = FuenteCandidata(clave="ref1", url="https://repositorio.unap.edu.pe/tesis/123", titulo_citado="Mi Tesis de Prueba")
        
        html = '<html><head><title>Otra Tesis Completamente Distinta</title></head><body>Contenido</body></html>'
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.url = httpx.URL("https://repositorio.unap.edu.pe/tesis/123")
        mock_response.content = b'<html><head><title>Otra Tesis Completamente Distinta</title></head><body>Contenido</body></html>'
        mock_response.headers = {"content-type": "text/html"}
        mock_client.get.return_value = mock_response
        
        resultado = verificador.verificar_fuente(candidata, client=mock_client)
        
        assert resultado.estado == "no_verificado"
        assert resultado.motivo == "titulo_no_coincide"
        assert resultado.metodo_verificacion == "url"

    def test_url_pdf_verificada_solo_contexto(self, verificador):
        candidata = FuenteCandidata(clave="ref1", url="https://repositorio.unap.edu.pe/documento.pdf", titulo_citado="Test")
        
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.url = httpx.URL("https://repositorio.unap.edu.pe/documento.pdf")
        mock_response.content = b"%PDF-1.4"
        mock_response.headers = {"content-type": "application/pdf"}
        mock_client.get.return_value = mock_response
        
        resultado = verificador.verificar_fuente(candidata, client=mock_client)
        
        assert resultado.estado == "verificada"
        assert resultado.metodo_verificacion == "url"

    def test_url_timeout_sin_respuesta(self, verificador):
        candidata = FuenteCandidata(clave="ref1", url="https://repositorio.unap.edu.pe/lento", titulo_citado="Test")
        
        mock_client = MagicMock()
        mock_client.get.side_effect = httpx.TimeoutException("Timeout")
        
        resultado = verificador.verificar_fuente(candidata, client=mock_client)
        
        assert resultado.estado == "no_verificado"
        assert resultado.motivo == "sin_respuesta"
        assert resultado.metodo_verificacion == "url"