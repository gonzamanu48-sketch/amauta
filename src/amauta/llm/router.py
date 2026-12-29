"""Router LLM síncrono con fallback multi-proveedor (NVIDIA → Groq → Gemini)."""
import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import httpx
import yaml

from amauta.state import EstadoMonografia


class LLMError(Exception):
    """Error del router LLM. Nunca incluye el texto del prompt."""
    def __init__(self, mensaje: str, proveedor: str | None = None, codigo: int | None = None):
        self.proveedor = proveedor
        self.codigo = codigo
        super().__init__(mensaje)


class ProveedorLLM:
    """Wrapper para un proveedor LLM con su configuración."""
    def __init__(self, config: dict):
        self.nombre = config["nombre"]
        self.base_url = config["base_url"]
        self.api_key_env = config["api_key_env"]
        self.modelos = {m["nombre"]: m for m in config["modelos"]}
        self.api_key = os.environ.get(self.api_key_env)
    
    def disponible(self) -> bool:
        return bool(self.api_key)
    
    def obtener_modelo_para_tarea(self, tarea: str) -> str | None:
        for modelo_nombre, modelo_config in self.modelos.items():
            if tarea in modelo_config.get("tarea", []):
                return modelo_nombre
        return None


def cargar_config() -> list[ProveedorLLM]:
    """Carga la configuración de modelos desde config/modelos.yaml."""
    ruta = Path("config/modelos.yaml")
    if not ruta.exists():
        raise LLMError("No existe config/modelos.yaml")
    with open(ruta, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return [ProveedorLLM(p) for p in data.get("proveedores", [])]


def obtener_timeout_tarea(tarea: str) -> float:
    """Obtiene el timeout en segundos para una tarea desde config/modelos.yaml."""
    try:
        ruta = Path("config/modelos.yaml")
        if ruta.exists():
            with open(ruta, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            for t in data.get("tareas", []):
                if t.get("nombre") == tarea:
                    return float(t.get("timeout", 60))
    except Exception:
        pass
    return 60.0


def _escribir_log(proyecto_id: str, entrada: dict) -> None:
    """Escribe una entrada en el log del proyecto (sin prompt ni respuesta)."""
    log_dir = Path(f"proyectos/{proyecto_id}")
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "log.jsonl"
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entrada, ensure_ascii=False) + "\n")


def _llamar_proveedor(proveedor: ProveedorLLM, modelo: str, mensajes: list[dict], temperatura: float, max_tokens: int, timeout: float) -> tuple[str, dict | None]:
    """Realiza la llamada HTTP síncrona al proveedor. Retorna (contenido, tokens_uso)."""
    if proveedor.nombre == "gemini":
        return _llamar_gemini(proveedor, modelo, mensajes, temperatura, max_tokens, timeout)
    
    headers = {
        "Authorization": f"Bearer {proveedor.api_key}",
        "Content-Type": "application/json",
    }
    url = f"{proveedor.base_url}/chat/completions"
    payload = {
        "model": modelo,
        "messages": mensajes,
        "temperature": temperatura,
        "max_tokens": max_tokens,
    }
    
    with httpx.Client(timeout=timeout) as client:
        try:
            resp = client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as e:
            raise LLMError("Timeout", proveedor=proveedor.nombre, codigo=408) from e
        except httpx.RequestError as e:
            raise LLMError(
                f"Error de red: {type(e).__name__}",
                proveedor=proveedor.nombre,
            ) from e
    
    if resp.status_code == 429:
        raise LLMError("Rate limit (429)", proveedor=proveedor.nombre, codigo=429)
    if resp.status_code in (400, 401):
        raise LLMError(f"Error cliente {resp.status_code}", proveedor=proveedor.nombre, codigo=resp.status_code)
    if resp.status_code >= 500:
        raise LLMError(f"Error servidor {resp.status_code}", proveedor=proveedor.nombre, codigo=resp.status_code)
    if resp.status_code != 200:
        raise LLMError(f"Error HTTP {resp.status_code}", proveedor=proveedor.nombre, codigo=resp.status_code)
    
    data = resp.json()
    if not isinstance(data, dict) or "choices" not in data or not data["choices"]:
        raise LLMError(
            "Respuesta sin choices del proveedor",
            proveedor=proveedor.nombre,
            codigo=resp.status_code,
        )
    mensaje = data["choices"][0].get("message", {}) or {}
    contenido = mensaje.get("content", "")
    if not contenido:
        raise LLMError("Respuesta vacía del proveedor", proveedor=proveedor.nombre, codigo=resp.status_code)
    tokens = data.get("usage")
    return contenido, tokens


def _llamar_gemini(proveedor: ProveedorLLM, modelo: str, mensajes: list[dict], temperatura: float, max_tokens: int, timeout: float) -> tuple[str, dict | None]:
    """Llama a la API de Gemini (formato diferente a OpenAI)."""
    headers = {"Content-Type": "application/json"}
    url = f"{proveedor.base_url}/models/{modelo}:generateContent?key={proveedor.api_key}"
    
    contents = []
    for msg in mensajes:
        role = "user" if msg["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": msg["content"]}]})
    
    payload = {
        "contents": contents,
        "generationConfig": {
            "temperature": temperatura,
            "maxOutputTokens": max_tokens,
        },
    }
    
    with httpx.Client(timeout=timeout) as client:
        try:
            resp = client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as e:
            raise LLMError("Timeout", proveedor=proveedor.nombre, codigo=408) from e
        except httpx.RequestError as e:
            raise LLMError(
                f"Error de red: {type(e).__name__}",
                proveedor=proveedor.nombre,
            ) from e
    
    if resp.status_code == 429:
        raise LLMError("Rate limit (429)", proveedor=proveedor.nombre, codigo=429)
    if resp.status_code in (400, 401):
        raise LLMError(f"Error cliente {resp.status_code}", proveedor=proveedor.nombre, codigo=resp.status_code)
    if resp.status_code >= 500:
        raise LLMError(f"Error servidor {resp.status_code}", proveedor=proveedor.nombre, codigo=resp.status_code)
    if resp.status_code != 200:
        raise LLMError(f"Error HTTP {resp.status_code}", proveedor=proveedor.nombre, codigo=resp.status_code)
    
    data = resp.json()
    if not isinstance(data, dict) or "candidates" not in data or not data["candidates"]:
        raise LLMError(
            "Respuesta sin candidates del proveedor",
            proveedor=proveedor.nombre,
            codigo=resp.status_code,
        )
    contenido = data["candidates"][0].get("content", {}).get("parts", [{}])[0].get("text", "")
    if not contenido:
        raise LLMError("Respuesta vacía del proveedor", proveedor=proveedor.nombre, codigo=resp.status_code)
    tokens = data.get("usageMetadata")
    return contenido, tokens


def _reintentar_con_espera(proveedor: ProveedorLLM, modelo: str, mensajes: list[dict], temperatura: float, max_tokens: int, reintentado: bool, timeout: float) -> tuple[str, dict | None]:
    """Intenta llamar al proveedor. Si 429/timeout, espera y reintenta una vez."""
    def _intentar_llamada():
        try:
            return _llamar_proveedor(proveedor, modelo, mensajes, temperatura, max_tokens, timeout)
        except httpx.TimeoutException as e:
            raise LLMError("Timeout", proveedor=proveedor.nombre, codigo=408) from e
        except httpx.RequestError as e:
            raise LLMError(
                f"Error de red: {type(e).__name__}",
                proveedor=proveedor.nombre,
            ) from e

    try:
        return _intentar_llamada()
    except LLMError as e:
        if e.codigo == 429 and not reintentado:
            espera = 2
            if hasattr(e, 'headers') and e.headers and 'Retry-After' in e.headers:
                try:
                    espera = int(e.headers['Retry-After'])
                except (ValueError, TypeError):
                    pass
            time.sleep(espera)
            return _intentar_llamada()
        if isinstance(e.__cause__, httpx.TimeoutException) and not reintentado:
            time.sleep(2)
            return _intentar_llamada()
        raise


def llamar(tarea: str, mensajes: list[dict], proyecto_id: str) -> str:
    """
    Llama al LLM para una tarea dada con fallback automático entre proveedores.
    
    Args:
        tarea: una de ['requisitos', 'normativo', 'esquema', 'investigacion', 'verificacion', 'redaccion', 'critica']
        mensajes: lista de dicts con 'role' y 'content' (formato OpenAI)
        proyecto_id: ID del proyecto para logging
    
    Returns:
        Contenido de la respuesta del LLM (string)
    
    Raises:
        LLMError: si todos los proveedores fallan
    """
    proveedores = cargar_config()
    errores = []
    
    for proveedor in proveedores:
        if not proveedor.disponible():
            _escribir_log(proyecto_id, {
                "timestamp": datetime.now().isoformat(),
                "proveedor": proveedor.nombre,
                "modelo": None,
                "tarea": tarea,
                "tokens": None,
                "evento": "omitido",
                "detalle": f"Clave {proveedor.api_key_env} no configurada"
            })
            continue
        
        modelo_nombre = proveedor.obtener_modelo_para_tarea(tarea)
        if not modelo_nombre:
            _escribir_log(proyecto_id, {
                "timestamp": datetime.now().isoformat(),
                "proveedor": proveedor.nombre,
                "modelo": None,
                "tarea": tarea,
                "tokens": None,
                "evento": "omitido",
                "detalle": f"Sin modelo para tarea '{tarea}'"
            })
            continue
        
        modelo_config = proveedor.modelos[modelo_nombre]
        temperatura = modelo_config.get("temperature", 0.1)
        max_tokens = modelo_config.get("max_tokens", 4096)
        timeout = obtener_timeout_tarea(tarea)
        
        try:
            contenido, tokens = _reintentar_con_espera(proveedor, modelo_nombre, mensajes, temperatura, max_tokens, False, timeout)
            
            _escribir_log(proyecto_id, {
                "timestamp": datetime.now().isoformat(),
                "proveedor": proveedor.nombre,
                "modelo": modelo_nombre,
                "tarea": tarea,
                "tokens": tokens,
                "evento": "exito"
            })
            return contenido
        
        except LLMError as e:
            _escribir_log(proyecto_id, {
                "timestamp": datetime.now().isoformat(),
                "proveedor": proveedor.nombre,
                "modelo": modelo_nombre,
                "tarea": tarea,
                "tokens": None,
                "evento": "error",
                "detalle": f"{e.codigo}: {str(e)}"
            })
            errores.append(f"{proveedor.nombre}: {e}")
            
            if e.codigo in (400, 401):
                continue
            continue
    
    raise LLMError(f"Todos los proveedores fallaron para tarea '{tarea}': {'; '.join(errores)}")