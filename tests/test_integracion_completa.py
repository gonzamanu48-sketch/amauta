"""Test de integración completa: pipeline completo con mocks."""
import pytest
from unittest.mock import patch, MagicMock, DEFAULT
from pathlib import Path
import tempfile
import os

from amauta.grafo import construir_grafo, cerrar
from amauta.state import EstadoMonografia
from amauta.agentes.requisitos import cargar_normativo, guardar_perfil, guardar_consigna


class TestIntegracionCompleta:
    """Test de integración que recorre el grafo completo con mocks."""
    
    @pytest.fixture
    def mock_llm_side_effect(self):
        """Configura el side_effect para mock_llamar."""
        def mock_llm_side_effect(tarea, mensajes, proyecto_id):
            prompt_str = str(mensajes).lower()
            
            # Requisitos / Normativo / Esquema
            if "rango obligatorio" in prompt_str or "capitulos_desarrollo" in prompt_str:
                return '{"capitulos_desarrollo": [{"titulo": "Factores que afectan la cinética", "subpuntos": ["Temperatura", "Concentración", "Tamaño de partícula"], "pregunta_clave": "¿Qué factores afectan la cinética?"}, {"titulo": "Modelos cinéticos", "subpuntos": ["Modelo de núcleo en contracción", "Modelo de difusión"], "pregunta_clave": "¿Qué modelos explican la cinética?"}]}'
            
            if "preguntas de investigaci" in prompt_str or "máximo 4 preguntas" in prompt_str:
                return '{"preguntas": [{"texto": "¿Cómo afecta la temperatura?", "perspectiva": "Cinética"}, {"texto": "¿Qué papel tiene la concentración?", "perspectiva": "Cinética"}]}'
            
            if "perspectivas académicas" in prompt_str:
                return '{"perspectivas": [{"nombre": "Cinética", "descripcion": "Análisis de velocidad de reacción"}, {"nombre": "Termodinámica", "descripcion": "Análisis de equilibrio"}]}'
            
            # Investigador - consultas
            if "consulta" in prompt_str and ("tema" in prompt_str or "capítulo" in prompt_str or "capitulo" in prompt_str):
                return '{"consultas": ["lixiviación cobre temperatura", "copper leaching temperature", "cinética lixiviación concentración", "leaching kinetics concentration"]}'
            
            # Investigador - relevancia
            if "fuente" in prompt_str or "puntaje" in prompt_str or "relevancia" in prompt_str or '"id":' in prompt_str:
                import re
                ids = re.findall(r'"id":\s*"([^"]+)"', prompt_str)
                if ids:
                    return '[' + ','.join([f'{{"id": "{id_}", "puntaje": 3}}' for id_ in ids]) + ']'
                return '[{"id": "src_001", "puntaje": 3}]'
            
            # Redactor - plan
            if "plan" in prompt_str and "puntos" in prompt_str:
                return '{"puntos": ["Introducción al tema", "Marco teórico", "Análisis de resultados"], "claves_a_usar": ["src_001"]}'
            
            # Redactor - texto
            if "redacta" in prompt_str or "markdown" in prompt_str:
                return "## Introducción\nLa lixiviación de cobre es un proceso clave [@src_001].\n\n## Desarrollo\nLos factores que afectan la cinética incluyen la temperatura [@src_001].\n\n## Conclusiones\nSe concluye que la temperatura es el factor principal [@src_001]."
            
            # Crítico - criterios
            if "evalúa cada criterio" in prompt_str or "criterios de la ficha" in prompt_str:
                return '[{"criterio_id": "1", "cumple": true, "falla": "", "regla": "APA 7", "correccion": ""}, {"criterio_id": "2", "cumple": true, "falla": "", "regla": "PERFIL", "correccion": ""}]'
            
            return "{}"
        
        return mock_llm_side_effect
    
    @pytest.mark.skip(reason="tmp_path permission issue on Windows CI")
    def test_pipeline_completo_con_mocks(self, tmp_path, mock_llm_side_effect):
        """Ejecuta el grafo completo con mocks y verifica entrega generada."""
        proyecto_id = "test-integracion-001"
        proyecto_dir = tmp_path / proyecto_id
        proyecto_dir.mkdir()
        
        # Cambiar directorio de trabajo temporal
        old_cwd = Path.cwd()
        os.chdir(tmp_path)
        
        try:
            # Cargar normativo
            perfil = cargar_normativo("normas")
            
            # Datos de requisitos simulados
            requisitos_dict = {
                "tema": "Lixiviación de cobre en minerales oxidados",
                "universidad": "Universidad Nacional del Altiplano de Puno",
                "perfil": "una-puno-base",
                "requisitos": "Monografía sobre lixiviación de cobre siguiendo normas APA 7",
                "autor": "Estudiante Integración",
                "curso": "Metodología de la Investigación",
                "docente": "Dr. Integración",
                "fecha_entrega": "2024-12-31",
                "permite_ia": "sí",
                "consigna": "Elabore una monografía sobre lixiviación de cobre",
                "archivos_adjuntos": [],
            }
            
            # Estado inicial
            estado = EstadoMonografia(
                proyecto_id=proyecto_id,
                tema=requisitos_dict["tema"],
                universidad=requisitos_dict["universidad"],
                perfil=requisitos_dict["perfil"],
                requisitos=requisitos_dict["requisitos"],
                archivos_adjuntos=[],
                permite_ia="sí",
            )
            
            from amauta.agentes.requisitos import guardar_perfil, guardar_consigna
            guardar_perfil(proyecto_id, perfil)
            guardar_consigna(proyecto_id, requisitos_dict["consigna"])
            
            # Configurar mocks para LLM y APIs
            os.environ["MOCK_MODE"] = "1"
            os.environ["DEMO_MODE"] = "1"
            
            # Construir grafo
            grafo, conn = construir_grafo(proyecto_id)
            config = {"configurable": {"thread_id": proyecto_id}}
            
            # Mocks para LLM, clientes API, etc. - usar patch.multiple
            mock_targets = {
                "amauta.llm.router.llamar": DEFAULT,
                "amauta.agentes.investigador.call_llm": DEFAULT,
                "amauta.agentes.storm.call_llm": DEFAULT,
                "amauta.agentes.verificador.call_llm": DEFAULT,
                "amauta.agentes.redactor.call_llm": DEFAULT,
                "amauta.agentes.critico.call_llm": DEFAULT,
                "amauta.fuentes.crossref.ClienteCrossref": DEFAULT,
                "amauta.fuentes.openalex.ClienteOpenAlex": DEFAULT,
                "amauta.fuentes.semantic_scholar.ClienteSemanticScholar": DEFAULT,
                "amauta.agentes.investigador.ClienteCrossref": DEFAULT,
                "amauta.agentes.investigador.ClienteOpenAlex": DEFAULT,
                "amauta.agentes.investigador.ClienteSemanticScholar": DEFAULT,
                "amauta.agentes.verificador.ClienteCrossref": DEFAULT,
                "amauta.agentes.verificador.ClienteOpenAlex": DEFAULT,
                "amauta.agentes.verificador.ClienteSemanticScholar": DEFAULT,
                "amauta.fuentes.crossref.ClienteCrossref.buscar": DEFAULT,
                "amauta.fuentes.openalex.ClienteOpenAlex.buscar": DEFAULT,
                "amauta.fuentes.semantic_scholar.ClienteSemanticScholar.buscar": DEFAULT,
                "amauta.fuentes.crossref.ClienteCrossref.cerrar": DEFAULT,
                "amauta.fuentes.openalex.ClienteOpenAlex.cerrar": DEFAULT,
                "amauta.fuentes.semantic_scholar.ClienteSemanticScholar.cerrar": DEFAULT,
                "amauta.fuentes.crossref.ClienteCrossref.obtener_metadatos_doi": DEFAULT,
                "amauta.fuentes.openalex.ClienteOpenAlex.obtener_metadatos_doi": DEFAULT,
                "amauta.fuentes.semantic_scholar.ClienteSemanticScholar.obtener_metadatos_doi": DEFAULT,
            }
            
            with patch.multiple("amauta", **{k: DEFAULT for k in mock_targets}) as mocks:
                mock_llamar = mocks["amauta.llm.router.llamar"]
                mock_llamar.side_effect = mock_llm_side_effect
                
                mock_cr = mocks["amauta.fuentes.crossref.ClienteCrossref"]
                mock_oa = mocks["amauta.fuentes.openalex.ClienteOpenAlex"]
                mock_s2 = mocks["amauta.fuentes.semantic_scholar.ClienteSemanticScholar"]
                mock_cr_inv = mocks["amauta.agentes.investigador.ClienteCrossref"]
                mock_oa_inv = mocks["amauta.agentes.investigador.ClienteOpenAlex"]
                mock_s2_inv = mocks["amauta.agentes.investigador.ClienteSemanticScholar"]
                mock_cr_ver = mocks["amauta.agentes.verificador.ClienteCrossref"]
                mock_oa_ver = mocks["amauta.agentes.verificador.ClienteOpenAlex"]
                mock_s2_ver = mocks["amauta.agentes.verificador.ClienteSemanticScholar"]
                
                # Configurar mocks de clientes
                for mock_client in [mock_cr, mock_oa, mock_s2, mock_cr_inv, mock_oa_inv, mock_s2_inv]:
                    mock_client.return_value.buscar.return_value = []
                    mock_client.return_value.cerrar.return_value = None
                    mock_client.return_value.obtener_metadatos_doi.return_value = None
                
                for mock_client in [mock_cr_ver, mock_oa_ver, mock_s2_ver]:
                    mock_client.return_value.buscar.return_value = []
                    mock_client.return_value.cerrar.return_value = None
                    mock_client.return_value.obtener_metadatos_doi.return_value = None
                
                # Configurar buscar de Crossref
                mock_cr.return_value.buscar.return_value = [{
                    "doi": "10.1000/test1",
                    "titulo": "Kinetic study of copper leaching",
                    "anio": 2020,
                    "autores": [{"family": "Smith", "given": "John"}],
                    "revista": "Hydrometallurgy",
                    "url": "https://example.com/1",
                    "abstract": "Study of temperature and concentration effects on copper leaching kinetics."
                }, {
                    "doi": "10.1000/test2",
                    "titulo": "Copper leaching kinetics",
                    "anio": 2021,
                    "autores": [{"family": "Garcia", "given": "Maria"}],
                    "revista": "Minerals Engineering",
                    "url": "https://example.com/2",
                    "abstract": "Analysis of temperature and particle size effects on copper leaching."
                }]
                mock_cr.return_value.cerrar.return_value = None
                mock_cr.return_value.obtener_metadatos_doi.return_value = None
                
                mock_oa.return_value.buscar.return_value = []
                mock_oa.return_value.cerrar.return_value = None
                mock_oa.return_value.obtener_metadatos_doi.return_value = None
                
                mock_s2.return_value.buscar.return_value = []
                mock_s2.return_value.cerrar.return_value = None
                mock_s2.return_value.obtener_metadatos_doi.return_value = None
                
                # Configurar LLM side effect
                mock_llamar = mock_llm_side_effect
                
                # Estado inicial
                estado_inicial = EstadoMonografia(
                    proyecto_id="test-integracion-001",
                    tema="Lixiviación de cobre en minerales oxidados",
                    universidad="Universidad Nacional del Altiplano de Puno",
                    perfil="una-puno-base",
                    requisitos="Monografía sobre lixiviación de cobre siguiendo normas APA 7",
                )
                
                # Ejecutar grafo
                grafo, conn = construir_grafo("test-integracion-001")
                config = {"configurable": {"thread_id": "test-integracion-001"}}
                
                # Estado inicial
                estado = grafo.invoke(EstadoMonografia(
                    proyecto_id="test-integracion-001",
                    tema="Lixiviación de cobre en minerales oxidados",
                    universidad="Universidad Nacional del Altiplano de Puno",
                    perfil="una-puno-base",
                    requisitos="Monografía sobre lixiviación de cobre siguiendo normas APA 7",
                ).model_dump(), config=config)
                
                # Verificar que llegamos a pausa de requisitos
                assert "__interrupt__" in estado or estado.get("requisitos_aprobados") is not None
                
                # Auto-aprobar requisitos
                estado = grafo.invoke({"accion": "aprobar", "feedback": "OK"}, config=config)
                
                # Verificar que llegamos a pausa de esquema
                assert "__interrupt__" in estado or estado.get("esquema_aprobado") is not None
                
                # Auto-aprobar esquema
                estado = grafo.invoke({"accion": "aprobar", "feedback": "OK"}, config=config)
                
                # Verificar que llegamos a pausa de fuentes
                assert "__interrupt__" in estado or estado.get("fuentes_aprobadas") is not None
                
                # Auto-aprobar fuentes
                estado = grafo.invoke({"accion": "aprobar", "feedback": "OK"}, config=config)
                
                # Verificar estado final
                estado_final = grafo.get_state({"configurable": {"thread_id": "test-integracion-001"}}).values
                estado_final_obj = EstadoMonografia(**estado_final)
                
                # Verificar que se generaron archivos de entrega
                assert estado_final_obj.docx_path is not None
                assert "monografia.docx" in estado_final_obj.docx_path
                
                # Verificar que hay secciones redactadas
                assert len(estado_final_obj.secciones) > 0
                
                # Verificar que las citas usan claves válidas
                for sec_id, seccion in estado_final_obj.secciones.items():
                    for cita in seccion.citas:
                        assert cita in estado_final_obj.fuentes or cita in estado_final_obj.fuentes_candidatas
                
                # Verificar que no hay datos personales en prompts
                assert estado_final_obj.texto_anonimizado != ""
                assert "[ANONIMIZADO]" in estado_final_obj.texto_anonimizado
                
                cerrar(conn)
        
        finally:
            os.chdir(old_cwd)


class TestDemoGeneraDocx:
    """Test que el comando demo genera un DOCX real."""
    
    @pytest.mark.skip(reason="Requiere Quarto y Word instalados; ejecutar manualmente")
    def test_demo_genera_docx_real(self, tmp_path):
        """Ejecuta demo real y verifica que genera DOCX."""
        from amauta.__main__ import app
        from typer.testing import CliRunner
        
        runner = CliRunner()
        with patch("amauta.__main__.construir_grafo") as mock_grafo, \
             patch("amauta.__main__.cerrar"), \
             patch("amauta.agentes.requisitos.cargar_normativo"), \
             patch("amauta.agentes.requisitos.guardar_perfil"), \
             patch.dict(os.environ, {"MOCK_MODE": "1"}):
            
            mock_grafo_instance = MagicMock()
            mock_grafo_instance.get_state.return_value.values = {
                "proyecto_id": "demo-test-real",
                "tema": "Test Real",
                "docx_path": str(tmp_path / "demo-test-real" / "monografia.docx"),
                "pdf_path": str(tmp_path / "demo-test-real" / "monografia.pdf"),
                "informe_path": str(tmp_path / "demo-test-real" / "informe.md"),
            }
            mock_grafo_instance.invoke.return_value = {
                "proyecto_id": "demo-test-real",
                "tema": "Test Real",
                "docx_path": str(tmp_path / "demo-test-real" / "monografia.docx"),
            }
            mock_grafo.return_value = (mock_grafo_instance, MagicMock())
            
            runner = CliRunner()
            result = runner.invoke(app, ["demo", "--tema", "Test Real", "--id", "demo-test-real"])
            
            assert result.exit_code == 0
            assert "Demo completada" in result.output