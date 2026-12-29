"""Módulo de maquetado: QMD -> DOCX (Quarto/apaquarto) -> PDF (Word)."""
import logging
import subprocess
import shutil
from pathlib import Path
from typing import Dict, Any, Optional, Tuple

logger = logging.getLogger(__name__)


def renderizar_cuerpo(qmd_path: Path, salida_dir: Path) -> Path:
    """
    Convierte QMD a DOCX usando Quarto + apaquarto.
    
    Returns:
        Ruta al DOCX generado.
    """
    salida_dir.mkdir(parents=True, exist_ok=True)
    
    # Quarto render a DOCX
    qmd_abs = qmd_path.resolve()
    salida_abs = salida_dir.resolve()
    cmd = [
        "quarto", "render", str(qmd_abs),
        "--to", "docx",
        "--output-dir", str(salida_abs),
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if result.returncode != 0:
            logger.error(f"Quarto render falló: {result.stderr}")
            raise RuntimeError(f"Quarto render falló: {result.stderr}")
        
        # Buscar el DOCX generado (preferir el que corresponde al QMD)
        esperado = salida_abs / f"{qmd_abs.stem}.docx"
        docx_files = list(salida_abs.glob("*.docx"))
        if not docx_files:
            raise RuntimeError("Quarto no generó archivo DOCX")
        if esperado.exists():
            docx_path = esperado
        else:
            docx_path = max(docx_files, key=lambda p: p.stat().st_mtime)
        logger.info(f"Cuerpo renderizado a DOCX: {docx_path}")
        return docx_path
        
    except subprocess.TimeoutExpired:
        raise RuntimeError("Timeout en Quarto render (300s)")
    except FileNotFoundError:
        raise RuntimeError("Quarto no encontrado en PATH")


def _quitar_portada_apaquarto(docx_path: Path) -> None:
    """
    Quita la primera página (portada que genera apaquarto) del DOCX.
    Modifica el archivo in-place.
    """
    from docx import Document
    
    doc = Document(str(docx_path))
    paragraphs = list(doc.paragraphs)
    if not paragraphs:
        return

    inicio_contenido = 0
    for i, p in enumerate(paragraphs):
        if p.style.name.startswith("Heading"):
            inicio_contenido = i
            break

    if inicio_contenido > 0:
        for p in paragraphs[:inicio_contenido]:
            elemento = p._element
            padre = elemento.getparent()
            if padre is not None:
                padre.remove(elemento)
        doc.save(str(docx_path))
        logger.info(f"Portada apaquarto removida de {docx_path}")


def unir_caratula_cuerpo(caratula_path: Path, cuerpo_path: Path, salida_path: Path) -> Path:
    """
    Une carátula + cuerpo en un solo DOCX usando docxcompose.
    
    Returns:
        Ruta al DOCX final unido.
    """
    try:
        from docxcompose.composer import Composer
        from docx import Document
    except ImportError:
        raise RuntimeError("docxcompose y python-docx son requeridos para unir documentos")
    
    salida_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Cargar carátula como documento base
    master = Document(str(caratula_path))
    if not master.paragraphs or 'w:type="page"' not in master.paragraphs[-1]._p.xml:
        master.add_page_break()
    composer = Composer(master)
    
    # Añadir cuerpo
    cuerpo_doc = Document(str(cuerpo_path))
    composer.append(cuerpo_doc)
    
    # Guardar
    composer.save(str(salida_path))
    logger.info(f"Documento unido guardado en: {salida_path}")
    return salida_path


def a_pdf(docx_path: Path, salida_pdf: Path) -> Optional[Path]:
    """
    Convierte DOCX a PDF usando docx2pdf (requiere Word instalado).
    
    Returns:
        Ruta al PDF generado, o None si falla.
    """
    try:
        from docx2pdf import convert
    except ImportError:
        logger.warning("docx2pdf no instalado, saltando generación de PDF")
        return None
    
    salida_pdf.parent.mkdir(parents=True, exist_ok=True)
    docx_abs = Path(docx_path).resolve()
    pdf_abs = Path(salida_pdf).resolve()
    
    try:
        convert(str(docx_abs), str(pdf_abs))
        if not pdf_abs.exists():
            logger.warning(f"docx2pdf no generó el PDF esperado: {pdf_abs}")
            return None
        logger.info(f"PDF generado: {pdf_abs}")
        return pdf_abs
    except Exception as e:
        logger.warning(f"Fallo al generar PDF con docx2pdf: {e}. Solo se entregará DOCX.")
        return None


def maquetar_completo(
    qmd_path: Path,
    caratula_path: Path,
    proyecto_dir: Path,
    limpiar_intermedios: bool = True
) -> Dict[str, Optional[Path]]:
    """
    Pipeline completo de maquetado:
    1. QMD -> DOCX (cuerpo) con Quarto/apaquarto
    2. Quitar portada apaquarto del cuerpo
    3. Unir carátula + cuerpo
    4. DOCX -> PDF con docx2pdf/Word
    
    Returns:
        Dict con rutas: {"docx": ..., "pdf": ... (o None)}
    """
    proyecto_dir = Path(proyecto_dir)
    proyecto_dir.mkdir(parents=True, exist_ok=True)
    intermedios_dir = proyecto_dir / "_intermedios"
    if intermedios_dir.exists():
        shutil.rmtree(intermedios_dir, ignore_errors=True)

    # 1. Renderizar cuerpo
    cuerpo_docx = renderizar_cuerpo(qmd_path, intermedios_dir)
    
    # 2. Quitar portada apaquarto
    _quitar_portada_apaquarto(cuerpo_docx)
    
    # 3. Unir carátula + cuerpo
    final_docx = proyecto_dir / "monografia.docx"
    unir_caratula_cuerpo(caratula_path, cuerpo_docx, final_docx)
    
    # 4. Generar PDF
    final_pdf = proyecto_dir / "monografia.pdf"
    pdf_path = a_pdf(final_docx, final_pdf)
    
    # 5. Limpiar intermedios si se pide
    if limpiar_intermedios:
        if intermedios_dir.exists():
            shutil.rmtree(intermedios_dir, ignore_errors=True)
        for f in [qmd_path.with_suffix(".docx")]:
            if f.exists() and f != final_docx:
                try:
                    f.unlink()
                except OSError:
                    pass
    
    return {
        "docx": final_docx,
        "pdf": pdf_path,
    }