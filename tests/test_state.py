import pytest
from amauta.state import EstadoMonografia, FuenteVerificada, SeccionRedactada


class TestFuenteVerificada:
    def test_fuente_valida_verificada(self):
        fuente = FuenteVerificada(clave="test1", estado="verificada", doi="10.1000/test", url="https://example.com")
        assert fuente.clave == "test1"
        assert fuente.estado == "verificada"
        assert fuente.doi == "10.1000/test"
    
    def test_fuente_valida_no_verificada(self):
        fuente = FuenteVerificada(clave="test2", estado="no_verificado", url="https://example.com")
        assert fuente.estado == "no_verificado"
        assert fuente.doi is None
    
    def test_fuente_estado_invalido(self):
        with pytest.raises(ValueError):
            FuenteVerificada(clave="test3", estado="invalido")


class TestSeccionRedactada:
    def test_seccion_valida(self):
        seccion = SeccionRedactada(clave="intro", contenido="Contenido", citas=["[@fuente1]"])
        assert seccion.clave == "intro"
        assert seccion.contenido == "Contenido"
        assert seccion.citas == ["[@fuente1]"]
        assert seccion.aprobada is False
    
    def test_seccion_aprobada(self):
        seccion = SeccionRedactada(clave="intro", contenido="Contenido", aprobada=True)
        assert seccion.aprobada is True


class TestEstadoMonografia:
    def test_estado_minimo_valido(self):
        estado = EstadoMonografia(
            proyecto_id="test-001",
            tema="Test",
            universidad="UNA Puno",
            perfil="ingenieria",
            requisitos="Requisitos de prueba"
        )
        assert estado.proyecto_id == "test-001"
        assert estado.tema == "Test"
        assert estado.requisitos_aprobados is False
        assert estado.correcciones == {}
        assert estado.seccion_actual == ""
        assert estado.max_iteraciones == 2
    
    def test_estado_serializacion_roundtrip(self):
        estado = EstadoMonografia(
            proyecto_id="test-002",
            tema="Test Serializacion",
            universidad="UNA Puno",
            perfil="ingenieria",
            requisitos="Requisitos"
        )
        estado.correcciones = {"introduccion": 1}
        estado.seccion_actual = "introduccion"
        
        data = estado.model_dump()
        estado2 = EstadoMonografia(**data)
        
        assert estado2.proyecto_id == estado.proyecto_id
        assert estado2.correcciones == {"introduccion": 1}
        assert estado2.seccion_actual == "introduccion"
    
    def test_estado_defaults_correcciones_y_seccion(self):
        estado = EstadoMonografia(
            proyecto_id="test-003",
            tema="Test Defaults",
            universidad="UNA Puno",
            perfil="ingenieria",
            requisitos="Requisitos"
        )
        assert estado.correcciones == {}
        assert estado.seccion_actual == ""
        assert estado.max_iteraciones == 2