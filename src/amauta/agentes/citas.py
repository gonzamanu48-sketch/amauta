"""Manejo de citas y similitud - Fase 5. Sin LLM."""
import re
from typing import List, Set, Dict, Optional
from pathlib import Path


def extraer_claves(texto: str) -> Set[str]:
    """Extrae todas las claves de cita [@clave] y [@a; @b] del texto."""
    claves: Set[str] = set()
    # Patrón para [@clave] o [@clave1; @clave2; ...]
    patron = r'\[@([^\]]+)\]'
    for match in re.finditer(patron, texto):
        contenido = match.group(1).strip()
        # Separar por ; si hay múltiples
        for parte in contenido.split(';'):
            clave = parte.strip()
            # Quitar @ inicial si existe (para casos como [@a; @b])
            if clave.startswith('@'):
                clave = clave[1:]
            if clave:
                claves.add(clave)
    return claves


def validar_claves(texto: str, claves_verificadas: Set[str]) -> Set[str]:
    """Devuelve el conjunto de claves en el texto que NO están en claves_verificadas."""
    claves_en_texto = extraer_claves(texto)
    return claves_en_texto - claves_verificadas


def _limpiar_para_conteo(texto: str) -> str:
    """Quita claves de cita y marcado simple para conteo de palabras."""
    # Quitar [@clave] y [@a; @b]
    texto = re.sub(r'\[@[^\]]+\]', '', texto)
    # Quitar marcado markdown básico que no cuenta como palabras
    # Primero quitar **negrita**, *cursiva*, `codigo`
    texto = re.sub(r'\*\*([^*]+)\*\*', r'\1', texto)  # **texto** -> texto
    texto = re.sub(r'\*([^*]+)\*', r'\1', texto)      # *texto* -> texto
    texto = re.sub(r'`([^`]+)`', r'\1', texto)        # `texto` -> texto
    # Quitar otros símbolos markdown
    texto = re.sub(r'[#>*_\-\[\]()]', ' ', texto)
    # Colapsar espacios
    return re.sub(r'\s+', ' ', texto).strip()


def contar_palabras(texto: str) -> int:
    """Cuenta palabras del texto sin contar claves ni marcado."""
    limpio = _limpiar_para_conteo(texto)
    if not limpio:
        return 0
    return len(limpio.split())


def _generar_shingles(texto: str, n: int = 5) -> Set[str]:
    """Genera shingles (n-gramas de palabras) normalizados."""
    palabras = re.findall(r'\b\w+\b', texto.lower())
    if len(palabras) < n:
        return set()
    shingles = set()
    for i in range(len(palabras) - n + 1):
        shingle = ' '.join(palabras[i:i+n])
        shingles.add(shingle)
    return shingles


def similitud(texto: str, fuentes: List[Dict], n: int = 5, umbral: float = 0.15) -> Dict[str, float]:
    """
    Calcula similitud de Jaccard entre shingles del texto y resumen de cada fuente.
    
    Args:
        texto: Texto de la sección redactada
        fuentes: Lista de dicts con clave 'clave' y 'resumen' (o 'abstract')
        n: Tamaño del shingle en palabras (default 5)
        umbral: Umbral mínimo para reportar (default 0.15)
    
    Returns:
        Dict {clave_fuente: indice_similitud} solo para índices >= umbral
    """
    shingles_texto = _generar_shingles(texto, n)
    if not shingles_texto:
        return {}
    
    resultado = {}
    for fuente in fuentes:
        clave = fuente.get('clave')
        resumen = fuente.get('resumen') or fuente.get('abstract') or ''
        if not resumen or not clave:
            continue
        shingles_fuente = _generar_shingles(resumen, n)
        if not shingles_fuente:
            continue
        
        interseccion = shingles_texto & shingles_fuente
        union = shingles_texto | shingles_fuente
        if union:
            indice = len(interseccion) / len(union)
            if indice >= umbral:
                resultado[clave] = round(indice, 4)
    
    return resultado


def citas_por_parrafo(texto: str) -> List[Dict]:
    """
    Analiza párrafos y detecta cuáles no tienen citas.
    
    Returns:
        Lista de dicts: {'indice': int, 'texto': str, 'tiene_cita': bool, 'claves': List[str]}
    """
    # Dividir en párrafos (líneas vacías o doble salto)
    parrafos = [p.strip() for p in re.split(r'\n\s*\n', texto) if p.strip()]
    
    resultado = []
    for i, parrafo in enumerate(parrafos):
        claves = extraer_claves(parrafo)
        resultado.append({
            'indice': i,
            'texto': parrafo[:200] + ('...' if len(parrafo) > 200 else ''),
            'tiene_cita': len(claves) > 0,
            'claves': list(claves)
        })
    
    return resultado


def _cargar_config_redaccion() -> dict:
    ruta = Path("config/redaccion.yaml")
    if ruta.exists():
        import yaml
        with open(ruta, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {
        "shingle_palabras": 5,
        "umbral_similitud": 0.15,
    }


def analizar_similitud_seccion(texto: str, fuentes: List[Dict]) -> Dict[str, float]:
    """Wrapper que usa config/redaccion.yaml para parámetros."""
    config = _cargar_config_redaccion()
    n = config.get("shingle_palabras", 5)
    umbral = config.get("umbral_similitud", 0.15)
    return similitud(texto, fuentes, n, umbral)


def analizar_citas_por_parrafo(texto: str) -> List[Dict]:
    """Wrapper para análisis de párrafos sin cita."""
    return citas_por_parrafo(texto)