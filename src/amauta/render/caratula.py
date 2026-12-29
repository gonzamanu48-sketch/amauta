"""Generación de la carátula institucional con docxtpl."""
import logging
from pathlib import Path
from typing import Dict, Any, Optional
import json

logger = logging.getLogger(__name__)


def _cargar_plantilla_base() -> str:
    """Devuelve el contenido de una plantilla DOCX base mínima si no hay plantilla real."""
    # Esta es una plantilla base muy simple que docxtpl puede usar
    # En producción se debe usar una plantilla .docx real
    return None


def _preparar_datos_caratula(estado: Dict[str, Any], perfil: Dict[str, Any], requisitos: Dict[str, Any]) -> Dict[str, Any]:
    """Prepara los datos para la plantilla de carátula."""
    universidad = perfil.get("universidad", "Universidad")
    facultad = perfil.get("facultad", "Facultad")
    tema = estado.get("tema", "Tema de la monografía")
    
    # Datos de requisitos
    autor = requisitos.get("autor", "Autor")
    curso = requisitos.get("curso", "Curso")
    docente = requisitos.get("docente", "Docente")
    fecha = requisitos.get("fecha_entrega", "Fecha")
    
    # Logos
    logos = perfil.get("formato", {}).get("logos", {})
    
    return {
        "universidad": universidad,
        "facultad": facultad,
        "tema": tema,
        "autor": autor,
        "curso": curso,
        "docente": docente,
        "fecha": fecha,
        "logo_uni_path": logos.get("universidad", ""),
        "logo_fac_path": logos.get("facultad", ""),
    }


def generar_caratula(
    estado: Dict[str, Any],
    perfil: Dict[str, Any],
    requisitos: Dict[str, Any],
    ruta_salida: Path,
    ruta_plantilla: Optional[Path] = None
) -> None:
    """
    Genera la carátula institucional como DOCX usando docxtpl.
    
    Si no hay plantilla real en plantillas/caratulas/, genera una provisional
    con python-docx y registra "PROVISIONAL" en el log.
    """
    try:
        from docxtpl import DocxTemplate
        from docx import Document
        from docx.shared import Pt, Cm, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except ImportError:
        raise RuntimeError("docxtpl y python-docx son requeridos para generar la carátula")
    
    datos = _preparar_datos_caratula(estado, perfil, requisitos)
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    
    # Buscar plantilla real
    plantilla_real = None
    if ruta_plantilla and ruta_plantilla.exists():
        plantilla_real = ruta_plantilla
    else:
        # Buscar en plantillas/caratulas/
        plantillas_dir = Path("plantillas/caratulas")
        if plantillas_dir.exists():
            for f in plantillas_dir.glob("*.docx"):
                plantilla_real = f
                break
    
    if plantilla_real:
        # Usar plantilla real con docxtpl
        tpl = DocxTemplate(str(plantilla_real))
        tpl.render(datos)
        tpl.save(str(ruta_salida))
        logger.info(f"Carátula generada con plantilla real: {plantilla_real}")
    else:
        # Generar plantilla provisional con python-docx
        logger.warning("PROVISIONAL: No se encontró plantilla de carátula real. Generando carátula provisional.")
        _generar_caratula_provisional(datos, ruta_salida)
        logger.info(f"Carátula provisional generada: {ruta_salida}")


def _generar_caratula_provisional(datos: Dict[str, Any], ruta_salida: Path) -> None:
    """Genera una carátula básica con python-docx cuando no hay plantilla real."""
    from docx import Document
    from docx.shared import Pt, Cm, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    
    doc = Document()
    
    # Configurar márgenes
    for section in doc.sections:
        section.top_margin = Cm(2.54)
        section.bottom_margin = Cm(2.54)
        section.left_margin = Cm(2.54)
        section.right_margin = Cm(2.54)
    
    # Título de la universidad
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(datos["universidad"])
    run.bold = True
    run.font.size = Pt(16)
    run.font.name = "Times New Roman"
    
    # Facultad
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(datos["facultad"])
    run.font.size = Pt(14)
    run.font.name = "Times New Roman"
    
    # Espacio
    for _ in range(4):
        doc.add_paragraph()
    
    # Título de la monografía
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(datos["tema"])
    run.bold = True
    run.font.size = Pt(18)
    run.font.name = "Times New Roman"
    
    # Espacio
    for _ in range(4):
        doc.add_paragraph()
    
    # Datos del autor
    campos = [
        ("Autor:", datos["autor"]),
        ("Curso:", datos["curso"]),
        ("Docente:", datos["docente"]),
        ("Fecha:", datos["fecha"]),
    ]
    
    for label, value in campos:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(f"{label} ")
        run.bold = True
        run.font.size = Pt(12)
        run.font.name = "Times New Roman"
        run = p.add_run(value)
        run.font.size = Pt(12)
        run.font.name = "Times New Roman"
    
    doc.save(str(ruta_salida))