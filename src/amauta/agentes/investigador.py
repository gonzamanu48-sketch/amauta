"""Agente Investigador - Fase 4b.
Búsqueda académica por palabras clave en Crossref, OpenAlex, Semantic Scholar.
Genera consultas con LLM, busca, deduplica, filtra, puntúa relevancia.
"""
import json
import hashlib
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Any

from pydantic import BaseModel, Field

from ..llm.router import llamar as call_llm
from ..fuentes.crossref import ClienteCrossref
from ..fuentes.openalex import ClienteOpenAlex
from ..fuentes.semantic_scholar import ClienteSemanticScholar
from ..state import EstadoMonografia, FuenteVerificada, FuenteCandidata


# ─── Modelos Pydantic ──────────────────────────────────────────────

class ConsultasOutput(BaseModel):
    consultas: List[str] = Field(default_factory=list)


class RelevanciaOutput(BaseModel):
    puntuaciones: List[Dict[str, Any]] = Field(default_factory=list)


class FuenteCandidataInterna(BaseModel):
    """Fuente candidata interna con metadatos completos de APIs."""
    id_interno: str
    doi: Optional[str] = None
    url: Optional[str] = None
    titulo: Optional[str] = None
    autores: Optional[List[Dict[str, str]]] = None
    anio: Optional[int] = None
    revista: Optional[str] = None
    abstract: Optional[str] = None
    apis_count: int = 1
    capitulos: List[str] = Field(default_factory=list)
    consultas_origen: List[str] = Field(default_factory=list)
    puntaje_relevancia: Optional[int] = None


# ─── Utilidades ────────────────────────────────────────────────────

def _normalizar_doi(doi: Optional[str]) -> Optional[str]:
    if not doi:
        return None
    doi = doi.strip().lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if doi.startswith(prefix):
            doi = doi[len(prefix):]
    return doi


def _normalizar_titulo(titulo: str) -> str:
    """Normaliza título para deduplicación: minúsculas, sin tildes, sin puntuación."""
    if not titulo:
        return ""
    # Quitar tildes
    titulo = unicodedata.normalize("NFD", titulo)
    titulo = "".join(c for c in titulo if unicodedata.category(c) != "Mn")
    # Minúsculas y solo alfanuméricos/espacios
    titulo = "".join(c.lower() for c in titulo if c.isalnum() or c.isspace())
    # Colapsar espacios
    return " ".join(titulo.split())


def _clave_cache(consulta: str) -> str:
    return hashlib.sha256(consulta.encode()).hexdigest()[:16]


def _cargar_config_investigacion() -> dict:
    ruta = Path("config/investigacion.yaml")
    if ruta.exists():
        import yaml
        with open(ruta, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {
        "min_por_capitulo": 3,
        "max_rondas": 2,
        "resultados_por_consulta": 10,
        "consultas_por_capitulo": 4,
        "lote_relevancia": 15,
        "puntaje_minimo": 2,
    }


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


# ─── Caché ─────────────────────────────────────────────────────────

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


# ─── Función 1: generar_consultas ──────────────────────────────────

def generar_consultas(
    capitulo: str,
    tema: str,
    idiomas: List[str],
    ronda: int = 1,
    consultas_previas: Optional[List[str]] = None,
    proyecto_id: str = "",
) -> List[str]:
    """Genera consultas de búsqueda para un capítulo (una llamada LLM).
    
    Args:
        capitulo: Título del capítulo
        tema: Tema general de la monografía
        idiomas: Lista de idiomas (ej. ["es", "en"])
        ronda: 1 o 2
        consultas_previas: Consultas ya usadas en ronda 1 (para ronda 2)
        proyecto_id: ID del proyecto para logging
    
    Returns:
        Lista de consultas (3-4 strings de 2-6 palabras)
    """
    config = _cargar_config_investigacion()
    num_consultas = config.get("consultas_por_capitulo", 4)
    
    # Leer prompt
    prompt_path = Path("src/amauta/agentes/prompts/investigador_consultas.md")
    with open(prompt_path, "r", encoding="utf-8") as f:
        prompt_template = f.read()
    
    consultas_previas_str = ""
    if ronda == 2 and consultas_previas:
        consultas_previas_str = "\n".join([f"- {c}" for c in consultas_previas])
    else:
        consultas_previas_str = "(ninguna)"
    
    idiomas_str = ", ".join(idiomas)
    
    prompt = prompt_template.format(
        tema=tema,
        capitulo=capitulo,
        idiomas=idiomas_str,
        ronda=ronda,
        consultas_previas=consultas_previas_str,
        num_consultas=num_consultas,
    )
    
    max_intentos = 2
    for intento in range(max_intentos):
        respuesta = call_llm("investigacion", [{"role": "user", "content": prompt}], proyecto_id)
        try:
            data = json.loads(respuesta)
            output = ConsultasOutput(**data)
            consultas = output.consultas[:num_consultas]
            # Validar: 2-6 palabras cada una
            consultas_validas = []
            for c in consultas:
                palabras = c.split()
                if 2 <= len(palabras) <= 6:
                    consultas_validas.append(c)
            if len(consultas_validas) >= num_consultas // 2:  # Al menos la mitad válidas
                return consultas_validas[:num_consultas]
        except Exception as e:
            if intento == max_intentos - 1:
                raise ValueError(f"Error generando consultas tras {max_intentos} intentos: {e}")
            prompt = f"{prompt}\n\nEl intento anterior falló: {e}. Devuelve SOLO JSON válido con clave 'consultas'."
    
    return []


# ─── Función 2: buscar ─────────────────────────────────────────────

def buscar(
    consultas: List[str],
    filtros: Dict[str, Any],
    proyecto_id: str,
    api_calls_usadas: Dict[str, int],
) -> List[FuenteCandidataInterna]:
    """Busca en Crossref, OpenAlex, Semantic Scholar.
    
    Args:
        consultas: Lista de strings de consulta
        filtros: Dict con rangos (anio_inicio, anio_fin), tipos, idiomas
        proyecto_id: Para caché y logging
        api_calls_usadas: Contador mutable de llamadas API
    
    Returns:
        Lista de FuenteCandidataInterna (metadatos crudos de APIs)
    """
    config = _cargar_config_investigacion()
    limite = config.get("resultados_por_consulta", 10)
    max_calls = _leer_max_api_calls_busqueda()
    
    clientes = [
        ("crossref", ClienteCrossref()),
        ("openalex", ClienteOpenAlex()),
        ("semantic_scholar", ClienteSemanticScholar()),
    ]
    
    todas_fuentes: List[FuenteCandidataInterna] = []
    clientes_fallados: List[str] = []
    
    for consulta in consultas:
        if api_calls_usadas.get("busqueda", 0) >= max_calls:
            break
        
        for nombre_cliente, cliente in clientes:
            if api_calls_usadas.get("busqueda", 0) >= max_calls:
                break
            
            try:
                cache_key = f"{nombre_cliente}:{consulta}"
                cacheados = _cargar_cache(proyecto_id, cache_key)
                
                if cacheados is not None:
                    for item in cacheados:
                        fc = _dict_a_fuente_candidata(item, nombre_cliente, consulta)
                        if fc:
                            todas_fuentes.append(fc)
                    api_calls_usadas[nombre_cliente] = api_calls_usadas.get(nombre_cliente, 0) + 1
                    api_calls_usadas["busqueda"] = api_calls_usadas.get("busqueda", 0) + 1
                    continue
                
                resultados = cliente.buscar(consulta, limite)
                _guardar_cache(proyecto_id, cache_key, resultados)
                
                for item in resultados:
                    fc = _dict_a_fuente_candidata(item, nombre_cliente, consulta)
                    if fc:
                        todas_fuentes.append(fc)
                
                api_calls_usadas[nombre_cliente] = api_calls_usadas.get(nombre_cliente, 0) + 1
                api_calls_usadas["busqueda"] = api_calls_usadas.get("busqueda", 0) + 1
                
            except Exception as e:
                # Registrar cliente fallado y continuar
                if nombre_cliente not in clientes_fallados:
                    clientes_fallados.append(nombre_cliente)
            finally:
                try:
                    cliente.cerrar()
                except Exception:
                    pass
    
    # Aplicar filtros de año, tipo, idioma si vienen en filtros
    if filtros:
        todas_fuentes = _aplicar_filtros(todas_fuentes, filtros)
    
    return todas_fuentes


def _dict_a_fuente_candidata(item: dict, api_origen: str, consulta_origen: str) -> Optional[FuenteCandidataInterna]:
    """Convierte dict de API a FuenteCandidataInterna."""
    doi = _normalizar_doi(item.get("doi"))
    titulo = item.get("titulo")
    if not titulo:
        return None
    
    # Generar ID interno único
    if doi:
        id_interno = f"doi:{doi}"
    else:
        titulo_norm = _normalizar_titulo(titulo)
        id_interno = f"title:{hashlib.sha256(titulo_norm.encode()).hexdigest()[:12]}"
    
    return FuenteCandidataInterna(
        id_interno=id_interno,
        doi=doi,
        url=item.get("url"),
        titulo=titulo,
        autores=item.get("autores"),
        anio=item.get("anio"),
        revista=item.get("revista"),
        abstract=item.get("abstract"),
        apis_count=1,
        capitulos=[],
        consultas_origen=[consulta_origen],
    )


def _aplicar_filtros(fuentes: List[FuenteCandidataInterna], filtros: Dict[str, Any]) -> List[FuenteCandidataInterna]:
    """Aplica filtros de año, tipo, idioma."""
    anio_inicio = filtros.get("anio_inicio")
    anio_fin = filtros.get("anio_fin")
    # tipos = filtros.get("tipos", [])  # No implementado en APIs actuales
    # idiomas = filtros.get("idiomas", [])  # No disponible en metadatos básicos
    
    resultado = []
    for f in fuentes:
        if anio_inicio and f.anio and f.anio < anio_inicio:
            continue
        if anio_fin and f.anio and f.anio > anio_fin:
            continue
        resultado.append(f)
    return resultado


# ─── Función 3: deduplicar ─────────────────────────────────────────

def deduplicar(fuentes: List[FuenteCandidataInterna]) -> List[FuenteCandidataInterna]:
    """Deduplica por DOI normalizado; si no hay DOI, por título normalizado.
    Fusiona metadatos entre APIs, conservando abstract de OpenAlex si existe.
    """
    por_doi: Dict[str, FuenteCandidataInterna] = {}
    por_titulo: Dict[str, FuenteCandidataInterna] = {}
    
    for f in fuentes:
        if f.doi:
            doi_norm = f.doi
            if doi_norm in por_doi:
                # Fusionar metadatos
                existente = por_doi[doi_norm]
                _fusionar_fuentes(existente, f)
            else:
                por_doi[doi_norm] = f
        else:
            titulo_norm = _normalizar_titulo(f.titulo or "")
            if titulo_norm in por_titulo:
                existente = por_titulo[titulo_norm]
                _fusionar_fuentes(existente, f)
            else:
                por_titulo[titulo_norm] = f
    
    # Combinar: primero los con DOI, luego los sin DOI
    unicas = list(por_doi.values()) + list(por_titulo.values())
    # Ordenar por número de APIs (más fuentes = más confianza) y año descendente
    unicas.sort(key=lambda x: (-x.apis_count, -(x.anio or 0)))
    return unicas


def _fusionar_fuentes(destino: FuenteCandidataInterna, origen: FuenteCandidataInterna) -> None:
    """Fusiona metadatos de origen en destino, priorizando OpenAlex para abstract."""
    destino.apis_count += 1
    
    # Combinar capítulos y consultas
    for cap in origen.capitulos:
        if cap not in destino.capitulos:
            destino.capitulos.append(cap)
    for cons in origen.consultas_origen:
        if cons not in destino.consultas_origen:
            destino.consultas_origen.append(cons)
    
    # Preferir abstract de OpenAlex (suele ser más completo)
    if origen.abstract and not destino.abstract:
        destino.abstract = origen.abstract
    elif origen.abstract and destino.abstract:
        # Si ambos tienen abstract, mantener el más largo (OpenAlex suele ser más completo)
        if len(origen.abstract) > len(destino.abstract):
            destino.abstract = origen.abstract
    
    # Completar campos faltantes
    if not destino.url and origen.url:
        destino.url = origen.url
    if not destino.revista and origen.revista:
        destino.revista = origen.revista
    if not destino.autores and origen.autores:
        destino.autores = origen.autores
    if not destino.anio and origen.anio:
        destino.anio = origen.anio


# ─── Función 4: filtrar_completas ──────────────────────────────────

def filtrar_completas(fuentes: List[FuenteCandidataInterna]) -> List[FuenteCandidataInterna]:
    """Descarta fuentes sin autor, año o título. No corrige nada."""
    completas = []
    for f in fuentes:
        if f.titulo and f.anio and f.autores and len(f.autores) > 0:
            completas.append(f)
    return completas


# ─── Función 5: puntuar_relevancia ─────────────────────────────────

def puntuar_relevancia(
    fuentes: List[FuenteCandidataInterna],
    capitulo: str,
    tema: str,
    proyecto_id: str,
) -> List[FuenteCandidataInterna]:
    """Puntúa relevancia por lotes con LLM. Descarta puntaje < puntaje_minimo.
    
    El LLM recibe solo id_interno, título y resumen. Devuelve solo {id, puntaje 0-3}.
    El LLM NUNCA modifica campos bibliográficos.
    """
    config = _cargar_config_investigacion()
    lote_size = config.get("lote_relevancia", 15)
    puntaje_minimo = config.get("puntaje_minimo", 2)
    
    if not fuentes:
        return []
    
    # Leer prompt
    prompt_path = Path("src/amauta/agentes/prompts/investigador_relevancia.md")
    with open(prompt_path, "r", encoding="utf-8") as f:
        prompt_template = f.read()
    
    fuentes_con_puntaje: List[FuenteCandidataInterna] = []
    
    # Procesar por lotes
    for i in range(0, len(fuentes), lote_size):
        lote = fuentes[i:i + lote_size]
        
        fuentes_entrada = [
            {
                "id": f.id_interno,
                "titulo": f.titulo or "",
                "resumen": f.abstract or "",
            }
            for f in lote
        ]
        
        # Usar placeholder seguro para el JSON de fuentes (evita conflicto con .format)
        fuentes_json = json.dumps(fuentes_entrada, ensure_ascii=False)
        prompt = prompt_template.format(
            tema=tema,
            capitulo=capitulo,
            lote_size=len(lote),
        ).replace("{FUENTES_JSON}", fuentes_json)
        
        max_intentos = 2
        puntuaciones = {}
        
        for intento in range(max_intentos):
            respuesta = call_llm("investigacion", [{"role": "user", "content": prompt}], proyecto_id)
            try:
                data = json.loads(respuesta)
                # Validar formato: lista de {id, puntaje}
                for item in data:
                    if isinstance(item, dict) and "id" in item and "puntaje" in item:
                        pid = item["id"]
                        puntaje = int(item["puntaje"])
                        if 0 <= puntaje <= 3:
                            puntuaciones[pid] = puntaje
                break
            except Exception as e:
                if intento == max_intentos - 1:
                    # Si falla, asignar puntaje 0 a todas
                    for f in lote:
                        puntuaciones[f.id_interno] = 0
                else:
                    prompt = f"{prompt}\n\nEl intento anterior falló: {e}. Devuelve SOLO JSON válido: lista de objetos {{id, puntaje}}."
        
        # Aplicar puntajes y filtrar
        for f in lote:
            puntaje = puntuaciones.get(f.id_interno, 0)
            if puntaje >= puntaje_minimo:
                f.puntaje_relevancia = puntaje
                fuentes_con_puntaje.append(f)
    
    # Ordenar por puntaje descendente
    fuentes_con_puntaje.sort(key=lambda x: -(x.puntaje_relevancia or 0))
    return fuentes_con_puntaje


# ─── Función 6: investigar_capitulo ────────────────────────────────

def investigar_capitulo(
    capitulo: str,
    tema: str,
    filtros: Dict[str, Any],
    proyecto_id: str,
    api_calls_usadas: Dict[str, int],
) -> tuple[List[FuenteCandidataInterna], bool]:
    """Ciclo completo de investigación para un capítulo.
    
    Returns:
        (fuentes_filtradas, cobertura_baja)
    """
    config = _cargar_config_investigacion()
    min_por_capitulo = config.get("min_por_capitulo", 3)
    max_rondas = config.get("max_rondas", 2)
    idiomas = ["es", "en"]
    
    todas_fuentes: List[FuenteCandidataInterna] = []
    consultas_usadas: List[str] = []
    fuentes_relevantes: List[FuenteCandidataInterna] = []
    cobertura_baja = False
    
    for ronda in range(1, max_rondas + 1):
        # Generar consultas para esta ronda
        consultas = generar_consultas(
            capitulo=capitulo,
            tema=tema,
            idiomas=idiomas,
            ronda=ronda,
            consultas_previas=consultas_usadas if ronda == 2 else None,
            proyecto_id=proyecto_id,
        )
        
        if not consultas:
            break
        
        consultas_usadas.extend(consultas)
        
        # Buscar
        fuentes_ronda = buscar(consultas, filtros, proyecto_id, api_calls_usadas)
        
        # Marcar capítulo de origen
        for f in fuentes_ronda:
            if capitulo not in f.capitulos:
                f.capitulos.append(capitulo)
        
        todas_fuentes.extend(fuentes_ronda)
        
        # Deduplicar y filtrar
        fuentes_unicas = deduplicar(todas_fuentes)
        fuentes_completas = filtrar_completas(fuentes_unicas)
        
        # Puntuar relevancia
        fuentes_relevantes = puntuar_relevancia(fuentes_completas, capitulo, tema, proyecto_id)
        
        # Verificar si alcanzó mínimo
        if len(fuentes_relevantes) >= min_por_capitulo:
            return fuentes_relevantes, False
        
        # Si es la última ronda y no alcanzó, marcar cobertura baja
        if ronda == max_rondas:
            cobertura_baja = True
    
    return fuentes_relevantes, cobertura_baja


# ─── Función 7: Nodo "investigador" del grafo ──────────────────────

def nodo_investigador(estado: EstadoMonografia) -> Dict[str, Any]:
    """Nodo del grafo LangGraph: investiga todos los capítulos del esquema aprobado.
    
    Recorre capítulos, junta y deduplica entre capítulos,
    guarda en estado cada fuente con los capítulos a los que sirve,
    pasa al verificador.
    """
    proyecto_id = estado.proyecto_id
    tema = estado.tema_anonimizado or estado.texto_anonimizado
    if not tema:
        raise ValueError("El investigador requiere tema anonimizado")
    
    if not estado.esquema_aprobado:
        raise ValueError("No hay esquema aprobado")
    
    esquema = estado.esquema
    capitulos = [c["titulo"] for c in esquema.get("capitulos_desarrollo", [])]
    if not capitulos:
        raise ValueError("Esquema sin capítulos de desarrollo")
    
    # Filtros desde perfil institucional / requisitos
    filtros = {}
    perfil = estado.perfil_institucional or {}
    if "anio_inicio" in perfil:
        filtros["anio_inicio"] = perfil["anio_inicio"]
    if "anio_fin" in perfil:
        filtros["anio_fin"] = perfil["anio_fin"]
    
    api_calls_usadas: Dict[str, int] = dict(estado.api_calls_usadas or {})
    api_calls_usadas.setdefault("busqueda", 0)
    todas_fuentes_por_capitulo: Dict[str, List[FuenteCandidataInterna]] = {}
    capitulos_cobertura_baja: List[str] = []
    
    for capitulo in capitulos:
        fuentes_cap, cobertura_baja = investigar_capitulo(
            capitulo=capitulo,
            tema=tema,
            filtros=filtros,
            proyecto_id=proyecto_id,
            api_calls_usadas=api_calls_usadas,
        )
        todas_fuentes_por_capitulo[capitulo] = fuentes_cap
        if cobertura_baja:
            capitulos_cobertura_baja.append(capitulo)
    
    # Deduplicar globalmente (una fuente puede servir a varios capítulos)
    todas_fuentes_planas: List[FuenteCandidataInterna] = []
    for fuentes in todas_fuentes_por_capitulo.values():
        todas_fuentes_planas.extend(fuentes)
    
    fuentes_globales = deduplicar(todas_fuentes_planas)
    
    # Construir fuentes_por_capitulo final (clave -> lista de capítulos)
    fuentes_por_capitulo: Dict[str, List[str]] = {}
    fuentes_candidatas_estado: List[FuenteVerificada] = []
    
    for f in fuentes_globales:
        # Generar clave estable para el estado
        if f.doi:
            clave = f"doi:{f.doi}"
        else:
            titulo_norm = _normalizar_titulo(f.titulo or "")
            clave = f"title:{hashlib.sha256(titulo_norm.encode()).hexdigest()[:12]}"
        
        # Registrar qué capítulos cubre esta fuente
        for cap in f.capitulos:
            fuentes_por_capitulo.setdefault(cap, []).append(clave)
        
        # Convertir a FuenteVerificada para el estado
        fv = FuenteVerificada(
            clave=clave,
            clave_origen=clave,
            doi=f.doi,
            titulo=f.titulo,
            autores=[{"family": a.get("family", ""), "given": a.get("given", "")} for a in (f.autores or [])],
            anio=f.anio,
            revista=f.revista,
            url=f.url,
            estado="no_verificado",
            nivel_lectura="resumen" if f.abstract else "metadatos",
            metodo_verificacion="doi_api" if f.doi else "url",
        )
        fuentes_candidatas_estado.append(fv)
    
    tope_alcanzado = api_calls_usadas.get("busqueda", 0) >= _leer_max_api_calls_busqueda()
    
    return {
        "fuentes_candidatas": [fc.model_dump() for fc in fuentes_candidatas_estado],
        "fuentes_por_capitulo": fuentes_por_capitulo,
        "api_calls_usadas": api_calls_usadas,
        "tope_alcanzado": tope_alcanzado,
        "capitulos_cobertura_baja": capitulos_cobertura_baja,
    }


# ─── Compatibilidad con tests existentes ───────────────────────────

# Mantener funciones antiguas para que no fallen tests que las importan
def _generar_consultas_llm(tema: str, capitulos: List[str], proyecto_id: str) -> List[Any]:
    """Wrapper de compatibilidad para tests antiguos."""
    from types import SimpleNamespace
    
    class ConsultaInvestigacion:
        def __init__(self, capitulo: str, consulta_es: str, consulta_en: str, consulta_libre: str):
            self.capitulo = capitulo
            self.consulta_es = consulta_es
            self.consulta_en = consulta_en
            self.consulta_libre = consulta_libre
    
    resultados = []
    for cap in capitulos:
        consultas = generar_consultas(cap, tema, ["es", "en"], 1, None, proyecto_id)
        # Distribuir en es, en, libre
        consulta_es = consultas[0] if len(consultas) > 0 else ""
        consulta_en = consultas[1] if len(consultas) > 1 else ""
        consulta_libre = consultas[2] if len(consultas) > 2 else (consultas[3] if len(consultas) > 3 else "")
        resultados.append(ConsultaInvestigacion(cap, consulta_es, consulta_en, consulta_libre))
    return resultados


def _buscar_en_fuentes(consulta: str, limite: int, proyecto_id: str, api_calls_usadas: Dict[str, int]) -> List[dict]:
    """Wrapper de compatibilidad para tests antiguos."""
    filtros = {}
    fuentes = buscar([consulta], filtros, proyecto_id, api_calls_usadas)
    # Convertir a dict simple
    return [
        {
            "doi": f.doi,
            "titulo": f.titulo,
            "autores": f.autores,
            "anio": f.anio,
            "revista": f.revista,
            "url": f.url,
            "abstract": f.abstract,
        }
        for f in fuentes
    ]


def _deduplicar_fuentes(fuentes: List[dict]) -> List[dict]:
    """Wrapper de compatibilidad para tests antiguos."""
    # Convertir a FuenteCandidataInterna
    internas = []
    for item in fuentes:
        fc = _dict_a_fuente_candidata(item, "test", "test")
        if fc:
            # Preservar _capitulo_origen si existe
            if "_capitulo_origen" in item:
                fc.capitulos = [item["_capitulo_origen"]]
            if "_consulta_origen" in item:
                fc.consultas_origen = [item["_consulta_origen"]]
            internas.append(fc)
    
    deduplicadas = deduplicar(internas)
    
    # Convertir de vuelta a dict
    return [
        {
            "doi": f.doi,
            "titulo": f.titulo,
            "autores": f.autores,
            "anio": f.anio,
            "revista": f.revista,
            "url": f.url,
            "abstract": f.abstract,
            "_apis": f.apis_count,
            "_capitulo_origen": f.capitulos[0] if f.capitulos else None,
            "_consulta_origen": f.consultas_origen[0] if f.consultas_origen else None,
        }
        for f in deduplicadas
    ]


def ejecutar_investigador(estado: EstadoMonografia) -> Dict[str, Any]:
    """Función principal de compatibilidad: llama al nodo_investigador."""
    return nodo_investigador(estado)


# ─── Funciones auxiliares para tests ───────────────────────────────

def _similitud_titulo(titulo1: str, titulo2: str) -> float:
    """Función de compatibilidad para tests."""
    from difflib import SequenceMatcher
    n1 = _normalizar_titulo(titulo1)
    n2 = _normalizar_titulo(titulo2)
    return SequenceMatcher(None, n1, n2).ratio()


def _leer_max_api_calls_busqueda_compat() -> int:
    return _leer_max_api_calls_busqueda()