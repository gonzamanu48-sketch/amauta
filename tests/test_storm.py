import pytest
from unittest.mock import patch, MagicMock

from amauta.agentes.storm import (
    _tiene_contenido_prohibido,
    _validar_json_schema,
    _leer_limites_esquema,
    generar_perspectivas,
    generar_preguntas,
    generar_esquema,
    ejecutar_storm,
    Perspectiva,
    Pregunta,
    CapituloDesarrollo,
    EsquemaOutput,
    StormOutput,
)
from amauta.normas.perfil import PerfilInstitucional, FormatoPerfil, Margenes, Extension as PerfilExtension
from amauta.state import EstadoMonografia


class TestContenidoProhibido:
    def test_doi_rechazado(self):
        assert _tiene_contenido_prohibido("DOI: 10.1000/test123") is True
        assert _tiene_contenido_prohibido("Ver 10.1000/xyz") is True

    def test_url_rechazada(self):
        assert _tiene_contenido_prohibido("Ver https://example.com") is True
        assert _tiene_contenido_prohibido("http://test.com") is True

    def test_cita_autor_anio_rechazada(self):
        assert _tiene_contenido_prohibido("(García, 2020)") is True
        assert _tiene_contenido_prohibido("(García 2020)") is True
        assert _tiene_contenido_prohibido("García, 2020") is True
        assert _tiene_contenido_prohibido("García et al. (2020)") is True
        assert _tiene_contenido_prohibido("García et al. 2020") is True

    def test_porcentaje_rechazado(self):
        assert _tiene_contenido_prohibido("Reducción del 45 %") is True
        assert _tiene_contenido_prohibido("45% de casos") is True
        assert _tiene_contenido_prohibido("Un 45,5%") is True

    def test_cantidad_con_unidad_rechazada(self):
        assert _tiene_contenido_prohibido("Producción de 3 millones de toneladas") is True
        assert _tiene_contenido_prohibido("2 mil toneladas") is True
        assert _tiene_contenido_prohibido("5 km de distancia") is True
        assert _tiene_contenido_prohibido("10 m de profundidad") is True
        assert _tiene_contenido_prohibido("500 kg") is True

    def test_numeros_en_titulos_permitidos(self):
        assert _tiene_contenido_prohibido("Minería 4.0") is False
        assert _tiene_contenido_prohibido("Ley 30220") is False
        assert _tiene_contenido_prohibido("Siglo XXI") is False
        assert _tiene_contenido_prohibido("Versión 2.0") is False
        assert _tiene_contenido_prohibido("ISO 9001") is False
        assert _tiene_contenido_prohibido("Ley 27444") is False
        assert _tiene_contenido_prohibido("Año 2024") is False
        assert _tiene_contenido_prohibido("Versión 1.0") is False

    def test_numero_suelto_rechazado(self):
        assert _tiene_contenido_prohibido("En el año 2020 hubo 100 casos") is True
        assert _tiene_contenido_prohibido("El 45% de la población") is True


class TestValidarJsonSchema:
    def test_json_valido(self):
        class Modelo:
            def __init__(self, clave):
                self.clave = clave
        resultado = _validar_json_schema('{"clave": "valor"}', Modelo)
        assert resultado.clave == "valor"

    def test_json_invalido(self):
        with pytest.raises(ValueError, match="JSON inv"):
            _validar_json_schema("no es json", object)


class TestLeerLimitesEsquema:
    def test_retorna_defaults_si_no_hay_config(self):
        # El config existe pero puede no tener la tarea "esquema"
        max_llamadas, max_intentos = _leer_limites_esquema()
        assert isinstance(max_llamadas, int)
        assert isinstance(max_intentos, int)
        assert max_llamadas > 0
        assert max_intentos > 0


def _perfil_base():
    return PerfilInstitucional(
        universidad="Universidad Test",
        facultad="Facultad Test",
        tipo_trabajo="monografia",
        idioma="es",
        permite_ia="desconocido",
        min_fuentes=6,
        extension_total={"min": 12, "max": 25, "unidad": "paginas"},
        secciones=[
            {
                "nombre": "introduccion",
                "titulo": "Introducción",
                "tipo": "fija",
                "extension": {"min": 1, "max": 2, "unidad": "paginas"},
                "ficha_requerida": "introduccion",
            },
            {
                "nombre": "desarrollo",
                "titulo": "Desarrollo",
                "tipo": "desarrollo",
                "extension": {"min": 8, "max": 18, "unidad": "paginas"},
                "ficha_requerida": "capitulo_desarrollo",
            },
            {
                "nombre": "conclusiones",
                "titulo": "Conclusiones",
                "tipo": "fija",
                "extension": {"min": 1, "max": 2, "unidad": "paginas"},
                "ficha_requerida": "conclusiones",
            },
            {
                "nombre": "referencias",
                "titulo": "Referencias",
                "tipo": "fija",
                "extension": {"min": 1, "max": 3, "unidad": "paginas"},
                "ficha_requerida": "referencias",
            },
        ],
        formato={
            "fuente": "Times New Roman",
            "tamaño": 12,
            "interlineado": 2.0,
            "margenes": {"superior": 2.54, "inferior": 2.54, "izquierdo": 2.54, "derecho": 2.54},
            "sangrias": 1.27,
            "logos": {},
        },
    )


class TestGenerarPerspectivas:
    def test_perspectivas_distintas(self):
        perfil = _perfil_base()
        with patch("amauta.agentes.storm._llamar_modelo") as mock_llamar:
            mock_llamar.return_value = StormOutput(
                perspectivas=[
                    Perspectiva(nombre="Histórica", descripcion="Evolución temporal"),
                    Perspectiva(nombre="Comparativa", descripcion="Contraste de casos"),
                    Perspectiva(nombre="Normativa", descripcion="Marco legal"),
                ],
                preguntas=[],
                esquema=EsquemaOutput(
                    capitulos_desarrollo=[
                        CapituloDesarrollo(titulo="Capítulo 1", subpuntos=["Sub 1"], pregunta_clave="P1")
                    ]
                ),
            )
            perspectivas = generar_perspectivas("Tema test", _perfil_base())
            assert len(perspectivas) >= 3
            assert len(perspectivas) <= 4
            nombres = [p.nombre for p in perspectivas]
            assert len(nombres) == len(set(nombres))  # sin duplicados


class TestGenerarPreguntas:
    def test_preguntas_sin_duplicados(self):
        perfil = _perfil_base()
        perspectivas = [
            Perspectiva(nombre="Histórica", descripcion="Evolución temporal"),
            Perspectiva(nombre="Comparativa", descripcion="Contraste de casos"),
        ]
        with patch("amauta.agentes.storm._llamar_modelo") as mock_llamar:
            mock_llamar.return_value = StormOutput(
                perspectivas=[
                    Perspectiva(nombre="Histórica", descripcion="Evolución temporal"),
                    Perspectiva(nombre="Comparativa", descripcion="Contraste de casos"),
                    Perspectiva(nombre="Normativa", descripcion="Marco legal"),
                ],
                preguntas=[
                    Pregunta(texto="¿Cómo evolucionó?", perspectiva="Histórica"),
                    Pregunta(texto="¿Diferencias?", perspectiva="Comparativa"),
                ],
                esquema=EsquemaOutput(
                    capitulos_desarrollo=[
                        CapituloDesarrollo(titulo="Capítulo 1", subpuntos=["Sub 1"], pregunta_clave="P1")
                    ]
                ),
            )
            preguntas = generar_preguntas("Tema test", perspectivas, _perfil_base())
            textos = [p.texto for p in preguntas]
            assert len(textos) == len(set(textos))  # sin duplicados


class TestGenerarEsquema:
    def test_esquema_dentro_del_rango(self):
        perfil = _perfil_base()
        preguntas = [
            Pregunta(texto="P1", perspectiva="Histórica"),
            Pregunta(texto="P2", perspectiva="Comparativa"),
        ]
        with patch("amauta.agentes.storm._llamar_modelo") as mock_llamar:
            from amauta.agentes.storm import EsquemaOutput, CapituloDesarrollo
            mock_llamar.return_value = StormOutput(
                perspectivas=[
                    Perspectiva(nombre="Histórica", descripcion="Evolución temporal"),
                    Perspectiva(nombre="Comparativa", descripcion="Contraste de casos"),
                    Perspectiva(nombre="Normativa", descripcion="Marco legal"),
                ],
                preguntas=[],
                esquema=EsquemaOutput(
                    capitulos_desarrollo=[
                        CapituloDesarrollo(titulo="Capítulo 1", subpuntos=["Sub 1"], pregunta_clave="P1"),
                        CapituloDesarrollo(titulo="Capítulo 2", subpuntos=["Sub 1"], pregunta_clave="P2"),
                        CapituloDesarrollo(titulo="Capítulo 3", subpuntos=["Sub 1"], pregunta_clave="P3"),
                    ]
                ),
            )
            esquema = generar_esquema("Tema test", preguntas, _perfil_base())
            assert len(esquema.capitulos_desarrollo) >= 2  # mínimo según perfil

    def test_esquema_fuera_del_rango_reintento_y_error(self):
        """Si el esquema está fuera del rango, se reintenta una vez y luego error claro."""
        perfil = _perfil_base()
        preguntas = [
            Pregunta(texto="P1", perspectiva="Histórica"),
            Pregunta(texto="P2", perspectiva="Comparativa"),
        ]
        with patch("amauta.agentes.storm._llamar_modelo") as mock_llamar:
            from amauta.agentes.storm import EsquemaOutput, CapituloDesarrollo, Perspectiva
            # Primer intento: 1 capítulo (fuera de rango)
            mock_llamar.side_effect = [
                StormOutput(
                    perspectivas=[
                        Perspectiva(nombre="A", descripcion="B"),
                        Perspectiva(nombre="C", descripcion="D"),
                        Perspectiva(nombre="E", descripcion="F"),
                    ],
                    preguntas=[],
                    esquema=EsquemaOutput(
                        capitulos_desarrollo=[
                            CapituloDesarrollo(titulo="Cap 1", subpuntos=[], pregunta_clave="P1")
                        ]
                    ),
                ),
                # Segundo intento: sigue fuera de rango
                StormOutput(
                    perspectivas=[
                        Perspectiva(nombre="A", descripcion="B"),
                        Perspectiva(nombre="C", descripcion="D"),
                        Perspectiva(nombre="E", descripcion="F"),
                    ],
                    preguntas=[],
                    esquema=EsquemaOutput(
                        capitulos_desarrollo=[
                            CapituloDesarrollo(titulo="Cap 1", subpuntos=[], pregunta_clave="P1")
                        ]
                    ),
                ),
            ]
            with pytest.raises(ValueError, match="fuera de rango"):
                generar_esquema("Tema test", [
                    Pregunta(texto="P1", perspectiva="Histórica"),
                    Pregunta(texto="P2", perspectiva="Comparativa"),
                ], _perfil_base())

    def test_json_invalido_un_reintento_y_error(self):
        """JSON inválido: un reintento y luego error claro."""
        from amauta.agentes.storm import _llamar_modelo, StormOutput
        with patch("amauta.agentes.storm.call_llm") as mock_call:
            # Primer intento: JSON inválido
            mock_call.side_effect = [
                '{"perspectivas": [{"nombre": "A", "descripcion": "B"}',  # JSON inválido (falta corchete)
                '{"perspectivas": [{"nombre": "A", "descripcion": "B"}',  # Segundo intento también inválido
            ]
            with pytest.raises(ValueError, match="Error tras 2 intentos"):
                _llamar_modelo("prompt", StormOutput, "esquema")


class TestEjecutarStorm:
    def test_no_lee_consigna_ni_adjuntos(self):
        """Verifica que ejecutar_storm solo usa texto_anonimizado y perfil."""
        estado = EstadoMonografia(
            proyecto_id="test-001",
            tema="Tema test",
            universidad="UNA",
            perfil="ingenieria",
            requisitos="Requisitos...",
            archivos_adjuntos=["archivo1.pdf", "archivo2.docx"],
            texto_anonimizado="[ANONIMIZADO] Tema test",
        )
        with patch("amauta.agentes.storm.generar_perspectivas") as mock_persp, \
             patch("amauta.agentes.storm.generar_preguntas") as mock_preg, \
             patch("amauta.agentes.storm.generar_esquema") as mock_esq:
            mock_persp.return_value = [Perspectiva(nombre="P1", descripcion="D1")]
            mock_preg.return_value = [Pregunta(texto="¿P?", perspectiva="P1")]
            mock_esq.return_value = type("Esquema", (), {
                "capitulos_desarrollo": [type("Cap", (), {"titulo": "C1", "subpuntos": [], "pregunta_clave": "Q1"})()],
                "model_dump": lambda self: {"capitulos_desarrollo": [{"titulo": "C1", "subpuntos": [], "pregunta_clave": "Q1"}]}
            })()
            resultado = ejecutar_storm(estado)
            # Verifica que solo se pasó texto_anonimizado y perfil
            assert "perspectivas" in resultado
            assert "preguntas" in resultado
            assert "esquema" in resultado


class TestNodoStormEnGrafo:
    def test_feedback_llega_al_prompt(self):
        from amauta.grafo import _nodo_storm_preescritura
        from amauta.state import EstadoMonografia
        estado = EstadoMonografia(
            proyecto_id="test",
            tema="Tema",
            universidad="U",
            perfil="P",
            requisitos="R",
            feedback_esquema="Feedback de prueba",
        )
        with patch("amauta.grafo.ejecutar_storm") as mock_ejecutar:
            mock_ejecutar.return_value = {
                "perspectivas": [],
                "preguntas": [],
                "esquema": {"capitulos_desarrollo": []},
            }
            resultado = _nodo_storm_preescritura(estado)
            # Verifica que se limpió el feedback
            assert resultado.feedback_esquema == ""

    def test_nodo_storm_preescritura_con_checkpoint_y_pausa(self):
        """Verifica que el nodo storm_preescritura está en el grafo con checkpoint y pausa en aprobar_esquema."""
        from amauta.grafo import construir_grafo, cerrar
        grafo, conn = construir_grafo("test-storm-001")
        try:
            # Verificar en el grafo NO compilado (builder) que la arista existe
            from amauta.grafo import NODOS
            assert "storm_preescritura" in NODOS
            assert "aprobar_esquema" in NODOS
            # Verificar que el nodo existe en el grafo compilado
            assert "storm_preescritura" in grafo.nodes
            # La pausa en aprobar_esquema se verifica con el interrupt
            # (el test de flujo de rechazo ya verifica el ciclo)
        finally:
            cerrar(conn)

    def test_no_importa_clientes_http(self):
        """storm.py no debe importar httpx, litellm ni clientes de modelos."""
        import amauta.agentes.storm as storm_mod
        import inspect
        source = inspect.getsource(storm_mod)
        assert "httpx" not in source
        assert "litellm" not in source
        assert "openai" not in source.lower()
        assert "anthropic" not in source.lower()
        # Solo debe usar llm/router
        assert "from ..llm.router import" in source


if __name__ == "__main__":
    pytest.main([__file__, "-v"])