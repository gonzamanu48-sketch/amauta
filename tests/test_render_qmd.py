"""Tests para render/qmd.py"""
import pytest
from pathlib import Path
import tempfile
import shutil

from amauta.render.qmd import (
    construir_qmd,
    guardar_qmd,
    _cargar_perfil,
    _obtener_orden_secciones,
    _construir_yaml_header,
    _construir_cuerpo_qmd,
)


class TestCargarPerfil:
    def test_cargar_perfil_base(self):
        perfil = _cargar_perfil("una-puno-base")
        assert perfil["universidad"] == "Universidad Nacional del Altiplano de Puno"
        assert perfil["facultad"] == "Facultad de Ingeniería de Minas"
        assert perfil["tipo_trabajo"] == "monografia"
        assert perfil["idioma"] == "es"
        assert "secciones" in perfil
        assert "formato" in perfil

    def test_cargar_perfil_inexistente_usa_base(self):
        perfil = _cargar_perfil("no-existe")
        assert perfil["universidad"] == "Universidad Nacional del Altiplano de Puno"


class TestObtenerOrdenSecciones:
    def test_orden_segun_perfil(self):
        perfil = _cargar_perfil("una-puno-base")
        orden = _obtener_orden_secciones(perfil)
        assert orden == ["introduccion", "desarrollo", "conclusiones", "referencias"]


class TestConstruirYamlHeader:
    def test_yaml_header_basico(self):
        perfil = _cargar_perfil("una-puno-base")
        estado = {"tema": "Test Tema"}
        header = _construir_yaml_header("Test Tema", perfil, estado)
        
        assert header["title"] == "Test Tema"
        assert header["lang"] == "es"
        assert "format" in header
        assert header["format"]["docx"]["csl"] == "csl/apa.csl"
        assert header["format"]["docx"]["bibliography"] == "referencias.bib"
        assert header["fontsize"] == "12pt"
        assert header["fontfamily"] == "Times New Roman"
        assert header["linestretch"] == 2.0


class TestConstruirCuerpoQmd:
    def test_cuerpo_omitir_referencias(self):
        secciones = {
            "introduccion": {"contenido": "Contenido intro"},
            "referencias": {"contenido": "No debería aparecer"},
            "conclusiones": {"contenido": "Contenido conclusiones"},
        }
        orden = ["introduccion", "referencias", "conclusiones"]
        estado = {}
        
        cuerpo = _construir_cuerpo_qmd(secciones, orden, estado)
        
        assert "## Introducción" in cuerpo
        assert "Contenido intro" in cuerpo
        assert "## Conclusiones" in cuerpo
        assert "Contenido conclusiones" in cuerpo
        assert "referencias" not in cuerpo.lower() or "No debería aparecer" not in cuerpo

    def test_cuerpo_secciones_vacias_omitidas(self):
        secciones = {
            "introduccion": {"contenido": "  "},  # solo espacios
            "conclusiones": {"contenido": "Contenido real"},
        }
        orden = ["introduccion", "conclusiones"]
        estado = {}
        
        cuerpo = _construir_cuerpo_qmd(secciones, orden, estado)
        
        assert "## Introducción" not in cuerpo
        assert "## Conclusiones" in cuerpo


class TestConstruirQmdCompleto:
    def test_qmd_completo_estructura(self):
        perfil_id = "una-puno-base"
        estado = {
            "tema": "Mi Tema de Prueba",
            "secciones": {
                "introduccion": {"contenido": "Intro contenido"},
                "desarrollo": {"contenido": "Desarrollo contenido"},
                "conclusiones": {"contenido": "Conclusiones contenido"},
                "referencias": {"contenido": "No va en QMD"},
            }
        }
        
        qmd = construir_qmd(estado, perfil_id)
        
        # Verificar estructura YAML
        assert qmd.startswith("---\n")
        assert "title: Mi Tema de Prueba" in qmd
        assert "csl: csl/apa.csl" in qmd
        assert "bibliography: referencias.bib" in qmd
        assert qmd.count("---") >= 2
        
        # Verificar cuerpo
        assert "## Introducción" in qmd
        assert "Intro contenido" in qmd
        assert "## Desarrollo" in qmd
        assert "Desarrollo contenido" in qmd
        assert "## Conclusiones" in qmd
        assert "Conclusiones contenido" in qmd
        
        # Referencias NO en el cuerpo
        assert "No va en QMD" not in qmd


class TestGuardarQmd:
    def test_guardar_qmd_crea_archivo(self):
        qmd = "---\ntitle: Test\n---\n\n## Intro\nContenido"
        
        with tempfile.TemporaryDirectory() as tmpdir:
            ruta = Path(tmpdir) / "test.qmd"
            guardar_qmd(qmd, ruta)
            
            assert ruta.exists()
            contenido = ruta.read_text(encoding="utf-8")
            assert contenido == qmd