import os
from typing import List, Optional
from pyzotero import zotero
from ..state import FuenteCandidata


def leer_coleccion_zotero(
    zotero_user_id: str,
    zotero_api_key: str,
    collection_key: str,
    library_type: str = "user",
    limit: int = 100,
) -> List[FuenteCandidata]:
    """
    Lee una colección de Zotero y convierte sus ítems en FuenteCandidata.
    
    Args:
        zotero_user_id: ID de usuario de Zotero (desde .env ZOTERO_USER_ID)
        zotero_api_key: API key de Zotero (desde .env ZOTERO_API_KEY)
        collection_key: Clave de la colección a leer (obligatorio)
        library_type: "user" o "group" (default: "user")
        limit: Número máximo de ítems por página (default: 100)
    
    Returns:
        Lista de FuenteCandidata con doi, url, titulo_citado y clave_origen=key de Zotero
    
    Raises:
        ValueError: Si collection_key no se proporciona
        RuntimeError: Si hay error conectando con Zotero
    """
    if not collection_key:
        raise ValueError("collection_key es obligatorio para leer una colección de Zotero")
    
    if not zotero_user_id:
        raise ValueError("ZOTERO_USER_ID no configurado en .env")
    
    if not zotero_api_key:
        raise ValueError("ZOTERO_API_KEY no configurado en .env")
    
    try:
        zot = zotero.Zotero(zotero_user_id, library_type, zotero_api_key)
    except Exception as e:
        raise RuntimeError(f"Error conectando con Zotero: {e}")
    
    items = []
    start = 0
    
    while True:
        try:
            batch = zot.collection_items(collection_key, start=start, limit=limit)
        except Exception as e:
            raise RuntimeError(f"Error leyendo colección Zotero: {e}")
        
        if not batch:
            break
        
        items.extend(batch)
        
        # If we got fewer than limit, we've reached the end
        if len(batch) < limit:
            break
        start += limit
    
    fuentes = []
    for item in items:
        # Solo ítems principales, sin adjuntos ni notas
        if item.get("data", {}).get("itemType") in {"attachment", "note"}:
            continue
        
        data = item.get("data", {})
        key = item.get("key", "")
        if not key:
            continue
        
        # Extraer DOI
        doi = None
        if "DOI" in data and data["DOI"]:
            doi = data["DOI"]
        elif "extra" in data and data["extra"]:
            # Buscar DOI en campo extra
            import re
            match = re.search(r"(10\.\d{4,9}/[-._;()/:A-Z0-9]+)", data["extra"], re.IGNORECASE)
            if match:
                doi = match.group(1)
        
        # Extraer URL
        url = None
        if "url" in data and data["url"]:
            url = data["url"]
        elif "archive" in data and data["archive"]:
            url = data["archive"]
        
        titulo = data.get("title", "").strip()
        if not titulo:
            titulo = "Sin título"
        
        fuente = FuenteCandidata(
            clave=key,
            doi=doi,
            url=url,
            titulo_citado=titulo,
        )
        fuentes.append(fuente)
    
    return fuentes