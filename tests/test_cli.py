"""Tests para CLI (src/amauta/__main__.py)"""
import json
import shutil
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


class TestCLINuevaContinuar:
    def test_nueva_hasta_primera_pausa_y_continuar_en_invocacion_nueva(self, tmp_path, monkeypatch):
        """CLI real con SQLite: nueva pausa en requisitos y continuar reanuda con Command(resume)."""
        import httpx
        from typer.testing import CliRunner
        from amauta.__main__ import app
        from amauta.grafo import construir_grafo, cerrar
        import amauta.agentes.requisitos as requisitos_mod

        repo_root = Path(__file__).resolve().parents[1]
        shutil.copytree(repo_root / "config", tmp_path / "config")
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(requisitos_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
        monkeypatch.setattr(requisitos_mod, "PERFILES_DIR", tmp_path / "perfiles")
        monkeypatch.setenv("NVIDIA_API_KEY", "test-nvidia")
        monkeypatch.delenv("GROQ_API_KEY", raising=False)
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)

        prompts_llm = []

        def fake_post(self, url, headers=None, json=None, **kwargs):
            contenido = json["messages"][0]["content"]
            prompts_llm.append(contenido.lower())
            if "perspectivas académicas" in contenido.lower():
                data = {
                    "perspectivas": [
                        {"nombre": "Perspectiva histórica", "descripcion": "Evolución temporal"},
                        {"nombre": "Perspectiva comparativa", "descripcion": "Contraste de casos"},
                        {"nombre": "Perspectiva normativa", "descripcion": "Marco legal"},
                    ]
                }
            elif "capitulos_desarrollo" in contenido.lower() or "rango obligatorio" in contenido.lower():
                data = {
                    "capitulos_desarrollo": [
                        {
                            "titulo": "Antecedentes y contexto",
                            "subpuntos": ["Evolución histórica", "Marco normativo"],
                            "pregunta_clave": "¿Cómo ha evolucionado el proceso?",
                        },
                        {
                            "titulo": "Análisis comparativo",
                            "subpuntos": ["Casos representativos", "Factores explicativos"],
                            "pregunta_clave": "¿Qué diferencias existen entre casos?",
                        },
                    ]
                }
            elif "preguntas de investigaci" in contenido.lower():
                data = {
                    "preguntas": [
                        {"texto": "¿Cómo ha evolucionado el proceso?", "perspectiva": "Perspectiva histórica"},
                        {"texto": "¿Qué diferencias existen entre casos?", "perspectiva": "Perspectiva comparativa"},
                    ]
                }
            else:
                raise AssertionError(f"Prompt inesperado al LLM: {contenido[:100]}")
            resp = MagicMock()
            resp.status_code = 200
            resp.json.return_value = {
                "choices": [{"message": {"content": json_dumps(data)}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            }
            return resp

        def json_dumps(data):
            return json.dumps(data, ensure_ascii=False)

        monkeypatch.setattr(httpx.Client, "post", fake_post)

        entradas_nueva = "\n".join([
            "", "Lixiviación de cobre en minerales oxidados",
            "", "", "",
            "", "",
            "", "", "", "", "", "", "", "",
            "si", "no",
            "Ana Pérez", "Dr. García", "2024-12-31",
            "Metodología de la Investigación", "2024-2",
            "no",
        ]) + "\n"
        runner = CliRunner()
        resultado_nueva = runner.invoke(app, ["nueva", "--id", "cli-test-001"], input=entradas_nueva)
        assert resultado_nueva.exit_code == 0, resultado_nueva.output
        assert "Pausa 1" in resultado_nueva.output

        requisitos_json = tmp_path / "proyectos" / "cli-test-001" / "requisitos.json"
        assert requisitos_json.exists()
        datos = json.loads(requisitos_json.read_text(encoding="utf-8"))
        assert datos == {
            "autor": "Ana Pérez",
            "docente": "Dr. García",
            "fecha_entrega": "2024-12-31",
            "curso": "Metodología de la Investigación",
        }

        resultado_continuar = runner.invoke(app, ["continuar", "cli-test-001"], input="s\n")
        assert resultado_continuar.exit_code == 0, resultado_continuar.output
        assert "¿Aprueba el esquema?" in resultado_continuar.output
        assert len(prompts_llm) >= 3

        grafo, conn = construir_grafo("cli-test-001")
        try:
            config = {"configurable": {"thread_id": "cli-test-001"}}
            estado = EstadoMonografia(**grafo.get_state(config).values)
        finally:
            cerrar(conn)

        assert estado.requisitos_aprobados is True
        assert estado.esquema_aprobado is False
        assert estado.perfil == "una-puno-base"
        assert estado.esquema.get("capitulos_desarrollo")
        assert "Ana Pérez" not in json.dumps(estado.model_dump(), default=str)
        assert "Dr. García" not in json.dumps(estado.model_dump(), default=str)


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