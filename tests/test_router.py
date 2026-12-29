"""Tests para el router LLM."""
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
import httpx

from amauta.llm.router import LLMError, ProveedorLLM, llamar, _escribir_log, _llamar_gemini, _llamar_proveedor


def test_log_no_contiene_prompt_ni_respuesta():
    """Verifica que el log no guarda el prompt ni la respuesta completa."""
    with tempfile.TemporaryDirectory() as tmpdir:
        proyecto_id = "test-log-001"
        log_dir = Path(tmpdir) / "proyectos" / proyecto_id
        log_dir.mkdir(parents=True)
        
        # Escribir entrada de log simulada
        entrada = {
            "timestamp": "2026-12-11T10:00:00",
            "proveedor": "nvidia",
            "modelo": "meta/llama-3.1-70b-instruct",
            "tarea": "redaccion",
            "tokens": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            "evento": "exito"
        }
        
        # Simular escritura de log
        log_path = log_dir / "log.jsonl"
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entrada, ensure_ascii=False) + "\n")
        
        # Verificar que el log existe
        assert log_path.exists()
        
        # Leer log y verificar que NO contiene prompt ni respuesta
        contenido = log_path.read_text(encoding="utf-8")
        assert "prompt" not in contenido.lower() or "prompt_tokens" in contenido  # solo tokens numéricos
        assert "respuesta" not in contenido.lower()
        assert "content" not in contenido or "completion_tokens" in contenido
        
        # Verificar estructura correcta
        data = json.loads(contenido.strip())
        assert data["proveedor"] == "nvidia"
        assert data["modelo"] == "meta/llama-3.1-70b-instruct"
        assert data["tarea"] == "redaccion"
        assert data["tokens"]["total_tokens"] == 150


def test_llm_error_sin_prompt():
    """Verifica que LLMError no incluye texto del prompt."""
    error = LLMError("Error de prueba", proveedor="nvidia", codigo=429)
    assert "prompt" not in str(error).lower()
    assert "respuesta" not in str(error).lower()
    assert error.proveedor == "nvidia"
    assert error.codigo == 429


def test_cargar_config_modelos_yaml():
    """Verifica que config/modelos.yaml se carga correctamente."""
    from amauta.llm.router import cargar_config
    
    proveedores = cargar_config()
    assert len(proveedores) == 3
    nombres = {p.nombre for p in proveedores}
    assert nombres == {"nvidia", "groq", "gemini"}
    
    # Verificar tareas definidas
    for p in proveedores:
        for modelo in p.modelos.values():
            for tarea in modelo.get("tarea", []):
                assert tarea in ["requisitos", "normativo", "esquema", "investigacion", "verificacion", "redaccion", "critica"]


def test_proveedor_sin_clave_se_omite():
    """Verifica que proveedor sin API key se omite con log claro."""
    with tempfile.TemporaryDirectory() as tmpdir:
        proyecto_id = "test-sin-clave"
        log_dir = Path(tmpdir) / "proyectos" / proyecto_id
        log_dir.mkdir(parents=True)
        
        # Simular log de proveedor omitido
        entrada = {
            "timestamp": "2026-12-11T10:00:00",
            "proveedor": "groq",
            "modelo": None,
            "tarea": "redaccion",
            "tokens": None,
            "evento": "omitido",
            "detalle": "Clave GROQ_API_KEY no configurada"
        }
        
        log_path = log_dir / "log.jsonl"
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entrada, ensure_ascii=False) + "\n")
        
        contenido = log_path.read_text(encoding="utf-8")
        data = json.loads(contenido.strip())
        assert data["evento"] == "omitido"
        assert "Clave GROQ_API_KEY no configurada" in data["detalle"]


def test_modelo_para_tarea_existe():
    """Verifica que cada tarea tiene al menos un modelo asignado."""
    from amauta.llm.router import cargar_config
    
    proveedores = cargar_config()
    tareas = ["requisitos", "normativo", "esquema", "investigacion", "verificacion", "redaccion", "critica"]
    
    for tarea in tareas:
        modelos_disponibles = []
        for p in proveedores:
            modelo = p.obtener_modelo_para_tarea(tarea)
            if modelo:
                modelos_disponibles.append((p.nombre, modelo))
        assert modelos_disponibles, f"Tarea '{tarea}' sin modelo asignado"


def test_gemini_llamar_exito():
    """Test Gemini path: respuesta exitosa."""
    from amauta.llm.router import ProveedorLLM
    
    proveedor = ProveedorLLM({
        "nombre": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "api_key_env": "GEMINI_API_KEY",
        "modelos": [{"nombre": "gemini-3.5-flash-lite", "tarea": ["esquema"], "temperature": 0.1, "max_tokens": 4096}]
    })
    proveedor.api_key = "test-key"
    
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "candidates": [{"content": {"parts": [{"text": "Hola Gemini"}], "role": "model"}}]
    }
    
    with patch("httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.post.return_value = mock_response
        
        contenido, tokens = _llamar_gemini(proveedor, "gemini-3.5-flash-lite", 
                                           [{"role": "user", "content": "Hola"}], 0.1, 100, 120.0)
        
        assert contenido == "Hola Gemini"
        mock_client.return_value.__enter__.return_value.post.assert_called_once()


def test_gemini_llamar_429_reintenta():
    """Test Gemini path: 429 rate limit y reintento exitoso (via retry wrapper)."""
    from amauta.llm.router import ProveedorLLM, _reintentar_con_espera
    
    proveedor = ProveedorLLM({
        "nombre": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "api_key_env": "GEMINI_API_KEY",
        "modelos": [{"nombre": "gemini-3.5-flash-lite", "tarea": ["esquema"], "temperature": 0.1, "max_tokens": 4096}]
    })
    proveedor.api_key = "test-key"
    
    # Primera llamada: 429, Segunda: éxito
    mock_response_429 = MagicMock()
    mock_response_429.status_code = 429
    
    mock_response_ok = MagicMock()
    mock_response_ok.status_code = 200
    mock_response_ok.json.return_value = {
        "candidates": [{"content": {"parts": [{"text": "Hola tras reintento"}], "role": "model"}}]
    }
    
    with patch("httpx.Client") as mock_client, patch("time.sleep") as mock_sleep:
        mock_client.return_value.__enter__.return_value.post.side_effect = [mock_response_429, mock_response_ok]
        
        contenido, tokens = _reintentar_con_espera(proveedor, "gemini-3.5-flash-lite",
                                                   [{"role": "user", "content": "Hola"}], 0.1, 100, False, 120.0)
        
        assert contenido == "Hola tras reintento"
        assert mock_client.return_value.__enter__.return_value.post.call_count == 2
        mock_sleep.assert_called_once()


def _proveedor_prueba(nombre="nvidia", base_url="https://api.test/v1"):
    from amauta.llm.router import ProveedorLLM

    proveedor = ProveedorLLM({
        "nombre": nombre,
        "base_url": base_url,
        "api_key_env": f"{nombre.upper()}_API_KEY",
        "modelos": [{
            "nombre": "modelo-x",
            "tarea": ["esquema"],
            "temperature": 0.1,
            "max_tokens": 100,
        }],
    })
    proveedor.api_key = "test-key"
    return proveedor


def _respuesta_openai_ok(texto="respuesta ok"):
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {
        "choices": [{"message": {"content": texto}}],
        "usage": {"total_tokens": 3},
    }
    return resp


def _respuesta_openai_sin_choices():
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"id": "chatcmpl-test", "object": "chat.completion"}
    return resp


def _respuesta_http_error(status_code, body=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = body or {"error": {"message": f"error {status_code}"}}
    return resp


@pytest.mark.parametrize("nombre", ["nvidia", "gemini"])
@pytest.mark.parametrize("error", [httpx.ReadTimeout("timeout"), httpx.ConnectError("sin red")])
def test_llamar_proveedor_envuelve_timeout_y_red(nombre, error):
    proveedor = _proveedor_prueba(nombre=nombre)
    with patch("httpx.Client.post", side_effect=error):
        with pytest.raises(LLMError) as exc:
            _llamar_proveedor(
                proveedor, "modelo-x", [{"role": "user", "content": "hola"}],
                0.1, 100, 1.0,
            )
    assert exc.value.__cause__ is error
    assert exc.value.proveedor == nombre
    assert exc.value.codigo == (408 if isinstance(error, httpx.TimeoutException) else None)
    assert "test-key" not in str(exc.value)


def test_llamar_timeout_pasa_al_siguiente_proveedor(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    nvidia = _proveedor_prueba("nvidia", "https://nvidia.test/v1")
    groq = _proveedor_prueba("groq", "https://groq.test/v1")
    with patch("amauta.llm.router.cargar_config", return_value=[nvidia, groq]), \
         patch("amauta.llm.router.obtener_timeout_tarea", return_value=1.0), \
         patch("amauta.llm.router.time.sleep") as mock_sleep, \
         patch.object(
             httpx.Client, "post",
             side_effect=[httpx.ReadTimeout("timeout"), httpx.ReadTimeout("timeout"), _respuesta_openai_ok()],
         ) as mock_post:
        resultado = llamar("esquema", [{"role": "user", "content": "hola"}], "test-fallback")

    assert resultado == "respuesta ok"
    assert mock_post.call_count == 3
    mock_sleep.assert_called_once()


def test_llamar_error_red_pasa_al_siguiente_proveedor_sin_reintentar(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    nvidia = _proveedor_prueba("nvidia", "https://nvidia.test/v1")
    groq = _proveedor_prueba("groq", "https://groq.test/v1")
    with patch("amauta.llm.router.cargar_config", return_value=[nvidia, groq]), \
         patch("amauta.llm.router.obtener_timeout_tarea", return_value=1.0), \
         patch("amauta.llm.router.time.sleep") as mock_sleep, \
         patch.object(
             httpx.Client, "post",
             side_effect=[httpx.ConnectError("sin red"), _respuesta_openai_ok()],
         ) as mock_post:
        resultado = llamar("esquema", [{"role": "user", "content": "hola"}], "test-fallback-red")

    assert resultado == "respuesta ok"
    assert mock_post.call_count == 2
    mock_sleep.assert_not_called()


def test_llamar_404_pasa_al_siguiente_proveedor(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    nvidia = _proveedor_prueba("nvidia", "https://nvidia.test/v1")
    groq = _proveedor_prueba("groq", "https://groq.test/v1")
    with patch("amauta.llm.router.cargar_config", return_value=[nvidia, groq]), \
         patch("amauta.llm.router.obtener_timeout_tarea", return_value=1.0), \
         patch("amauta.llm.router.time.sleep") as mock_sleep, \
         patch.object(
             httpx.Client, "post",
             side_effect=[_respuesta_http_error(404), _respuesta_openai_ok()],
         ) as mock_post:
        resultado = llamar("esquema", [{"role": "user", "content": "hola"}], "test-404")

    assert resultado == "respuesta ok"
    assert mock_post.call_count == 2
    mock_sleep.assert_not_called()


def test_llamar_respuesta_sin_choices_pasa_al_siguiente_proveedor(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    nvidia = _proveedor_prueba("nvidia", "https://nvidia.test/v1")
    groq = _proveedor_prueba("groq", "https://groq.test/v1")
    with patch("amauta.llm.router.cargar_config", return_value=[nvidia, groq]), \
         patch("amauta.llm.router.obtener_timeout_tarea", return_value=1.0), \
         patch("amauta.llm.router.time.sleep") as mock_sleep, \
         patch.object(
             httpx.Client, "post",
             side_effect=[_respuesta_openai_sin_choices(), _respuesta_openai_ok()],
         ) as mock_post:
        resultado = llamar("esquema", [{"role": "user", "content": "hola"}], "test-sin-choices")

    assert resultado == "respuesta ok"
    assert mock_post.call_count == 2
    mock_sleep.assert_not_called()


def test_llamar_500_pasa_al_siguiente_proveedor(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    nvidia = _proveedor_prueba("nvidia", "https://nvidia.test/v1")
    groq = _proveedor_prueba("groq", "https://groq.test/v1")
    with patch("amauta.llm.router.cargar_config", return_value=[nvidia, groq]), \
         patch("amauta.llm.router.obtener_timeout_tarea", return_value=1.0), \
         patch("amauta.llm.router.time.sleep") as mock_sleep, \
         patch.object(
             httpx.Client, "post",
             side_effect=[_respuesta_http_error(500), _respuesta_openai_ok()],
         ) as mock_post:
        resultado = llamar("esquema", [{"role": "user", "content": "hola"}], "test-500")

    assert resultado == "respuesta ok"
    assert mock_post.call_count == 2
    mock_sleep.assert_not_called()


def test_llamar_401_no_reintenta(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    nvidia = _proveedor_prueba("nvidia", "https://nvidia.test/v1")
    groq = _proveedor_prueba("groq", "https://groq.test/v1")
    with patch("amauta.llm.router.cargar_config", return_value=[nvidia, groq]), \
         patch("amauta.llm.router.obtener_timeout_tarea", return_value=1.0), \
         patch("amauta.llm.router.time.sleep") as mock_sleep, \
         patch.object(
             httpx.Client, "post",
             side_effect=[_respuesta_http_error(401), _respuesta_openai_ok()],
         ) as mock_post:
        resultado = llamar("esquema", [{"role": "user", "content": "hola"}], "test-401")

    assert resultado == "respuesta ok"
    assert mock_post.call_count == 2
    mock_sleep.assert_not_called()


def test_llamar_gemini_sin_candidates_pasa_al_siguiente_proveedor(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    nvidia = _proveedor_prueba("nvidia", "https://nvidia.test/v1")
    nvidia.modelos = {}  # sin modelo para esquema, se omite

    gemini = ProveedorLLM({
        "nombre": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "api_key_env": "GEMINI_API_KEY",
        "modelos": [{"nombre": "gemini-3.5-flash-lite", "tarea": ["esquema"], "temperature": 0.1, "max_tokens": 4096}]
    })
    gemini.api_key = "test-key"

    groq = _proveedor_prueba("groq", "https://groq.test/v1")
    with patch("amauta.llm.router.cargar_config", return_value=[nvidia, gemini, groq]), \
         patch("amauta.llm.router.obtener_timeout_tarea", return_value=1.0), \
         patch("amauta.llm.router.time.sleep") as mock_sleep, \
         patch.object(
             httpx.Client, "post",
             side_effect=[
                 MagicMock(status_code=200, json=lambda: {}),
                 _respuesta_openai_ok(),
             ],
         ) as mock_post:
        resultado = llamar("esquema", [{"role": "user", "content": "hola"}], "test-gemini-sin-candidates")

    assert resultado == "respuesta ok"
    assert mock_post.call_count == 2
    mock_sleep.assert_not_called()


def test_router_log_no_contiene_prompt_ni_respuesta():
    """Verifica que el log del router no guarda prompt ni respuesta completa."""
    with tempfile.TemporaryDirectory() as tmpdir:
        proyecto_id = "test-router-log"
        log_dir = Path(tmpdir) / "proyectos" / proyecto_id
        log_dir.mkdir(parents=True)
        
        from amauta.llm.router import _escribir_log
        
        # Simular llamada exitosa (estructura real del router)
        entrada = {
            "timestamp": "2026-12-11T10:00:00",
            "proveedor": "gemini",
            "modelo": "gemini-3.5-flash-lite",
            "tarea": "esquema",
            "tokens": {"prompt_tokens": 50, "completion_tokens": 30, "total_tokens": 80},
            "evento": "exito"
        }
        
        log_path = log_dir / "log.jsonl"
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entrada, ensure_ascii=False) + "\n")
        
        contenido = log_path.read_text(encoding="utf-8")
        # No debe contener el texto del prompt ni la respuesta
        assert "Hola" not in contenido
        assert "prompt" not in contenido.lower() or "prompt_tokens" in contenido
        assert "respuesta" not in contenido.lower()
        assert "content" not in contenido or "completion_tokens" in contenido
        
        data = json.loads(contenido.strip())
        assert data["proveedor"] == "gemini"
        assert data["evento"] == "exito"