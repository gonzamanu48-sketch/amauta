"""Construcción del archivo QMD para Quarto/apaquarto."""
from typing import Dict, Any, List, Optional
from pathlib import Path
import yaml

from amauta.agentes.secciones import armar_orden_secciones


def _cargar_perfil(perfil_id: str) -> Dict[str, Any]:
    """Carga el perfil institucional desde normas/perfiles/."""
    ruta = Path(f"normas/perfiles/{perfil_id}.yaml")
    if not ruta.exists():
        ruta = Path("normas/perfiles/una-puno-base.yaml")
    with open(ruta, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _obtener_orden_secciones(perfil: Dict[str, Any]) -> List[str]:
    """Devuelve el orden de secciones según el perfil."""
    return [sec["nombre"] for sec in perfil.get("secciones", [])]


def _construir_yaml_header(
    tema: str,
    perfil: Dict[str, Any],
    estado: Dict[str, Any],
    recursos_dir: Optional[Path] = None,
    bibliography_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Construye el header YAML para el archivo QMD."""
    formato = perfil.get("formato", {})
    fuente = formato.get("fuente", "Times New Roman")
    tamaño = formato.get("tamaño", 12)
    interlineado = formato.get("interlineado", 2.0)
    margenes = formato.get("margenes", {"superior": 2.54, "inferior": 2.54, "izquierdo": 2.54, "derecho": 2.54})
    
    docx = {
        "reference-doc": "_extensions/wjschne/apaquarto/apaquarto.docx",
        "csl": "csl/apa.csl",
        "bibliography": "referencias.bib",
        "nocite": "@*",
    }
    if recursos_dir is not None:
        base = Path(recursos_dir)
        docx["reference-doc"] = (base / "_extensions/wjschne/apaquarto/apaquarto.docx").resolve().as_posix()
        docx["csl"] = (base / "csl/apa.csl").resolve().as_posix()
    if bibliography_path is not None:
        docx["bibliography"] = Path(bibliography_path).resolve().as_posix()
    
    return {
        "title": tema,
        "citeproc": True,
        "format": {
            "docx": docx
        },
        "lang": perfil.get("idioma", "es"),
        "fontsize": f"{tamaño}pt",
        "fontfamily": fuente,
        "linestretch": interlineado,
        "margin-top": f"{margenes.get('superior', 2.54)}cm",
        "margin-bottom": f"{margenes.get('inferior', 2.54)}cm",
        "margin-left": f"{margenes.get('izquierdo', 2.54)}cm",
        "margin-right": f"{margenes.get('derecho', 2.54)}cm",
    }


def _titulo_seccion(spec: Dict[str, Any], sec_id: str) -> str:
    """Devuelve el título legible de una sección para el QMD."""
    if spec.get("titulo"):
        return spec["titulo"]
    if sec_id == "introduccion":
        return "Introducción"
    if sec_id == "conclusiones":
        return "Conclusiones"
    return sec_id.replace("_", " ").capitalize()


def _orden_desde_estado(perfil: Dict[str, Any], estado: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Obtiene el orden de secciones: usa el generado en redacción si existe, si no el del perfil."""
    orden = estado.get("orden_secciones")
    if orden:
        return orden
    if estado.get("esquema"):
        return armar_orden_secciones(perfil, estado["esquema"])
    return [{"seccion_id": s.get("nombre"), "titulo": s.get("titulo"), "tipo": s.get("tipo")} for s in perfil.get("secciones", [])]


def _construir_cuerpo_qmd(secciones: Dict[str, Any], orden_secciones: List[Dict[str, Any]], estado: Dict[str, Any]) -> str:
    """Construye el cuerpo del QMD con las secciones en orden."""
    lineas = []
    referencias_agregada = False
    
    for item in orden_secciones:
        spec = item if isinstance(item, dict) else {"seccion_id": item, "nombre": item, "titulo": None}
        sec_id = spec.get("seccion_id") or spec.get("nombre")
        if not sec_id:
            continue
        if sec_id == "referencias":
            lineas.append(f"## {_titulo_seccion(spec, sec_id)}\n")
            referencias_agregada = True
            continue
        if sec_id not in secciones:
            continue
        
        sec = secciones[sec_id]
        contenido = sec.get("contenido", "").strip()
        if not contenido:
            continue
        
        titulo = _titulo_seccion(spec, sec_id)
        lineas.append(f"## {titulo}\n")
        lineas.append(contenido)
        lineas.append("")  # línea en blanco entre secciones
    
    if not referencias_agregada:
        lineas.append("## Referencias\n")

    return "\n".join(lineas)


def construir_qmd(
    estado: Dict[str, Any],
    perfil_id: str = "una-puno-base",
    recursos_dir: Optional[Path] = None,
    bibliography_path: Optional[Path] = None,
) -> str:
    """
    Construye el contenido completo del archivo QMD.
    
    Args:
        estado: Diccionario con el estado de la monografía (secciones, tema, etc.)
        perfil_id: ID del perfil institucional (archivo en normas/perfiles/)
        recursos_dir: Raíz con csl/ y _extensions/; si se indica, usa rutas absolutas.
        bibliography_path: Ruta del .bib; si se indica, la usa en el QMD.
    
    Returns:
        Contenido completo del archivo QMD como string.
    """
    perfil = _cargar_perfil(perfil_id)
    tema = estado.get("tema", "Monografía")
    secciones = estado.get("secciones", {})
    orden_secciones = _orden_desde_estado(perfil, estado)
    
    # Header YAML
    yaml_header = _construir_yaml_header(
        tema, perfil, estado,
        recursos_dir=recursos_dir,
        bibliography_path=bibliography_path,
    )
    yaml_str = yaml.dump(yaml_header, allow_unicode=True, sort_keys=False, default_flow_style=False)
    
    # Cuerpo
    cuerpo = _construir_cuerpo_qmd(secciones, orden_secciones, estado)
    
    # Combinar
    qmd = f"---\n{yaml_str}---\n\n{cuerpo}"
    
    return qmd


def guardar_qmd(qmd: str, ruta_salida: Path) -> None:
    """Guarda el QMD en disco."""
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta_salida, "w", encoding="utf-8") as f:
        f.write(qmd)