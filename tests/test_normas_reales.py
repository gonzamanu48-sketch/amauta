import pytest
from amauta.agentes.normativo import cargar_normativo, ErrorNormativo


class TestNormasReales:
    """Tests que cargan los archivos reales de normas/ y verifican que funcionan."""

    def test_perfil_una_puno_base_carga_sin_error(self):
        """El perfil una-puno-base debe cargar sin error desde las carpetas reales."""
        resultado = cargar_normativo("una-puno-base")
        
        assert "perfil" in resultado
        assert "fichas" in resultado
        assert "secciones_ordenadas" in resultado

    def test_secciones_en_orden_correcto(self):
        """Las secciones deben salir en orden: introduccion, desarrollo, conclusiones, referencias."""
        resultado = cargar_normativo("una-puno-base")
        secciones = resultado["secciones_ordenadas"]
        
        assert secciones == ["introduccion", "desarrollo", "conclusiones", "referencias"]

    def test_cada_criterio_tiene_fuente_y_referencia_no_vacias(self):
        """Cada criterio de cada ficha debe tener fuente y referencia no vacías."""
        resultado = cargar_normativo("una-puno-base")
        fichas = resultado["fichas"]
        
        for ficha_id, ficha in fichas.items():
            for criterio in ficha.criterios:
                assert criterio.fuente, f"Criterio en {ficha_id} sin fuente"
                assert criterio.fuente in ("APA7", "PERFIL"), f"Fuente inválida en {ficha_id}: {criterio.fuente}"
                assert criterio.referencia, f"Criterio en {ficha_id} sin referencia"
                assert criterio.referencia.strip(), f"Referencia vacía en {ficha_id}"

    def test_fichas_cargadas_completas(self):
        """Todas las fichas requeridas por el perfil deben estar cargadas."""
        resultado = cargar_normativo("una-puno-base")
        fichas = resultado["fichas"]
        
        # Verificar que están las 4 fichas requeridas
        assert "introduccion" in resultado["fichas"]
        assert "capitulo_desarrollo" in resultado["fichas"]
        assert "conclusiones" in resultado["fichas"]
        assert "referencias" in resultado["fichas"]

    def test_perfil_tiene_campos_correctos(self):
        """El perfil debe tener los campos correctos según el modelo."""
        resultado = cargar_normativo("una-puno-base")
        perfil = resultado["perfil"]
        
        assert perfil.universidad == "Universidad Nacional del Altiplano de Puno"
        assert perfil.facultad == "Facultad de Ingeniería de Minas"
        assert perfil.tipo_trabajo == "monografia"
        assert perfil.idioma == "es"
        assert perfil.permite_ia == "desconocido"
        assert len(perfil.secciones) == 4

    def test_secciones_tienen_orden_correcto(self):
        """Las secciones del perfil deben estar en el orden correcto."""
        resultado = cargar_normativo("una-puno-base")
        perfil = resultado["perfil"]
        
        nombres = [s.nombre for s in perfil.secciones]
        assert nombres == ["introduccion", "desarrollo", "conclusiones", "referencias"]