import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from amauta.agentes.requisitos import (
    NORMAS_BASE_PATH,
    Extension,
    cargar_normativo,
    entrevistar_requisitos,
    generar_proyecto_id,
    guardar_requisitos,
    normalizar_curso_semestre,
)
from amauta.normas.perfil import FormatoPerfil, Margenes, PerfilInstitucional, SeccionPerfil
from amauta.state import EstadoMonografia


class TempDirs:
    def __init__(self):
        self.base = Path(tempfile.mkdtemp(prefix="amauta_test_"))
        self.proyectos = self.base / "proyectos"
        self.perfiles = self.base / "perfiles"
        self.proyectos.mkdir(parents=True)
        self.perfiles.mkdir(parents=True)

    def cleanup(self):
        shutil.rmtree(self.base, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.cleanup()


@pytest.fixture
def temp_dirs():
    td = TempDirs()
    yield td
    td.cleanup()


class TestNormalizarCursoSemestre:
    def test_normaliza_espacios_tildes_mayusculas(self):
        assert normalizar_curso_semestre("Metodología Investigación") == "metodologia-investigacion"
        assert normalizar_curso_semestre("  CURSO  ") == "curso"
        assert normalizar_curso_semestre("curso-con-espacios") == "curso-con-espacios"

    def test_rechaza_path_traversal(self):
        with pytest.raises(ValueError):
            normalizar_curso_semestre("../malicioso")
        with pytest.raises(ValueError):
            normalizar_curso_semestre("curso/otro")
        with pytest.raises(ValueError):
            normalizar_curso_semestre("curso\\otro")

    def test_rechaza_vacio(self):
        with pytest.raises(ValueError):
            normalizar_curso_semestre("")
        with pytest.raises(ValueError):
            normalizar_curso_semestre("   ")


class TestGenerarProyectoId:
    def test_formato_yyyymmdd_hhmmss_xxxx(self):
        pid = generar_proyecto_id()
        parts = pid.split("-")
        assert len(parts) == 3
        assert len(parts[0]) == 8
        assert len(parts[1]) == 6
        assert len(parts[2]) == 4


class TestCargarNormativo:
    def test_carga_perfil_base_valido(self):
        perfil = cargar_normativo(NORMAS_BASE_PATH)
        assert isinstance(perfil, PerfilInstitucional)
        assert perfil.universidad == "Universidad Nacional del Altiplano de Puno"
        assert perfil.facultad == "Facultad de Ingeniería de Minas"
        assert perfil.tipo_trabajo == "monografia"
        assert perfil.idioma == "es"
        assert perfil.permite_ia == "desconocido"
        assert perfil.min_fuentes == 6
        assert isinstance(perfil.extension_total, Extension)
        assert perfil.extension_total.min == 12
        assert perfil.extension_total.max == 25
        assert perfil.extension_total.unidad == "paginas"
        assert len(perfil.secciones) == 4
        assert isinstance(perfil.formato, FormatoPerfil)
        assert isinstance(perfil.formato.margenes, Margenes)


def make_inputs(
    tipo="monografia",
    tema="Tema de prueba",
    requisitos="Requisitos de prueba",
    permite_ia="si",
    curso="curso-test",
    semestre="2024-1",
    reutilizar_perfil="no",
    guardar_perfil="no",
):
    """Genera inputs en el orden exacto de la entrevista."""
    return iter([
        tipo,           # tipo_trabajo
        tema,           # tema
        requisitos,     # requisitos/consigna
        permite_ia,     # permite_ia
        curso,          # curso
        semestre,       # semestre
        reutilizar_perfil,  # reutilizar perfil existente
        guardar_perfil, # guardar perfil
    ])


class TestEntrevistarRequisitos:
    def test_tipo_tema_obligatorios(self, temp_dirs):
        inputs = make_inputs(tipo="bibliografica", tema="Mi tema", requisitos="Mi consigna")
        def preguntar(prompt):
            return next(inputs)
        def confirmar(prompt):
            return True

        with patch("amauta.agentes.requisitos.NORMAS_BASE_PATH", NORMAS_BASE_PATH), \
             patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos), \
             patch("amauta.agentes.requisitos.PERFILES_DIR", temp_dirs.perfiles):
            estado = entrevistar_requisitos(preguntar, confirmar)

        assert estado.tema == "Mi tema"
        assert estado.requisitos == "Mi consigna"
        assert estado.proyecto_id is not None
        assert estado.universidad == "Universidad Nacional del Altiplano de Puno"
        assert estado.perfil == "una-puno-base"
        assert estado.requisitos_aprobados is False

    def test_tipo_campo_no_avanza(self, temp_dirs):
        inputs = iter([
            "campo", "monografia",   # tipo (campo rechazado, luego valido)
            "Mi tema",               # tema
            "Mi consigna",           # requisitos
            "si",                    # permite_ia
            "curso-test", "2024-1", "no", "no"  # curso, semestre, reutilizar, guardar
        ])
        def preguntar(prompt):
            return next(inputs)
        def confirmar(prompt):
            return True

        with patch("amauta.agentes.requisitos.NORMAS_BASE_PATH", NORMAS_BASE_PATH), \
             patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos), \
             patch("amauta.agentes.requisitos.PERFILES_DIR", temp_dirs.perfiles):
            estado = entrevistar_requisitos(preguntar, confirmar)

        assert estado.tema == "Mi tema"

    def test_requisitos_vacio_marca_pendiente(self, temp_dirs):
        inputs = make_inputs(requisitos="")
        def preguntar(prompt):
            return next(inputs)
        def confirmar(prompt):
            return True

        with patch("amauta.agentes.requisitos.NORMAS_BASE_PATH", NORMAS_BASE_PATH), \
             patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos), \
             patch("amauta.agentes.requisitos.PERFILES_DIR", temp_dirs.perfiles):
            estado = entrevistar_requisitos(preguntar, confirmar)

        assert "Pendiente" in estado.requisitos or estado.requisitos == ""

    def test_perfil_existente_no_sobrescribe(self, temp_dirs):
        existing = temp_dirs.perfiles / "curso-semestre.yaml"
        yaml_text = (
            "universidad: Universidad Test\n"
            "facultad: Facultad Test\n"
            "tipo_trabajo: monografia\n"
            "idioma: es\n"
            "permite_ia: si\n"
            "min_fuentes: 10\n"
            "extension_total:\n"
            "  min: 20\n"
            "  max: 30\n"
            "  unidad: paginas\n"
            "secciones:\n"
            "  - nombre: introduccion\n"
            "    titulo: Introducción\n"
            "    tipo: fija\n"
            "    extension: {min: 1, max: 2, unidad: paginas}\n"
            "    ficha_requerida: introduccion\n"
            "formato:\n"
            "  fuente: Arial\n"
            "  tamaño: 11\n"
            "  interlineado: 1.5\n"
            "  margenes: {superior: 2.5, inferior: 2.5, izquierdo: 2.5, derecho: 2.5}\n"
            "  sangrias: 1.0\n"
            "  logos: {}\n"
        )
        existing.write_text(yaml_text, encoding="utf-8")

        inputs = make_inputs(curso="curso", semestre="semestre", reutilizar_perfil="si")
        def preguntar(prompt):
            return next(inputs)
        def confirmar(prompt):
            if "Reutilizar" in prompt:
                return True
            return True

        with patch("amauta.agentes.requisitos.NORMAS_BASE_PATH", NORMAS_BASE_PATH), \
             patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos), \
             patch("amauta.agentes.requisitos.PERFILES_DIR", temp_dirs.perfiles):
            estado = entrevistar_requisitos(preguntar, confirmar)

        assert estado.universidad == "Universidad Test"

    def test_nombre_archivo_perfil_sin_espacios_datos_personales(self, temp_dirs):
        inputs = make_inputs(curso="Curso Con Espacios", semestre="2024-1", guardar_perfil="si")
        def preguntar(prompt):
            return next(inputs)
        def confirmar(prompt):
            return True

        with patch("amauta.agentes.requisitos.NORMAS_BASE_PATH", NORMAS_BASE_PATH), \
             patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos), \
             patch("amauta.agentes.requisitos.PERFILES_DIR", temp_dirs.perfiles):
            estado = entrevistar_requisitos(preguntar, confirmar)

        # Verificar que el archivo se creó con nombre normalizado
        archivos = list(temp_dirs.perfiles.glob("*.yaml"))
        assert len(archivos) == 1
        assert " " not in archivos[0].name
        assert "Curso" not in archivos[0].name
        assert "curso-con-espacios-2024-1.yaml" == archivos[0].name

    def test_perfil_generado_no_contiene_tema(self, temp_dirs):
        """El perfil reutilizable no debe contener el tema del trabajo (dato personal)."""
        inputs = make_inputs(tema="Mi Tema Secreto", guardar_perfil="si")
        def preguntar(prompt):
            return next(inputs)
        def confirmar(prompt):
            return True

        with patch("amauta.agentes.requisitos.NORMAS_BASE_PATH", NORMAS_BASE_PATH), \
             patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos), \
             patch("amauta.agentes.requisitos.PERFILES_DIR", temp_dirs.perfiles):
            estado = entrevistar_requisitos(preguntar, confirmar)

        # Verificar que el archivo de perfil no contiene el tema
        archivos = list(temp_dirs.perfiles.glob("*.yaml"))
        assert len(archivos) == 1
        contenido = archivos[0].read_text(encoding="utf-8")
        assert "Mi Tema Secreto" not in contenido
        assert "tema" not in contenido.lower()

    def test_permite_ia_no_exige_confirmacion(self, temp_dirs):
        """Si permite_ia='no', debe exigir confirmación de borrador."""
        inputs = make_inputs(permite_ia="no")
        confirmar_called = []
        def preguntar(prompt):
            return next(inputs)
        def confirmar(prompt):
            if "borrador" in prompt.lower() or "continuar" in prompt.lower():
                confirmar_called.append(prompt)
                return True
            return True

        with patch("amauta.agentes.requisitos.NORMAS_BASE_PATH", NORMAS_BASE_PATH), \
             patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos), \
             patch("amauta.agentes.requisitos.PERFILES_DIR", temp_dirs.perfiles):
            estado = entrevistar_requisitos(preguntar, confirmar)

        assert estado.permite_ia == "no"
        assert estado.ia_decision == "borrador_estudio"
        assert len(confirmar_called) == 1

    def test_permite_ia_no_sin_confirmacion_aborta(self, temp_dirs):
        """Si permite_ia='no' y no confirma, debe abortar."""
        inputs = make_inputs(permite_ia="no")
        def preguntar(prompt):
            return next(inputs)
        def confirmar(prompt):
            if "borrador" in prompt.lower() or "continuar" in prompt.lower():
                return False
            return True

        with patch("amauta.agentes.requisitos.NORMAS_BASE_PATH", NORMAS_BASE_PATH), \
             patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos), \
             patch("amauta.agentes.requisitos.PERFILES_DIR", temp_dirs.perfiles):
            with pytest.raises(ValueError, match="cancel"):
                entrevistar_requisitos(preguntar, confirmar)

    def test_permite_ia_no_se_queda_desconocido_y_pendiente(self, temp_dirs):
        """Si permite_ia='no se', queda 'desconocido' y se marca pendiente."""
        inputs = make_inputs(permite_ia="no se")
        def preguntar(prompt):
            return next(inputs)
        def confirmar(prompt):
            return True

        with patch("amauta.agentes.requisitos.NORMAS_BASE_PATH", NORMAS_BASE_PATH), \
             patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos), \
             patch("amauta.agentes.requisitos.PERFILES_DIR", temp_dirs.perfiles):
            estado = entrevistar_requisitos(preguntar, confirmar)

        assert estado.permite_ia == "desconocido"
        assert estado.ia_decision is None


class TestGuardarRequisitos:
    def test_guarda_json_utf8(self, temp_dirs):
        estado = EstadoMonografia(
            proyecto_id="20240101-120000-abcd",
            tema="Tema test",
            universidad="Universidad Test",
            perfil="test",
            requisitos="Requisitos de prueba",
        )
        with patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos):
            ruta = guardar_requisitos(estado)
        assert ruta.exists()
        content = ruta.read_text(encoding="utf-8")
        assert "Tema test" in content
        assert "Requisitos de prueba" in content


class TestSinLlamadasLLM:
    def test_entrevistar_no_importa_llm_router(self):
        import amauta.agentes.requisitos as mod
        assert not hasattr(mod, "llm")
        assert not hasattr(mod, "router")
        import inspect
        source = inspect.getsource(mod.entrevistar_requisitos)
        assert "llm" not in source
        assert "router" not in source


class TestEstadoSerializadoSinCallables:
    def test_graph_state_to_dict_sin_callables(self):
        estado = EstadoMonografia(
            proyecto_id="test",
            tema="t",
            universidad="u",
            perfil="p",
            requisitos="r",
        )
        d = estado.model_dump()
        assert callable(d.get("requisitos")) is False
        for v in d.values():
            assert not callable(v), f"Valor callable encontrado: {v}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])