"""Tests para CLI (src/amauta/__main__.py)"""
import pytest
from pathlib import Path
import tempfile
from unittest.mock import patch, MagicMock

from amauta.__main__ import (
    _mostrar_resumen_requisitos,
    _mostrar_resumen_esquema,
    _mostrar_resumen_fuentes,
)
from amauta.state import EstadoMonografia, FuenteVerificada, Autor


class TestCLIResumenes:
    def test_mostrar_resumen_requisitos(self, capsys):
        estado = EstadoMonografia(
            proyecto_id="test-001",
            tema="Mi Tema",
            universidad="Universidad Test",
            perfil="perfil-test",
            requisitos="Requisitos de prueba para la monografía.",
            permite_ia="sí",
        )
        
        _mostrar_resumen_requisitos(estado)
        captured = capsys.readouterr()
        assert "Mi Tema" in captured.out
        assert "Universidad Test" in captured.out
        assert "perfil-test" in captured.out
        assert "sí" in captured.out

    def test_mostrar_resumen_esquema(self, capsys):
        estado = EstadoMonografia(
            proyecto_id="test-001",
            tema="Test",
            universidad="Uni",
            perfil="perfil",
            requisitos="Req",
            esquema={
                "capitulos_desarrollo": [
                    {"titulo": "Capítulo 1", "subpuntos": ["Sub 1", "Sub 2"]},
                    {"titulo": "Capítulo 2", "subpuntos": ["Sub 3"]},
                ]
            },
        )
        
        _mostrar_resumen_esquema(estado)
        captured = capsys.readouterr()
        assert "Capítulo 1" in captured.out
        assert "Sub 1" in captured.out
        assert "Capítulo 2" in captured.out

    def test_mostrar_resumen_fuentes(self, capsys):
        estado = EstadoMonografia(
            proyecto_id="test-001",
            tema="Test",
            universidad="Uni",
            perfil="perfil",
            requisitos="Req",
            fuentes={
                "fuente1": FuenteVerificada(
                    clave="fuente1",
                    estado="verificada",
                    titulo="Artículo de prueba",
                    autores=[Autor(family="García", given="Juan")],
                    anio=2020,
                    revista="Revista Test",
                ),
                "fuente2": FuenteVerificada(
                    clave="fuente2",
                    estado="no_verificado",
                    titulo="Artículo no verificado",
                    autores=[Autor(family="López", given="María")],
                    anio=2021,
                ),
            },
            no_verificadas=[{"clave": "nv1", "titulo": "No verificada", "motivo": "DOI inválido"}],
        )
        
        _mostrar_resumen_fuentes(estado)
        captured = capsys.readouterr()
        assert "Artículo de prueba" in captured.out
        assert "García, J." in captured.out
        assert "2020" in captured.out
        assert "Verificada" in captured.out
        assert "No verificada" in captured.out
        assert "DOI inválido" in captured.out


class TestCLICommands:
    def test_demo_crea_proyecto(self):
        """Test que demo crea proyecto y ejecuta pipeline (mock)."""
        from amauta.__main__ import app
        from typer.testing import CliRunner
        import os
        
        runner = CliRunner()
        with patch("amauta.__main__.construir_grafo") as mock_grafo, \
             patch("amauta.__main__.cerrar"), \
             patch("amauta.agentes.requisitos.cargar_normativo"), \
             patch("amauta.agentes.requisitos.guardar_perfil"), \
             patch.dict(os.environ, {"MOCK_MODE": "1"}):
            
            # Mock grafo que retorna estado final con docx
            mock_grafo_instance = MagicMock()
            mock_grafo_instance.get_state.return_value.values = {
                "proyecto_id": "demo-test",
                "tema": "Test",
                "docx_path": "proyectos/demo-test/monografia.docx",
                "pdf_path": "proyectos/demo-test/monografia.pdf",
                "informe_path": "proyectos/demo-test/informe.md",
            }
            mock_grafo_instance.invoke.return_value = {
                "proyecto_id": "demo-test",
                "tema": "Test",
                "docx_path": "proyectos/demo-test/monografia.docx",
            }
            mock_grafo.return_value = (mock_grafo_instance, MagicMock())
            
            runner = CliRunner()
            result = runner.invoke(app, ["demo", "--tema", "Test Demo", "--id", "demo-test"])
            
            assert result.exit_code == 0
            assert "Demo completada" in result.output or "Demo completada" in result.output


class TestVerificarConexion:
    def test_verificar_conexion_cli(self):
        """Test que el comando verificar existe."""
        from amauta.__main__ import app
        from typer.testing import CliRunner
        
        runner = CliRunner()
        with patch("amauta.verificar_conexion.main") as mock_verificar:
            mock_verificar.return_value = None
            runner = CliRunner()
            result = runner.invoke(app, ["verificar"])
            assert result.exit_code == 0
            mock_verificar.assert_called_once()