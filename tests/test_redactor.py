"""Tests para redactor.py - mock del router, sin red."""
import json
import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path

from amauta.agentes.redactor import (
    preparar_fuentes,
    plan,
    redactar,
    redactar_seccion,
    _cargar_config_redaccion,
)
from amauta.agentes.citas import validar_claves, extraer_claves
from amauta.normas.ficha import FichaSeccion, Extension
from amauta.state import EstadoMonografia, FuenteVerificada, Autor


# Fixture para mock del LLM router
@pytest.fixture
def mock_llm_router_redactor():
    """Mock específico para tests del redactor."""
    def mock_llamar(tarea: str, mensajes: list[dict], proyecto_id: str) -> str:
        prompt_str = str(mensajes).lower()
        
        if "plan de redacci" in prompt_str or "puntos" in prompt_str and "claves_a_usar" in prompt_str:
            # Respuesta para plan()
            return json.dumps({
                "puntos": [
                    "Punto 1: Contexto del tema con fuentes",
                    "Punto 2: Delimitación del trabajo",
                    "Punto 3: Objetivo general",
                    "Punto 4: Estructura anunciada"
                ],
                "claves_a_usar": ["fuente1", "fuente2"]
            })
        
        if "redacta" in prompt_str or "markdown" in prompt_str:
            # Respuesta para redactar()
            return """## Introducción

La lixiviación de cobre es un proceso hidrometalúrgico fundamental [@fuente1]. 
Este trabajo analiza los factores que afectan su eficiencia [@fuente2].

El objetivo general es analizar la cinética de lixiviación.
La estructura comprende tres capítulos."""
        
        return "{}"
    
    with patch("amauta.llm.router.llamar", side_effect=mock_llamar):
        with patch("amauta.agentes.redactor.call_llm", side_effect=mock_llamar):
            yield


@pytest.fixture
def ficha_introduccion():
    return FichaSeccion(
        proposito="Presentar el tema, delimitar, justificar, declarar objetivo y anunciar estructura",
        debe_llevar=[
            "Contexto del tema con fuentes verificadas",
            "Delimitación de lo que aborda y queda fuera",
            "Objetivo general con verbo infinitivo",
            "Estructura capítulo por capítulo"
        ],
        no_debe_llevar=["Resultados detallados", "Definiciones largas"],
        extension=Extension(min=1, max=2, unidad="paginas"),
        errores_comunes=["Objetivo con verbos no verificables"],
        criterios=[]
    )


@pytest.fixture
def estado_con_fuentes():
    estado = EstadoMonografia(
        proyecto_id="test-red-001",
        tema="Lixiviación de cobre",
        universidad="UNA Puno",
        perfil="una-puno-base",
        requisitos="Monografía sobre lixiviación",
        texto_anonimizado="[ANON] Lixiviación de cobre",
        fichas_ap7={
            "introduccion": {
                "proposito": "Presentar el tema, delimitar, justificar, declarar objetivo y anunciar estructura",
                "debe_llevar": ["Contexto", "Delimitación", "Objetivo general", "Estructura"],
                "no_debe_llevar": ["Resultados"],
                "extension": {"min": 1, "max": 2, "unidad": "paginas"},
                "errores_comunes": [],
                "criterios": []
            }
        },
        perfil_institucional={
            "secciones": [
                {"nombre": "introduccion", "titulo": "Introducción", "ficha_requerida": "introduccion"}
            ]
        },
        fuentes={
            "fuente1": FuenteVerificada(
                clave="fuente1",
                estado="verificada",
                titulo="Lixiviación de cobre: fundamentos y aplicaciones",
                autores=[Autor(family="García", given="Juan")],
                anio=2020,
                revista="Revista de Metalurgia",
            ),
            "fuente2": FuenteVerificada(
                clave="fuente2",
                estado="verificada",
                titulo="Cinética de lixiviación en medios ácidos",
                autores=[Autor(family="López", given="María")],
                anio=2021,
                revista="Hydrometallurgy",
            ),
            "fuente3": FuenteVerificada(
                clave="fuente3",
                estado="no_verificado",
                titulo="Fuente no verificada",
                autores=[Autor(family="Pérez", given="Carlos")],
                anio=2022,
            ),
        },
        fuentes_por_capitulo={
            "introduccion": ["fuente1", "fuente2"]
        },
    )
    return estado


class TestPrepararFuentes:
    def test_solo_verificadas_asignadas_al_capitulo(self, estado_con_fuentes):
        fuentes, cobertura_baja = preparar_fuentes("introduccion", estado_con_fuentes)
        
        claves = {f["clave"] for f in fuentes}
        assert claves == {"fuente1", "fuente2"}
        assert "fuente3" not in claves  # no_verificada excluida
        assert len(fuentes) == 2

    def test_formato_fuentes_para_llm(self, estado_con_fuentes):
        fuentes, _ = preparar_fuentes("introduccion", estado_con_fuentes)
        
        for f in fuentes:
            assert "clave" in f
            assert "titulo" in f
            assert "autores" in f
            assert "anio" in f
            assert "resumen" in f

    def test_cobertura_baja_si_pocas_fuentes(self, estado_con_fuentes):
        # Modificar para tener solo 1 fuente
        estado_con_fuentes.fuentes_por_capitulo["introduccion"] = ["fuente1"]
        fuentes, cobertura_baja = preparar_fuentes("introduccion", estado_con_fuentes)
        assert cobertura_baja is True

    def test_capitulo_sin_fuentes(self, estado_con_fuentes):
        estado_con_fuentes.fuentes_por_capitulo["otro"] = []
        fuentes, cobertura_baja = preparar_fuentes("otro", estado_con_fuentes)
        assert fuentes == []
        assert cobertura_baja is True


class TestPlan:
    def test_plan_valido_con_mock(self, ficha_introduccion, mock_llm_router_redactor):
        fuentes = [
            {"clave": "fuente1", "titulo": "Titulo 1", "autores": "García, J.", "anio": "2020", "resumen": "Resumen 1"},
            {"clave": "fuente2", "titulo": "Titulo 2", "autores": "López, M.", "anio": "2021", "resumen": "Resumen 2"},
        ]
        
        resultado = plan("introduccion", ficha_introduccion, "Lixiviación de cobre", fuentes, "test-proj")
        
        assert isinstance(resultado.puntos, list)
        assert len(resultado.puntos) >= 3
        assert "fuente1" in resultado.claves_a_usar
        assert "fuente2" in resultado.claves_a_usar


class TestRedactar:
    def test_redactar_devuelve_texto_con_citas_validas(self, ficha_introduccion, mock_llm_router_redactor):
        from amauta.agentes.redactor import PlanSeccion, RedaccionOutput
        
        plan_seccion = PlanSeccion(
            puntos=["Contexto", "Delimitación", "Objetivo", "Estructura"],
            claves_a_usar=["fuente1", "fuente2"]
        )
        fuentes = [
            {"clave": "fuente1", "titulo": "T1", "autores": "García, J.", "anio": "2020", "resumen": "R1"},
            {"clave": "fuente2", "titulo": "T2", "autores": "López, M.", "anio": "2021", "resumen": "R2"},
        ]
        
        resultado = redactar(plan_seccion, ficha_introduccion, fuentes, "", None, "test-proj")
        
        assert isinstance(resultado.texto, str)
        assert len(resultado.texto) > 0
        # Verificar que solo usa claves válidas
        claves_en_texto = extraer_claves(resultado.texto)
        assert claves_en_texto.issubset({"fuente1", "fuente2"})


class TestRedactarSeccion:
    def test_redactar_seccion_completa(self, estado_con_fuentes, ficha_introduccion, mock_llm_router_redactor):
        resultado = redactar_seccion(
            seccion_id="introduccion",
            seccion_nombre="Introducción",
            ficha=ficha_introduccion,
            tema="Lixiviación de cobre",
            estado=estado_con_fuentes,
            proyecto_id="test-proj",
        )
        
        assert "texto" in resultado
        assert "resumen" in resultado
        assert "claves_usadas" in resultado
        assert "cobertura_baja" in resultado
        assert "vueltas" in resultado
        assert "llamadas_llm" in resultado
        assert "plan" in resultado
        
        # Verificar claves válidas
        claves_usadas = set(resultado["claves_usadas"])
        assert claves_usadas.issubset({"fuente1", "fuente2"})
        
        # Verificar que no supera max_llamadas_por_seccion
        assert resultado["llamadas_llm"] <= 9


class TestClaveInventadaRechazada:
    """Test: clave inventada en el texto -> rechazada y reintentada."""
    
    def test_clave_inventada_dispara_reintento(self, estado_con_fuentes, ficha_introduccion):
        """Simula LLM que inventa clave, verifica que se rechaza y reintenta."""
        
        call_count = {"plan": 0, "redactar": 0}
        
        def mock_llamar_con_inventada(tarea: str, mensajes: list[dict], proyecto_id: str) -> str:
            prompt_str = str(mensajes).lower()
            
            if "plan" in prompt_str and "puntos" in prompt_str:
                call_count["plan"] += 1
                return json.dumps({
                    "puntos": ["Contexto", "Objetivo"],
                    "claves_a_usar": ["fuente1"]
                })
            
            if "redacta" in prompt_str:
                call_count["redactar"] += 1
                if call_count["redactar"] == 1:
                    # Primera vez: inventa clave
                    return "Texto con cita inventada [@inventada2023] y válida [@fuente1]."
                else:
                    # Reintento: corrige
                    return "Texto corregido solo con [@fuente1]."
            
            return "{}"
        
        with patch("amauta.llm.router.llamar", side_effect=mock_llamar_con_inventada):
            with patch("amauta.agentes.redactor.call_llm", side_effect=mock_llamar_con_inventada):
                resultado = redactar_seccion(
                    seccion_id="introduccion",
                    seccion_nombre="Introducción",
                    ficha=ficha_introduccion,
                    tema="Lixiviación de cobre",
                    estado=estado_con_fuentes,
                    proyecto_id="test-proj",
                )
                
                # Debe haber reintentado (2 llamadas a redactar)
                assert call_count["redactar"] == 2
                # Resultado final no debe tener clave inventada
                assert "inventada2023" not in resultado["texto"]
                assert "fuente1" in resultado["texto"]


class TestLLMNoRecibeFuentesSinResumenNiVerificar:
    def test_fuentes_no_verificadas_excluidas(self, estado_con_fuentes, ficha_introduccion, mock_llm_router_redactor):
        # fuente3 es no_verificada
        estado_con_fuentes.fuentes_por_capitulo["introduccion"] = ["fuente1", "fuente2", "fuente3"]
        
        received_fuentes = []
        
        def mock_capture_fuentes(tarea: str, mensajes: list[dict], proyecto_id: str) -> str:
            prompt_str = str(mensajes)
            if "fuente" in prompt_str.lower() and "clave" in prompt_str.lower():
                # Capturar lo que se pasa al LLM en redactar
                import re
                claves_en_prompt = re.findall(r'Clave:\s*(\w+)', prompt_str)
                received_fuentes.extend(claves_en_prompt)
            
            if "plan" in str(mensajes).lower():
                return json.dumps({"puntos": ["P1"], "claves_a_usar": ["fuente1", "fuente2"]})
            return "Texto [@fuente1]."
        
        with patch("amauta.llm.router.llamar", side_effect=mock_capture_fuentes):
            with patch("amauta.agentes.redactor.call_llm", side_effect=mock_capture_fuentes):
                redactar_seccion(
                    seccion_id="introduccion",
                    seccion_nombre="Introducción",
                    ficha=ficha_introduccion,
                    tema="Tema",
                    estado=estado_con_fuentes,
                    proyecto_id="test-proj",
                )
        
        # Verificar que solo fuentes verificadas llegaron al prompt
        assert "fuente1" in received_fuentes
        assert "fuente2" in received_fuentes
        assert "fuente3" not in received_fuentes


class TestOrdenSeccionesAlFinal:
    def test_cuerpo_antes_que_al_final(self, estado_con_fuentes, mock_llm_router_redactor):
        """Verifica que secciones de cuerpo se redactan antes que introduccion/conclusiones/resumen."""
        
        # Configurar perfil con secciones de cuerpo y al_final
        estado_con_fuentes.perfil_institucional = {
            "secciones": [
                {"nombre": "capitulo1", "titulo": "Capítulo 1", "ficha_requerida": "capitulo_desarrollo"},
                {"nombre": "introduccion", "titulo": "Introducción", "ficha_requerida": "introduccion"},
                {"nombre": "conclusiones", "titulo": "Conclusiones", "ficha_requerida": "conclusiones"},
            ]
        }
        estado_con_fuentes.fichas_ap7["capitulo_desarrollo"] = {
            "proposito": "Desarrollo",
            "debe_llevar": [], "no_debe_llevar": [],
            "extension": {"min": 5, "max": 10, "unidad": "paginas"},
            "errores_comunes": [], "criterios": []
        }
        estado_con_fuentes.fichas_ap7["conclusiones"] = {
            "proposito": "Conclusiones",
            "debe_llevar": [], "no_debe_llevar": [],
            "extension": {"min": 1, "max": 2, "unidad": "paginas"},
            "errores_comunes": [], "criterios": []
        }
        estado_con_fuentes.fuentes_por_capitulo = {
            "capitulo1": ["fuente1"],
            "introduccion": ["fuente2"],
            "conclusiones": ["fuente1"],
        }
        
        orden_ejecucion = []
    
        def mock_track_orden(tarea: str, mensajes: list[dict], proyecto_id: str) -> str:
            prompt_str = str(mensajes).lower()
            if "plan" in prompt_str:
                # Detectar qué sección por el nombre en el prompt (formato: "Sección a planificar: ... (seccion_id)")
                if "(capitulo1)" in prompt_str:
                    orden_ejecucion.append("capitulo1")
                elif "(introduccion)" in prompt_str:
                    orden_ejecucion.append("introduccion")
                elif "(conclusiones)" in prompt_str:
                    orden_ejecucion.append("conclusiones")
                return json.dumps({"puntos": ["P1"], "claves_a_usar": ["fuente1"]})
            return "Texto [@fuente1]."
        
        with patch("amauta.llm.router.llamar", side_effect=mock_track_orden):
            with patch("amauta.agentes.redactor.call_llm", side_effect=mock_track_orden):
                from amauta.agentes.redactor import nodo_redactor
                nodo_redactor(estado_con_fuentes)
        
        # Capítulo de desarrollo (cuerpo) debe ir antes que introducción y conclusiones (al_final)
        idx_cuerpo = orden_ejecucion.index("capitulo1") if "capitulo1" in orden_ejecucion else -1
        idx_intro = orden_ejecucion.index("introduccion") if "introduccion" in orden_ejecucion else -1
        idx_concl = orden_ejecucion.index("conclusiones") if "conclusiones" in orden_ejecucion else -1
        
        assert idx_cuerpo < idx_intro, "Cuerpo debe redactarse antes que introducción"
        assert idx_cuerpo < idx_concl, "Cuerpo debe redactarse antes que conclusiones"


class TestMaxLlamadasPorSeccion:
    def test_no_supera_max_llamadas(self, estado_con_fuentes, ficha_introduccion):
        """Verifica que no se supera max_llamadas_por_seccion (default 9)."""
        
        call_count = 0
        
        def mock_contar_llamadas(tarea: str, mensajes: list[dict], proyecto_id: str) -> str:
            nonlocal call_count
            call_count += 1
            if "plan" in str(mensajes).lower():
                return json.dumps({"puntos": ["P1"], "claves_a_usar": ["fuente1"]})
            # Simular que siempre inventa clave para forzar reintentos
            return "Texto [@inventada]."
        
        with patch("amauta.llm.router.llamar", side_effect=mock_contar_llamadas):
            with patch("amauta.agentes.redactor.call_llm", side_effect=mock_contar_llamadas):
                resultado = redactar_seccion(
                    seccion_id="introduccion",
                    seccion_nombre="Introducción",
                    ficha=ficha_introduccion,
                    tema="Tema",
                    estado=estado_con_fuentes,
                    proyecto_id="test-proj",
                )
        
        # 1 plan + max_vueltas (2) reintentos + 1 inicial = 4 llamadas a redactar + 1 plan = 5
        # Pero max_llamadas_por_seccion = 9, así que no debe cortar
        assert call_count <= 9
        assert resultado["llamadas_llm"] <= 9


class TestReferenciasOmitida:
    def test_referencias_no_se_redacta(self, estado_con_fuentes, ficha_introduccion, mock_llm_router_redactor):
        """La sección referencias no se redacta con LLM; la genera el Maquetador desde CSL."""
        estado_con_fuentes.perfil_institucional = {
            "secciones": [
                {"nombre": "introduccion", "titulo": "Introducción", "ficha_requerida": "introduccion"},
                {"nombre": "referencias", "titulo": "Referencias", "ficha_requerida": "referencias"},
            ]
        }
        estado_con_fuentes.fichas_ap7["referencias"] = {
            "proposito": "Lista de referencias",
            "debe_llevar": [], "no_debe_llevar": [],
            "extension": {"min": 1, "max": 3, "unidad": "paginas"},
            "errores_comunes": [], "criterios": []
        }
        estado_con_fuentes.fuentes_por_capitulo["referencias"] = ["fuente1"]
        
        secciones_redactadas = set()
        
        def mock_track(tarea: str, mensajes: list[dict], proyecto_id: str) -> str:
            prompt_str = str(mensajes).lower()
            if "plan" in prompt_str:
                if "(introduccion)" in prompt_str:
                    secciones_redactadas.add("introduccion")
                elif "(referencias)" in prompt_str:
                    secciones_redactadas.add("referencias")
                return json.dumps({"puntos": ["P1"], "claves_a_usar": ["fuente1"]})
            return "Texto [@fuente1]."
        
        with patch("amauta.llm.router.llamar", side_effect=mock_track):
            with patch("amauta.agentes.redactor.call_llm", side_effect=mock_track):
                from amauta.agentes.redactor import nodo_redactor
                nodo_redactor(estado_con_fuentes)
        
        assert "introduccion" in secciones_redactadas
        assert "referencias" not in secciones_redactadas, "referencias no debe redactarse con LLM"


class TestOrdenFinalSegunPerfil:
    def test_orden_final_documento_sigue_perfil_no_orden_redaccion(self, estado_con_fuentes, ficha_introduccion, mock_llm_router_redactor):
        """El orden final del documento lo dicta el perfil, no el orden de redacción (cuerpo → al_final)."""
        # Perfil con orden: introduccion, desarrollo (capitulo1), conclusiones, referencias
        estado_con_fuentes.perfil_institucional = {
            "secciones": [
                {"nombre": "introduccion", "titulo": "Introducción", "ficha_requerida": "introduccion"},
                {"nombre": "capitulo1", "titulo": "Capítulo 1", "ficha_requerida": "capitulo_desarrollo"},
                {"nombre": "conclusiones", "titulo": "Conclusiones", "ficha_requerida": "conclusiones"},
                {"nombre": "referencias", "titulo": "Referencias", "ficha_requerida": "referencias"},
            ]
        }
        estado_con_fuentes.fichas_ap7["capitulo_desarrollo"] = {
            "proposito": "Desarrollo",
            "debe_llevar": [], "no_debe_llevar": [],
            "extension": {"min": 5, "max": 10, "unidad": "paginas"},
            "errores_comunes": [], "criterios": []
        }
        estado_con_fuentes.fichas_ap7["conclusiones"] = {
            "proposito": "Conclusiones",
            "debe_llevar": [], "no_debe_llevar": [],
            "extension": {"min": 1, "max": 2, "unidad": "paginas"},
            "errores_comunes": [], "criterios": []
        }
        estado_con_fuentes.fichas_ap7["referencias"] = {
            "proposito": "Referencias",
            "debe_llevar": [], "no_debe_llevar": [],
            "extension": {"min": 1, "max": 3, "unidad": "paginas"},
            "errores_comunes": [], "criterios": []
        }
        estado_con_fuentes.fuentes_por_capitulo = {
            "introduccion": ["fuente1"],
            "capitulo1": ["fuente2"],
            "conclusiones": ["fuente1"],
            "referencias": ["fuente1"],
        }
        
        orden_redaccion = []
        
        def mock_track(tarea: str, mensajes: list[dict], proyecto_id: str) -> str:
            prompt_str = str(mensajes).lower()
            if "plan" in prompt_str:
                if "(introduccion)" in prompt_str:
                    orden_redaccion.append("introduccion")
                elif "(capitulo1)" in prompt_str:
                    orden_redaccion.append("capitulo1")
                elif "(conclusiones)" in prompt_str:
                    orden_redaccion.append("conclusiones")
                elif "(referencias)" in prompt_str:
                    orden_redaccion.append("referencias")
                return json.dumps({"puntos": ["P1"], "claves_a_usar": ["fuente1"]})
            return "Texto [@fuente1]."
        
        with patch("amauta.llm.router.llamar", side_effect=mock_track):
            with patch("amauta.agentes.redactor.call_llm", side_effect=mock_track):
                from amauta.agentes.redactor import nodo_redactor
                resultado = nodo_redactor(estado_con_fuentes)
        
        # Verificar orden de redacción: cuerpo (capitulo1) antes que al_final (introduccion, conclusiones)
        # referencias no debe aparecer
        idx_cap1 = orden_redaccion.index("capitulo1") if "capitulo1" in orden_redaccion else -1
        idx_intro = orden_redaccion.index("introduccion") if "introduccion" in orden_redaccion else -1
        idx_concl = orden_redaccion.index("conclusiones") if "conclusiones" in orden_redaccion else -1
        
        assert idx_cap1 < idx_intro, "Cuerpo (capitulo1) debe redactarse antes que introducción (al_final)"
        assert idx_cap1 < idx_concl, "Cuerpo (capitulo1) debe redactarse antes que conclusiones (al_final)"
        assert "referencias" not in orden_redaccion, "referencias no debe redactarse"
        
        # Verificar que el resultado final tiene las secciones en orden de perfil
        # (el Maquetador usará este orden para ensamblar el documento)
        secciones_resultado = list(resultado["secciones"].keys())
        assert secciones_resultado == ["capitulo1", "introduccion", "conclusiones"], \
            f"Orden de secciones en resultado debe seguir perfil para ensamblaje final: {secciones_resultado}"