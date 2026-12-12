import httpx
import time
from typing import Optional, Dict, Any
from dataclasses import dataclass


class ErrorFuente(Exception):
    def __init__(self, mensaje: str, codigo: Optional[int] = None, reintentable: bool = False):
        self.codigo = codigo
        self.reintentable = reintentable
        super().__init__(mensaje)


@dataclass
class MetadatosFuente:
    doi: Optional[str] = None
    titulo: Optional[str] = None
    autores: Optional[list[str]] = None
    anio: Optional[int] = None
    revista: Optional[str] = None
    url: Optional[str] = None


class ClienteBase:
    def __init__(self, timeout: float = 20.0, max_reintentos: int = 1):
        self.timeout = timeout
        self.max_reintentos = max_reintentos
        self._client: Optional[httpx.Client] = None

    def _get_client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                timeout=httpx.Timeout(self.timeout),
                follow_redirects=True,
                limits=httpx.Limits(max_keepalive_connections=5, max_connections=10),
            )
        return self._client

    def cerrar(self):
        if self._client:
            self._client.close()
            self._client = None

    def _reintentar_si_429(self, respuesta: httpx.Response) -> bool:
        if respuesta.status_code == 429:
            return True
        if 500 <= respuesta.status_code < 600:
            return True
        return False

    def _esperar_retry_after(self, respuesta: httpx.Response) -> float:
        retry_after = respuesta.headers.get("Retry-After")
        if retry_after:
            try:
                return float(retry_after)
            except ValueError:
                pass
        return 2.0

    def _hacer_peticion(self, url: str, headers: Optional[Dict[str, str]] = None, params: Optional[Dict[str, Any]] = None) -> httpx.Response:
        client = self._get_client()
        ultimo_error = None
        
        for intento in range(self.max_reintentos + 1):
            try:
                respuesta = client.get(url, headers=headers, params=params)
                if self._reintentar_si_429(respuesta) and intento < self.max_reintentos:
                    espera = self._esperar_retry_after(respuesta)
                    time.sleep(espera)
                    continue
                return respuesta
            except httpx.TimeoutException as e:
                ultimo_error = e
                if intento < self.max_reintentos:
                    time.sleep(2.0)
                    continue
                raise ErrorFuente(f"Timeout tras {self.max_reintentos + 1} intentos", codigo=408, reintentable=True)
            except httpx.RequestError as e:
                ultimo_error = e
                if intento < self.max_reintentos:
                    time.sleep(1.0)
                    continue
                raise ErrorFuente(f"Error de red: {e}", codigo=0, reintentable=True)
        
        raise ErrorFuente(f"Error desconocido tras reintentos: {ultimo_error}", codigo=0, reintentable=True)

    def obtener_metadatos_doi(self, doi: str) -> Optional[MetadatosFuente]:
        raise NotImplementedError

    def cerrar(self):
        if self._client:
            self._client.close()
            self._client = None