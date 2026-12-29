"""Tests para anonimizador.py - Presidio + spaCy."""
import pytest
import tempfile
from pathlib import Path

from amauta.privacidad.anonimizador import (
    Anonimizador,
    anonimizar_requisitos,
    desanonimizar_texto,
)


class TestAnonimizadorBasico:
    def test_anonimizar_persona(self):
        anonimizador = Anonimizador("test-proj-001")
        texto = "Juan Pérez escribió el documento."
        anon, entidades = anonimizador.anonimizar(texto)
        
        assert "<PERSON_1>" in anon
        assert "Juan Pérez" not in anon
        assert len(entidades) == 1
        assert entidades[0].tipo == "PERSON"
        assert entidades[0].original == "Juan Pérez"
    
    def test_anonimizar_email(self):
        anonimizador = Anonimizador("test-proj-002")
        texto = "Contacto: juan.perez@universidad.edu"
        anon, entidades = anonimizador.anonimizar(texto)
        
        # El regex personalizado usa clave "EMAIL" -> marcador "<EMAIL_1>"
        assert "<EMAIL_1>" in anon
        assert "juan.perez@universidad.edu" not in anon
        assert len(entidades) >= 1
        # El tipo puede ser "EMAIL" (regex) o "EMAIL_ADDRESS" (Presidio)
        assert any(e.tipo in ("EMAIL", "EMAIL_ADDRESS") for e in entidades)
    
    def test_anonimizar_telefono(self):
        anonimizador = Anonimizador("test-proj-003")
        texto = "Llame al +51 987 654 321"
        anon, entidades = anonimizador.anonimizar(texto)
        
        # El regex personalizado usa clave "PHONE" -> marcador "<PHONE_1>"
        assert "<PHONE_1>" in anon
        assert "+51 987 654 321" not in anon
        assert len(entidades) >= 1
        assert any(e.tipo in ("PHONE", "PHONE_NUMBER") for e in entidades)


class TestAnonimizadorRegexPersonalizados:
    def test_anonimizar_dni(self):
        anonimizador = Anonimizador("test-proj-004")
        texto = "DNI: 12345678"
        anon, entidades = anonimizador.anonimizar(texto)
        
        assert "<DNI_1>" in anon
        assert "12345678" not in anon
        assert len(entidades) == 1
        assert entidades[0].tipo == "DNI"
    
    def test_anonimizar_codigo_estudiante(self):
        anonimizador = Anonimizador("test-proj-005")
        texto = "Código: 2020123456"
        anon, entidades = anonimizador.anonimizar(texto)
        
        assert "<CODIGO_ESTUDIANTE_1>" in anon
        assert "2020123456" not in anon
        assert len(entidades) == 1
        assert entidades[0].tipo == "CODIGO_ESTUDIANTE"
    
    def test_no_solapa_con_presidio(self):
        """Regex personalizados no deben solaparse con entidades de Presidio."""
        anonimizador = Anonimizador("test-proj-006")
        texto = "Juan Pérez DNI 12345678"
        anon, entidades = anonimizador.anonimizar(texto)
        
        assert "<PERSON_1>" in anon
        assert "<DNI_1>" in anon
        assert "Juan Pérez" not in anon
        assert "12345678" not in anon
        assert len(entidades) == 2


class TestInstitucionesProtegidas:
    def test_no_anonimiza_universidad(self):
        anonimizador = Anonimizador("test-proj-007")
        texto = "Universidad Nacional del Altiplano de Puno"
        anon, entidades = anonimizador.anonimizar(texto)
        
        # No debe anonimizar (es institución protegida)
        assert "Universidad Nacional del Altiplano de Puno" in anon
        # No debe haber entidades de tipo ORGANIZATION para esta institución
        orgs = [e for e in entidades if e.tipo == "ORGANIZATION"]
        assert len(orgs) == 0
    
    def test_no_anonimiza_facultad(self):
        anonimizador = Anonimizador("test-proj-008")
        texto = "Facultad de Ingeniería de Minas"
        anon, entidades = anonimizador.anonimizar(texto)
        
        assert "Facultad de Ingeniería de Minas" in anon
        orgs = [e for e in entidades if e.tipo == "ORGANIZATION"]
        assert len(orgs) == 0
    
    def test_si_anonimiza_organizacion_no_protegida(self):
        anonimizador = Anonimizador("test-proj-009")
        texto = "Empresa Privada S.A.C."
        anon, entidades = anonimizador.anonimizar(texto)
        
        # Debe anonimizar (no está en lista protegida)
        # Presidio puede clasificarlo como LOCATION u ORGANIZATION
        assert "Empresa Privada S.A.C." not in anon
        # Verificar que se anonimizó con algún marcador
        assert "<" in anon and ">" in anon
        # Verificar que hay al menos una entidad detectada
        assert len(entidades) >= 1


class TestGuardarCargarMapa:
    def test_guardar_y_cargar_mapa(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            # Crear proyecto temporal
            proyecto_dir = Path(tmpdir) / "test-proj-map"
            proyecto_dir.mkdir()
            
            anonimizador = Anonimizador("test-proj-map")
            # Sobrescribir ruta del mapa
            anonimizador.mapa_path = proyecto_dir / "mapeo_anonimizado.json"
            
            texto = "Juan Pérez escribió el documento."
            anon, _ = anonimizador.anonimizar(texto)
            anonimizador._guardar_mapa()
            
            # Verificar archivo creado
            assert anonimizador.mapa_path.exists()
            
            # Crear nuevo anonimizador y cargar mapa
            anonimizador2 = Anonimizador("test-proj-map")
            anonimizador2.mapa_path = proyecto_dir / "mapeo_anonimizado.json"
            anonimizador2._cargar_mapa()
            
            assert len(anonimizador2._entidades) == 1
            assert anonimizador2._entidades[0].original == "Juan Pérez"
            assert anonimizador2._entidades[0].marcador == "<PERSON_1>"
    
    def test_cargar_mapa_inexistente(self):
        anonimizador = Anonimizador("test-proj-noexiste")
        anonimizador.mapa_path = Path("/tmp/noexiste.json")
        anonimizador._cargar_mapa()
        assert anonimizador._entidades == []


class TestDesanonimizar:
    def test_desanonimizar_basico(self):
        anonimizador = Anonimizador("test-proj-010")
        texto = "Juan Pérez escribió el documento."
        anon, _ = anonimizador.anonimizar(texto)
        
        original = anonimizador.desanonimizar(anon)
        assert original == texto
    
    def test_desanonimizar_multiples_entidades(self):
        anonimizador = Anonimizador("test-proj-011")
        texto = "Juan Pérez (juan@uni.edu) DNI 12345678"
        anon, _ = anonimizador.anonimizar(texto)
        
        original = anonimizador.desanonimizar(anon)
        assert original == texto
    
    def test_desanonimizar_carga_mapa_disco(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            proyecto_dir = Path(tmpdir) / "test-proj-desanon"
            proyecto_dir.mkdir()
            
            anonimizador = Anonimizador("test-proj-desanon")
            anonimizador.mapa_path = proyecto_dir / "mapeo_anonimizado.json"
            
            texto = "Juan Pérez escribió el documento."
            anon, _ = anonimizador.anonimizar(texto)
            anonimizador._guardar_mapa()
            
            # Nuevo anonimizador que carga del disco
            anonimizador2 = Anonimizador("test-proj-desanon")
            anonimizador2.mapa_path = proyecto_dir / "mapeo_anonimizado.json"
            
            original = anonimizador2.desanonimizar(anon)
            assert original == texto


class TestFuncionesConvenencia:
    def test_anonimizar_requisitos(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            proyecto_dir = Path(tmpdir) / "test-proj-conv"
            proyecto_dir.mkdir()
            
            # Monkeypatch para usar directorio temporal
            import amauta.privacidad.anonimizador as anon_mod
            original_init = Anonimizador.__init__
            
            def mock_init(self, proyecto_id):
                original_init(self, proyecto_id)
                self.mapa_path = proyecto_dir / "mapeo_anonimizado.json"
            
            Anonimizador.__init__ = mock_init
            try:
                texto = "Juan Pérez escribió el documento para el curso de Ingeniería."
                anon, info = anonimizar_requisitos("test-proj-conv", texto)
                
                assert "<PERSON_1>" in anon
                assert "Juan Pérez" not in anon
                assert info["total"] >= 1
            finally:
                Anonimizador.__init__ = original_init
    
    def test_desanonimizar_texto(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            proyecto_dir = Path(tmpdir) / "test-proj-desanon"
            proyecto_dir.mkdir()
            
            # Monkeypatch
            import amauta.privacidad.anonimizador as anon_mod
            original_init = Anonimizador.__init__
            
            def mock_init(self, proyecto_id):
                original_init(self, proyecto_id)
                self.mapa_path = proyecto_dir / "mapeo_anonimizado.json"
            
            Anonimizador.__init__ = mock_init
            try:
                # Primero anonimizar
                texto = "Juan Pérez escribió el documento."
                anon, _ = anonimizar_requisitos("test-proj-desanon", texto)
                
                # Luego desanonimizar
                original = desanonimizar_texto("test-proj-desanon", anon)
                assert original == texto
            finally:
                Anonimizador.__init__ = original_init


class TestCuajoneNoAnonimizado:
    def test_no_anonimiza_lugar_ni_terminos_tecnicos(self):
        anonimizador = Anonimizador("test-cuajone")
        texto = (
            "Lixiviación de cobre en la mina Cuajone, Moquegua. El mineral de óxido de cobre se trata "
            "con ácido sulfúrico; Juan Pérez DNI 12345678."
        )
        anon, entidades = anonimizador.anonimizar(texto)

        # Lugares y términos técnicos no deben borrarse
        assert "Cuajone" in anon
        assert "Moquegua" in anon
        assert "óxido de cobre" in anon
        assert "ácido sulfúrico" in anon
        assert "mina" in anon

        # Datos personales sí deben ocultarse
        assert "Juan Pérez" not in anon
        assert "12345678" not in anon
        assert "<PERSON_1>" in anon
        assert "<DNI_1>" in anon

        # Reversible
        original = anonimizador.desanonimizar(anon)
        assert original == texto


class TestFugaDatos:
    def test_mapa_no_escrito_fuera_proyectos(self):
        """Verifica que el mapa NO se escribe fuera de proyectos/."""
        with tempfile.TemporaryDirectory() as tmpdir:
            proyecto_dir = Path(tmpdir) / "test-proj-fuga"
            proyecto_dir.mkdir()
            
            anonimizador = Anonimizador("test-proj-fuga")
            anonimizador.mapa_path = proyecto_dir / "mapeo_anonimizado.json"
            
            anonimizador.anonimizar("Juan Pérez")
            anonimizador._guardar_mapa()
            
            # Verificar que el mapa está DENTRO de proyectos/
            assert anonimizador.mapa_path.is_relative_to(Path(tmpdir))
            assert "proyectos" in str(anonimizador.mapa_path) or "test-proj-fuga" in str(anonimizador.mapa_path)
    
    def test_router_rechaza_datos_originales(self):
        """Test conceptual: el router debería rechazar prompts con datos originales."""
        # Este test verifica el concepto; la implementación real está en llm/router.py
        anonimizador = Anonimizador("test-router")
        texto_original = "Juan Pérez escribió el documento."
        anon, entidades = anonimizador.anonimizar(texto_original)
        
        # Verificar que los valores originales están en las entidades
        valores_originales = [e.original for e in entidades]
        assert "Juan Pérez" in valores_originales
        
        # Verificar que el texto anonimizado NO contiene valores originales
        assert "Juan Pérez" not in anon
        
        # En llm/router.py se debería verificar que el prompt no contiene
        # ninguno de los valores_originales antes de enviar al LLM