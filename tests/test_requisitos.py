import json
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from amauta.agentes.requisitos import (
    NORMAS_BASE_PATH,
    Extension,
    FormatoPerfil,
    cargar_normativo,
    entrevistar,
    generar_proyecto_id,
    guardar_consigna,
    normalizar_curso_semestre,
)
from amauta.normas.perfil import Margenes, PerfilInstitucional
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
        assert isinstance(perfil.formato, FormatoPerfil)
        assert isinstance(perfil.formato.margenes, Margenes)


def make_inputs(
    tipo="monografia",
    tema="Tema de prueba",
    ext_min="12",
    ext_max="25",
    ext_unidad="paginas",
    min_fuentes="6",
    idioma="es",
    formato_fuente="",
    formato_tamano="",
    formato_interlineado="",
    margen_sup="",
    margen_inf="",
    margen_izq="",
    margen_der="",
    sangria="",
    permite_ia="si",
    consigna="no",
    autor="Ana Pérez",
    docente="Dr. García",
    fecha_entrega="2024-12-31",
    curso="curso-test",
    semestre="2024-1",
    guardar_perfil="no",
):
    """Genera inputs en el orden exacto de la entrevista."""
    return iter([
        tipo,           # tipo_trabajo
        tema,           # tema
        ext_min,        # extension min
        ext_max,        # extension max
        ext_unidad,     # extension unidad
        min_fuentes,    # min_fuentes
        idioma,         # idioma
        formato_fuente, # formato fuente
        formato_tamano, # formato tamaño
        formato_interlineado, # formato interlineado
        margen_sup,     # margen superior
        margen_inf,     # margen inferior
        margen_izq,     # margen izquierdo
        margen_der,     # margen derecho
        sangria,        # sangria
        permite_ia,     # permite_ia
        consigna,       # consigna
        autor,          # autor (solo local)
        docente,        # docente (solo local)
        fecha_entrega,  # fecha de entrega (solo local)
        curso,          # curso
        semestre,       # semestre
        guardar_perfil, # guardar perfil
    ])


class TestEntrevistar:
    def test_tipo_tema_extension_obligatorios_repreguntan(self, temp_dirs):
        inputs = iter([
            "",                     # tipo_trabajo (vacio -> usa base)
            "", "Mi tema",          # tema (repregunta)
            "12", "25", "paginas",  # extension
            "6", "es",              # min_fuentes, idioma
            "", "", "", "", "", "", "", "",  # formato (8 vacíos)
            "si", "no",             # permite_ia, consigna
            "Ana", "Docente", "2024-12-31",  # autor, docente, fecha
            "curso-test", "2024-1", "no"  # curso, semestre, guardar
        ])
        def preguntar(prompt):
            return next(inputs)
        def confirmar(prompt):
            return True

        with patch("amauta.agentes.requisitos.NORMAS_BASE_PATH", NORMAS_BASE_PATH), \
             patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos), \
             patch("amauta.agentes.requisitos.PERFILES_DIR", temp_dirs.perfiles):
            resultado = entrevistar(preguntar, confirmar)

        assert resultado["tipo_trabajo"] == "monografia"
        assert resultado["tema"] == "Mi tema"
        assert resultado["extension"].min == 12
        assert resultado["extension"].max == 25
        assert resultado["extension"].unidad == "paginas"

    def test_tipo_campo_no_avanza(self, temp_dirs):
        inputs = iter([
            "campo", "monografia",   # tipo (campo rechazado, luego valido)
            "Mi tema",               # tema
            "12", "25", "paginas",   # extension
            "6", "es",               # min_fuentes, idioma
            "", "", "", "", "", "", "", "",  # formato (8 vacíos)
            "si", "no",              # permite_ia, consigna
            "Ana", "Docente", "2024-12-31",  # autor, docente, fecha
            "curso-test", "2024-1", "no"  # curso, semestre, guardar
        ])
        def preguntar(prompt):
            return next(inputs)
        def confirmar(prompt):
            return True

        with patch("amauta.agentes.requisitos.NORMAS_BASE_PATH", NORMAS_BASE_PATH), \
             patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos), \
             patch("amauta.agentes.requisitos.PERFILES_DIR", temp_dirs.perfiles):
            resultado = entrevistar(preguntar, confirmar)

        assert resultado["tipo_trabajo"] == "monografia"

    def test_no_se_en_ia_queda_desconocido_y_pendiente(self, temp_dirs):
        inputs = make_inputs(permite_ia="no se")
        def preguntar(prompt):
            return next(inputs)
        def confirmar(prompt):
            return True

        with patch("amauta.agentes.requisitos.NORMAS_BASE_PATH", NORMAS_BASE_PATH), \
             patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos), \
             patch("amauta.agentes.requisitos.PERFILES_DIR", temp_dirs.perfiles):
            resultado = entrevistar(preguntar, confirmar)

        assert resultado["permite_ia"] == "desconocido"
        assert "permite_ia" in resultado["pendientes"]

    def test_permite_ia_no_exige_confirmacion(self, temp_dirs):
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
            resultado = entrevistar(preguntar, confirmar)

        assert resultado["permite_ia"] == "no"
        assert resultado["ia_decision"] == "borrador_estudio"
        assert len(confirmar_called) == 1

    def test_permite_ia_no_sin_confirmacion_aborta(self, temp_dirs):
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
                entrevistar(preguntar, confirmar)

    def test_extension_min_gt_max_repregunta(self, temp_dirs):
        inputs = iter([
            "monografia", "Tema",    # tipo, tema
            "25", "12", "paginas",   # ext min>max (error)
            "12", "25", "paginas",   # ext corregida
            "6", "es",               # min_fuentes, idioma
            "", "", "", "", "", "", "", "",  # formato (8 vacíos)
            "si", "no",              # permite_ia, consigna
            "Ana", "Docente", "2024-12-31",  # autor, docente, fecha
            "curso-test", "2024-1", "no"  # curso, semestre, guardar
        ])
        def preguntar(prompt):
            return next(inputs)
        def confirmar(prompt):
            return True

        with patch("amauta.agentes.requisitos.NORMAS_BASE_PATH", NORMAS_BASE_PATH), \
             patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos), \
             patch("amauta.agentes.requisitos.PERFILES_DIR", temp_dirs.perfiles):
            resultado = entrevistar(preguntar, confirmar)

        assert resultado["extension"].min == 12
        assert resultado["extension"].max == 25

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
            "  min: 10\n"
            "  max: 20\n"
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

        inputs = make_inputs(curso="curso", semestre="semestre", guardar_perfil="si")
        def preguntar(prompt):
            return next(inputs)
        def confirmar(prompt):
            if "Reutilizar" in prompt:
                return True
            return True

        with patch("amauta.agentes.requisitos.NORMAS_BASE_PATH", NORMAS_BASE_PATH), \
             patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos), \
             patch("amauta.agentes.requisitos.PERFILES_DIR", temp_dirs.perfiles):
            resultado = entrevistar(preguntar, confirmar)

        assert resultado["perfil_reutilizable"] is not None
        assert resultado["perfil_reutilizable"].extension_total.min == 10

    def test_perfil_generado_no_contiene_tema(self, temp_dirs):
        inputs = make_inputs(tema="Mi Tema Secreto", guardar_perfil="si")
        def preguntar(prompt):
            return next(inputs)
        def confirmar(prompt):
            return True

        with patch("amauta.agentes.requisitos.NORMAS_BASE_PATH", NORMAS_BASE_PATH), \
             patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos), \
             patch("amauta.agentes.requisitos.PERFILES_DIR", temp_dirs.perfiles):
            resultado = entrevistar(preguntar, confirmar)

        assert resultado["perfil_reutilizable"] is not None
        assert "tema" not in str(resultado["perfil_reutilizable"].__dict__).lower()
        assert "Mi Tema Secreto" not in str(resultado["perfil_reutilizable"].__dict__)

    def test_nombre_archivo_perfil_sin_espacios_datos_personales(self, temp_dirs):
        inputs = make_inputs(curso="Curso Con Espacios", semestre="2024-1", guardar_perfil="si")
        def preguntar(prompt):
            return next(inputs)
        def confirmar(prompt):
            return True

        with patch("amauta.agentes.requisitos.NORMAS_BASE_PATH", NORMAS_BASE_PATH), \
             patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos), \
             patch("amauta.agentes.requisitos.PERFILES_DIR", temp_dirs.perfiles):
            resultado = entrevistar(preguntar, confirmar)

        assert resultado["perfil_nombre"] == "curso-con-espacios-2024-1"
        assert " " not in resultado["perfil_nombre"]
        assert ".yaml" not in resultado["perfil_nombre"]
        assert "Curso" not in resultado["perfil_nombre"]

    def test_usa_proyecto_id_recibido_y_guarda_caratula_solo_en_local(self, temp_dirs):
        proyecto_id = "20240101-120000-abcd"
        inputs = make_inputs()
        def preguntar(prompt):
            return next(inputs)
        def confirmar(prompt):
            if "Guardar perfil" in prompt:
                return False
            return True

        with patch("amauta.agentes.requisitos.NORMAS_BASE_PATH", NORMAS_BASE_PATH), \
             patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos), \
             patch("amauta.agentes.requisitos.PERFILES_DIR", temp_dirs.perfiles):
            resultado = entrevistar(preguntar, confirmar, proyecto_id=proyecto_id)

        assert resultado["proyecto_id"] == proyecto_id
        assert resultado["perfil_nombre"] == "una-puno-base"
        assert resultado["universidad"] == "Universidad Nacional del Altiplano de Puno"

        ruta = temp_dirs.proyectos / proyecto_id / "requisitos.json"
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        assert datos == {
            "autor": "Ana Pérez",
            "docente": "Dr. García",
            "fecha_entrega": "2024-12-31",
            "curso": "curso-test",
        }
        assert "Ana Pérez" not in resultado["requisitos_texto"]
        assert "Dr. García" not in resultado["requisitos_texto"]
        assert "datos_caratula" not in resultado


class TestGuardarConsigna:
    def test_guarda_txt_utf8(self, temp_dirs):
        proyecto_id = "20240101-120000-abcd"
        with patch("amauta.agentes.requisitos.PROYECTOS_DIR", temp_dirs.proyectos):
            ruta = guardar_consigna(proyecto_id, "Consigna de prueba\ncon tildes")
        assert ruta.exists()
        content = ruta.read_text(encoding="utf-8")
        assert "Consigna de prueba" in content
        assert "tildes" in content


class TestSinLlamadasLLM:
    def test_entrevistar_no_importa_llm_router(self):
        import amauta.agentes.requisitos as mod
        assert not hasattr(mod, "llm")
        assert not hasattr(mod, "router")
        import inspect
        source = inspect.getsource(mod.entrevistar)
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