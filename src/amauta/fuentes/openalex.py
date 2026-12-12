import os
import urllib.parse
from typing import Optional, Dict, Any, List
from .base import ClienteBase, MetadatosFuente, ErrorFuente


class ClienteOpenAlex(ClienteBase):
    def __init__(self, timeout: float = 20.0, max_reintentos: int = 1):
        super().__init__(timeout, max_reintentos)
        self.base_url = "https://api.openalex.org"
        self.email = os.environ.get("CONTACTO_EMAIL", "")
        self.api_key = os.environ.get("OPENALEX_API_KEY", "")

    def _reconstruir_abstract(self, abstract_inverted_index: Optional[Dict[str, List[int]]]) -> Optional[str]:
        if not abstract_inverted_index:
            return None
        max_pos = max(max(posiciones) for posiciones in abstract_inverted_index.values())
        palabras = [""] * (max_pos + 1)
        for palabra, posiciones in abstract_inverted_index.items():
            for pos in posiciones:
                if pos < len(palabras):
                    palabras[pos] = palabra
        return " ".join(palabras)

    def buscar(self, consulta: str, limite: int = 10) -> List[dict]:
        url = f"{self.base_url}/works"
        params = {
            "search": consulta,
            "per-page": limite,
            "select": "doi,title,authorships,publication_year,primary_location,open_access,abstract_inverted_index",
        }
        if self.email:
            params["mailto"] = self.email
        if self.api_key:
            params["api_key"] = self.api_key
        
        headers = {"User-Agent": f"Amauta/1.0 (mailto:{self.email})"} if self.email else {"User-Agent": "Amauta/1.0"}
        
        try:
            respuesta = self._hacer_peticion(url, headers=headers, params=params)
        except Exception as e:
            raise
        
        if respuesta.status_code == 429:
            # Rate limit: no rompemos el flujo, devolvemos lista vacía
            return []
        if respuesta.status_code != 200:
            raise Exception(f"OpenAlex búsqueda HTTP {respuesta.status_code}: {respuesta.text[:200]}")
        
        try:
            data = respuesta.json()
        except Exception as e:
            raise Exception(f"Error parseando JSON OpenAlex búsqueda: {e}")
        
        resultados = []
        if "results" in data:
            for obra in data["results"]:
                metadatos = self._extraer_metadatos(obra)
                if metadatos:
                    # Reconstruir abstract si está disponible
                    abstract = self._reconstruir_abstract(obra.get("abstract_inverted_index"))
                    if abstract:
                        metadatos["abstract"] = abstract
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

    def _extraer_metadatos(self, obra: Dict[str, Any]) -> Optional[dict]:
        if not obra:
            return None
        
        doi = obra.get("doi")
        if doi and doi.startswith("https://doi.org/"):
            doi = doi[len("https://doi.org/"):]
        
        titulo = obra.get("title") or obra.get("display_name")
        
        autores = []
        if "authorships" in obra:
            for auth in obra["authorships"]:
                if "author" in auth:
                    author = auth["author"]
                    display_name = author.get("display_name", "")
                    # Try to parse display_name into family/given
                    parts = display_name.split()
                    if len(parts) >= 2:
                        family = parts[-1]
                        given = " ".join(parts[:-1])
                    else:
                        family = display_name
                        given = ""
                    autores.append({"family": family, "given": given})
        
        anio = obra.get("publication_year")
        
        revista = None
        if "host_venue" in obra and obra["host_venue"]:
            revista = obra["host_venue"].get("display_name")
        elif "primary_location" in obra and obra["primary_location"]:
            source = obra["primary_location"].get("source")
            if source:
                revista = source.get("display_name")
        
        url = obra.get("open_access", {}).get("oa_url") or obra.get("doi") or obra.get("id")
        if url and url.startswith("https://doi.org/"):
            url = url
        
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
        url = f"{self.base_url}/works/doi:{urllib.parse.quote(doi_norm)}"
        
        params = {"mailto": self.email} if self.email else {}
        if self.api_key:
            params["api_key"] = self.api_key
        
        headers = {"User-Agent": f"Amauta/1.0 (mailto:{self.email})"} if self.email else {"User-Agent": "Amauta/1.0"}
        
        try:
            respuesta = self._hacer_peticion(url, headers=headers, params=params)
        except Exception as e:
            raise
        
        if respuesta.status_code == 404:
            return None
        
        if respuesta.status_code != 200:
            raise Exception(f"OpenAlex HTTP {respuesta.status_code}: {respuesta.text[:200]}")
        
        try:
            data = respuesta.json()
        except Exception as e:
            raise Exception(f"Error parseando JSON OpenAlex: {e}")
        
        return self._extraer_metadatos(data)