import json
from typing import Optional
from pydantic import BaseModel, Field, field_validator
from pathlib import Path
import yaml

from ..llm.router import llamar as call_llm
from ..normas.ficha import Extension
from ..normas.perfil import Extension as PerfilExtension, FormatoPerfil, Margenes, PerfilInstitucional
from ..state import EstadoMonografia
from .requisitos import cargar_normativo, NORMAS_BASE_PATH


class Perspectiva(BaseModel):
    model_config = {"extra": "forbid"}
    nombre: str = Field(..., min_length=1)
    descripcion: str = Field(..., min_length=1)


class Pregunta(BaseModel):
    model_config = {"extra": "forbid"}
    texto: str = Field(..., min_length=1)
    perspectiva: str = Field(..., min_length=1)


class CapituloDesarrollo(BaseModel):
    model_config = {"extra": "forbid"}
    titulo: str = Field(..., min_length=1)
    subpuntos: list[str] = Field(default_factory=list)
    pregunta_clave: str = Field(..., min_length=1)


class PerspectivasOutput(BaseModel):
    model_config = {"extra": "ignore"}
    perspectivas: list[Perspectiva] = Field(..., min_length=3, max_length=4)


class PreguntasOutput(BaseModel):
    model_config = {"extra": "ignore"}
    preguntas: list[Pregunta] = Field(default_factory=list)

    @field_validator("preguntas")
    @classmethod
    def preguntas_sin_duplicados(cls, v: list[Pregunta]) -> list[Pregunta]:
        vistos = set()
        for p in v:
            key = p.texto.lower().strip()
            if key in vistos:
                raise ValueError(f"Pregunta duplicada: {p.texto}")
            vistos.add(key)
        return v


class EsquemaOutput(BaseModel):
    model_config = {"extra": "ignore"}
    capitulos_desarrollo: list[CapituloDesarrollo] = Field(..., min_length=1)


class StormOutput(BaseModel):
    model_config = {"extra": "forbid"}
    perspectivas: list[Perspectiva] = Field(..., min_length=3, max_length=4)
    preguntas: list[Pregunta] = Field(default_factory=list)
    esquema: EsquemaOutput


def _tiene_contenido_prohibido(texto: str, es_titulo: bool = False) -> bool:
    import re
    # Primero, verificar contenido explícitamente prohibido ANTES de limpiar
    # DOI - siempre prohibido
    if re.search(r"\b10\.\d{4,9}/[-._;()/:A-Z0-9]+\b", texto, re.IGNORECASE):
        return True
    # URL - siempre prohibido
    if re.search(r"https?://\S+", texto):
        return True
    # Citas autor-año: (García, 2020), (García 2020), García, 2020, García et al. (2020), García et al. 2020 - siempre prohibido
    if re.search(r"\(\w+(?:,\s*\w+)*,\s*\d{4}\)", texto):
        return True
    if re.search(r"\(\w+(?:\s+et\s+al\.)?\s+\d{4}\)", texto):
        return True
    if re.search(r"\b\w+(?:,\s*\w+)*,\s*\d{4}\b", texto):
        return True
    if re.search(r"\b\w+\s+et\s+al\.\s*\(\d{4}\)", texto):
        return True
    if re.search(r"\b\w+\s+et\s+al\.\s*\d{4}\b", texto):
        return True
    # Porcentajes: 45%, 45 %, 45,5% - siempre prohibido
    if re.search(r"\b\d+(?:[.,]\d+)?\s*%", texto):
        return True
    
    # Si es título, NO rechazar cantidades con unidad ni números sueltos
    if es_titulo:
        return False
    
    # Para subpuntos y pregunta_clave: también rechazar cantidades con unidad/escala y números sueltos
    # Cantidades con unidad o escala: "3 millones", "2 mil toneladas", "5 km", "10 m"
    if re.search(r"\b\d+(?:[.,]\d+)?\s+(?:millones?|mil(?:lones?)?|billones?|km|m|cm|mm|kg|g|t|ha|toneladas?)\b", texto, re.IGNORECASE):
        return True
    
    # Ahora verificar si hay números que NO son patrones permitidos
    # Primero, vamos a "enmascarar" los patrones permitidos para que no se detecten como prohibidos
    texto_limpio = texto
    
    # Patrones permitidos que pueden contener números:
    # - Versión X.Y, vX.Y
    texto_limpio = re.sub(r"\b(?:v|versi[oó]n)\s*\d+(?:\.\d+)?\b", "", texto_limpio, flags=re.IGNORECASE)
    # Ley XXXXX
    texto_limpio = re.sub(r"\bley\s+\d{4,5}\b", "", texto_limpio, flags=re.IGNORECASE)
    # ISO XXXX
    texto_limpio = re.sub(r"\biso\s+\d{4,5}\b", "", texto_limpio, flags=re.IGNORECASE)
    # Siglo XX
    texto_limpio = re.sub(r"\bsiglo\s+[xiv]+\b", "", texto_limpio, flags=re.IGNORECASE)
    # Año XXXX
    texto_limpio = re.sub(r"\ba[ñn]o\s+\d{4}\b", "", texto_limpio, flags=re.IGNORECASE)
    # ISO XXXX
    texto_limpio = re.sub(r"\biso\s+\d{4,5}\b", "", texto_limpio, flags=re.IGNORECASE)
    # Ley XXXXX
    texto_limpio = re.sub(r"\bley\s+\d{4,5}\b", "", texto_limpio, flags=re.IGNORECASE)
    # Productos con versión: "Minería 4.0", "Python 3.11", etc. (SOLO si es una palabra capitalizada + versión)
    # Usar lookbehind para asegurarnos que es una palabra capitalizada + versión
    texto_limpio = re.sub(r"\b[A-ZÁÉÍÓÚÑ]\w*\s+\d+(?:\.\d+)?\b", "", texto_limpio)
    
    # Ahora verificar si quedan números prohibidos en el texto limpio
    # Cantidades con unidad o escala
    if re.search(r"\b\d+(?:[.,]\d+)?\s+(?:millones?|mil(?:lones?)?|billones?|km|m|cm|mm|kg|g|t|ha|toneladas?)\b", texto_limpio, re.IGNORECASE):
        return True
    # Números sueltos
    if re.search(r"\b\d{1,3}(?:[.,]\d{3})*(?:[.,]\d+)?\b", texto_limpio):
        return True
    
    return False


def _validar_json_schema(texto: str, modelo: type[BaseModel]) -> BaseModel:
    try:
        data = json.loads(texto)
        return modelo(**data)
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON inválido: {e}")
    except Exception as e:
        raise ValueError(f"Validación fallida: {e}")


def _leer_limites_esquema() -> tuple[int, int]:
    """Lee max_llamadas_intento y max_intentos desde config/modelos.yaml."""
    try:
        ruta = Path("config/modelos.yaml")
        if ruta.exists():
            with open(ruta, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            for t in data.get("tareas", []):
                if t.get("nombre") == "esquema":
                    return t.get("max_llamadas_intento", 3), t.get("max_intentos", 2)
    except Exception:
        pass
    return 3, 2


def _llamar_modelo(prompt: str, modelo: type[BaseModel], tarea: str = "esquema", proyecto_id: str = "storm") -> BaseModel:
    max_llamadas, max_intentos = _leer_limites_esquema()
    for intento in range(max_intentos):
        respuesta = call_llm(tarea, [{"role": "user", "content": prompt}], proyecto_id)
        try:
            return _validar_json_schema(respuesta, modelo)
        except ValueError as e:
            if intento == max_intentos - 1:
                raise ValueError(f"Error tras {max_intentos} intentos: {e}")
            prompt = f"{prompt}\n\nEl intento anterior falló: {e}. Devuelve SOLO JSON válido sin texto adicional."
    raise ValueError("No debería llegar aquí")


def generar_perspectivas(tema: str, perfil: PerfilInstitucional, proyecto_id: str = "storm") -> list[Perspectiva]:
    prompt = f"""Genera 3 a 4 perspectivas académicas distintas para una monografía sobre: "{tema}".
Cada perspectiva debe tener un nombre corto y una descripción de 1-2 frases.
Deben ser enfoques metodológicos/teóricos DIFERENTES (no variaciones del mismo).
Ejemplos: histórica, comparativa, cuantitativa, cualitativa, normativa, casos de estudio, etc.

Responde SOLO con JSON válido que contenga EXCLUSIVAMENTE el campo "perspectivas":
{{
  "perspectivas": [
    {{"nombre": "Perspectiva histórica", "descripcion": "Análisis de la evolución temporal..."}},
    {{"nombre": "Perspectiva comparativa", "descripcion": "Contraste entre casos/regiones..."}},
    {{"nombre": "Perspectiva normativa", "descripcion": "Análisis del marco legal..."}}
  ]
}}
NO incluyas campos "preguntas" ni "esquema"."""
    resultado = _llamar_modelo(prompt, PerspectivasOutput, "esquema", proyecto_id)
    return resultado.perspectivas


def generar_preguntas(tema: str, perspectivas: list[Perspectiva], perfil: PerfilInstitucional, proyecto_id: str = "storm") -> list[Pregunta]:
    perspectivas_str = "\n".join([f"- {p.nombre}: {p.descripcion}" for p in perspectivas])
    prompt = f"""Genera preguntas de investigación para una monografía sobre: "{tema}".
Perspectivas disponibles:
{perspectivas_str}

Máximo 4 preguntas POR perspectiva (total 9-16).
Cada pregunta debe ser específica, investigable y asignada a UNA perspectiva.
NO dupliques preguntas ni las hagas genéricas.

Responde SOLO con JSON válido que contenga EXCLUSIVAMENTE el campo "preguntas":
{{
  "preguntas": [
    {{"texto": "¿Cómo ha evolucionado X en el periodo Y?", "perspectiva": "Perspectiva histórica"}},
    {{"texto": "¿Qué diferencias existen entre A y B en Z?", "perspectiva": "Perspectiva comparativa"}}
  ]
}}
NO incluyas campos "perspectivas" ni "esquema"."""
    resultado = _llamar_modelo(prompt, PreguntasOutput, "esquema", proyecto_id)
    return resultado.preguntas


def _calcular_rango_capitulos(perfil: PerfilInstitucional) -> tuple[int, int]:
    ext_desarrollo = None
    ext_capitulo = None
    for sec in perfil.secciones:
        if sec.nombre == "desarrollo":
            ext_desarrollo = sec.extension
        if sec.ficha_requerida == "capitulo_desarrollo":
            ext_capitulo = sec.extension
    if not ext_desarrollo or not ext_capitulo:
        return (3, 6)
    min_caps = max(1, ext_desarrollo.min // max(1, ext_capitulo.max))
    max_caps = max(1, ext_desarrollo.max // max(1, ext_capitulo.min))
    return (max(2, min_caps), max(6, max_caps))


def _validar_rango_esquema(esquema: EsquemaOutput, min_caps: int, max_caps: int) -> bool:
    n = len(esquema.capitulos_desarrollo)
    return min_caps <= n <= max_caps


def generar_esquema(tema: str, preguntas: list[Pregunta], perfil: PerfilInstitucional, proyecto_id: str = "storm") -> EsquemaOutput:
    min_caps, max_caps = _calcular_rango_capitulos(perfil)
    preguntas_str = "\n".join([f"- ({p.perspectiva}) {p.texto}" for p in preguntas])
    prompt = f"""Genera el ESQUEMA DE CAPÍTULOS DE DESARROLLO para una monografía sobre: "{tema}".

RANGO OBLIGATORIO: {min_caps} a {max_caps} capítulos (basado en extensión perfil/ficha).
Preguntas de investigación disponibles:
{preguntas_str}

REGLAS ESTRICTAS:
- Cada capítulo: título, 2-4 subpuntos, UNA pregunta clave.
- SOLO títulos y subpuntos (NO texto, NO datos, NO cifras, NO citas, NO DOIs, NO URLs).
- Número de capítulos DENTRO del rango {min_caps}-{max_caps}.
- Si el JSON tiene contenido prohibido (DOI, URL, cifras, citas autor-año), se rechazará.

Responde SOLO con JSON válido:
{{
  "capitulos_desarrollo": [
    {{"titulo": "Título del capítulo 1", "subpuntos": ["Subpunto 1", "Subpunto 2"], "pregunta_clave": "Pregunta asociada"}},
    {{"titulo": "Título del capítulo 2", "subpuntos": ["Subpunto 1", "Subpunto 3"], "pregunta_clave": "Pregunta asociada"}}
  ]
}}"""
    for intento in range(3):
        resultado = _llamar_modelo(prompt, EsquemaOutput, "esquema", proyecto_id)
        if not _validar_rango_esquema(resultado, min_caps, max_caps):
            prompt = f"{prompt}\n\nEl esquema tenía {len(resultado.capitulos_desarrollo)} capítulos; debe tener {min_caps}-{max_caps}. Reintenta."
            continue
        
        hay_prohibido = False
        for cap in resultado.capitulos_desarrollo:
            if _tiene_contenido_prohibido(cap.titulo, es_titulo=True):
                hay_prohibido = True
                prompt = f"{prompt}\n\nSe detectó contenido prohibido (DOI, URL, cita autor-año, porcentaje) en título: '{cap.titulo[:100]}'. Genera SOLO títulos descriptivos SIN DOI, URL, cita autor-año, porcentajes. Reintenta."
                break
            for subpunto in cap.subpuntos:
                if _tiene_contenido_prohibido(subpunto, es_titulo=False):
                    hay_prohibido = True
                    prompt = f"{prompt}\n\nSe detectó contenido prohibido (cifras, unidades, DOIs, URLs, citas) en subpunto: '{subpunto[:100]}'. Genera SOLO subpuntos descriptivos SIN números, porcentajes, unidades, fechas, DOIs, URLs ni citas. Reintenta."
                    break
            if hay_prohibido:
                break
        
        if not hay_prohibido:
            return resultado
    
    raise ValueError(f"Esquema inválido tras 3 intentos (rango {min_caps}-{max_caps} capítulos, sin contenido prohibido)")


def _perfil_desde_estado(estado: EstadoMonografia) -> PerfilInstitucional:
    pi = estado.perfil_institucional
    if not pi or not pi.get("secciones"):
        return cargar_normativo(NORMAS_BASE_PATH)
    return PerfilInstitucional(
        universidad=pi.get("universidad", "Universidad Nacional del Altiplano de Puno"),
        facultad=pi.get("facultad", "Facultad de Ingeniería de Minas"),
        tipo_trabajo=pi.get("tipo_trabajo", "monografia"),
        idioma=pi.get("idioma", "es"),
        permite_ia=pi.get("permite_ia", "desconocido"),
        min_fuentes=pi.get("min_fuentes", 6),
        extension_total=PerfilExtension(**pi.get("extension_total", {"min": 12, "max": 25, "unidad": "paginas"})),
        secciones=pi.get("secciones", []),
        formato=FormatoPerfil(**pi["formato"]) if pi.get("formato") else FormatoPerfil(
            fuente="Times New Roman", tamaño=12, interlineado=2.0,
            margenes=Margenes(superior=2.54, inferior=2.54, izquierdo=2.54, derecho=2.54),
            sangrias=1.27, logos={}
        ),
    )


def ejecutar_storm(estado: EstadoMonografia) -> dict:
    texto_tema = estado.tema_anonimizado or estado.texto_anonimizado or ""
    perfil = _perfil_desde_estado(estado)
    proyecto_id = estado.proyecto_id
    perspectivas = generar_perspectivas(texto_tema, perfil, proyecto_id)
    preguntas = generar_preguntas(texto_tema, perspectivas, perfil, proyecto_id)
    esquema = generar_esquema(texto_tema, preguntas, perfil, proyecto_id)
    return {
        "perspectivas": [p.model_dump() for p in perspectivas],
        "preguntas": [p.model_dump() for p in preguntas],
        "esquema": esquema.model_dump(),
    }


__all__ = ["ejecutar_storm", "generar_perspectivas", "generar_preguntas", "generar_esquema"]