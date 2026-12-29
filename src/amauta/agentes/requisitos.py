import json
import re
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from ..normas.perfil import Extension, FormatoPerfil, Margenes, PerfilInstitucional
from ..state import EstadoMonografia

BASE_DIR = Path(__file__).parent.parent.parent.parent
NORMAS_BASE_PATH = BASE_DIR / "normas" / "perfiles" / "una-puno-base.yaml"
PROYECTOS_DIR = BASE_DIR / "proyectos"
PERFILES_DIR = BASE_DIR / "normas" / "perfiles"

TIPOS_VALIDOS = {"bibliografica", "analisis", "campo", "monografia"}
TIPOS_OBLIGATORIOS = {"tipo_trabajo", "tema", "extension"}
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
    with ruta.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    extension_data = data.get("extension_total", {})
    extension_total = Extension(
        min=extension_data.get("min", 12),
        max=extension_data.get("max", 25),
        unidad=extension_data.get("unidad", "paginas"),
    )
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
    secciones = []
    for s in data.get("secciones", []):
        ext = s.get("extension", {})
        secciones.append({
            "nombre": s["nombre"],
            "titulo": s["titulo"],
            "tipo": s.get("tipo", "fija"),
            "extension": {
                "min": ext.get("min", 1),
                "max": ext.get("max", 5),
                "unidad": ext.get("unidad", "paginas"),
            },
            "ficha_requerida": s["ficha_requerida"],
        })
    return PerfilInstitucional(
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


def guardar_perfil(perfil: PerfilInstitucional, curso: str, semestre: str) -> Path:
    c = normalizar_curso_semestre(curso)
    s = normalizar_curso_semestre(semestre)
    nombre_archivo = f"{c}-{s}.yaml"
    ruta = PERFILES_DIR / nombre_archivo
    if ruta.exists():
        raise FileExistsError(f"Perfil ya existe: {ruta}")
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
        "secciones": [
            {
                "nombre": sec.nombre,
                "titulo": sec.titulo,
                "tipo": sec.tipo,
                "extension": {
                    "min": sec.extension.min,
                    "max": sec.extension.max,
                    "unidad": sec.extension.unidad,
                },
                "ficha_requerida": sec.ficha_requerida,
            }
            for sec in perfil.secciones
        ],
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


def guardar_consigna(proyecto_id: str, texto: str) -> Path:
    proyecto_dir = PROYECTOS_DIR / proyecto_id
    proyecto_dir.mkdir(parents=True, exist_ok=True)
    ruta = proyecto_dir / "consigna.txt"
    with ruta.open("w", encoding="utf-8") as f:
        f.write(texto)
    return ruta


def guardar_requisitos_locales(proyecto_id: str, datos: dict) -> Path:
    """Guarda datos de carátula solo en el proyecto local (nunca salen a APIs)."""
    proyecto_dir = PROYECTOS_DIR / proyecto_id
    proyecto_dir.mkdir(parents=True, exist_ok=True)
    ruta = proyecto_dir / "requisitos.json"
    with ruta.open("w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
    return ruta


def cargar_requisitos_locales(proyecto_id: str) -> dict:
    ruta = PROYECTOS_DIR / proyecto_id / "requisitos.json"
    with ruta.open(encoding="utf-8") as f:
        return json.load(f)


def generar_resumen(estado: EstadoMonografia) -> str:
    lines = [
        f"Proyecto: {estado.proyecto_id}",
        f"Tema: {estado.tema}",
        f"Requisitos: {estado.requisitos}",
        f"Permite IA: {estado.permite_ia}",
    ]
    if estado.ia_decision:
        lines.append(f"Decisión IA: {estado.ia_decision}")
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


def preguntar_extension(preguntar: Callable[[str], str], base: Extension) -> Extension:
    while True:
        resp_min = preguntar(f"Extensión mínima ({base.unidad}) [{base.min}]: ").strip()
        resp_max = preguntar(f"Extensión máxima ({base.unidad}) [{base.max}]: ").strip()
        prompt = f"Unidad (palabras/paginas/caracteres) [{base.unidad}]: "
        resp_unidad = preguntar(prompt).strip().lower()

        min_val = int(resp_min) if resp_min else base.min
        max_val = int(resp_max) if resp_max else base.max
        unidad = resp_unidad if resp_unidad in UNIDADES_VALIDAS else base.unidad

        try:
            return Extension(min=min_val, max=max_val, unidad=unidad)
        except ValueError as e:
            print(f"  Error: {e}")


def preguntar_opcional(preguntar: Callable[[str], str], prompt: str, default: Any = None) -> Any:
    default_str = f" [{default}]" if default is not None else ""
    resp = preguntar(f"{prompt}{default_str}: ").strip()
    if not resp:
        return default
    return resp


def preguntar_min_fuentes(preguntar: Callable[[str], str], base: int | None) -> int | None:
    resp = preguntar_opcional(preguntar, "Mínimo de fuentes", base)
    if resp is None or resp == "":
        return None
    try:
        return int(resp)
    except ValueError:
        print("  Valor inválido, se deja como pendiente")
        return None


def preguntar_idioma(preguntar: Callable[[str], str], base: str | None) -> str | None:
    return preguntar_opcional(preguntar, "Idioma", base)


def preguntar_formato(preguntar: Callable[[str], str], base: FormatoPerfil | None) -> FormatoPerfil | None:
    print("Formato (deja vacío para usar base o marcar pendiente):")
    fuente = preguntar_opcional(preguntar, "  Fuente", base.fuente if base else None)
    tamaño = preguntar_opcional(preguntar, "  Tamaño", base.tamaño if base else None)
    interlineado = preguntar_opcional(
        preguntar, "  Interlineado", base.interlineado if base else None
    )
    margenes = None
    if base and base.margenes:
        margenes_dict = base.margenes.model_dump()
        margenes = {}
        for k, v in margenes_dict.items():
            resp = preguntar_opcional(preguntar, f"  Margen {k}", v)
            if resp is not None:
                try:
                    margenes[k] = float(resp)
                except ValueError:
                    pass
    sangria = preguntar_opcional(preguntar, "  Sangría", base.sangrias if base else None)

    if any(v is not None for v in [fuente, tamaño, interlineado, margenes, sangria]):
        return FormatoPerfil(
            fuente=fuente,
            tamaño=int(tamaño) if tamaño is not None else None,
            interlineado=float(interlineado) if interlineado is not None else None,
            margenes=Margenes(**margenes) if margenes else None,
            sangrias=float(sangria) if sangria is not None else None,
            logos={},
        )
    return None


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


def preguntar_consigna(preguntar: Callable[[str], str]) -> str | None:
    resp = preguntar("¿Quieres pegar la consigna/rúbrica? (si/no): ").strip().lower()
    if resp == "si":
        print("Pega la consigna (Ctrl+D o línea vacía para terminar):")
        lineas = []
        while True:
            try:
                linea = input()
                if not linea:
                    break
                lineas.append(linea)
            except EOFError:
                break
        return "\n".join(lineas) if lineas else None
    return None


def preguntar_datos_caratula(preguntar: Callable[[str], str]) -> dict:
    """Pide datos personales de carátula que solo se guardan en el proyecto local."""
    print("\n--- Datos de carátula (solo se guardan en local) ---")
    autor = preguntar("Autor: ").strip() or "Autor"
    docente = preguntar("Docente: ").strip() or "Docente"
    fecha_entrega = preguntar("Fecha de entrega (ej: 2024-12-31): ").strip() or "Fecha"
    return {"autor": autor, "docente": docente, "fecha_entrega": fecha_entrega}


def _preguntar_curso_semestre_completo(
    preguntar: Callable[[str], str],
) -> tuple[str, str, str, str]:
    while True:
        curso = preguntar("Curso (ej: metodologia-investigacion): ").strip()
        semestre = preguntar("Semestre (ej: 2024-1): ").strip()
        try:
            curso_norm = normalizar_curso_semestre(curso)
            semestre_norm = normalizar_curso_semestre(semestre)
            return curso_norm, semestre_norm, curso, semestre
        except ValueError as e:
            print(f"  Error: {e}")


def preguntar_curso_semestre(preguntar: Callable[[str], str]) -> tuple[str, str]:
    curso_norm, semestre_norm, _, _ = _preguntar_curso_semestre_completo(preguntar)
    return curso_norm, semestre_norm


def entrevistar(
    preguntar: Callable[[str], str],
    confirmar: Callable[[str], bool],
    base_path: Path = NORMAS_BASE_PATH,
    proyecto_id: str | None = None,
) -> dict:
    perfil_base = cargar_normativo(base_path)
    if proyecto_id is None:
        proyecto_id = generar_proyecto_id()

    print(f"\n=== Entrevista de requisitos - Proyecto {proyecto_id} ===\n")

    tipo = preguntar_tipo_trabajo(preguntar, "monografia")
    tema = preguntar_tema(preguntar)
    extension = preguntar_extension(preguntar, perfil_base.extension_total)

    pendientes: list[str] = []

    min_fuentes = preguntar_min_fuentes(preguntar, perfil_base.min_fuentes)
    if min_fuentes is None:
        pendientes.append("min_fuentes")

    idioma = preguntar_idioma(preguntar, perfil_base.idioma)
    if idioma is None:
        pendientes.append("idioma")

    formato = preguntar_formato(preguntar, perfil_base.formato)
    if formato is None:
        pendientes.append("formato")

    permite_ia, ia_decision = preguntar_permite_ia(preguntar, confirmar, perfil_base.permite_ia)
    if permite_ia == "desconocido":
        pendientes.append("permite_ia")

    consigna_texto = preguntar_consigna(preguntar)
    consigna_path = None
    if consigna_texto:
        consigna_path = str(guardar_consigna(proyecto_id, consigna_texto))

    requisitos_texto = f"Tipo: {tipo}\nTema: {tema}\nExtensión: {extension.min}-{extension.max} {extension.unidad}"
    if min_fuentes:
        requisitos_texto += f"\nMín. fuentes: {min_fuentes}"
    if idioma:
        requisitos_texto += f"\nIdioma: {idioma}"
    if formato:
        fmt = formato
        parts = []
        if fmt.fuente:
            parts.append(f"fuente={fmt.fuente}")
        if fmt.tamaño:
            parts.append(f"tamaño={fmt.tamaño}")
        if fmt.interlineado:
            parts.append(f"interlineado={fmt.interlineado}")
        if fmt.margenes:
            parts.append(f"márgenes={fmt.margenes}")
        if fmt.sangrias:
            parts.append(f"sangría={fmt.sangrias}")
        if parts:
            requisitos_texto += f"\nFormato: {', '.join(parts)}"
    requisitos_texto += f"\nPermite IA: {permite_ia}"
    if ia_decision:
        requisitos_texto += f"\nDecisión IA: {ia_decision}"
    if pendientes:
        requisitos_texto += f"\nPendientes: {', '.join(pendientes)}"

    datos_caratula = preguntar_datos_caratula(preguntar)

    print("\n--- Perfil reutilizable ---")
    curso, semestre, curso_texto, _ = _preguntar_curso_semestre_completo(preguntar)
    datos_caratula["curso"] = curso_texto
    perfil_ruta = PERFILES_DIR / f"{curso}-{semestre}.yaml"

    perfil_reutilizable = None
    if perfil_ruta.exists():
        print(f"Ya existe perfil: {perfil_ruta.name}")
        if confirmar("¿Reutilizar perfil existente? (si/no): "):
            with perfil_ruta.open(encoding="utf-8") as f:
                data = yaml.safe_load(f)
            extension_data = data.get("extension_total", {})
            extension_perfil = Extension(
                min=extension_data.get("min", 12),
                max=extension_data.get("max", 25),
                unidad=extension_data.get("unidad", "paginas"),
            )
            formato_data = data.get("formato", {})
            margenes_data = formato_data.get("margenes", {})
            margenes = Margenes(
                superior=margenes_data.get("superior", 2.54),
                inferior=margenes_data.get("inferior", 2.54),
                izquierdo=margenes_data.get("izquierdo", 2.54),
                derecho=margenes_data.get("derecho", 2.54),
            )
            formato_perfil = FormatoPerfil(
                fuente=formato_data.get("fuente"),
                tamaño=formato_data.get("tamaño"),
                interlineado=formato_data.get("interlineado"),
                margenes=margenes if margenes else None,
                sangrias=formato_data.get("sangrias"),
                logos=formato_data.get("logos", {}),
            )
            perfil_reutilizable = PerfilInstitucional(
                universidad=data.get("universidad", "Universidad Nacional del Altiplano de Puno"),
                facultad=data.get("facultad", "Facultad de Ingeniería de Minas"),
                tipo_trabajo=data.get("tipo_trabajo", "monografia"),
                idioma=data.get("idioma", "es"),
                permite_ia=data.get("permite_ia", "desconocido"),
                min_fuentes=data.get("min_fuentes"),
                extension_total=extension_perfil,
                secciones=data.get("secciones", []),
                formato=formato_perfil,
            )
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

    requisitos_locales_path = guardar_requisitos_locales(proyecto_id, datos_caratula)
    perfil_nombre = f"{curso}-{semestre}" if perfil_reutilizable else Path(base_path).stem

    return {
        "proyecto_id": proyecto_id,
        "universidad": perfil_base.universidad,
        "tipo_trabajo": tipo,
        "tema": tema,
        "extension": extension,
        "min_fuentes": min_fuentes,
        "idioma": idioma,
        "formato": formato,
        "permite_ia": permite_ia,
        "ia_decision": ia_decision,
        "pendientes": pendientes,
        "consigna_path": consigna_path,
        "requisitos_texto": requisitos_texto,
        "perfil_reutilizable": perfil_reutilizable,
        "perfil_nombre": perfil_nombre,
        "requisitos_locales_path": str(requisitos_locales_path),
    }


__all__ = [
    "entrevistar",
    "cargar_normativo",
    "guardar_perfil",
    "guardar_consigna",
    "guardar_requisitos_locales",
    "cargar_requisitos_locales",
    "generar_resumen",
    "normalizar_curso_semestre",
    "generar_proyecto_id",
]