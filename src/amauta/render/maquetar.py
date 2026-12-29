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
    cmd = [
        "quarto", "render", str(qmd_path),
        "--to", "docx",
        "--output-dir", str(salida_dir),
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if result.returncode != 0:
            logger.error(f"Quarto render falló: {result.stderr}")
            raise RuntimeError(f"Quarto render falló: {result.stderr}")
        
        # Buscar el DOCX generado
        docx_files = list(salida_dir.glob("*.docx"))
        if not docx_files:
            raise RuntimeError("Quarto no generó archivo DOCX")
        
        docx_path = docx_files[0]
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
    
    # Quitar la primera página: buscar section break o page break al inicio
    # La portada de apaquarto suele ser el primer párrafo/section
    # Estrategia simple: si el documento tiene más de una sección, quitar la primera
    if len(doc.sections) > 1:
        # No es trivial quitar una sección en python-docx
        # Alternativa: recrear el documento sin la primera sección
        pass
    
    # Método alternativo: quitar los primeros párrafos hasta el primer heading real
    # Esto es más robusto
    paragraphs = list(doc.paragraphs)
    if len(paragraphs) > 10:  # Umbral heurístico
        # Buscar el primer heading de nivel 1 o 2 (## o ### en QMD)
        inicio_contenido = 0
        for i, p in enumerate(paragraphs):
            if p.style.name.startswith("Heading"):
                inicio_contenido = i
                break
        
        if inicio_contenido > 0:
            # Crear nuevo documento con el contenido a partir del heading
            from docx import Document as DocxDocument
            new_doc = DocxDocument()
            
            # Copiar estilos
            for style in doc.styles:
                if style.name not in new_doc.styles:
                    try:
                        new_doc.styles.add_style(style.name, style.type)
                    except:
                        pass
            
            # Copiar contenido a partir del heading
            for p in paragraphs[inicio_contenido:]:
                new_p = new_doc.add_paragraph()
                new_p.style = p.style
                for run in p.runs:
                    new_run = new_p.add_run(run.text)
                    new_run.bold = run.bold
                    new_run.italic = run.italic
                    new_run.font.size = run.font.size
                    new_run.font.name = run.font.name
                    new_run.font.color.rgb = run.font.color.rgb
            
            # Copiar tablas
            for table in doc.tables:
                new_table = new_doc.add_table(rows=len(table.rows), cols=len(table.columns))
                for i, row in enumerate(table.rows):
                    for j, cell in enumerate(row.cells):
                        new_table.cell(i, j).text = cell.text
            
            new_doc.save(str(docx_path))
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
    
    try:
        convert(str(docx_path), str(salida_pdf))
        logger.info(f"PDF generado: {salida_pdf}")
        return salida_pdf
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
    # 1. Renderizar cuerpo
    cuerpo_docx = renderizar_cuerpo(qmd_path, proyecto_dir)
    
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
        for f in [cuerpo_docx, qmd_path.with_suffix(".docx")]:
            if f.exists() and f != final_docx:
                try:
                    f.unlink()
                except:
                    pass
    
    return {
        "docx": final_docx,
        "pdf": pdf_path,
    }