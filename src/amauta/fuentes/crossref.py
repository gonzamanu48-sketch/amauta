import os
import urllib.parse
from typing import Optional, Dict, Any, List
from .base import ClienteBase, MetadatosFuente, ErrorFuente


class ClienteCrossref(ClienteBase):
    def __init__(self, timeout: float = 20.0, max_reintentos: int = 1):
        super().__init__(timeout, max_reintentos)
        self.base_url = "https://api.crossref.org"
        self.email = os.environ.get("CONTACTO_EMAIL", "")

    def buscar(self, consulta: str, limite: int = 10) -> List[dict]:
        url = f"{self.base_url}/works"
        params = {
            "query.bibliographic": consulta,
            "rows": limite,
            "select": "DOI,title,author,published-print,published-online,created,container-title,URL",
        }
        if self.email:
            params["mailto"] = self.email
        
        headers = {"User-Agent": f"Amauta/1.0 (mailto:{self.email})"} if self.email else {"User-Agent": "Amauta/1.0"}
        
        try:
            respuesta = self._hacer_peticion(url, headers=headers, params=params)
        except Exception as e:
            raise
        
        if respuesta.status_code == 429:
            # Rate limit: no rompemos el flujo, devolvemos lista vacía
            return []
        if respuesta.status_code != 200:
            raise Exception(f"Crossref búsqueda HTTP {respuesta.status_code}: {respuesta.text[:200]}")
        
        try:
            data = respuesta.json()
        except Exception as e:
            raise Exception(f"Error parseando JSON Crossref búsqueda: {e}")
        
        resultados = []
        if "message" in data and "items" in data["message"]:
            for item in data["message"]["items"]:
                metadatos = self._extraer_metadatos(item)
                if metadatos:
                    resultados.append(metadatos)
        return resultados

    def _normalizar_doi(self, doi: str) -> str:
        doi = doi.strip()
        if doi.startswith("https://doi.org/"):
            doi = doi[len("https://doi.org/"):]
        elif doi.startswith("http://doi.org/"):
            doi = doi[len("http://doi.org/"):]
        elif doi.startswith("doi:"):
            doi = doi[4:]
        return doi.lower().strip()

    def _extraer_metadatos(self, item: Dict[str, Any]) -> Optional[dict]:
        if not item:
            return None
        
        doi = item.get("DOI")
        titulo = None
        if "title" in item and item["title"]:
            titulo = item["title"][0] if isinstance(item["title"], list) else item["title"]
        
        autores = []
        if "author" in item:
            for autor in item["author"]:
                given = autor.get("given", "")
                family = autor.get("family", "")
                if given or family:
                    autores.append({"family": family, "given": given})
        
        anio = None
        if "published-print" in item and "date-parts" in item["published-print"]:
            parts = item["published-print"]["date-parts"][0]
            if parts:
                anio = parts[0]
        elif "published-online" in item and "date-parts" in item["published-online"]:
            parts = item["published-online"]["date-parts"][0]
            if parts:
                anio = parts[0]
        elif "created" in item and "date-parts" in item["created"]:
            parts = item["created"]["date-parts"][0]
            if parts:
                anio = parts[0]
        
        revista = None
        if "container-title" in item and item["container-title"]:
            revista = item["container-title"][0] if isinstance(item["container-title"], list) else item["container-title"]
        
        url = item.get("URL")
        
        return {
            "doi": doi.lower() if doi else None,
            "titulo": titulo,
            "autores": autores if autores else None,
            "anio": anio,
            "revista": revista,
            "url": url,
        }

    def obtener_metadatos_doi(self, doi: str) -> Optional[dict]:
        doi_norm = self._normalizar_doi(doi)
        url = f"{self.base_url}/works/{urllib.parse.quote(doi_norm)}"
        
        headers = {"User-Agent": f"Amauta/1.0 (mailto:{self.email})"} if self.email else {"User-Agent": "Amauta/1.0"}
        params = {"mailto": self.email} if self.email else None
        
        try:
            respuesta = self._hacer_peticion(url, headers=headers, params=params)
        except Exception as e:
            raise
        
        if respuesta.status_code == 404:
            return None
        
        if respuesta.status_code != 200:
            raise Exception(f"Crossref HTTP {respuesta.status_code}: {respuesta.text[:200]}")
        
        try:
            data = respuesta.json()
        except Exception as e:
            raise Exception(f"Error parseando JSON Crossref: {e}")
        
        if "message" not in data:
            return None
        
        return self._extraer_metadatos(data["message"])