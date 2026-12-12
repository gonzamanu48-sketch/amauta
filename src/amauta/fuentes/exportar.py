import re
import unicodedata
from pathlib import Path
from typing import List, Dict, Set, Optional
from ..state import FuenteVerificada, Autor


def _normalizar_apellido(texto: str) -> str:
    """Normaliza un apellido para usar en clave: sin tildes, minúsculas, solo alfanumérico."""
    if not texto:
        return "sinapellido"
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[^a-zA-Z0-9]", "", texto.lower())
    return texto or "sinapellido"


def _extraer_apellido_principal(autores: Optional[List[Autor]]) -> str:
    """Extrae el apellido del primer autor para la clave."""
    if not autores:
        return "sinapellido"
    for a in autores:
        if a.family:
            return _normalizar_apellido(a.family)
        if a.literal:
            # institución: primera palabra significativa (última palabra larga)
            palabras = a.literal.split()
            candidatos = [p for p in palabras if len(p) > 2 and p.lower() not in {"de", "la", "el", "los", "las", "y", "un", "una", "del", "universidad", "instituto", "facultad", "nacional"}]
            if candidatos:
                return _normalizar_apellido(candidatos[-1])
    return "sinapellido"


def asignar_claves(fuentes: Dict[str, FuenteVerificada], existentes: Optional[Set[str]] = None) -> Dict[str, FuenteVerificada]:
    """
    Asigna claves estables a las fuentes verificadas.
    Formato: apellido_normalizado + año + letra (a,b,c...) si hay choque.
    No reasigna claves ya existentes en 'existentes'.
    Lanza ValueError si hay duplicados o claves vacías tras la asignación.
    """
    if existentes is None:
        existentes = set()
    
    # Verificar claves originales duplicadas en fuentes verificadas
    claves_originales = [f.clave for _, f in fuentes.items() if f.estado == "verificada"]
    if len(claves_originales) != len(set(claves_originales)):
        duplicadas = [c for c in claves_originales if claves_originales.count(c) > 1]
        raise ValueError(f"Claves originales duplicadas: {set(duplicadas)}")
    
    usadas = set(existentes)
    resultado = {}
    
    for clave_original, fuente in fuentes.items():
        if fuente.estado != "verificada":
            resultado[clave_original] = fuente
            continue
        
        # Generar clave basada en apellido + año para fuentes verificadas
        apellido = _extraer_apellido_principal(fuente.autores)
        anio = str(fuente.anio) if fuente.anio else "sf"
        base = f"{apellido}{anio}"
        
        # Encontrar letra disponible
        contador = 0
        while True:
            letra = chr(ord('a') + contador) if contador < 26 else f"{contador}"
            candidata = f"{base}{letra}"
            if candidata not in usadas:
                usada = candidata
                break
            contador += 1
        
        if usada in usadas:
            raise ValueError(f"Clave duplicada generada: {usada}")
        
        usadas.add(usada)
        
        # Crear nueva fuente con clave actualizada
        nueva_fuente = fuente.model_copy(update={"clave": usada, "clave_origen": clave_original})
        resultado[usada] = nueva_fuente
    
    return resultado


def _escapar_bibtex(texto: str, es_doi_o_url: bool = False) -> str:
    """Escapa caracteres especiales para BibTeX."""
    if es_doi_o_url:
        return texto
    if not texto:
        return ""
    # Usar placeholder para backslash para evitar doble escape
    PLACEHOLDER = "\x00"
    resultado = texto
    # Primero: backslash a placeholder
    resultado = resultado.replace("\\", PLACEHOLDER)
    # Luego: resto de escapes (sus reemplazos contienen backslashes)
    resultado = resultado.replace("{", r"\{")
    resultado = resultado.replace("}", r"\}")
    resultado = resultado.replace("~", r"\textasciitilde{}")
    resultado = resultado.replace("^", r"\textasciicircum{}")
    resultado = resultado.replace("&", r"\&")
    resultado = resultado.replace("%", r"\%")
    resultado = resultado.replace("$", r"\$")
    resultado = resultado.replace("#", r"\#")
    resultado = resultado.replace("_", r"\_")
    # Finalmente: placeholder a escape correcto
    resultado = resultado.replace(PLACEHOLDER, r"\textbackslash{}")
    return resultado


def _formato_autores_bibtex(autores: Optional[List]) -> str:
    """Formatea autores para BibTeX: 'Apellido, Nombre and Apellido, Nombre'."""
    if not autores:
        return ""
    partes = []
    for a in autores:
        if a.literal:
            partes.append(f"{{{a.literal}}}")
        elif a.family and a.given:
            partes.append(f"{a.family}, {a.given}")
        elif a.family:
            partes.append(a.family)
        elif a.given:
            partes.append(a.given)
        elif a.literal:
            partes.append(f"{{{a.literal}}}")
    return " and ".join(partes)


def _formato_autores_ris(autores: Optional[List]) -> List[str]:
    """Formatea autores para RIS: lista de 'AU  - Apellido, Nombre'."""
    if not autores:
        return []
    lineas = []
    for a in autores:
        if a.literal:
            lineas.append(f"AU  - {a.literal}")
        elif a.family and a.given:
            lineas.append(f"AU  - {a.family}, {a.given}")
        elif a.family:
            lineas.append(f"AU  - {a.family}")
        elif a.given:
            lineas.append(f"AU  - {a.given}")
    return lineas


def exportar_csl_json(fuentes: List[FuenteVerificada], ruta: Path) -> None:
    """Exporta fuentes verificadas a CSL JSON (array único)."""
    items = []
    for f in fuentes:
        if f.estado != "verificada":
            continue
        item = {
            "id": f.clave,
            "type": f.tipo,
            "title": f.titulo,
            "author": [],
            "issued": {"date-parts": [[f.anio]]} if f.anio else None,
            "container-title": f.revista,
            "DOI": f.doi,
            "URL": f.url,
        }
        if f.autores:
            for a in f.autores:
                autor_csl = {}
                if a.family:
                    autor_csl["family"] = a.family
                if a.given:
                    autor_csl["given"] = a.given
                if a.literal:
                    autor_csl["literal"] = a.literal
                if autor_csl:
                    item["author"].append(autor_csl)
        # Eliminar campos None
        item = {k: v for k, v in item.items() if v is not None}
        items.append(item)
    
    ruta.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def exportar_ris(fuentes: List[FuenteVerificada], ruta: Path) -> None:
    """Exporta fuentes verificadas a formato RIS."""
    lineas = []
    for f in fuentes:
        if f.estado != "verificada":
            continue
        # Tipo de referencia
        if f.tipo == "article-journal":
            lineas.append("TY  - JOUR")
        else:
            lineas.append("TY  - ELEC")
        
        if f.titulo:
            lineas.append(f"TI  - {f.titulo}")
        
        if f.autores:
            for au in _formato_autores_ris(f.autores):
                lineas.append(au)
        
        if f.anio:
            lineas.append(f"PY  - {f.anio}")
        
        if f.revista:
            lineas.append(f"JO  - {f.revista}")
        
        if f.doi:
            lineas.append(f"DO  - {f.doi}")
        
        if f.url:
            lineas.append(f"UR  - {f.url}")
        
        lineas.append("ER  - ")
        lineas.append("")  # línea en blanco entre registros
    
    ruta.write_text("\n".join(lineas), encoding="utf-8")


def exportar_bibtex(fuentes: List[FuenteVerificada], ruta: Path) -> None:
    """Exporta fuentes verificadas a formato BibTeX."""
    lineas = []
    for f in fuentes:
        if f.estado != "verificada":
            continue
        
        entry_type = "article" if f.tipo == "article-journal" else "online"
        lineas.append(f"@{entry_type}{{{f.clave},")
        
        if f.titulo:
            lineas.append(f"  title = {{{_escapar_bibtex(f.titulo)}}},")
        
        if f.autores:
            autores_bib = _formato_autores_bibtex(f.autores)
            lineas.append(f"  author = {{{autores_bib}}},")
        
        if f.anio:
            lineas.append(f"  year = {{{f.anio}}},")
        
        if f.revista:
            field = "journal" if f.tipo == "article-journal" else "organization"
            lineas.append(f"  {field} = {{{_escapar_bibtex(f.revista)}}},")
        
        if f.doi:
            lineas.append(f"  doi = {{{f.doi}}},")
        
        if f.url:
            lineas.append(f"  url = {{{f.url}}},")
        
        lineas.append("}")
        lineas.append("")
    
    ruta.write_text("\n".join(lineas), encoding="utf-8")


def exportar_informe_no_verificadas(fuentes: Dict[str, FuenteVerificada], ruta: Path) -> None:
    """Genera informe con fuentes no verificadas y sus motivos."""
    lineas = ["# Informe de fuentes no verificadas\n"]
    no_verificadas = [f for f in fuentes.values() if f.estado != "verificada"]
    
    if not no_verificadas:
        lineas.append("Todas las fuentes fueron verificadas correctamente.\n")
    else:
        for f in no_verificadas:
            lineas.append(f"## {f.clave} ({f.clave_origen or 'sin origen'})")
            lineas.append(f"- Motivo: {f.motivo or 'sin motivo'}")
            lineas.append(f"- Método: {f.metodo_verificacion}")
            if f.doi:
                lineas.append(f"- DOI: {f.doi}")
            if f.url:
                lineas.append(f"- URL: {f.url}")
            if f.titulo:
                lineas.append(f"- Título API: {f.titulo}")
            lineas.append("")
    
    ruta.write_text("\n".join(lineas), encoding="utf-8")


import json

def exportar_referencias(
    fuentes: Dict[str, FuenteVerificada],
    directorio: Path,
) -> tuple[Path, Path, Path, Path]:
    """
    Exporta referencias a CSL JSON, RIS, BibTeX e informe de no verificadas.
    Retorna (csl_path, ris_path, bib_path, informe_path).
    """
    directorio.mkdir(parents=True, exist_ok=True)
    
    fuentes_verificadas = [f for f in fuentes.values() if f.estado == "verificada"]
    
    csl_path = directorio / "referencias.csl.json"
    ris_path = directorio / "referencias.ris"
    bib_path = directorio / "referencias.bib"
    informe_path = directorio / "informe_no_verificadas.md"
    
    exportar_csl_json(fuentes_verificadas, csl_path)
    exportar_ris(fuentes_verificadas, ris_path)
    exportar_bibtex(fuentes_verificadas, bib_path)
    exportar_informe_no_verificadas(fuentes, informe_path)
    
    return csl_path, ris_path, bib_path, informe_path