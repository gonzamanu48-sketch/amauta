import pytest
from unittest.mock import MagicMock, patch
from amauta.fuentes.zotero import leer_coleccion_zotero
from amauta.state import FuenteCandidata


def test_leer_coleccion_zotero_exito():
    """Mock de pyzotero devuelve ítems → lista FuenteCandidata."""
    with patch("amauta.fuentes.zotero.zotero.Zotero") as mock_zotero_class:
        mock_zotero = MagicMock()
        mock_zotero_class.return_value = mock_zotero
        
        # Simular paginación con limit=1 para forzar múltiples páginas
        mock_zotero.collection_items.side_effect = [
            [  # página 1
                {"key": "KEY1", "data": {"title": "Artículo 1", "DOI": "10.1000/1", "url": "https://example.com/1", "itemType": "journalArticle", "extra": ""}},
            ],
            [  # página 2
                {"key": "KEY2", "data": {"title": "Artículo 2", "url": "https://example.com/2", "itemType": "webpage", "extra": ""}},
            ],
            [  # página 3
                {"key": "KEY3", "data": {"title": "Artículo 3", "DOI": "10.1000/3", "itemType": "journalArticle", "extra": "DOI: 10.1000/3"}},
            ],
            [],  # fin
        ]
        
        fuentes = leer_coleccion_zotero(
            zotero_user_id="12345",
            zotero_api_key="test-key",
            collection_key="ABC123",
            limit=1
        )
        
        assert len(fuentes) == 3
        assert fuentes[0].clave == "KEY1"
        assert fuentes[0].doi == "10.1000/1"
        assert fuentes[0].url == "https://example.com/1"
        assert fuentes[0].titulo_citado == "Artículo 1"
        
        assert fuentes[1].clave == "KEY2"
        assert fuentes[1].doi is None
        assert fuentes[1].url == "https://example.com/2"
        assert fuentes[1].titulo_citado == "Artículo 2"
        
        assert fuentes[2].clave == "KEY3"
        assert fuentes[2].doi == "10.1000/3"
        assert fuentes[2].titulo_citado == "Artículo 3"


def test_leer_coleccion_zotero_filtra_adjuntos_y_notas():
    """Adjuntos y notas se ignoran."""
    with patch("amauta.fuentes.zotero.zotero.Zotero") as mock_zotero_class:
        mock_zotero = MagicMock()
        mock_zotero_class.return_value = mock_zotero
        
        mock_zotero.collection_items.return_value = [
            {"key": "KEY1", "data": {"title": "Artículo", "DOI": "10.1000/1", "itemType": "journalArticle"}},
            {"key": "KEY2", "data": {"title": "PDF adjunto", "itemType": "attachment"}},
            {"key": "KEY3", "data": {"title": "Nota", "itemType": "note"}},
            {"key": "KEY4", "data": {"title": "Otro artículo", "itemType": "journalArticle"}},
        ]
        
        fuentes = leer_coleccion_zotero("123", "key", "COLL1")
        
        assert len(fuentes) == 2
        claves = {f.clave for f in fuentes}
        assert claves == {"KEY1", "KEY4"}


def test_leer_coleccion_zotero_doi_en_extra():
    """DOI extraído del campo extra si no está en campo DOI."""
    with patch("amauta.fuentes.zotero.zotero.Zotero") as mock_zotero_class:
        mock_zotero = MagicMock()
        mock_zotero_class.return_value = mock_zotero
        
        mock_zotero.collection_items.return_value = [
            {"key": "KEY1", "data": {"title": "Sin DOI directo", "extra": "DOI: 10.1000/extra", "itemType": "journalArticle"}},
        ]
        
        fuentes = leer_coleccion_zotero("123", "key", "COLL1")
        
        assert len(fuentes) == 1
        assert fuentes[0].doi == "10.1000/extra"


def test_leer_coleccion_zotero_paginacion():
    """Paginación completa (múltiples llamadas a collection_items)."""
    with patch("amauta.fuentes.zotero.zotero.Zotero") as mock_zotero_class:
        mock_zotero = MagicMock()
        mock_zotero_class.return_value = mock_zotero
        
        # 250 ítems en 3 páginas (100, 100, 50)
        page1 = [{"key": f"KEY{i}", "data": {"title": f"Art {i}", "itemType": "journalArticle"}} for i in range(100)]
        page2 = [{"key": f"KEY{i}", "data": {"title": f"Art {i}", "itemType": "journalArticle"}} for i in range(100, 200)]
        page3 = [{"key": f"KEY{i}", "data": {"title": f"Art {i}", "itemType": "journalArticle"}} for i in range(200, 250)]
        
        mock_zotero.collection_items.side_effect = [page1, page2, page3, []]
        
        fuentes = leer_coleccion_zotero("123", "key", "COLL1")
        
        assert len(fuentes) == 250


def test_leer_coleccion_zotero_error_sin_collection_key():
    """Error claro si falta collection_key."""
    with pytest.raises(ValueError, match="collection_key es obligatorio"):
        leer_coleccion_zotero("123", "key", "")


def test_leer_coleccion_zotero_error_sin_credenciales():
    """Error claro si faltan credenciales."""
    with pytest.raises(ValueError, match="ZOTERO_USER_ID no configurado"):
        leer_coleccion_zotero("", "key", "COLL1")
    
    with pytest.raises(ValueError, match="ZOTERO_API_KEY no configurado"):
        leer_coleccion_zotero("123", "", "COLL1")


def test_leer_coleccion_zotero_error_conexion():
    """Error de conexión propagado."""
    with patch("amauta.fuentes.zotero.zotero.Zotero") as mock_zotero_class:
        mock_zotero = MagicMock()
        mock_zotero_class.return_value = mock_zotero
        mock_zotero.collection_items.side_effect = Exception("Network error")
        
        with pytest.raises(RuntimeError, match="Error leyendo colección Zotero"):
            leer_coleccion_zotero("123", "key", "COLL1")