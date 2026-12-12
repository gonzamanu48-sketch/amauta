import pytest
from amauta.normas.ficha import FichaSeccion, Criterio, Extension


class TestCriterio:
    def test_criterio_valido_apa7(self):
        c = Criterio(
            descripcion="El objetivo general responde al problema",
            fuente="APA7",
            referencia="Manual APA 7, seccion 2.3"
        )
        assert c.fuente == "APA7"
        assert c.referencia == "Manual APA 7, seccion 2.3"

    def test_criterio_valido_perfil(self):
        c = Criterio(
            descripcion="Los objetivos son medibles",
            fuente="PERFIL",
            referencia="Reglamento UNA Puno, art. 15"
        )
        assert c.fuente == "PERFIL"

    def test_criterio_sin_fuente_falla(self):
        with pytest.raises(ValueError, match="fuente"):
            Criterio(descripcion="Test", fuente="INVALIDO", referencia="ref")

    def test_criterio_referencia_vacia_falla(self):
        with pytest.raises(ValueError, match="referencia"):
            Criterio(descripcion="Test", fuente="APA7", referencia="   ")

    def test_criterio_campo_desconocido_falla(self):
        with pytest.raises(ValueError, match="Extra inputs"):
            Criterio(descripcion="Test", fuente="APA7", referencia="ref", campo_extra="valor")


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


class TestFichaSeccion:
    def test_ficha_valida(self):
        f = FichaSeccion(
            proposito="Presentar el tema",
            debe_llevar=["Contexto", "Objetivos"],
            no_debe_llevar=["Resultados"],
            extension=Extension(min=2, max=5, unidad="paginas"),
            errores_comunes=["Objetivos vagos"],
            criterios=[
                Criterio(descripcion="Obj. general responde al problema", fuente="APA7", referencia="APA 2.3"),
                Criterio(descripcion="Objetivos medibles", fuente="PERFIL", referencia="Reglamento art. 15")
            ]
        )
        assert f.proposito == "Presentar el tema"
        assert len(f.criterios) == 2

    def test_ficha_criterio_sin_fuente_falla(self):
        with pytest.raises(ValueError, match="String should have at least 1 character"):
            FichaSeccion(
                proposito="Test",
                extension=Extension(min=1, max=2, unidad="paginas"),
                criterios=[Criterio(descripcion="Test", fuente="APA7", referencia="")]
            )

    def test_ficha_campos_desconocidos_falla(self):
        with pytest.raises(ValueError, match="Extra inputs"):
            FichaSeccion(
                proposito="Test",
                extension=Extension(min=1, max=2, unidad="paginas"),
                campo_extra="valor"
            )

    def test_ficha_extension_invalida(self):
        with pytest.raises(ValueError, match="max debe ser >="):
            FichaSeccion(
                proposito="Test",
                extension=Extension(min=10, max=5, unidad="paginas"),
                criterios=[Criterio(descripcion="Test", fuente="APA7", referencia="ref")]
            )

    def test_ficha_unidad_invalida(self):
        with pytest.raises(ValueError, match="unidad"):
            FichaSeccion(
                proposito="Test",
                extension=Extension(min=1, max=5, unidad="capitulos"),
                criterios=[Criterio(descripcion="Test", fuente="APA7", referencia="ref")]
            )