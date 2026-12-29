"""Ensamblado de orden de secciones para redacción, crítico y QMD."""
from typing import Any, Dict, List
import re


def _slug_seccion(titulo: str, indice: int) -> str:
    base = "".join(c if c.isalnum() else "_" for c in str(titulo or "").strip()).lower()
    base = re.sub(r"_+", "_", base).strip("_") or f"capitulo_{indice}"
    return f"{base}_{indice}"


def armar_orden_secciones(perfil: Dict[str, Any], esquema: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Arma las secciones del documento: introducción, un capítulo por cada
    capítulo del esquema aprobado y conclusiones.

    Devuelve especificaciones con:
      - seccion_id: identificador estable de la sección
      - clave_capitulo: clave usada en estado.fuentes_por_capitulo (título del capítulo o nombre fijo)
      - nombre: id de sección del perfil/orden
      - titulo: título legible para el documento
      - tipo: "fija" o "desarrollo"
      - ficha_requerida: ficha APA 7 a usar
    """
    specs: List[Dict[str, Any]] = []
    por_nombre = {s.get("nombre"): s for s in perfil.get("secciones", []) if isinstance(s, dict)}

    intro = por_nombre.get("introduccion")
    if intro:
        specs.append({
            **intro,
            "seccion_id": "introduccion",
            "clave_capitulo": "introduccion",
            "tipo": "fija",
            "ficha_requerida": intro.get("ficha_requerida", "introduccion"),
        })

    for i, cap in enumerate(esquema.get("capitulos_desarrollo", []), 1):
        titulo = cap.get("titulo") or f"Capítulo {i}"
        specs.append({
            "nombre": _slug_seccion(titulo, i),
            "titulo": titulo,
            "tipo": "desarrollo",
            "seccion_id": f"capitulo_{i}_{_slug_seccion(titulo, i)}",
            "clave_capitulo": titulo,
            "ficha_requerida": "capitulo_desarrollo",
            "extension": {"min": 2, "max": 4, "unidad": "paginas"},
        })

    concl = por_nombre.get("conclusiones")
    if concl:
        specs.append({
            **concl,
            "seccion_id": "conclusiones",
            "clave_capitulo": "conclusiones",
            "tipo": "fija",
            "ficha_requerida": concl.get("ficha_requerida", "conclusiones"),
        })

    return specs


def specs_por_id(specs: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {s.get("seccion_id") or s.get("nombre"): s for s in specs}
