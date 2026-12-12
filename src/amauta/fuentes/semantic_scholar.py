import os
import urllib.parse
from typing import Optional, Dict, Any, List
from .base import ClienteBase, MetadatosFuente, ErrorFuente


class ClienteSemanticScholar(ClienteBase):
    def __init__(self, timeout: float = 20.0, max_reintentos: int = 1):
        super().__init__(timeout, max_reintentos)
        self.base_url = "https://api.semanticscholar.org/graph/v1"
        self.api_key = os.environ.get("SEMANTIC_SCHOLAR_API_KEY", "")

    def buscar(self, consulta: str, limite: int = 10) -> List[dict]:
        url = f"{self.base_url}/paper/search"
        params = {
            "query": consulta,
            "limit": limite,
            "fields": "title,authors,year,venue,journal,url,externalIds,abstract",
        }
        
        headers = {"User-Agent": "Amauta/1.0"}
        if self.api_key:
            headers["x-api-key"] = self.api_key
        
        try:
            respuesta = self._hacer_peticion(url, headers=headers, params=params)
        except Exception as e:
            raise
        
        if respuesta.status_code == 429:
            # Rate limit: no rompemos el flujo, devolvemos lista vacía
            return []
        if respuesta.status_code != 200:
            raise Exception(f"Semantic Scholar búsqueda HTTP {respuesta.status_code}: {respuesta.text[:200]}")
        
        try:
            data = respuesta.json()
        except Exception as e:
            raise Exception(f"Error parseando JSON Semantic Scholar búsqueda: {e}")
        
        resultados = []
        if "data" in data:
            for paper in data["data"]:
                metadatos = self._extraer_metadatos(paper)
                if metadatos:
                    if paper.get("abstract"):
                        metadatos["abstract"] = paper["abstract"]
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

    def _extraer_metadatos(self, paper: Dict[str, Any]) -> Optional[dict]:
        if not paper:
            return None
        
        doi = paper.get("externalIds", {}).get("DOI")
        if doi and doi.startswith("https://doi.org/"):
            doi = doi[len("https://doi.org/"):]
        
        titulo = paper.get("title")
        
        autores = []
        if "authors" in paper:
            for autor in paper["authors"]:
                nombre = autor.get("name")
                if nombre:
                    parts = nombre.split()
                    if len(parts) >= 2:
                        family = parts[-1]
                        given = " ".join(parts[:-1])
                    else:
                        family = nombre
                        given = ""
                    autores.append({"family": family, "given": given})
        
        anio = paper.get("year")
        
        revista = paper.get("venue") or paper.get("journal", {}).get("name") if isinstance(paper.get("journal"), dict) else paper.get("journal")
        
        url = paper.get("url") or (f"https://doi.org/{doi}" if doi else None)
        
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
        url = f"{self.base_url}/paper/DOI:{urllib.parse.quote(doi_norm)}"
        
        params = {
            "fields": "title,authors,year,venue,journal,url,externalIds"
        }
        
        headers = {"User-Agent": "Amauta/1.0"}
        if self.api_key:
            headers["x-api-key"] = self.api_key
        
        try:
            respuesta = self._hacer_peticion(url, headers=headers, params=params)
        except Exception as e:
            raise
        
        if respuesta.status_code == 404:
            return None
        
        if respuesta.status_code != 200:
            raise Exception(f"Semantic Scholar HTTP {respuesta.status_code}: {respuesta.text[:200]}")
        
        try:
            data = respuesta.json()
        except Exception as e:
            raise Exception(f"Error parseando JSON Semantic Scholar: {e}")
        
        return self._extraer_metadatos(data)