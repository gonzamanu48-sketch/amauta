import os
import httpx
import yaml
from pathlib import Path
from typing import Optional, List
from difflib import SequenceMatcher
import unicodedata

from ..fuentes import ClienteCrossref, ClienteOpenAlex, ClienteSemanticScholar, ErrorFuente
from ..state import FuenteCandidata, FuenteVerificada, Autor


def _normalizar_texto(texto: str) -> str:
    if not texto:
        return ""
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = texto.lower()
    texto = "".join(c for c in texto if c.isalnum() or c.isspace())
    return " ".join(texto.split())


def _similitud_titulo(titulo1: str, titulo2: str) -> float:
    if not titulo1 or not titulo2:
        return 0.0
    n1 = _normalizar_texto(titulo1)
    n2 = _normalizar_texto(titulo2)
    return SequenceMatcher(None, n1, n2).ratio()


def _extraer_titulo_html(html: str) -> Optional[str]:
    import re
    if not html:
        return None
    match = re.search(r"<title[^>]*>([^<]+)</title>", html, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    match = re.search(r"<h1[^>]*>([^<]+)</h1>", html, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return None


def _dominio_permitido(url: str, dominios_permitidos: List[str]) -> bool:
    from urllib.parse import urlparse
    try:
        parsed = urlparse(url)
        host = parsed.netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        for dominio in dominios_permitidos:
            if dominio.startswith("*."):
                sufijo = dominio[1:]
                if host.endswith(sufijo):
                    return True
            else:
                if host == dominio.lower():
                    return True
        return False
    except Exception:
        return False


def _cargar_dominios_permitidos() -> List[str]:
    config_path = Path("config/fuentes_permitidas.yaml")
    if not config_path.exists():
        return []
    with open(config_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data.get("dominios_permitidos", [])


class VerificadorFuentes:
    def __init__(self):
        self.crossref = ClienteCrossref()
        self.openalex = ClienteOpenAlex()
        self.semantic_scholar = ClienteSemanticScholar()
        self.dominios_permitidos = _cargar_dominios_permitidos()
        self.UMBRAL_SIMILITUD = 0.85
        self.MAX_BYTES_URL = 200 * 1024

    def _verificar_por_doi(self, candidata: FuenteCandidata) -> FuenteVerificada:
        doi = candidata.doi
        titulo_citado = candidata.titulo_citado
        
        apis = [
            ("crossref", self.crossref),
            ("openalex", self.openalex),
            ("semantic_scholar", self.semantic_scholar),
        ]
        
        resultados = {}
        api_fallo = False
        
        for nombre, cliente in apis:
            try:
                metadatos = cliente.obtener_metadatos_doi(doi)
                resultados[nombre] = metadatos
            except ErrorFuente as e:
                if e.reintentable:
                    api_fallo = True
                resultados[nombre] = None
            except Exception:
                api_fallo = True
                resultados[nombre] = None
        
        metadatos_encontrados = [m for m in resultados.values() if m is not None]
        
        if not metadatos_encontrados:
            if api_fallo:
                return FuenteVerificada(
                    clave=candidata.clave,
                    estado="no_verificado",
                    motivo="sin_respuesta",
                    doi=doi,
                    metodo_verificacion="doi_api",
                )
            else:
                return FuenteVerificada(
                    clave=candidata.clave,
                    estado="no_verificado",
                    motivo="doi_inexistente",
                    doi=doi,
                    metodo_verificacion="doi_api",
                )
        
        metadatos = metadatos_encontrados[0]
        
        titulo_api = metadatos.get("titulo")
        similitud = _similitud_titulo(titulo_citado, titulo_api) if titulo_api else 0.0
        
        autores_api = metadatos.get("autores")
        autores_struct = None
        if autores_api:
            autores_struct = []
            for a in autores_api:
                if isinstance(a, dict) and ("family" in a or "given" in a):
                    autores_struct.append(Autor(family=a.get("family"), given=a.get("given")))
                elif isinstance(a, str):
                    # legacy string format fallback
                    parts = a.split()
                    if len(parts) >= 2:
                        autores_struct.append(Autor(family=parts[-1], given=" ".join(parts[:-1])))
                    else:
                        autores_struct.append(Autor(literal=a))
        
        tipo = "article-journal" if candidata.doi else "webpage"
        
        if similitud >= self.UMBRAL_SIMILITUD:
            return FuenteVerificada(
                clave=candidata.clave,
                clave_origen=candidata.clave,
                estado="verificada",
                titulo=metadatos.get("titulo"),
                autores=autores_struct,
                anio=metadatos.get("anio"),
                revista=metadatos.get("revista"),
                tipo="article-journal",
                doi=metadatos.get("doi"),
                url=metadatos.get("url"),
                metodo_verificacion="doi_api",
            )
        else:
            return FuenteVerificada(
                clave=candidata.clave,
                clave_origen=candidata.clave,
                estado="no_verificado",
                motivo="titulo_no_coincide",
                titulo=metadatos.get("titulo"),
                autores=autores_struct,
                anio=metadatos.get("anio"),
                revista=metadatos.get("revista"),
                tipo="article-journal",
                doi=metadatos.get("doi"),
                url=metadatos.get("url"),
                metodo_verificacion="doi_api",
            )

    def _verificar_por_url(self, candidata: FuenteCandidata, client: Optional[httpx.Client] = None) -> FuenteVerificada:
        url = candidata.url
        titulo_citado = candidata.titulo_citado
        
        if not _dominio_permitido(url, self.dominios_permitidos):
            return FuenteVerificada(
                clave=candidata.clave,
                estado="no_verificado",
                motivo="url_invalida",
                url=url,
                metodo_verificacion="url",
            )
        
        owns_client = False
        if client is None:
            client = httpx.Client(timeout=20.0, follow_redirects=True)
            owns_client = True
        
        try:
            headers = {"User-Agent": "Amauta/1.0"}
            respuesta = client.get(url, headers=headers)
            
            if respuesta.status_code != 200:
                return FuenteVerificada(
                    clave=candidata.clave,
                    clave_origen=candidata.clave,
                    estado="no_verificado",
                    motivo="url_invalida",
                    url=str(respuesta.url),
                    tipo="webpage",
                    metodo_verificacion="url",
                )
            
            url_final = str(respuesta.url)
            if not _dominio_permitido(url_final, self.dominios_permitidos):
                return FuenteVerificada(
                    clave=candidata.clave,
                    clave_origen=candidata.clave,
                    estado="no_verificado",
                    motivo="url_invalida",
                    url=url_final,
                    tipo="webpage",
                    metodo_verificacion="url",
                )
            
            content_type = respuesta.headers.get("content-type", "").lower()
            content_length = len(respuesta.content)
            
            if content_length > self.MAX_BYTES_URL:
                content_length = self.MAX_BYTES_URL
                contenido = respuesta.content[:self.MAX_BYTES_URL]
            else:
                contenido = respuesta.content
            
            if "application/pdf" in content_type or url_final.lower().endswith(".pdf"):
                return FuenteVerificada(
                    clave=candidata.clave,
                    clave_origen=candidata.clave,
                    estado="verificada",
                    url=url_final,
                    tipo="webpage",
                    metodo_verificacion="url",
                )
            
            if "text/html" in content_type:
                try:
                    html = contenido.decode("utf-8", errors="ignore")
                except Exception:
                    html = contenido.decode("latin-1", errors="ignore")
                
                titulo_html = _extraer_titulo_html(html)
                if titulo_html:
                    similitud = _similitud_titulo(titulo_citado, titulo_html)
                    if similitud >= self.UMBRAL_SIMILITUD:
                        return FuenteVerificada(
                            clave=candidata.clave,
                            clave_origen=candidata.clave,
                            estado="verificada",
                            titulo=titulo_html,
                            url=url_final,
                            tipo="webpage",
                            metodo_verificacion="url",
                        )
                    else:
                        return FuenteVerificada(
                            clave=candidata.clave,
                            clave_origen=candidata.clave,
                            estado="no_verificado",
                            motivo="titulo_no_coincide",
                            titulo=titulo_html,
                            url=url_final,
                            tipo="webpage",
                            metodo_verificacion="url",
                        )
                else:
                    return FuenteVerificada(
                        clave=candidata.clave,
                        clave_origen=candidata.clave,
                        estado="no_verificado",
                        motivo="url_invalida",
                        url=url_final,
                        tipo="webpage",
                        metodo_verificacion="url",
                    )
            
            return FuenteVerificada(
                clave=candidata.clave,
                clave_origen=candidata.clave,
                estado="no_verificado",
                motivo="url_invalida",
                url=url_final,
                tipo="webpage",
                metodo_verificacion="url",
            )
            
        except httpx.TimeoutException:
            return FuenteVerificada(
                clave=candidata.clave,
                clave_origen=candidata.clave,
                estado="no_verificado",
                motivo="sin_respuesta",
                url=url,
                tipo="webpage",
                metodo_verificacion="url",
            )
        except Exception:
            return FuenteVerificada(
                clave=candidata.clave,
                clave_origen=candidata.clave,
                estado="no_verificado",
                motivo="sin_respuesta",
                url=url,
                tipo="webpage",
                metodo_verificacion="url",
            )
        finally:
            if owns_client:
                client.close()

    def verificar_fuente(self, candidata: FuenteCandidata, client: Optional[httpx.Client] = None) -> FuenteVerificada:
        if candidata.doi:
            return self._verificar_por_doi(candidata)
        elif candidata.url:
            return self._verificar_por_url(candidata, client)
        else:
            return FuenteVerificada(
                clave=candidata.clave,
                estado="no_verificado",
                motivo="sin_doi_ni_url",
                metodo_verificacion="doi_api",
            )

    def cerrar(self):
        self.crossref.cerrar()
        self.openalex.cerrar()
        self.semantic_scholar.cerrar()


def verificar_fuentes(estado) -> dict:
    from ..state import FuenteCandidata
    
    verificador = VerificadorFuentes()
    client = httpx.Client(timeout=20.0, follow_redirects=True)
    
    fuentes_verificadas = {}
    no_verificadas = []
    
    for fc in estado.fuentes_candidatas:
        candidata = FuenteCandidata(
            clave=fc.clave,
            doi=fc.doi,
            url=fc.url,
            titulo_citado=fc.titulo or "",
        )
        verificada = verificador.verificar_fuente(candidata, client)
        # Preservar nivel_lectura del estado
        if verificada.estado == "verificada" and fc.nivel_lectura:
            verificada.nivel_lectura = fc.nivel_lectura
        fuentes_verificadas[verificada.clave] = verificada.model_dump()
        if verificada.estado == "no_verificado":
            no_verificadas.append({
                "clave": verificada.clave,
                "motivo": verificada.motivo,
                "titulo": verificada.titulo,
            })
    
    verificador.cerrar()
    client.close()
    
    return {
        "fuentes": fuentes_verificadas,
        "no_verificadas": no_verificadas,
    }