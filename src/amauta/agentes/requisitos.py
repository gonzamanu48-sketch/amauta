import re
import uuid
import json
import yaml
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from ..normas.perfil import Extension, FormatoPerfil, Margenes, PerfilInstitucional, SeccionPerfil
from ..state import EstadoMonografia
from .normativo import cargar_normativo as cargar_normativo_completo

BASE_DIR = Path(__file__).parent.parent.parent.parent
NORMAS_BASE_PATH = BASE_DIR / "normas" / "perfiles" / "una-puno-base.yaml"
PROYECTOS_DIR = BASE_DIR / "proyectos"
PERFILES_DIR = BASE_DIR / "normas" / "perfiles"

TIPOS_VALIDOS = {"bibliografica", "analisis", "campo", "monografia"}
UNIDADES_VALIDAS = {"palabras", "paginas", "caracteres"}
PERMITE_IA_VALIDOS = {"si", "no", "no se", "desconocido"}

PROYECTOS_DIR.mkdir(parents=True, exist_ok=True)
PERFILES_DIR.mkdir(parents=True, exist_ok=True)


def normalizar_curso_semestre(valor: str) -> str:
    original = valor.strip()
    if ".." in original or "/" in original or "\\" in original:
        raise ValueError("curso/semestre contiene caracteres no permitidos")
    valor = original.lower()
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u")):
        valor = valor.replace(a, b)
    valor = valor.replace("ñ", "n")
    valor = re.sub(r"[^a-z0-9-]", "-", valor)
    valor = re.sub(r"-+", "-", valor)
    valor = valor.strip("-")
    if not valor:
        raise ValueError("curso/semestre vacío tras normalizar")
    return valor


def generar_proyecto_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]


def cargar_normativo(ruta: Path = NORMAS_BASE_PATH) -> PerfilInstitucional:
    """Wrapper que usa el cargar_normativo de agentes/normativo.py y devuelve solo el PerfilInstitucional."""
    perfil_nombre = ruta.stem  # "una-puno-base"
    # normativo.py espera base_path = carpeta que contiene "perfiles/" y "apa7/"
    base_path = ruta.parent.parent
    resultado = cargar_normativo_completo(perfil_nombre, base_path=base_path)
    return resultado["perfil"]


def guardar_perfil(perfil: PerfilInstitucional, curso: str, semestre: str) -> Path:
    c = normalizar_curso_semestre(curso)
    s = normalizar_curso_semestre(semestre)
    nombre_archivo = f"{c}-{s}.yaml"
    ruta = PERFILES_DIR / nombre_archivo
    if ruta.exists():
        raise FileExistsError(f"Perfil ya existe: {ruta}")
    
    secciones_data = []
    for sec in perfil.secciones:
        secciones_data.append({
            "nombre": sec.nombre,
            "titulo": sec.titulo,
            "tipo": sec.tipo,
            "extension": {
                "min": sec.extension.min,
                "max": sec.extension.max,
                "unidad": sec.extension.unidad,
            },
            "ficha_requerida": sec.ficha_requerida,
        })
    
    data = {
        "universidad": perfil.universidad,
        "facultad": perfil.facultad,
        "tipo_trabajo": perfil.tipo_trabajo,
        "idioma": perfil.idioma,
        "permite_ia": perfil.permite_ia,
        "min_fuentes": perfil.min_fuentes,
        "extension_total": {
            "min": perfil.extension_total.min,
            "max": perfil.extension_total.max,
            "unidad": perfil.extension_total.unidad,
        },
        "secciones": secciones_data,
        "formato": {
            "fuente": perfil.formato.fuente,
            "tamaño": perfil.formato.tamaño,
            "interlineado": perfil.formato.interlineado,
            "margenes": {
                "superior": perfil.formato.margenes.superior,
                "inferior": perfil.formato.margenes.inferior,
                "izquierdo": perfil.formato.margenes.izquierdo,
                "derecho": perfil.formato.margenes.derecho,
            },
            "sangrias": perfil.formato.sangrias,
            "logos": perfil.formato.logos,
        },
    }
    with ruta.open("w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
    return ruta


def guardar_requisitos(estado: EstadoMonografia) -> Path:
    proyecto_dir = PROYECTOS_DIR / estado.proyecto_id
    proyecto_dir.mkdir(parents=True, exist_ok=True)
    ruta = proyecto_dir / "requisitos.json"
    
    data = {
        "proyecto_id": estado.proyecto_id,
        "tema": estado.tema,
        "universidad": estado.universidad,
        "perfil": estado.perfil,
        "requisitos": estado.requisitos,
        "requisitos_aprobados": estado.requisitos_aprobados,
        "feedback_requisitos": estado.feedback_requisitos,
        "fecha_creacion": datetime.now().isoformat(),
    }
    with ruta.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return ruta


def guardar_consigna(proyecto_id: str, texto: str) -> Path:
    proyecto_dir = PROYECTOS_DIR / proyecto_id
    proyecto_dir.mkdir(parents=True, exist_ok=True)
    ruta = proyecto_dir / "consigna.txt"
    with ruta.open("w", encoding="utf-8") as f:
        f.write(texto)
    return ruta


def generar_resumen(estado: EstadoMonografia) -> str:
    lines = [
        f"Proyecto: {estado.proyecto_id}",
        f"Universidad: {estado.universidad}",
        f"Perfil: {estado.perfil}",
        f"Tema: {estado.tema}",
        f"Requisitos: {estado.requisitos}",
    ]
    if estado.feedback_requisitos:
        lines.append(f"Feedback: {estado.feedback_requisitos}")
    return "\n".join(lines)


def preguntar_tipo_trabajo(preguntar: Callable[[str], str], base: str) -> str:
    while True:
        opts = ", ".join(sorted(TIPOS_VALIDOS))
        resp = preguntar(f"Tipo de trabajo ({opts}) [{base}]: ").strip().lower()
        if not resp:
            resp = base
        if resp in TIPOS_VALIDOS:
            if resp == "campo":
                print("⚠  v1 no cubre trabajo de campo (fuera de alcance).")
                print("   Elige 'bibliografica' o 'analisis', o escribe 'salir' para cancelar.")
                continue
            return resp
        print(f"  Valor inválido. Opciones: {', '.join(sorted(TIPOS_VALIDOS))}")


def preguntar_tema(preguntar: Callable[[str], str]) -> str:
    while True:
        resp = preguntar("Tema del trabajo: ").strip()
        if resp:
            return resp
        print("  El tema es obligatorio.")


def preguntar_texto_libre(preguntar: Callable[[str], str], prompt: str, default: str = "") -> str:
    default_str = f" [{default}]" if default else ""
    resp = preguntar(f"{prompt}{default_str}: ").strip()
    return resp if resp else default


def preguntar_opcional(preguntar: Callable[[str], str], prompt: str, default: Any = None) -> Any:
    default_str = f" [{default}]" if default is not None else ""
    resp = preguntar(f"{prompt}{default_str}: ").strip()
    if not resp:
        return default
    return resp


def preguntar_curso_semestre(preguntar: Callable[[str], str]) -> tuple[str, str]:
    while True:
        curso = preguntar("Curso (ej: metodologia-investigacion): ").strip()
        semestre = preguntar("Semestre (ej: 2024-1): ").strip()
        try:
            curso_norm = normalizar_curso_semestre(curso)
            semestre_norm = normalizar_curso_semestre(semestre)
            return curso_norm, semestre_norm
        except ValueError as e:
            print(f"  Error: {e}")


def preguntar_permite_ia(
    preguntar: Callable[[str], str], confirmar: Callable[[str], bool], base: str
) -> tuple[str, str | None]:
    while True:
        prompt = f"¿Permite el docente el uso de IA? (si/no/no se) [{base}]: "
        resp = preguntar(prompt).strip().lower()
        if not resp:
            resp = base
        if resp in PERMITE_IA_VALIDOS:
            break
        print("  Opciones: si, no, no se")

    if resp == "no":
        print("\n⚠  ADVERTENCIA: El docente NO permite uso de IA.")
        print("   Usar este bot para generar contenido puede constituir falta académica.")
        if not confirmar("¿Deseas continuar SOLO como borrador de estudio? (si/no): "):
            raise ValueError("Usuario canceló: no continuar sin permiso de IA")
        return "no", "borrador_estudio"
    elif resp == "no se":
        return "desconocido", None
    return resp, None


def entrevistar_requisitos(
    preguntar: Callable[[str], str],
    confirmar: Callable[[str], bool],
    base_path: Path = NORMAS_BASE_PATH,
) -> EstadoMonografia:
    perfil_base = cargar_normativo(base_path)
    proyecto_id = generar_proyecto_id()

    print(f"\n=== Entrevista de requisitos - Proyecto {proyecto_id} ===\n")

    tipo = preguntar_tipo_trabajo(preguntar, "monografia")
    tema = preguntar_tema(preguntar)
    requisitos_texto = preguntar_texto_libre(
        preguntar,
        "Requisitos / consigna / rúbrica (deja vacío si no tienes)",
        ""
    )

    permite_ia, ia_decision = preguntar_permite_ia(preguntar, confirmar, perfil_base.permite_ia)

    pendientes: list[str] = []
    if not requisitos_texto:
        pendientes.append("consigna")
    if permite_ia == "desconocido":
        pendientes.append("permite_ia")

    estado = EstadoMonografia(
        proyecto_id=proyecto_id,
        tema=tema,
        universidad=perfil_base.universidad,
        perfil="una-puno-base",
        requisitos=requisitos_texto or "Pendiente de definir con el docente",
        requisitos_aprobados=False,
        feedback_requisitos="",
    )
    # Agregar campos dinámicos para permitir_ia
    estado.permite_ia = permite_ia
    estado.ia_decision = ia_decision

    guardar_requisitos(estado)

    print("\n--- Perfil reutilizable ---")
    curso, semestre = preguntar_curso_semestre(preguntar)
    perfil_ruta = PERFILES_DIR / f"{curso}-{semestre}.yaml"

    perfil_reutilizable = None
    if perfil_ruta.exists():
        print(f"Ya existe perfil: {perfil_ruta.name}")
        if confirmar("¿Reutilizar perfil existente? (si/no): "):
            with perfil_ruta.open(encoding="utf-8") as f:
                data = yaml.safe_load(f)
            extension_total = data.get("extension_total", {"min": 12, "max": 25, "unidad": "paginas"})
            secciones = []
            for s in data.get("secciones", []):
                secciones.append(SeccionPerfil(
                    nombre=s["nombre"],
                    titulo=s["titulo"],
                    tipo=s.get("tipo", "fija"),
                    extension=s.get("extension", {"min": 1, "max": 5, "unidad": "paginas"}),
                    ficha_requerida=s["ficha_requerida"],
                ))
            formato_data = data.get("formato", {})
            margenes_data = formato_data.get("margenes", {})
            margenes = Margenes(
                superior=margenes_data.get("superior", 2.54),
                inferior=margenes_data.get("inferior", 2.54),
                izquierdo=margenes_data.get("izquierdo", 2.54),
                derecho=margenes_data.get("derecho", 2.54),
            )
            formato = FormatoPerfil(
                fuente=formato_data.get("fuente", "Times New Roman"),
                tamaño=formato_data.get("tamaño", 12),
                interlineado=formato_data.get("interlineado", 2.0),
                margenes=margenes,
                sangrias=formato_data.get("sangrias", 1.27),
                logos=formato_data.get("logos", {}),
            )
            perfil_reutilizable = PerfilInstitucional(
                universidad=data.get("universidad", "Universidad Nacional del Altiplano de Puno"),
                facultad=data.get("facultad", "Facultad de Ingeniería de Minas"),
                tipo_trabajo=data.get("tipo_trabajo", "monografia"),
                idioma=data.get("idioma", "es"),
                permite_ia=data.get("permite_ia", "desconocido"),
                min_fuentes=data.get("min_fuentes", 6),
                extension_total=extension_total,
                secciones=secciones,
                formato=formato,
            )
            # Actualizar estado con el perfil reutilizado
            estado.universidad = perfil_reutilizable.universidad
            estado.perfil = f"{curso}-{semestre}"
        else:
            print("Se usará perfil base para esta sesión (no se guarda nuevo perfil).")
    else:
        if confirmar("¿Guardar perfil reutilizable para este curso/semestre? (si/no): "):
            perfil_reutilizable = PerfilInstitucional(
                universidad=perfil_base.universidad,
                facultad=perfil_base.facultad,
                tipo_trabajo=perfil_base.tipo_trabajo,
                idioma=perfil_base.idioma,
                permite_ia=perfil_base.permite_ia,
                min_fuentes=perfil_base.min_fuentes,
                extension_total=perfil_base.extension_total,
                secciones=perfil_base.secciones,
                formato=perfil_base.formato,
            )
            guardar_perfil(perfil_reutilizable, curso, semestre)
            print(f"Perfil guardado en: {perfil_ruta}")

    return estado


__all__ = [
    "entrevistar_requisitos",
    "cargar_normativo",
    "guardar_perfil",
    "guardar_requisitos",
    "guardar_consigna",
    "generar_resumen",
    "normalizar_curso_semestre",
    "generar_proyecto_id",
]