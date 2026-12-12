import pytest
from amauta.normas.perfil import (
    PerfilInstitucional, SeccionPerfil, FormatoPerfil, Margenes, Extension, Extension as ExtensionPerfil
)


class TestMargenes:
    def test_margenes_validos(self):
        m = Margenes(superior=3.0, inferior=3.0, izquierdo=3.5, derecho=2.5)
        assert m.superior == 3.0

    def test_margenes_cero_falla(self):
        with pytest.raises(ValueError, match="greater than 0"):
            Margenes(superior=0, inferior=3.0, izquierdo=3.5, derecho=2.5)


class TestFormatoPerfil:
    def test_formato_valido(self):
        f = FormatoPerfil(
            fuente="Times New Roman",
            tamaño=12,
            interlineado=1.5,
            margenes=Margenes(superior=3.0, inferior=3.0, izquierdo=3.5, derecho=2.5),
            sangrias=1.25
        )
        assert f.fuente == "Times New Roman"
        assert f.tamaño == 12


class TestExtension:
    def test_extension_valida(self):
        e = Extension(min=2, max=5, unidad="paginas")
        assert e.min == 2
        assert e.max == 5

    def test_extension_max_menor_min_falla(self):
        with pytest.raises(ValueError, match="max debe ser >="):
            Extension(min=10, max=5, unidad="paginas")

    def test_extension_unidad_invalida_falla(self):
        with pytest.raises(ValueError, match="unidad"):
            Extension(min=1, max=5, unidad="capitulos")


class TestSeccionPerfil:
    def test_seccion_fija_valida(self):
        s = SeccionPerfil(
            nombre="introduccion",
            titulo="Introducción",
            tipo="fija",
            extension=Extension(min=2, max=5, unidad="paginas"),
            ficha_requerida="introduccion"
        )
        assert s.nombre == "introduccion"
        assert s.tipo == "fija"

    def test_seccion_desarrollo_valida(self):
        s = SeccionPerfil(
            nombre="marco_teorico",
            titulo="Marco Teórico",
            tipo="desarrollo",
            extension=Extension(min=8, max=15, unidad="paginas"),
            ficha_requerida="marco_teorico"
        )
        assert s.tipo == "desarrollo"

    def test_seccion_nombre_invalido_falla(self):
        with pytest.raises(ValueError, match="nombre"):
            SeccionPerfil(
                nombre="introducción",  # tilde no permitida
                titulo="Introducción",
                tipo="fija",
                extension=Extension(min=2, max=5, unidad="paginas"),
                ficha_requerida="introduccion"
            )

    def test_seccion_ficha_requerida_invalida_falla(self):
        with pytest.raises(ValueError, match="ficha_requerida"):
            SeccionPerfil(
                nombre="introduccion",
                titulo="Introducción",
                tipo="fija",
                extension=Extension(min=2, max=5, unidad="paginas"),
                ficha_requerida="intro/duccion"  # slash no permitido
            )

    def test_seccion_ficha_requerida_con_puntos_falla(self):
        with pytest.raises(ValueError, match="ficha_requerida"):
            SeccionPerfil(
                nombre="introduccion",
                titulo="Introducción",
                tipo="fija",
                extension=Extension(min=2, max=5, unidad="paginas"),
                ficha_requerida="../introduccion"  # path traversal
            )

    def test_seccion_titulo_con_tildes_y_enyne(self):
        """El campo titulo acepta tildes y ñ (nombre no)."""
        s = SeccionPerfil(
            nombre="introduccion",
            titulo="Introducción y análisis",
            tipo="fija",
            extension=Extension(min=2, max=5, unidad="paginas"),
            ficha_requerida="introduccion"
        )
        assert s.titulo == "Introducción y análisis"

    def test_seccion_nombre_sin_tildes_pero_titulo_con_tildes(self):
        """nombre no permite tildes, pero titulo sí."""
        s = SeccionPerfil(
            nombre="introduccion",
            titulo="Introducción",
            tipo="fija",
            extension=Extension(min=2, max=5, unidad="paginas"),
            ficha_requerida="introduccion"
        )
        assert s.nombre == "introduccion"
        assert s.titulo == "Introducción"

    def test_seccion_titulo_con_enyne(self):
        s = SeccionPerfil(
            nombre="espanol",
            titulo="Español",
            tipo="fija",
            extension=Extension(min=2, max=5, unidad="paginas"),
            ficha_requerida="espanol"
        )
        assert s.titulo == "Español"

    def test_seccion_sin_titulo_falla(self):
        with pytest.raises(ValueError, match="titulo"):
            SeccionPerfil(
                nombre="introduccion",
                tipo="fija",
                extension=Extension(min=2, max=5, unidad="paginas"),
                ficha_requerida="introduccion"
            )


class TestPerfilInstitucional:
    def test_perfil_valido(self):
        p = PerfilInstitucional(
            universidad="Universidad Nacional del Altiplano",
            facultad="Facultad de Ingenieria",
            tipo_trabajo="monografia",
            idioma="es",
            permite_ia="desconocido",
            secciones=[
                SeccionPerfil(
                    nombre="introduccion",
                    titulo="Introducción",
                    tipo="fija",
                    extension=Extension(min=2, max=5, unidad="paginas"),
                    ficha_requerida="introduccion"
                ),
                SeccionPerfil(
                    nombre="marco_teorico",
                    titulo="Marco Teórico",
                    tipo="fija",
                    extension=Extension(min=8, max=15, unidad="paginas"),
                    ficha_requerida="marco_teorico"
                ),
            ],
            extension_total=Extension(min=40, max=80, unidad="paginas"),
            min_fuentes=30,
            formato=FormatoPerfil(
                fuente="Times New Roman",
                tamaño=12,
                interlineado=1.5,
                margenes={"superior": 3.0, "inferior": 3.0, "izquierdo": 3.5, "derecho": 2.5},
                sangrias=1.25
            )
        )
        assert p.universidad == "Universidad Nacional del Altiplano"
        assert len(p.secciones) == 2

    def test_perfil_secciones_duplicadas_falla(self):
        with pytest.raises(ValueError, match="duplicadas"):
            PerfilInstitucional(
                universidad="UNA",
                facultad="Facultad",
                tipo_trabajo="monografia",
                idioma="es",
                permite_ia="desconocido",
                secciones=[
                    SeccionPerfil(nombre="intro", titulo="Intro", tipo="fija", extension=Extension(min=2, max=5, unidad="paginas"), ficha_requerida="intro"),
                    SeccionPerfil(nombre="intro", titulo="Intro", tipo="fija", extension=Extension(min=2, max=5, unidad="paginas"), ficha_requerida="intro2"),
                ],
                extension_total=Extension(min=40, max=80, unidad="paginas"),
                min_fuentes=30,
                formato=FormatoPerfil(
                    fuente="Arial", tamaño=12, interlineado=1.5,
                    margenes={"superior": 3.0, "inferior": 3.0, "izquierdo": 3.5, "derecho": 2.5},
                    sangrias=1.25
                )
            )

    def test_perfil_permite_ia_desconocido(self):
        p = PerfilInstitucional(
            universidad="UNA",
            facultad="Facultad",
            tipo_trabajo="monografia",
            idioma="es",
            permite_ia="desconocido",
            secciones=[SeccionPerfil(nombre="intro", titulo="Intro", tipo="fija", extension=Extension(min=2, max=5, unidad="paginas"), ficha_requerida="intro")],
            extension_total=Extension(min=40, max=80, unidad="paginas"),
            min_fuentes=30,
            formato=FormatoPerfil(
                fuente="Arial", tamaño=12, interlineado=1.5,
                margenes={"superior": 3.0, "inferior": 3.0, "izquierdo": 3.5, "derecho": 2.5},
                sangrias=1.25
            )
        )
        assert p.permite_ia == "desconocido"

    def test_perfil_permite_ia_invalido_falla(self):
        with pytest.raises(ValueError, match="permite_ia"):
            PerfilInstitucional(
                universidad="UNA",
                facultad="Facultad",
                tipo_trabajo="monografia",
                idioma="es",
                permite_ia="talvez",
                secciones=[SeccionPerfil(nombre="intro", titulo="Intro", tipo="fija", extension=Extension(min=2, max=5, unidad="paginas"), ficha_requerida="intro")],
                extension_total=Extension(min=40, max=80, unidad="paginas"),
                min_fuentes=30,
                formato=FormatoPerfil(
                    fuente="Arial", tamaño=12, interlineado=1.5,
                    margenes={"superior": 3.0, "inferior": 3.0, "izquierdo": 3.5, "derecho": 2.5},
                    sangrias=1.25
                )
            )

    def test_perfil_campos_desconocidos_falla(self):
        with pytest.raises(ValueError, match="Extra inputs"):
            PerfilInstitucional(
                universidad="UNA",
                facultad="Facultad",
                tipo_trabajo="monografia",
                idioma="es",
                permite_ia="desconocido",
                secciones=[SeccionPerfil(nombre="intro", titulo="Intro", tipo="fija", extension=Extension(min=2, max=5, unidad="paginas"), ficha_requerida="intro")],
                extension_total=Extension(min=40, max=80, unidad="paginas"),
                min_fuentes=30,
                formato=FormatoPerfil(
                    fuente="Arial", tamaño=12, interlineado=1.5,
                    margenes={"superior": 3.0, "inferior": 3.0, "izquierdo": 3.5, "derecho": 2.5},
                    sangrias=1.25
                ),
                campo_extra="valor"
            )

    def test_perfil_yaml_vacio_falla(self):
        import yaml
        from amauta.normas.perfil import PerfilInstitucional
        with pytest.raises(Exception):
            PerfilInstitucional(**yaml.safe_load(""))