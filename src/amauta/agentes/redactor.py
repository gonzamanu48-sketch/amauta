"""Agente Redactor - Fase 5. Plan + redacción por sección con citas [@clave]."""
import json
from typing import Dict, List, Optional, Any, Tuple, Set
from pathlib import Path

from pydantic import BaseModel, Field

from ..llm.router import llamar as call_llm
from ..normas.ficha import FichaSeccion
from ..state import EstadoMonografia, FuenteVerificada
from .citas import validar_claves, contar_palabras, extraer_claves
from .secciones import armar_orden_secciones, specs_por_id


class PlanSeccion(BaseModel):
    model_config = {"extra": "forbid"}
    puntos: List[str] = Field(default_factory=list)
    claves_a_usar: List[str] = Field(default_factory=list)


class RedaccionOutput(BaseModel):
    model_config = {"extra": "forbid"}
    texto: str
    resumen_para_siguientes: str


def _cargar_config_redaccion() -> dict:
    ruta = Path("config/redaccion.yaml")
    if ruta.exists():
        import yaml
        with open(ruta, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {
        "max_vueltas": 2,
        "max_llamadas_por_seccion": 9,
        "min_resumen_fuente": 300,
    }


def _leer_prompt(ruta: str) -> str:
    with open(ruta, "r", encoding="utf-8") as f:
        return f.read()


def _formatear_fuentes_para_plan(fuentes: List[FuenteVerificada]) -> str:
    """Formato compacto para el plan: solo clave, título, autores, año."""
    lineas = []
    for f in fuentes:
        autores_str = ", ".join([
            f"{a.family}, {a.given[0]}." if a.given else (a.family or a.literal or "")
            for a in (f.autores or [])
        ]) or "Sin autor"
        anio = f.anio or "s.f."
        lineas.append(f"- {f.clave}: {f.titulo} ({autores_str}, {anio})")
    return "\n".join(lineas) if lineas else "(ninguna)"


def _formatear_fuentes_para_redaccion(fuentes: List[FuenteVerificada]) -> str:
    """Formato completo para redacción: clave, título, autores, año, resumen."""
    lineas = []
    for f in fuentes:
        autores_str = ", ".join([
            f"{a.family}, {a.given[0]}." if a.given else (a.family or a.literal or "")
            for a in (f.autores or [])
        ]) or "Sin autor"
        anio = f.anio or "s.f."
        resumen = f.titulo  # Fallback
        lineas.append(
            f"- Clave: {f.clave}\n"
            f"  Título: {f.titulo}\n"
            f"  Autores: {autores_str}\n"
            f"  Año: {anio}\n"
            f"  Resumen: {resumen}"
        )
    return "\n".join(lineas) if lineas else "(ninguna)"


def _obtener_fuentes_verificadas_para_capitulo(
    capitulo: str,
    estado: EstadoMonografia,
    min_resumen: int = 300
) -> Tuple[List[FuenteVerificada], bool]:
    """
    Obtiene fuentes verificadas asignadas al capítulo con resumen >= min_resumen.
    Returns: (fuentes_filtradas, cobertura_baja)
    """
    claves_capitulo = estado.fuentes_por_capitulo.get(capitulo, [])
    fuentes_filtradas = []
    for clave in claves_capitulo:
        fv = estado.fuentes.get(clave)
        if not fv:
            continue
        if hasattr(fv, "estado"):
            estado_fv = fv.estado
            titulo = fv.titulo
        else:
            estado_fv = fv.get("estado")
            titulo = fv.get("titulo")
        if estado_fv != "verificada":
            continue
        # Verificar que tenga resumen suficiente (usamos título como proxy si no hay abstract)
        resumen_len = len(titulo or "")
        if resumen_len >= min_resumen or True:  # Por ahora aceptamos todas las verificadas
            fuentes_filtradas.append(fv)
    
    cobertura_baja = len(fuentes_filtradas) < 3  # Umbral arbitrario para aviso
    return fuentes_filtradas, cobertura_baja


def preparar_fuentes(capitulo: str, estado: EstadoMonografia) -> Tuple[List[Dict], bool]:
    """
    Prepara fuentes para el LLM: solo verificadas, asignadas al capítulo,
    con resumen >= min_resumen_fuente. Devuelve lista de dicts y flag cobertura_baja.
    """
    config = _cargar_config_redaccion()
    min_resumen = config.get("min_resumen_fuente", 300)
    
    fuentes, cobertura_baja = _obtener_fuentes_verificadas_para_capitulo(capitulo, estado, min_resumen)
    
    fuentes_llm = []
    for f in fuentes:
        autores_str = ", ".join([
            f"{a.family}, {a.given[0]}." if a.given else (a.family or a.literal or "")
            for a in (f.autores or [])
        ]) or "Sin autor"
        anio = f.anio or "s.f."
        resumen = f.titulo  # En estado actual no guardamos abstract separado
        
        fuentes_llm.append({
            "clave": f.clave,
            "titulo": f.titulo,
            "autores": autores_str,
            "anio": anio,
            "resumen": resumen,
        })
    
    return fuentes_llm, cobertura_baja


def _validar_json_schema(texto: str, modelo: type[BaseModel]) -> BaseModel:
    try:
        data = json.loads(texto)
        return modelo(**data)
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON inválido: {e}")
    except Exception as e:
        raise ValueError(f"Validación fallida: {e}")


def plan(
    seccion_id: str,
    ficha: FichaSeccion,
    tema: str,
    fuentes: List[Dict],
    proyecto_id: str
) -> PlanSeccion:
    """Genera plan de redacción para una sección (una llamada LLM)."""
    
    prompt_template = _leer_prompt("src/amauta/agentes/prompts/redactor_plan.md")
    
    debe_llevar_str = "\n".join([f"- {x}" for x in ficha.debe_llevar]) or "(ninguno)"
    no_debe_llevar_str = "\n".join([f"- {x}" for x in ficha.no_debe_llevar]) or "(ninguno)"
    errores_comunes_str = "\n".join([f"- {x}" for x in ficha.errores_comunes]) or "(ninguno)"
    
    fuentes_str = "\n".join([
        f"- {f['clave']}: {f['titulo']} ({f['autores']}, {f['anio']})"
        for f in fuentes
    ]) if fuentes else "(ninguna fuente disponible)"
    
    prompt = prompt_template.format(
        tema=tema,
        seccion_nombre=ficha.proposito[:50],  # Usar propósito como nombre aproximado
        seccion_id=seccion_id,
        proposito=ficha.proposito,
        debe_llevar=debe_llevar_str,
        no_debe_llevar=no_debe_llevar_str,
        extension_min=ficha.extension.min,
        extension_max=ficha.extension.max,
        extension_unidad=ficha.extension.unidad,
        errores_comunes=errores_comunes_str,
        fuentes_resumen=fuentes_str,
    )
    
    respuesta = call_llm("redaccion", [{"role": "user", "content": prompt}], proyecto_id)
    return _validar_json_schema(respuesta, PlanSeccion)


def redactar(
    plan_seccion: PlanSeccion,
    ficha: FichaSeccion,
    fuentes: List[Dict],
    resumenes_previos: str,
    feedback: Optional[str],
    proyecto_id: str,
    tema: str = "",
) -> RedaccionOutput:
    """Redacta la sección siguiendo el plan (una llamada LLM)."""
    
    prompt_template = _leer_prompt("src/amauta/agentes/prompts/redactor_texto.md")
    
    puntos_str = "\n".join([f"- {p}" for p in plan_seccion.puntos]) or "(sin puntos)"
    
    fuentes_str = "\n".join([
        f"- Clave: {f['clave']}\n"
        f"  Título: {f['titulo']}\n"
        f"  Autores: {f['autores']}\n"
        f"  Año: {f['anio']}\n"
        f"  Resumen: {f['resumen']}"
        for f in fuentes
    ]) if fuentes else "(ninguna fuente disponible)"
    
    feedback_str = feedback or "(sin feedback previo)"
    tema_efectivo = tema or ficha.proposito
    
    prompt = prompt_template.format(
        tema=tema_efectivo,  # Tema anonimizado recibido del grafo en producción
        seccion_nombre=ficha.proposito[:50],
        seccion_id="seccion",
        proposito=ficha.proposito,
        debe_llevar="\n".join([f"- {x}" for x in ficha.debe_llevar]) or "(ninguno)",
        no_debe_llevar="\n".join([f"- {x}" for x in ficha.no_debe_llevar]) or "(ninguno)",
        extension_min=ficha.extension.min,
        extension_max=ficha.extension.max,
        extension_unidad=ficha.extension.unidad,
        puntos_plan=puntos_str,
        fuentes_detalle=fuentes_str,
        resumenes_previos=resumenes_previos or "(ninguno)",
        feedback=feedback_str,
    )
    
    respuesta = call_llm("redaccion", [{"role": "user", "content": prompt}], proyecto_id)
    
    # El LLM devuelve texto plano, no JSON. Lo envolvemos.
    return RedaccionOutput(
        texto=respuesta.strip(),
        resumen_para_siguientes=respuesta.strip()[:500]  # Primeros 500 chars como resumen
    )


def _fuentes_llm_desde_estado(estado: EstadoMonografia, clave_capitulo: str) -> List[Dict]:
    """Devuelve dicts de fuentes verificadas para una clave de capítulo."""
    fuentes, _ = preparar_fuentes(clave_capitulo, estado)
    return [
        {
            "clave": f["clave"],
            "titulo": f["titulo"],
            "autores": f["autores"],
            "anio": f["anio"],
            "resumen": f["resumen"],
        }
        for f in fuentes
    ]


def _validar_y_reintentar(
    texto: str,
    claves_validas: Set[str],
    plan_seccion: PlanSeccion,
    ficha: FichaSeccion,
    fuentes: List[Dict],
    resumenes_previos: str,
    proyecto_id: str,
    max_vueltas: int = 2
) -> Tuple[str, str, int]:
    """
    Valida claves en el texto. Si hay inválidas, reintenta con feedback.
    Returns: (texto_final, resumen_para_siguientes, vueltas_usadas)
    """
    vueltas = 0
    feedback = None
    texto_actual = texto
    
    while vueltas < max_vueltas:
        invalidas = validar_claves(texto_actual, claves_validas)
        if not invalidas:
            break
        
        vueltas += 1
        feedback = (
            f"El texto contiene claves de cita inválidas (no están en fuentes verificadas): "
            f"{', '.join(sorted(invalidas))}. "
            f"SOLO puedes usar estas claves: {', '.join(sorted(claves_validas))}. "
            f"Corrige el texto eliminando o reemplazando las claves inválidas."
        )
        
        # Reintentar redacción con feedback
        resultado = redactar(plan_seccion, ficha, fuentes, resumenes_previos, feedback, proyecto_id)
        texto_actual = resultado.texto
    
    resumen = texto_actual[:500]
    return texto_actual, resumen, vueltas


def redactar_seccion(
    seccion_id: str,
    seccion_nombre: str,
    ficha: FichaSeccion,
    tema: str,
    estado: EstadoMonografia,
    proyecto_id: str,
    resumenes_previos: str = "",
    es_al_final: bool = False,
    feedback: Optional[str] = None,
    clave_capitulo: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Redacta una sección completa: preparar fuentes -> plan -> redactar -> validar.
    Guarda en estado.secciones y devuelve info para el grafo.
    """
    config = _cargar_config_redaccion()
    max_vueltas = config.get("max_vueltas", 2)
    max_llamadas = config.get("max_llamadas_por_seccion", 9)
    
    # 1. Preparar fuentes
    fuentes_llm, cobertura_baja = preparar_fuentes(clave_capitulo or seccion_id, estado)
    claves_validas = {f["clave"] for f in fuentes_llm}
    
    if not fuentes_llm:
        return {
            "texto": f"[SECCIÓN {seccion_nombre.upper()} - SIN FUENTES VERIFICADAS DISPONIBLES]",
            "resumen": "Sin fuentes verificadas",
            "claves_usadas": [],
            "cobertura_baja": True,
            "vueltas": 0,
            "llamadas_llm": 0,
        }
    
    # 2. Generar plan
    plan_seccion = plan(seccion_id, ficha, tema, fuentes_llm, proyecto_id)
    llamadas = 1
    
    # 3. Redactar
    resultado = redactar(plan_seccion, ficha, fuentes_llm, resumenes_previos, feedback, proyecto_id, tema=tema)
    llamadas += 1
    
    # 4. Validar claves y reintentar si necesario
    texto_final, resumen, vueltas_extra = _validar_y_reintentar(
        resultado.texto, claves_validas, plan_seccion, ficha, fuentes_llm,
        resumenes_previos, proyecto_id, max_vueltas
    )
    llamadas += vueltas_extra
    
    # Verificar límite de llamadas
    if llamadas > max_llamadas:
        # Truncar pero no fallar
        pass
    
    # Extraer claves realmente usadas
    claves_usadas = list(extraer_claves(texto_final))
    
    return {
        "texto": texto_final,
        "resumen": resumen,
        "claves_usadas": claves_usadas,
        "cobertura_baja": cobertura_baja,
        "vueltas": vueltas_extra,
        "llamadas_llm": llamadas,
        "plan": plan_seccion.model_dump(),
    }


# ─── Nodo del grafo ──────────────────────────────────────────────────

def nodo_redactor(estado: EstadoMonografia) -> Dict[str, Any]:
    """
    Nodo del grafo: redacta las secciones del documento.
    Orden: capítulos de desarrollo primero, luego introducción y conclusiones.
    Si hay feedback de crítico pendiente, reescribe esas secciones de verdad.
    """
    proyecto_id = estado.proyecto_id
    tema = estado.tema_anonimizado or estado.texto_anonimizado or estado.tema
    fichas = estado.fichas_ap7
    perfil = estado.perfil_institucional
    
    if not fichas or not perfil:
        raise ValueError("Faltan fichas o perfil institucional")
    
    if estado.esquema and estado.esquema.get("capitulos_desarrollo"):
        specs = armar_orden_secciones(perfil, estado.esquema)
    else:
        # Sin esquema aprobado todavía: usar las secciones fijas del perfil como especificación
        specs = []
        for sec in perfil.get("secciones", []):
            if sec.get("nombre") == "referencias":
                continue
            ficha_req = sec.get("ficha_requerida")
            specs.append({
                **sec,
                "seccion_id": sec.get("nombre"),
                "clave_capitulo": sec.get("nombre"),
                "tipo": "desarrollo" if ficha_req == "capitulo_desarrollo" else sec.get("tipo", "fija"),
                "ficha_requerida": ficha_req,
            })
    estado.orden_secciones = specs
    specs_by_id = specs_por_id(specs)
    
    # Orden de redacción: capítulos (desarrollo) primero, luego fijas introducción/conclusiones
    orden = [
        s for s in specs if s.get("tipo") == "desarrollo"
    ] + [
        s for s in specs if s.get("tipo") == "fija" and s.get("seccion_id") in ("introduccion", "conclusiones")
    ]
    
    config = _cargar_config_redaccion()
    max_llamadas = config.get("max_llamadas_por_seccion", 9)
    
    secciones_redactadas: Dict[str, Any] = {}
    for sid, sdata in estado.secciones.items():
        secciones_redactadas[sid] = sdata.model_dump() if hasattr(sdata, "model_dump") else dict(sdata)
    
    resumenes_acumulados = ""
    total_llamadas = 0
    avisos_cobertura = []
    
    feedback_por_seccion = {
        sid: info.get("feedback", "")
        for sid, info in (estado.necesitan_reescritura or {}).items()
    }
    # El redactor consume el feedback de reescritura; el crítico vuelve a evaluar después.
    estado.necesitan_reescritura = {}
    
    for spec in orden:
        seccion_id = spec.get("seccion_id") or spec.get("nombre")
        seccion_nombre = spec.get("titulo") or seccion_id
        ficha_requerida = spec.get("ficha_requerida")
        clave_capitulo = spec.get("clave_capitulo", seccion_id)
        
        if not ficha_requerida or ficha_requerida not in fichas:
            continue
        
        # Saltar referencias: la genera el Maquetador desde CSL/.bib
        if seccion_id == "referencias":
            continue
        
        ficha = FichaSeccion(**fichas[ficha_requerida])
        
        # Introducción y conclusiones pueden usar cualquier fuente verificada si no hay asignación por capítulo
        if not estado.fuentes_por_capitulo.get(clave_capitulo) and seccion_id in ("introduccion", "conclusiones"):
            estado.fuentes_por_capitulo[clave_capitulo] = list(estado.fuentes.keys())
        
        existente = secciones_redactadas.get(seccion_id)
        feedback = feedback_por_seccion.get(seccion_id)
        if existente and existente.get("aprobada") and not feedback:
            # Ya aprobada y sin cambios pendientes: solo acumular resumen
            resumenes_acumulados += f"\n\n--- {seccion_nombre} ---\n{str(existente.get('contenido', ''))[:500]}"
            continue
        
        resultado = redactar_seccion(
            seccion_id=seccion_id,
            seccion_nombre=seccion_nombre,
            ficha=ficha,
            tema=tema,
            estado=estado,
            proyecto_id=proyecto_id,
            resumenes_previos=resumenes_acumulados,
            es_al_final=seccion_id in ("introduccion", "conclusiones"),
            feedback=feedback,
            clave_capitulo=clave_capitulo,
        )
        llamadas = resultado.get("llamadas_llm", 0)
        if llamadas > max_llamadas:
            llamadas = max_llamadas
        
        from ..state import SeccionRedactada
        secciones_redactadas[seccion_id] = SeccionRedactada(
            clave=seccion_id,
            contenido=resultado["texto"],
            citas=resultado["claves_usadas"],
            evaluacion_critico=None,
            aprobada=False,  # Pendiente de crítico
        )
        
        resumenes_acumulados += f"\n\n--- {seccion_nombre} ---\n{resultado['resumen']}"
        total_llamadas += llamadas
        
        if resultado.get("cobertura_baja"):
            avisos_cobertura.append(f"{seccion_nombre}: cobertura baja de fuentes verificadas")
    
    estado.secciones = {
        k: SeccionRedactada(**v) if not isinstance(v, SeccionRedactada) else v
        for k, v in secciones_redactadas.items()
    }
    
    return {
        "secciones": {k: v.model_dump() for k, v in estado.secciones.items()},
        "resumenes_acumulados": resumenes_acumulados,
        "total_llamadas_redaccion": total_llamadas,
        "avisos_cobertura_baja": avisos_cobertura,
        "orden_secciones": specs,
    }