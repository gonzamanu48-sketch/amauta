"""Tests para render/caratula.py"""
import pytest
from pathlib import Path
import tempfile
import shutil

from amauta.render.caratula import (
    generar_caratula,
    _preparar_datos_caratula,
    _generar_caratula_provisional,
)


class TestPrepararDatosCaratula:
    def test_datos_basicos(self):
        estado = {"tema": "Mi Tema"}
        perfil = {
            "universidad": "Universidad Test",
            "facultad": "Facultad Test",
            "formato": {"logos": {}},
        }
        requisitos = {
            "autor": "Juan Pérez",
            "curso": "Curso 101",
            "docente": "Dr. García",
            "fecha_entrega": "2024-01-15",
        }
        
        datos = _preparar_datos_caratula(estado, perfil, requisitos)
        
        assert datos["universidad"] == "Universidad Test"
        assert datos["facultad"] == "Facultad Test"
        assert datos["tema"] == "Mi Tema"
        assert datos["autor"] == "Juan Pérez"
        assert datos["curso"] == "Curso 101"
        assert datos["docente"] == "Dr. García"
        assert datos["fecha"] == "2024-01-15"


class TestGenerarCaratulaProvisional:
    def test_genera_docx_valido(self):
        datos = {
            "universidad": "Universidad Test",
            "facultad": "Facultad Test",
            "tema": "Mi Tema de Prueba",
            "autor": "Juan Pérez",
            "curso": "Curso 101",
            "docente": "Dr. García",
            "fecha": "2024-01-15",
            "logo_uni_path": "",
            "logo_fac_path": "",
        }
        
        with tempfile.TemporaryDirectory() as tmpdir:
            ruta = Path(tmpdir) / "caratula.docx"
            _generar_caratula_provisional(datos, ruta)
            
            assert ruta.exists()
            
            # Verificar que es un DOCX válido
            from docx import Document
            doc = Document(str(ruta))
            
            # Verificar contenido básico
            full_text = "\n".join([p.text for p in doc.paragraphs])
            assert "Universidad Test" in full_text
            assert "Facultad Test" in full_text
            assert "Mi Tema de Prueba" in full_text
            assert "Juan Pérez" in full_text
            assert "Curso 101" in full_text
            assert "Dr. García" in full_text
            assert "2024-01-15" in full_text


class TestGenerarCaratula:
    def test_genera_provisional_sin_plantilla(self):
        estado = {"tema": "Tema Test"}
        perfil = {
            "universidad": "Uni Test",
            "facultad": "Fac Test",
            "formato": {"logos": {}},
        }
        requisitos = {
            "autor": "Autor Test",
            "curso": "Curso Test",
            "docente": "Docente Test",
            "fecha_entrega": "2024-06-01",
        }
        
        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_salida = Path(tmpdir) / "caratula.docx"
            
            # No pasa ruta_plantilla -> debe generar provisional
            generar_caratula(estado, perfil, requisitos, ruta_salida, ruta_plantilla=None)
            
            assert ruta_salida.exists()
            
            from docx import Document
            doc = Document(str(ruta_salida))
            full_text = "\n".join([p.text for p in doc.paragraphs])
            assert "Uni Test" in full_text
            assert "Tema Test" in full_text

    def test_usa_plantilla_si_existe(self):
        estado = {"tema": "Tema Test"}
        perfil = {
            "universidad": "Uni Test",
            "facultad": "Fac Test",
            "formato": {"logos": {}},
        }
        requisitos = {
            "autor": "Autor Test",
            "curso": "Curso Test",
            "docente": "Docente Test",
            "fecha_entrega": "2024-06-01",
        }
        
        with tempfile.TemporaryDirectory() as tmpdir:
            # Crear plantilla simple
            plantilla_path = Path(tmpdir) / "plantilla.docx"
            from docx import Document
            doc = Document()
            p = doc.add_paragraph("{{universidad}} - {{tema}} - {{autor}}")
            doc.save(str(plantilla_path))
            
            ruta_salida = Path(tmpdir) / "caratula.docx"
            generar_caratula(estado, perfil, requisitos, ruta_salida, ruta_plantilla=plantilla_path)
            
            assert ruta_salida.exists()
            
            from docx import Document
            doc = Document(str(ruta_salida))
            full_text = "\n".join([p.text for p in doc.paragraphs])
            assert "Uni Test" in full_text
            assert "Tema Test" in full_text
            assert "Autor Test" in full_text