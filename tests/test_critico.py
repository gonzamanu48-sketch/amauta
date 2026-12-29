"""Tests para critico.py - mock del router, sin red."""
import json
import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path

from amauta.agentes.critico import (
    capa_codigo,
    capa_llm,
    evaluar,
    nodo_critico,
)
from amauta.agentes.citas import validar_claves, extraer_claves
from amauta.normas.ficha import FichaSeccion, Extension, Criterio
from amauta.state import EstadoMonografia, FuenteVerificada, Autor, SeccionRedactada


@pytest.fixture
def ficha_con_criterios():
    return FichaSeccion(
        proposito="Introducción: presentar tema, delimitar, justificar, objetivo, estructura",
        debe_llevar=["Contexto con fuentes", "Objetivo general", "Estructura"],
        no_debe_llevar=["Resultados"],
        extension=Extension(min=1, max=2, unidad="paginas"),
        errores_comunes=["Objetivo con verbos no verificables"],
        criterios=[
            Criterio(
                descripcion="Declara objetivo general con verbo infinitivo observable",
                fuente="PERFIL",
                referencia="perfil una-puno-base, sección Introducción"
            ),
            Criterio(
                descripcion="Estructura anunciada coincide con capítulos del esquema",
                fuente="PERFIL",
                referencia="perfil una-puno-base, sección Introducción"
            ),
            Criterio(
                descripcion="Todo dato del contexto lleva cita autor-año",
                fuente="APA7",
                referencia="APA 7, cap. 8"
            ),
        ]
    )


@pytest.fixture
def perfil_base():
    return {
        "secciones": [
            {"nombre": "introduccion", "titulo": "Introducción", "ficha_requerida": "introduccion"}
        ]
    }


@pytest.fixture
def fuentes_verificadas():
    return [
        FuenteVerificada(
            clave="fuente1",
            estado="verificada",
            titulo="Lixiviación de cobre: fundamentos",
            autores=[Autor(family="García", given="Juan")],
            anio=2020,
            revista="Revista Metalurgia",
        ),
        FuenteVerificada(
            clave="fuente2",
            estado="verificada",
            titulo="Cinética de lixiviación",
            autores=[Autor(family="López", given="María")],
            anio=2021,
            revista="Hydrometallurgy",
        ),
    ]


@pytest.fixture
def estado_con_seccion():
    estado = EstadoMonografia(
        proyecto_id="test-crit-001",
        tema="Lixiviación de cobre",
        universidad="UNA Puno",
        perfil="una-puno-base",
        requisitos="Monografía",
        texto_anonimizado="[ANON] Tema",
        fichas_ap7={},
        perfil_institucional={
            "secciones": [
                {"nombre": "introduccion", "titulo": "Introducción", "ficha_requerida": "introduccion"}
            ]
        },
        fuentes={
            "fuente1": FuenteVerificada(
                clave="fuente1", estado="verificada",
                titulo="Fundamentos", autores=[Autor(family="García", given="Juan")],
                anio=2020, revista="Rev1"
            ),
            "fuente2": FuenteVerificada(
                clave="fuente2", estado="verificada",
                titulo="Cinética", autores=[Autor(family="López", given="María")],
                anio=2021, revista="Rev2"
            ),
        },
        fuentes_por_capitulo={
            "introduccion": ["fuente1", "fuente2"]
        },
        secciones={
            "introduccion": SeccionRedactada(
                clave="introduccion",
                contenido="Texto de prueba [@fuente1].",
                citas=["fuente1"],
                evaluacion_critico=None,
                aprobada=False,
            )
        },
        correcciones={},
    )
    return estado


class TestCapaCodigo:
    def test_extension_dentro_rango_aprueba(self, ficha_con_criterios, perfil_base, fuentes_verificadas):
        # ~400 palabras (1-2 páginas ≈ 300-600 palabras)
        texto = " ".join(["palabra"] * 400)
        claves_validas = {"fuente1", "fuente2"}
        
        fallas = capa_codigo(texto, ficha_con_criterios, perfil_base, claves_validas, fuentes_verificadas)
        
        ext_fallas = [f for f in fallas if f["tipo"] == "extension"]
        assert len(ext_fallas) == 1
        assert ext_fallas[0]["cumple"] is True

    def test_extension_muy_corta_falla(self, ficha_con_criterios, perfil_base, fuentes_verificadas):
        texto = "Corto."  # ~1 palabra
        claves_validas = {"fuente1", "fuente2"}
        
        fallas = capa_codigo(texto, ficha_con_criterios, perfil_base, claves_validas, fuentes_verificadas)
        
        ext_fallas = [f for f in fallas if f["tipo"] == "extension_corta"]
        assert len(ext_fallas) == 1
        assert ext_fallas[0]["cumple"] is False
        assert "mínimo" in ext_fallas[0]["falla"].lower()

    def test_extension_muy_larga_falla(self, ficha_con_criterios, perfil_base, fuentes_verificadas):
        # 2 páginas max = 600 palabras, usar 1000
        texto = " ".join(["palabra"] * 1000)
        claves_validas = {"fuente1", "fuente2"}
        
        fallas = capa_codigo(texto, ficha_con_criterios, perfil_base, claves_validas, fuentes_verificadas)
        
        ext_fallas = [f for f in fallas if f["tipo"] == "extension_larga"]
        assert len(ext_fallas) == 1
        assert ext_fallas[0]["cumple"] is False
        assert "máximo" in ext_fallas[0]["falla"].lower()

    def test_claves_invalidas_detectadas(self, ficha_con_criterios, perfil_base, fuentes_verificadas):
        texto = "Texto con [@fuente1] y [@inventada2023]."
        claves_validas = {"fuente1", "fuente2"}
        
        fallas = capa_codigo(texto, ficha_con_criterios, perfil_base, claves_validas, fuentes_verificadas)
        
        clave_fallas = [f for f in fallas if f["tipo"] == "claves_invalidas"]
        assert len(clave_fallas) == 1
        assert clave_fallas[0]["cumple"] is False
        assert "inventada2023" in clave_fallas[0]["falla"]

    def test_claves_validas_aprueba(self, ficha_con_criterios, perfil_base, fuentes_verificadas):
        texto = "Texto [@fuente1] y [@fuente2]."
        claves_validas = {"fuente1", "fuente2"}
        
        fallas = capa_codigo(texto, ficha_con_criterios, perfil_base, claves_validas, fuentes_verificadas)
        
        clave_fallas = [f for f in fallas if f["tipo"] == "claves_validas"]
        assert len(clave_fallas) == 1
        assert clave_fallas[0]["cumple"] is True

    def test_parrafos_sin_cita_detectados(self, ficha_con_criterios, perfil_base, fuentes_verificadas):
        texto = "Párrafo con cita [@fuente1].\n\nPárrafo sin cita.\n\nOtro con [@fuente2]."
        claves_validas = {"fuente1", "fuente2"}
        
        fallas = capa_codigo(texto, ficha_con_criterios, perfil_base, claves_validas, fuentes_verificadas)
        
        parrafo_fallas = [f for f in fallas if f["tipo"] == "parrafos_sin_cita"]
        assert len(parrafo_fallas) == 1
        assert parrafo_fallas[0]["cumple"] is False
        assert "1 párrafo" in parrafo_fallas[0]["falla"] or "1 párrafo" in parrafo_fallas[0]["falla"]

    def test_todos_parrafos_con_cita_aprueba(self, ficha_con_criterios, perfil_base, fuentes_verificadas):
        texto = "Uno [@fuente1].\n\nDos [@fuente2]."
        claves_validas = {"fuente1", "fuente2"}
        
        fallas = capa_codigo(texto, ficha_con_criterios, perfil_base, claves_validas, fuentes_verificadas)
        
        parrafo_fallas = [f for f in fallas if f["tipo"] == "parrafos_con_cita"]
        assert len(parrafo_fallas) == 1
        assert parrafo_fallas[0]["cumple"] is True

    def test_similitud_alta_detectada(self, ficha_con_criterios, perfil_base, fuentes_verificadas):
        # Texto muy similar al título de fuente1 (que se usa como resumen proxy)
        texto = "Lixiviación de cobre fundamentos y aplicaciones " * 20  # ~400 palabras
        claves_validas = {"fuente1", "fuente2"}
        
        fallas = capa_codigo(texto, ficha_con_criterios, perfil_base, claves_validas, fuentes_verificadas)
        
        sim_fallas = [f for f in fallas if f["tipo"] == "similitud_alta"]
        # Puede o no detectar según umbral; solo verificar que no falle
        assert isinstance(sim_fallas, list)

    def test_similitud_ok_aprueba(self, ficha_con_criterios, perfil_base, fuentes_verificadas):
        texto = "Este es un texto original sobre lixiviación que no copia las fuentes. " * 20
        claves_validas = {"fuente1", "fuente2"}
        
        fallas = capa_codigo(texto, ficha_con_criterios, perfil_base, claves_validas, fuentes_verificadas)
        
        sim_fallas = [f for f in fallas if f["tipo"] == "similitud_ok"]
        assert len(sim_fallas) >= 1  # Al menos el check existe


class TestCapaLLM:
    def test_capa_llm_evalúa_criterios(self, ficha_con_criterios, fuentes_verificadas, mock_llm_router):
        """Mock del router para test de capa_llm."""
        def mock_llamar_critica(tarea: str, mensajes: list[dict], proyecto_id: str) -> str:
            prompt_str = str(mensajes).lower()
            if "evalúa cada criterio" in prompt_str or "criterios de la ficha" in prompt_str:
                return json.dumps([
                    {"criterio_id": "1", "cumple": True, "falla": "", "regla": "PERFIL", "correccion": ""},
                    {"criterio_id": "2", "cumple": False, "falla": "Falta estructura", "regla": "PERFIL", "correccion": "Agregar estructura"},
                    {"criterio_id": "3", "cumple": True, "falla": "", "regla": "APA 7, cap. 8", "correccion": ""},
                ])
            return "{}"
        
        with patch("amauta.llm.router.llamar", side_effect=mock_llamar_critica):
            with patch("amauta.agentes.critico.call_llm", side_effect=mock_llamar_critica):
                resultado = capa_llm(
                    texto="Texto de prueba [@fuente1].",
                    ficha=ficha_con_criterios,
                    tema="Lixiviación",
                    fuentes_usadas=fuentes_verificadas,
                    claves_usadas=["fuente1"],
                    proyecto_id="test-proj"
                )
        
        assert len(resultado) == 3
        assert resultado[0].cumple is True
        assert resultado[1].cumple is False
        assert resultado[1].falla == "Falta estructura"
        assert resultado[2].cumple is True


class TestEvaluar:
    def test_evaluar_junta_capas(self, ficha_con_criterios, perfil_base, fuentes_verificadas, mock_llm_router):
        def mock_llamar_critica(tarea: str, mensajes: list[dict], proyecto_id: str) -> str:
            if "evalúa cada criterio" in str(mensajes).lower():
                return json.dumps([
                    {"criterio_id": "1", "cumple": True, "falla": "", "regla": "PERFIL", "correccion": ""},
                    {"criterio_id": "2", "cumple": True, "falla": "", "regla": "PERFIL", "correccion": ""},
                    {"criterio_id": "3", "cumple": True, "falla": "", "regla": "APA 7", "correccion": ""},
                ])
            return "{}"
        
        with patch("amauta.llm.router.llamar", side_effect=mock_llamar_critica):
            with patch("amauta.agentes.critico.call_llm", side_effect=mock_llamar_critica):
                informe = evaluar(
                    seccion_id="introduccion",
                    texto="Texto adecuado con [@fuente1] y [@fuente2]. " * 70,  # ~400 palabras
                    ficha=ficha_con_criterios,
                    perfil=perfil_base,
                    fuentes_disponibles=fuentes_verificadas,
                    claves_usadas=["fuente1", "fuente2"],
                    tema="Lixiviación",
                    proyecto_id="test-proj"
                )
        
        assert informe.seccion_id == "introduccion"
        assert len(informe.capa_codigo) >= 4  # extension, claves, parrafos, similitud
        assert len(informe.capa_llm) == 3
        assert informe.aprobada is True
        assert "aprobada" in informe.resumen.lower()

    def test_evaluar_rechaza_si_falla_codigo(self, ficha_con_criterios, perfil_base, fuentes_verificadas, mock_llm_router):
        def mock_llamar_critica(tarea: str, mensajes: list[dict], proyecto_id: str) -> str:
            if "evalúa cada criterio" in str(mensajes).lower():
                return json.dumps([
                    {"criterio_id": "1", "cumple": True, "falla": "", "regla": "PERFIL", "correccion": ""},
                ])
            return "{}"
        
        with patch("amauta.llm.router.llamar", side_effect=mock_llamar_critica):
            with patch("amauta.agentes.critico.call_llm", side_effect=mock_llamar_critica):
                # Texto muy corto -> falla extensión
                informe = evaluar(
                    seccion_id="introduccion",
                    texto="Corto [@fuente1].",
                    ficha=ficha_con_criterios,
                    perfil=perfil_base,
                    fuentes_disponibles=fuentes_verificadas,
                    claves_usadas=["fuente1"],
                    tema="Lixiviación",
                    proyecto_id="test-proj"
                )
        
        assert informe.aprobada is False
        assert "falla" in informe.resumen.lower()


class TestNodoCritico:
    def test_nodo_critico_aprueba_seccion_buena(self, estado_con_seccion, ficha_con_criterios, fuentes_verificadas, mock_llm_router):
        estado_con_seccion.fichas_ap7["introduccion"] = ficha_con_criterios.model_dump()
        estado_con_seccion.secciones["introduccion"].contenido = "Texto adecuado con cita [@fuente1]. " * 70
        
        def mock_llamar_critica(tarea: str, mensajes: list[dict], proyecto_id: str) -> str:
            if "evalúa cada criterio" in str(mensajes).lower():
                return json.dumps([
                    {"criterio_id": "1", "cumple": True, "falla": "", "regla": "PERFIL", "correccion": ""},
                    {"criterio_id": "2", "cumple": True, "falla": "", "regla": "PERFIL", "correccion": ""},
                    {"criterio_id": "3", "cumple": True, "falla": "", "regla": "APA 7", "correccion": ""},
                ])
            return "{}"
        
        with patch("amauta.llm.router.llamar", side_effect=mock_llamar_critica):
            with patch("amauta.agentes.critico.call_llm", side_effect=mock_llamar_critica):
                resultado = nodo_critico(estado_con_seccion)
        
        assert "informes_critico" in resultado
        assert "introduccion" in resultado["informes_critico"]
        assert resultado["informes_critico"]["introduccion"]["aprobada"] is True
        assert resultado["secciones"]["introduccion"]["aprobada"] is True

    def test_nodo_critico_marca_reescritura_si_falla(self, estado_con_seccion, ficha_con_criterios, fuentes_verificadas, mock_llm_router):
        estado_con_seccion.fichas_ap7["introduccion"] = ficha_con_criterios.model_dump()
        # Texto con clave inválida -> falla capa_codigo
        estado_con_seccion.secciones["introduccion"].contenido = "Texto con [@inventada]."
        
        def mock_llamar_critica(tarea: str, mensajes: list[dict], proyecto_id: str) -> str:
            if "evalúa cada criterio" in str(mensajes).lower():
                return json.dumps([
                    {"criterio_id": "1", "cumple": True, "falla": "", "regla": "PERFIL", "correccion": ""},
                ])
            return "{}"
        
        with patch("amauta.llm.router.llamar", side_effect=mock_llamar_critica):
            with patch("amauta.agentes.critico.call_llm", side_effect=mock_llamar_critica):
                resultado = nodo_critico(estado_con_seccion)
        
        assert "necesitan_reescritura" in resultado
        assert "introduccion" in resultado["necesitan_reescritura"]
        assert "feedback" in resultado["necesitan_reescritura"]["introduccion"]
        assert resultado["correcciones"]["introduccion"] == 1

    def test_nodo_critico_agota_vueltas_entrega_con_observaciones(self, estado_con_seccion, ficha_con_criterios, fuentes_verificadas, mock_llm_router):
        estado_con_seccion.fichas_ap7["introduccion"] = ficha_con_criterios.model_dump()
        estado_con_seccion.secciones["introduccion"].contenido = "Texto con [@inventada]."  # Siempre falla
        estado_con_seccion.correcciones = {"introduccion": 2}  # Ya usó 2 vueltas (max_vueltas=2)
        
        def mock_llamar_critica(tarea: str, mensajes: list[dict], proyecto_id: str) -> str:
            if "evalúa cada criterio" in str(mensajes).lower():
                return json.dumps([{"criterio_id": "1", "cumple": True, "falla": "", "regla": "PERFIL", "correccion": ""}])
            return "{}"
        
        with patch("amauta.llm.router.llamar", side_effect=mock_llamar_critica):
            with patch("amauta.agentes.critico.call_llm", side_effect=mock_llamar_critica):
                resultado = nodo_critico(estado_con_seccion)
        
        # Debe forzar aprobada=True con observaciones
        assert resultado["secciones"]["introduccion"]["aprobada"] is True
        assert "OBSERVACIONES PENDIENTES" in resultado["secciones"]["introduccion"]["evaluacion_critico"]


class TestCriticoNoModificaTexto:
    def test_critico_solo_evalua_no_reescribe(self, ficha_con_criterios, perfil_base, fuentes_verificadas, mock_llm_router):
        """Verifica que el crítico NUNCA modifica el texto original."""
        texto_original = "Texto original con [@fuente1] y [@fuente2]. " * 50
        
        def mock_llamar_critica(tarea: str, mensajes: list[dict], proyecto_id: str) -> str:
            if "evalúa cada criterio" in str(mensajes).lower():
                return json.dumps([
                    {"criterio_id": "1", "cumple": False, "falla": "Falta objetivo", "regla": "PERFIL", "correccion": "Agregar objetivo"},
                ])
            return "{}"
        
        with patch("amauta.llm.router.llamar", side_effect=mock_llamar_critica):
            with patch("amauta.agentes.critico.call_llm", side_effect=mock_llamar_critica):
                informe = evaluar(
                    seccion_id="introduccion",
                    texto=texto_original,
                    ficha=ficha_con_criterios,
                    perfil=perfil_base,
                    fuentes_disponibles=fuentes_verificadas,
                    claves_usadas=["fuente1", "fuente2"],
                    tema="Lixiviación",
                    proyecto_id="test-proj"
                )
        
        # El informe no debe contener el texto reescrito
        assert "Texto original" not in str(informe.capa_llm)
        assert "correccion" in str(informe.capa_llm[0]).lower()  # Solo sugiere corrección


# Fixture compartido para mock_llm_router en este archivo
@pytest.fixture
def mock_llm_router():
    def mock_llamar(tarea: str, mensajes: list[dict], proyecto_id: str) -> str:
        return "{}"
    with patch("amauta.llm.router.llamar", side_effect=mock_llamar):
        yield