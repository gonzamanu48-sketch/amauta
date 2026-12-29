"""Tests para render/maquetar.py"""
import pytest
from pathlib import Path
import tempfile

from amauta.render.maquetar import (
    _quitar_portada_apaquarto,
    unir_caratula_cuerpo,
)


class TestQuitarPortadaApaquarto:
    def test_no_falla_en_docx_simple(self):
        """No debe fallar con un DOCX simple."""
        from docx import Document
        
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir_path = Path(tmpdir)
            docx_path = tmpdir_path / "test.docx"
            doc = Document()
            doc.add_heading("Título", level=1)
            doc.add_paragraph("Contenido")
            doc.save(str(docx_path))
            
            # No debe lanzar excepción
            from amauta.render.maquetar import _quitar_portada_apaquarto
            _quitar_portada_apaquarto(docx_path)
            
            # Verificar que el archivo sigue existiendo
            assert docx_path.exists()


class TestUnirCaratulaCuerpo:
    def test_unir_dos_docx_simples(self):
        from docx import Document
        
        with tempfile.TemporaryDirectory() as tmpdir:
            # Carátula
            caratula = Path(tmpdir) / "caratula.docx"
            doc1 = Document()
            doc1.add_paragraph("CARÁTULA")
            doc1.save(str(caratula))
            
            # Cuerpo
            cuerpo = Path(tmpdir) / "cuerpo.docx"
            doc2 = Document()
            doc2.add_heading("Introducción", level=1)
            doc2.add_paragraph("Contenido del cuerpo")
            doc2.save(str(cuerpo))
            
            # Salida
            salida = Path(tmpdir) / "final.docx"
            
            unir_caratula_cuerpo(caratula, cuerpo, salida)
            
            assert salida.exists()
            
            # Verificar contenido combinado
            from docx import Document
            final_doc = Document(str(salida))
            full_text = "\n".join([p.text for p in final_doc.paragraphs])
            assert "CARÁTULA" in full_text
            assert "Introducción" in full_text
            assert "Contenido del cuerpo" in full_text