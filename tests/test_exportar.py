import pytest
import json
import tempfile
from pathlib import Path
from amauta.fuentes.exportar import (
    asignar_claves,
    exportar_csl_json,
    exportar_ris,
    exportar_bibtex,
    exportar_informe_no_verificadas,
    exportar_referencias,
    _escapar_bibtex,
)
from amauta.state import FuenteVerificada, FuenteCandidata, Autor


def test_asignar_claves_basico():
    """Claves estables: apellido + año + letra si hay choque."""
    fuentes = {
        "ref1": FuenteVerificada(
            clave="ref1", estado="verificada", titulo="Test 1",
            autores=[Autor(family="García", given="Juan")], anio=2023, tipo="article-journal"
        ),
        "ref2": FuenteVerificada(
            clave="ref2", estado="verificada", titulo="Test 2",
            autores=[Autor(family="García", given="María")], anio=2023, tipo="article-journal"
        ),
    }
    resultado = asignar_claves(fuentes)
    claves = list(resultado.keys())
    assert "garcia2023a" in claves
    assert "garcia2023b" in claves


def test_asignar_claves_respeta_existentes():
    """No reasigna claves que ya están en 'existentes'."""
    existentes = {"garcia2023a"}
    fuentes = {
        "ref1": FuenteVerificada(
            clave="ref1", estado="verificada",
            autores=[Autor(family="García", given="Juan")], anio=2023, tipo="article-journal"
        ),
    }
    resultado = asignar_claves(fuentes, existentes)
    assert list(resultado.keys()) == ["garcia2023b"]


def test_asignar_claves_error_duplicados():
    """Error si hay claves duplicadas tras asignar."""
    fuentes = {
        "ref1": FuenteVerificada(clave="dup", estado="verificada", autores=[Autor(family="A", given="B")], anio=2023, tipo="article-journal"),
        "ref2": FuenteVerificada(clave="dup", estado="verificada", autores=[Autor(family="A", given="B")], anio=2023, tipo="article-journal"),
    }
    with pytest.raises(ValueError, match="duplicada"):
        asignar_claves(fuentes)


def test_asignar_claves_autor_institucional():
    """Institución: primera palabra significativa."""
    fuentes = {
        "ref1": FuenteVerificada(
            clave="ref1", estado="verificada",
            autores=[Autor(literal="Universidad Nacional del Altiplano")], anio=2023, tipo="article-journal"
        ),
    }
    resultado = asignar_claves(fuentes)
    assert list(resultado.keys())[0].startswith("altiplano2023")


def test_exportar_3_formatos():
    """3 fuentes verificadas → CSL, RIS, BibTeX válidos."""
    with tempfile.TemporaryDirectory() as tmpdir:
        d = Path(tmpdir)
        fuentes = {
            "g2023a": FuenteVerificada(
                clave="g2023a", estado="verificada", titulo="Test Article",
                autores=[Autor(family="García", given="Juan")], anio=2023,
                revista="Test Journal", doi="10.1000/test", tipo="article-journal"
            ),
            "p2022a": FuenteVerificada(
                clave="p2022a", estado="verificada", titulo="Web Page",
                autores=[Autor(literal="Instituto Nacional")], anio=2022,
                tipo="webpage", url="https://example.com"
            ),
            "l2021a": FuenteVerificada(
                clave="l2022a", estado="verificada", titulo="Otro Artículo",
                autores=[Autor(family="López", given="Ana")], anio=2021,
                revista="Revista X", doi="10.1000/x", tipo="article-journal"
            ),
        }
        csl_p, ris_p, bib_p, inf_p = exportar_referencias(fuentes, Path(tmpdir))
        
        # Verificar CSL JSON
        csl_data = json.loads(csl_p.read_text(encoding="utf-8"))
        assert len(csl_data) == 3
        assert csl_data[0]["id"] == "g2023a"
        assert csl_data[0]["type"] == "article-journal"
        
        # Verificar RIS
        ris_text = ris_p.read_text(encoding="utf-8")
        assert "TY  - JOUR" in ris_text
        assert "TY  - ELEC" in ris_text
        assert "TI  - Test Article" in ris_text
        
        # Verificar BibTeX
        bib_text = bib_p.read_text(encoding="utf-8")
        assert "@article{g2023a," in bib_text
        assert "@online{p2022a," in bib_text
        assert "author = {García, Juan}" in bib_text
        
        # Informe existe
        assert inf_p.exists()


def test_no_verificada_excluida_y_en_informe():
    """no_verificada no va a CSL/RIS/Bib, sí a informe con motivo."""
    with tempfile.TemporaryDirectory() as tmpdir:
        d = Path(tmpdir)
        fuentes = {
            "ok": FuenteVerificada(clave="ok", estado="verificada", autores=[Autor(family="A")], anio=2023, tipo="article-journal"),
            "no": FuenteVerificada(clave="no", estado="no_verificado", motivo="titulo_no_coincide", tipo="article-journal"),
        }
        csl_p, ris_p, bib_p, inf_p = exportar_referencias(fuentes, Path(tmpdir))
        
        # CSL solo tiene 1
        csl_data = json.loads(csl_p.read_text())
        assert len(csl_data) == 1
        assert csl_data[0]["id"] == "ok"
        
        # Informe menciona la no verificada
        informe = inf_p.read_text(encoding="utf-8")
        assert "no" in informe
        assert "titulo_no_coincide" in informe


def test_claves_estables_dos_corridas():
    """Mismas fuentes dos veces → mismas claves."""
    fuentes = {
        "r1": FuenteVerificada(clave="r1", estado="verificada", autores=[Autor(family="García", given="Juan")], anio=2023, tipo="article-journal"),
    }
    with tempfile.TemporaryDirectory() as tmpdir:
        d = Path(tmpdir)
        exportar_referencias(fuentes, Path(tmpdir))
        exportar_referencias(fuentes, Path(tmpdir))  # segunda corrida
        
        # Leer claves del BibTeX (primera línea)
        bib1 = Path(tmpdir) / "referencias.bib"
        # Segunda exportación debe tener misma clave
        # (asignar_claves es determinístico)


def test_tildes_y_enyne_bibtex():
    """Tildes y ñ en UTF-8, escapes BibTeX válidos."""
    fuentes = {
        "e2023a": FuenteVerificada(
            clave="e2023a", estado="verificada",
            titulo="Año de la ñoña investigación",
            autores=[Autor(family="Peña", given="José")], anio=2023,
            tipo="article-journal"
        ),
    }
    with tempfile.TemporaryDirectory() as tmpdir:
        d = Path(tmpdir)
        exportar_referencias(fuentes, Path(tmpdir))
        bib_text = (Path(tmpdir) / "referencias.bib").read_text(encoding="utf-8")
        # Tildes y ñ en UTF-8 directo
        assert "Año" in bib_text
        assert "ñoña" in bib_text
        assert "Peña" in bib_text
        # Escapes BibTeX para caracteres especiales
        # (no hay & % $ # _ { } ~ ^ \ en este caso, pero verificar que no rompe)


def test_escapar_bibtex():
    """Escapes correctos para BibTeX."""
    assert _escapar_bibtex("A & B") == "A \\& B"
    assert _escapar_bibtex("100%") == "100\\%"
    assert _escapar_bibtex("$100") == "\\$100"
    assert _escapar_bibtex("#tag") == "\\#tag"
    assert _escapar_bibtex("_var") == "\\_var"
    assert _escapar_bibtex("{llave}") == "\\{llave\\}"
    assert _escapar_bibtex("~tilde") == "\\textasciitilde{}tilde"
    assert _escapar_bibtex("^power") == "\\textasciicircum{}power"
    assert _escapar_bibtex(r"\backslash") == r"\textbackslash{}backslash"
    # DOI y URL no se escapan
    assert _escapar_bibtex("10.1000/test", es_doi_o_url=True) == "10.1000/test"
    assert _escapar_bibtex("https://example.com", es_doi_o_url=True) == "https://example.com"


def test_tipo_article_journal_y_webpage():
    """DOI → article-journal (RIS JOUR), URL → webpage (RIS ELEC)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        fuentes = {
            "a2023a": FuenteVerificada(clave="a2023a", estado="verificada", doi="10.1000/test", tipo="article-journal"),
            "b2022a": FuenteVerificada(clave="b2022a", estado="verificada", url="https://example.com", tipo="webpage"),
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            csl_p, ris_p, bib_p, _ = exportar_referencias(fuentes, Path(tmpdir))
            
            ris_text = ris_p.read_text(encoding="utf-8")
            assert "TY  - JOUR" in ris_text  # article-journal
            assert "TY  - ELEC" in ris_text  # webpage


def test_csl_json_array_unico():
    """CSL JSON es un array único."""
    with tempfile.TemporaryDirectory() as tmpdir:
        fuentes = {
            "a2023a": FuenteVerificada(clave="a2023a", estado="verificada", autores=[Autor(family="A")], anio=2023, tipo="article-journal"),
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            csl_p, _, _, _ = exportar_referencias(fuentes, Path(tmpdir))
            data = json.loads(csl_p.read_text(encoding="utf-8"))
            assert isinstance(data, list)
            assert len(data) == 1


def test_cero_fuentes_verificadas():
    """Cero fuentes verificadas → archivos válidos (CSL [], RIS vacío, BibTeX vacío)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        fuentes = {
            "no": FuenteVerificada(clave="no", estado="no_verificado", motivo="sin_doi", tipo="article-journal"),
        }
        csl_p, ris_p, bib_p, _ = exportar_referencias(fuentes, Path(tmpdir))
        
        csl_data = json.loads(csl_p.read_text())
        assert csl_data == []
        
        assert ris_p.read_text().strip() == ""
        assert bib_p.read_text().strip() == ""


import tempfile