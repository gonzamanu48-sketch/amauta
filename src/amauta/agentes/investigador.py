import json
import os
import hashlib
from pathlib import Path
from typing import Dict, List, Optional, Any

from pydantic import BaseModel, Field

from ..llm.router import llamar as call_llm
from ..fuentes.crossref import ClienteCrossref
from ..fuentes.openalex import ClienteOpenAlex
from ..fuentes.semantic_scholar import ClienteSemanticScholar
from ..state import EstadoMonografia, FuenteVerificada


class ConsultaInvestigacion(BaseModel):
    capitulo: str
    consulta_es: str
    consulta_en: str
    consulta_libre: str


class ConsultasOutput(BaseModel):
    consultas: List[ConsultaInvestigacion] = Field(default_factory=list)


def _leer_max_api_calls_busqueda() -> int:
    try:
        ruta = Path("config/modelos.yaml")
        if ruta.exists():
            import yaml
            with open(ruta, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            for t in data.get("tareas", []):
                if t.get("nombre") == "investigacion":
                    return int(t.get("max_api_calls_busqueda", 60))
    except Exception:
        pass
    return 60


def _leer_max_api_calls_verificacion() -> int:
    try:
        ruta = Path("config/modelos.yaml")
        if ruta.exists():
            import yaml
            with open(ruta, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            for t in data.get("tareas", []):
                if t.get("nombre") == "verificacion":
                    return int(t.get("max_api_calls_verificacion", 60))
    except Exception:
        pass
    return 60


def _generar_consultas_llm(tema: str, capitulos: List[str], proyecto_id: str) -> List[ConsultaInvestigacion]:
    capitulos_str = "\n".join([f"- {c}" for c in capitulos])
    prompt = f"""Genera consultas de búsqueda académica para investigar una monografía sobre: "{tema}".

Capítulos de desarrollo:
{capitulos_str}

Para CADA capítulo, genera EXACTAMENTE 3 consultas:
1. En español
2. En inglés
3. Libre (puede ser en cualquier idioma, técnica o teórica)

REGLAS:
- Máximo 3 consultas POR capítulo (total = 3 × N capítulos)
- Cada consulta debe ser específica y investigable
- NO incluyas DOI, URLs, ni citas autor-año en las consultas
- Las consultas deben poder usarse directamente en APIs académicas

Responde SOLO con JSON válido:
{{
  "consultas": [
    {{
      "capitulo": "Nombre del capítulo 1",
      "consulta_es": "consulta en español",
      "consulta_en": "query in English",
      "consulta_libre": "tercera consulta"
    }}
  ]
}}"""
    max_llamadas, max_intentos = 3, 2
    for intento in range(max_intentos):
        respuesta = call_llm("investigacion", [{"role": "user", "content": prompt}], proyecto_id)
        try:
            data = json.loads(respuesta)
            return [ConsultaInvestigacion(**c) for c in data.get("consultas", [])]
        except Exception as e:
            if intento == max_intentos - 1:
                raise ValueError(f"Error generando consultas tras {max_intentos} intentos: {e}")
            prompt = f"{prompt}\n\nEl intento anterior falló: {e}. Devuelve SOLO JSON válido."
    raise ValueError("No debería llegar aquí")


def _normalizar_doi(doi: Optional[str]) -> Optional[str]:
    if not doi:
        return None
    doi = doi.strip().lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if doi.startswith(prefix):
            doi = doi[len(prefix):]
    return doi


def _clave_cache(consulta: str) -> str:
    return hashlib.sha256(consulta.encode()).hexdigest()[:16]


def _cargar_cache(proyecto_id: str, consulta: str) -> Optional[List[dict]]:
    cache_dir = Path(f"proyectos/{proyecto_id}/cache")
    cache_file = cache_dir / f"{_clave_cache(consulta)}.json"
    if cache_file.exists():
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return None


def _guardar_cache(proyecto_id: str, consulta: str, resultados: List[dict]) -> None:
    cache_dir = Path(f"proyectos/{proyecto_id}/cache")
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"{_clave_cache(consulta)}.json"
    try:
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(resultados, f, ensure_ascii=False)
    except Exception:
        pass


def _buscar_en_fuentes(consulta: str, limite: int, proyecto_id: str, api_calls_usadas: Dict[str, int]) -> List[dict]:
    if api_calls_usadas.get("busqueda", 0) >= _leer_max_api_calls_busqueda():
        return []

    resultados_todos = []
    clientes = [
        ("crossref", ClienteCrossref()),
        ("openalex", ClienteOpenAlex()),
    ]

    for nombre, cliente in clientes:
        if api_calls_usadas.get("busqueda", 0) >= _leer_max_api_calls_busqueda():
            break
        try:
            cacheados = _cargar_cache(proyecto_id, f"{nombre}:{consulta}")
            if cacheados is not None:
                resultados_todos.extend(cacheados)
                api_calls_usadas[nombre] = api_calls_usadas.get(nombre, 0) + 1
                api_calls_usadas["busqueda"] = api_calls_usadas.get("busqueda", 0) + 1
                continue

            resultados = cliente.buscar(consulta, limite)
            _guardar_cache(proyecto_id, f"{nombre}:{consulta}", resultados)
            resultados_todos.extend(resultados)
            api_calls_usadas[nombre] = api_calls_usadas.get(nombre, 0) + 1
            api_calls_usadas["busqueda"] = api_calls_usadas.get("busqueda", 0) + 1
        except Exception:
            pass
        finally:
            cliente.cerrar()

    if len(resultados_todos) < 5 and api_calls_usadas.get("busqueda", 0) < _leer_max_api_calls_busqueda():
        try:
            cacheados = _cargar_cache(proyecto_id, f"semantic:{consulta}")
            if cacheados is not None:
                resultados_todos.extend(cacheados)
                api_calls_usadas["semantic"] = api_calls_usadas.get("semantic", 0) + 1
                api_calls_usadas["busqueda"] = api_calls_usadas.get("busqueda", 0) + 1
            else:
                cliente_s2 = ClienteSemanticScholar()
                resultados = cliente_s2.buscar(consulta, limite)
                _guardar_cache(proyecto_id, f"semantic:{consulta}", resultados)
                resultados_todos.extend(resultados)
                api_calls_usadas["semantic"] = api_calls_usadas.get("semantic", 0) + 1
                api_calls_usadas["busqueda"] = api_calls_usadas.get("busqueda", 0) + 1
                cliente_s2.cerrar()
        except Exception:
            pass

    return resultados_todos


UMBRAL_DEDUPLICACION_SIN_DOI = 0.9
MAX_FUENTES_POR_CAPITULO = 5


def _similitud_titulo(titulo1: str, titulo2: str) -> float:
    if not titulo1 or not titulo2:
        return 0.0
    n1 = "".join(c for c in titulo1.lower() if c.isalnum() or c.isspace())
    n2 = "".join(c for c in titulo2.lower() if c.isalnum() or c.isspace())
    from difflib import SequenceMatcher
    return SequenceMatcher(None, n1, n2).ratio()


def _deduplicar_fuentes(fuentes: List[dict]) -> List[dict]:
    por_doi: Dict[str, dict] = {}
    sin_doi: List[dict] = []

    for f in fuentes:
        doi_norm = _normalizar_doi(f.get("doi"))
        if doi_norm:
            if doi_norm not in por_doi:
                por_doi[doi_norm] = f
                por_doi[doi_norm]["_apis"] = 1
            else:
                por_doi[doi_norm]["_apis"] = por_doi[doi_norm].get("_apis", 1) + 1
        else:
            sin_doi.append(f)

    duplicados_titulo: Dict[str, dict] = {}
    for f in sin_doi:
        titulo = f.get("titulo") or ""
        if not titulo.strip():
            continue
        duplicado = False
        for titulo_key, existente in duplicados_titulo.items():
            if _similitud_titulo(titulo, titulo_key) >= UMBRAL_DEDUPLICACION_SIN_DOI:
                existente["_apis"] = existente.get("_apis", 1) + 1
                duplicado = True
                break
        if not duplicado:
            duplicados_titulo[titulo] = f
            duplicados_titulo[titulo]["_apis"] = 1

    unicas = list(por_doi.values()) + list(duplicados_titulo.values())
    unicas.sort(key=lambda x: (-x.get("_apis", 1), -(x.get("anio") or 0)))
    return unicas


def ejecutar_investigador(estado: EstadoMonografia) -> Dict[str, Any]:
    proyecto_id = estado.proyecto_id
    tema = estado.tema
    if not estado.esquema_aprobado:
        raise ValueError("No hay esquema aprobado")

    esquema = estado.esquema
    capitulos = [c["titulo"] for c in esquema.get("capitulos_desarrollo", [])]
    if not capitulos:
        raise ValueError("Esquema sin capítulos de desarrollo")

    consultas = _generar_consultas_llm(tema, capitulos, proyecto_id)

    api_calls_usadas: Dict[str, int] = {"busqueda": 0}
    todas_fuentes: List[dict] = []

    for c in consultas:
        for consulta in [c.consulta_es, c.consulta_en, c.consulta_libre]:
            if not consulta.strip():
                continue
            fuentes = _buscar_en_fuentes(consulta, limite=5, proyecto_id=proyecto_id, api_calls_usadas=api_calls_usadas)
            for f in fuentes:
                f["_capitulo_origen"] = c.capitulo
                f["_consulta_origen"] = consulta
            todas_fuentes.extend(fuentes)
            if api_calls_usadas.get("busqueda", 0) >= _leer_max_api_calls_busqueda():
                break
        if api_calls_usadas.get("busqueda", 0) >= _leer_max_api_calls_busqueda():
            break

    fuentes_unicas = _deduplicar_fuentes(todas_fuentes)

    # Agrupar por capítulo y aplicar límite de 5 por capítulo
    fuentes_por_capitulo_temp: Dict[str, List[dict]] = {}
    for f in fuentes_unicas:
        if not f.get("doi") and not f.get("url"):
            continue
        cap_origen = f.get("_capitulo_origen")
        if cap_origen:
            fuentes_por_capitulo_temp.setdefault(cap_origen, []).append(f)

    # Limitar a MAX_FUENTES_POR_CAPITULO por capítulo (ordenados por _apis y año)
    fuentes_por_capitulo_limitadas: Dict[str, List[dict]] = {}
    for cap, fuentes in fuentes_por_capitulo_temp.items():
        fuentes.sort(key=lambda x: (-x.get("_apis", 1), -(x.get("anio") or 0)))
        fuentes_por_capitulo_limitadas[cap] = fuentes[:MAX_FUENTES_POR_CAPITULO]

    fuentes_candidatas = []
    fuentes_por_capitulo: Dict[str, List[str]] = {}

    for cap, fuentes in fuentes_por_capitulo_limitadas.items():
        for f in fuentes:
            clave = f"{_normalizar_doi(f.get('doi')) or hashlib.sha256((f.get('titulo') or '').encode()).hexdigest()[:12]}"
            fv = FuenteVerificada(
                clave=clave,
                doi=_normalizar_doi(f.get("doi")),
                titulo=f.get("titulo"),
                autores=f.get("autores"),
                anio=f.get("anio"),
                revista=f.get("revista"),
                url=f.get("url"),
                estado="no_verificado",
                nivel_lectura="resumen" if f.get("abstract") else "metadatos",
            )
            fuentes_candidatas.append(fv)
            fuentes_por_capitulo.setdefault(cap, []).append(clave)

    tope_alcanzado = api_calls_usadas.get("busqueda", 0) >= _leer_max_api_calls_busqueda()

    return {
        "fuentes_candidatas": [fc.model_dump() for fc in fuentes_candidatas],
        "fuentes_por_capitulo": fuentes_por_capitulo,
        "api_calls_usadas": api_calls_usadas,
        "tope_alcanzado": tope_alcanzado,
    }