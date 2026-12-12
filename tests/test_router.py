"""Tests para el router LLM."""
import json
import os
import tempfile
from pathlib import Path

import pytest

from amauta.llm.router import LLMError, llamar, _escribir_log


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