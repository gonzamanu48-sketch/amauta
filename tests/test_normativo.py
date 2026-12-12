import pytest
import tempfile
import yaml
from pathlib import Path
from amauta.agentes.normativo import cargar_normativo, ErrorNormativo
from amauta.state import EstadoMonografia


class TestCargarNormativo:
    def test_cargar_normativo_valido(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "perfiles").mkdir()
            (tmp / "apa7" / "secciones").mkdir(parents=True)
            
            # Crear perfil
            perfil_data = {
                "universidad": "Universidad Test",
                "facultad": "Facultad Test",
                "tipo_trabajo": "monografia",
                "idioma": "es",
                "permite_ia": "desconocido",
                "secciones": [
                    {"nombre": "introduccion", "titulo": "Introducción", "tipo": "fija", "extension": {"min": 2, "max": 5, "unidad": "paginas"}, "ficha_requerida": "introduccion"},
                    {"nombre": "marco_teorico", "titulo": "Marco Teórico", "tipo": "fija", "extension": {"min": 8, "max": 15, "unidad": "paginas"}, "ficha_requerida": "marco_teorico"},
                ],
                "extension_total": {"min": 40, "max": 80, "unidad": "paginas"},
                "min_fuentes": 30,
                "formato": {
                    "fuente": "Times New Roman",
                    "tamaño": 12,
                    "interlineado": 1.5,
                    "margenes": {"superior": 3.0, "inferior": 3.0, "izquierdo": 3.5, "derecho": 2.5},
                    "sangrias": 1.25
                }
            }
            (tmp / "perfiles" / "test.yaml").write_text(yaml.dump(perfil_data), encoding="utf-8")
            
            # Crear fichas
            ficha_intro = {
                "proposito": "Presentar el tema",
                "debe_llevar": ["Contexto", "Objetivos"],
                "no_debe_llevar": ["Resultados"],
                "extension": {"min": 2, "max": 5, "unidad": "paginas"},
                "errores_comunes": ["Objetivos vagos"],
                "criterios": [
                    {"descripcion": "Obj. general responde al problema", "fuente": "APA7", "referencia": "APA 2.3"},
                    {"descripcion": "Objetivos medibles", "fuente": "PERFIL", "referencia": "Reglamento art. 15"}
                ]
            }
            ficha_marco = {
                "proposito": "Marco teorico",
                "debe_llevar": ["Revision literatura"],
                "no_debe_llevar": ["Resultados"],
                "extension": {"min": 8, "max": 15, "unidad": "paginas"},
                "errores_comunes": ["Revision superficial"],
                "criterios": [
                    {"descripcion": "Cubre teorias principales", "fuente": "APA7", "referencia": "APA 3.1"},
                    {"descripcion": "Identifica vacios", "fuente": "APA7", "referencia": "APA 3.2"}
                ]
            }
            (tmp / "apa7" / "secciones" / "introduccion.yaml").write_text(yaml.dump(ficha_intro), encoding="utf-8")
            (tmp / "apa7" / "secciones" / "marco_teorico.yaml").write_text(yaml.dump(ficha_marco), encoding="utf-8")
            
            # Cargar normativo
            resultado = cargar_normativo("test", base_path=tmp)
            
            assert "perfil" in resultado
            assert "fichas" in resultado
            assert "secciones_ordenadas" in resultado
            assert len(resultado["fichas"]) == 2
            assert "introduccion" in resultado["fichas"]
            assert "marco_teorico" in resultado["fichas"]
            assert resultado["secciones_ordenadas"] == ["introduccion", "marco_teorico"]
            assert resultado["perfil"].universidad == "Universidad Test"

    def test_falta_ficha_lanza_error_con_lista(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "perfiles").mkdir()
            (tmp / "apa7" / "secciones").mkdir(parents=True)
            
            perfil_data = {
                "universidad": "UNA",
                "facultad": "Ingenieria",
                "tipo_trabajo": "monografia",
                "idioma": "es",
                "permite_ia": "desconocido",
                "secciones": [
                    {"nombre": "introduccion", "titulo": "Introducción", "tipo": "fija", "extension": {"min": 2, "max": 5, "unidad": "paginas"}, "ficha_requerida": "introduccion"},
                    {"nombre": "marco_teorico", "titulo": "Marco Teórico", "tipo": "fija", "extension": {"min": 8, "max": 15, "unidad": "paginas"}, "ficha_requerida": "marco_teorico"},
                ],
                "extension_total": {"min": 40, "max": 80, "unidad": "paginas"},
                "min_fuentes": 30,
                "formato": {
                    "fuente": "Times New Roman",
                    "tamaño": 12,
                    "interlineado": 1.5,
                    "margenes": {"superior": 3.0, "inferior": 3.0, "izquierdo": 3.5, "derecho": 2.5},
                    "sangrias": 1.25
                }
            }
            (tmp / "perfiles" / "test.yaml").write_text(yaml.dump(perfil_data), encoding="utf-8")
            
            # Solo existe una ficha
            ficha_intro = {
                "proposito": "Presentar el tema",
                "debe_llevar": ["Contexto", "Objetivos"],
                "no_debe_llevar": ["Resultados"],
                "extension": {"min": 2, "max": 5, "unidad": "paginas"},
                "errores_comunes": ["Objetivos vagos"],
                "criterios": [{"descripcion": "Obj. general responde al problema", "fuente": "APA7", "referencia": "APA 2.3"}]
            }
            (tmp / "apa7" / "secciones" / "introduccion.yaml").write_text(yaml.dump(ficha_intro), encoding="utf-8")
            
            with pytest.raises(ErrorNormativo) as exc_info:
                cargar_normativo("test", base_path=tmp)
            
            assert "Faltan" in str(exc_info.value)
            assert exc_info.value.faltantes == ["marco_teorico"]

    def test_ficha_requerida_con_ruta_invalida_falla(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "perfiles").mkdir()
            (tmp / "apa7" / "secciones").mkdir(parents=True)
            
            perfil_data = {
                "universidad": "UNA",
                "facultad": "Ingenieria",
                "tipo_trabajo": "monografia",
                "idioma": "es",
                "permite_ia": "desconocido",
                "secciones": [{"nombre": "intro", "tipo": "fija", "extension": {"min": 2, "max": 5, "unidad": "paginas"}, "ficha_requerida": "subdir/../introduccion"}],
                "extension_total": {"min": 40, "max": 80, "unidad": "paginas"},
                "min_fuentes": 30,
                "formato": {"fuente": "Times New Roman", "tamaño": 12, "interlineado": 1.5, "margenes": {"superior": 3.0, "inferior": 3.0, "izquierdo": 3.5, "derecho": 2.5}, "sangrias": 1.25}
            }
            (tmp / "perfiles" / "test.yaml").write_text(yaml.dump(perfil_data), encoding="utf-8")
            
            ficha = {"proposito": "Test", "debe_llevar": [], "no_debe_llevar": [], "extension": {"min": 2, "max": 5, "unidad": "paginas"}, "errores_comunes": [], "criterios": []}
            (tmp / "apa7" / "secciones" / "introduccion.yaml").write_text(yaml.dump(ficha), encoding="utf-8")
            
            with pytest.raises(ErrorNormativo) as exc_info:
                cargar_normativo("test", base_path=tmp)
            
            assert "invalida" in str(exc_info.value).lower() or "ficha_requerida" in str(exc_info.value).lower()

    def test_extension_min_mayor_max_falla(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "perfiles").mkdir()
            (tmp / "apa7" / "secciones").mkdir(parents=True)
            
            perfil_data = {
                "universidad": "UNA",
                "facultad": "Ingenieria",
                "tipo_trabajo": "monografia",
                "idioma": "es",
                "permite_ia": "desconocido",
                "secciones": [{"nombre": "intro", "titulo": "Intro", "tipo": "fija", "extension": {"min": 10, "max": 5, "unidad": "paginas"}, "ficha_requerida": "intro"}],
                "extension_total": {"min": 40, "max": 80, "unidad": "paginas"},
                "min_fuentes": 30,
                "formato": {"fuente": "Times New Roman", "tamaño": 12, "interlineado": 1.5, "margenes": {"superior": 3.0, "inferior": 3.0, "izquierdo": 3.5, "derecho": 2.5}, "sangrias": 1.25}
            }
            (tmp / "perfiles" / "test.yaml").write_text(yaml.dump(perfil_data), encoding="utf-8")
            
            ficha = {"proposito": "Test", "debe_llevar": [], "no_debe_llevar": [], "extension": {"min": 2, "max": 5, "unidad": "paginas"}, "errores_comunes": [], "criterios": []}
            (tmp / "apa7" / "secciones" / "intro.yaml").write_text(yaml.dump(ficha), encoding="utf-8")
            
            with pytest.raises(ErrorNormativo) as exc_info:
                cargar_normativo("test", base_path=tmp)
            
            assert "extension.max debe ser >=" in str(exc_info.value)

    def test_permite_ia_desconocido_valido(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "perfiles").mkdir()
            (tmp / "apa7" / "secciones").mkdir(parents=True)
            
            perfil_data = {
                "universidad": "UNA",
                "facultad": "Ingenieria",
                "tipo_trabajo": "monografia",
                "idioma": "es",
                "permite_ia": "desconocido",
                "secciones": [{"nombre": "intro", "titulo": "Intro", "tipo": "fija", "extension": {"min": 2, "max": 5, "unidad": "paginas"}, "ficha_requerida": "intro"}],
                "extension_total": {"min": 40, "max": 80, "unidad": "paginas"},
                "min_fuentes": 30,
                "formato": {"fuente": "Times New Roman", "tamaño": 12, "interlineado": 1.5, "margenes": {"superior": 3.0, "inferior": 3.0, "izquierdo": 3.5, "derecho": 2.5}, "sangrias": 1.25}
            }
            (tmp / "perfiles" / "test.yaml").write_text(yaml.dump(perfil_data), encoding="utf-8")
            
            ficha = {"proposito": "Test", "debe_llevar": [], "no_debe_llevar": [], "extension": {"min": 2, "max": 5, "unidad": "paginas"}, "errores_comunes": [], "criterios": []}
            (tmp / "apa7" / "secciones" / "intro.yaml").write_text(yaml.dump(ficha), encoding="utf-8")
            
            resultado = cargar_normativo("test", base_path=tmp)
            assert resultado["perfil"].permite_ia == "desconocido"

    def test_secciones_duplicadas_falla(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "perfiles").mkdir()
            (tmp / "apa7" / "secciones").mkdir(parents=True)
            
            perfil_data = {
                "universidad": "UNA",
                "facultad": "Ingenieria",
                "tipo_trabajo": "monografia",
                "idioma": "es",
                "permite_ia": "desconocido",
                "secciones": [
                    {"nombre": "intro", "titulo": "Intro", "tipo": "fija", "extension": {"min": 2, "max": 5, "unidad": "paginas"}, "ficha_requerida": "intro"},
                    {"nombre": "intro", "titulo": "Intro", "tipo": "fija", "extension": {"min": 2, "max": 5, "unidad": "paginas"}, "ficha_requerida": "intro2"},
                ],
                "extension_total": {"min": 40, "max": 80, "unidad": "paginas"},
                "min_fuentes": 30,
                "formato": {"fuente": "Times New Roman", "tamaño": 12, "interlineado": 1.5, "margenes": {"superior": 3.0, "inferior": 3.0, "izquierdo": 3.5, "derecho": 2.5}, "sangrias": 1.25}
            }
            (tmp / "perfiles" / "test.yaml").write_text(yaml.dump(perfil_data), encoding="utf-8")
            
            with pytest.raises(ErrorNormativo) as exc_info:
                cargar_normativo("test", base_path=tmp)
            
            assert "duplicadas" in str(exc_info.value)

    def test_yaml_vacio_falla(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "perfiles").mkdir()
            
            (tmp / "perfiles" / "test.yaml").write_text("", encoding="utf-8")
            
            with pytest.raises(ErrorNormativo) as exc_info:
                cargar_normativo("test", base_path=tmp)
            
            assert "vacio" in str(exc_info.value).lower() or "valid" in str(exc_info.value).lower()

    def test_ficha_requerida_con_ruta_invalida_falla(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "perfiles").mkdir()
            (tmp / "apa7" / "secciones").mkdir(parents=True)
            
            perfil_data = {
                "universidad": "UNA",
                "facultad": "Ingenieria",
                "tipo_trabajo": "monografia",
                "idioma": "es",
                "permite_ia": "desconocido",
                "secciones": [{"nombre": "intro", "tipo": "fija", "extension": {"min": 2, "max": 5, "unidad": "paginas"}, "ficha_requerida": "subdir/../introduccion"}],
                "extension_total": {"min": 40, "max": 80, "unidad": "paginas"},
                "min_fuentes": 30,
                "formato": {"fuente": "Times New Roman", "tamaño": 12, "interlineado": 1.5, "margenes": {"superior": 3.0, "inferior": 3.0, "izquierdo": 3.5, "derecho": 2.5}, "sangrias": 1.25}
            }
            (tmp / "perfiles" / "test.yaml").write_text(yaml.dump(perfil_data), encoding="utf-8")
            
            ficha = {"proposito": "Test", "debe_llevar": [], "no_debe_llevar": [], "extension": {"min": 2, "max": 5, "unidad": "paginas"}, "errores_comunes": [], "criterios": []}
            (tmp / "apa7" / "secciones" / "introduccion.yaml").write_text(yaml.dump(ficha), encoding="utf-8")
            
            with pytest.raises(ErrorNormativo) as exc_info:
                cargar_normativo("test", base_path=tmp)
            
            assert "invalida" in str(exc_info.value).lower() or "ficha_requerida" in str(exc_info.value).lower()

    def test_normativo_devuelve_modelo_no_dict(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "perfiles").mkdir()
            (tmp / "apa7" / "secciones").mkdir(parents=True)
            
            perfil_data = {
                "universidad": "UNA",
                "facultad": "Ingenieria",
                "tipo_trabajo": "monografia",
                "idioma": "es",
                "permite_ia": "desconocido",
                "secciones": [{"nombre": "intro", "titulo": "Intro", "tipo": "fija", "extension": {"min": 2, "max": 5, "unidad": "paginas"}, "ficha_requerida": "intro"}],
                "extension_total": {"min": 40, "max": 80, "unidad": "paginas"},
                "min_fuentes": 30,
                "formato": {"fuente": "Times New Roman", "tamaño": 12, "interlineado": 1.5, "margenes": {"superior": 3.0, "inferior": 3.0, "izquierdo": 3.5, "derecho": 2.5}, "sangrias": 1.25}
            }
            (tmp / "perfiles" / "test.yaml").write_text(yaml.dump(perfil_data), encoding="utf-8")
            
            ficha = {"proposito": "Test", "debe_llevar": [], "no_debe_llevar": [], "extension": {"min": 2, "max": 5, "unidad": "paginas"}, "errores_comunes": [], "criterios": []}
            (tmp / "apa7" / "secciones" / "intro.yaml").write_text(yaml.dump(ficha), encoding="utf-8")
            
            resultado = cargar_normativo("test", base_path=tmp)
            
            # Verificar que devuelve modelos Pydantic, no dicts
            from amauta.normas.perfil import PerfilInstitucional
            from amauta.normas.ficha import FichaSeccion
            assert isinstance(resultado["perfil"], PerfilInstitucional)
            assert isinstance(resultado["fichas"]["intro"], FichaSeccion)
            assert isinstance(resultado["secciones_ordenadas"], list)
            assert resultado["secciones_ordenadas"] == ["intro"]