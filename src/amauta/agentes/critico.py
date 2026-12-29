"""Agente Crítico - Fase 5. Evaluación por criterios (código + LLM) + similitud."""
import json
from typing import Dict, List, Any, Optional
from pathlib import Path

from pydantic import BaseModel, Field

from ..llm.router import llamar as call_llm
from ..normas.ficha import FichaSeccion, Criterio
from ..state import EstadoMonografia, FuenteVerificada
from .citas import (
    contar_palabras, extraer_claves, validar_claves,
    analizar_similitud_seccion, analizar_citas_por_parrafo
)
from .secciones import armar_orden_secciones, specs_por_id


class EvaluacionCriterio(BaseModel):
    model_config = {"extra": "forbid"}
    criterio_id: str
    cumple: bool
    falla: str = ""
    regla: str = ""
    correccion: str = ""


class InformeCritico(BaseModel):
    model_config = {"extra": "forbid"}
    seccion_id: str
    capa_codigo: List[Dict[str, Any]] = Field(default_factory=list)
    capa_llm: List[EvaluacionCriterio] = Field(default_factory=list)
    resumen: str = ""
    aprobada: bool = False


def _cargar_config_redaccion() -> dict:
    ruta = Path("config/redaccion.yaml")
    if ruta.exists():
        import yaml
        with open(ruta, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {
        "shingle_palabras": 5,
        "umbral_similitud": 0.15,
    }


def _leer_prompt(ruta: str) -> str:
    with open(ruta, "r", encoding="utf-8") as f:
        return f.read()


def _formatear_criterios(criterios: List[Criterio]) -> str:
    lineas = []
    for i, c in enumerate(criterios, 1):
        lineas.append(
            f"{i}. {c.descripcion}\n"
            f"   Fuente: {c.fuente}\n"
            f"   Referencia: {c.referencia}"
        )
    return "\n\n".join(lineas) if lineas else "(sin criterios)"


def _formatear_fuentes_usadas(fuentes: List[FuenteVerificada], claves_usadas: List[str]) -> str:
    claves_set = set(claves_usadas)
    lineas = []
    for f in fuentes:
        if f.clave in claves_set:
            autores_str = ", ".join([
                f"{a.family}, {a.given[0]}." if a.given else (a.family or a.literal or "")
                for a in (f.autores or [])
            ]) or "Sin autor"
            anio = f.anio or "s.f."
            lineas.append(f"- {f.clave}: {f.titulo} ({autores_str}, {anio})")
    return "\n".join(lineas) if lineas else "(ninguna)"


# ─── Capa de código (sin LLM) ────────────────────────────────────────

def capa_codigo(
    texto: str,
    ficha: FichaSeccion,
    perfil: Dict[str, Any],
    claves_validas: set,
    fuentes_disponibles: List[FuenteVerificada]
) -> List[Dict[str, Any]]:
    """
    Evaluación automática: extensión, claves válidas, párrafos sin cita, similitud.
    Returns: lista de fallas con regla y corrección.
    """
    fallas = []
    config = _cargar_config_redaccion()
    
    # 1. Extensión en rango
    palabras = contar_palabras(texto)
    ext = ficha.extension
    if ext.unidad == "palabras":
        min_pal, max_pal = ext.min, ext.max
    else:
        # Aproximación: 1 página ≈ 300 palabras (APA 7, interlineado 2.0, Times New Roman 12)
        min_pal = ext.min * 300
        max_pal = ext.max * 300
    
    if palabras < min_pal:
        fallas.append({
            "tipo": "extension_corta",
            "cumple": False,
            "falla": f"Texto tiene {palabras} palabras; mínimo requerido: {min_pal}",
            "regla": f"Ficha {ficha.proposito[:30]}... - extensión {ext.min}-{ext.max} {ext.unidad}",
            "correccion": f"Expandir el texto al menos a {min_pal} palabras cubriendo todos los puntos del plan"
        })
    elif palabras > max_pal:
        fallas.append({
            "tipo": "extension_larga",
            "cumple": False,
            "falla": f"Texto tiene {palabras} palabras; máximo permitido: {max_pal}",
            "regla": f"Ficha {ficha.proposito[:30]}... - extensión {ext.min}-{ext.max} {ext.unidad}",
            "correccion": f"Reducir el texto a máximo {max_pal} palabras, eliminando redundancias"
        })
    else:
        fallas.append({
            "tipo": "extension",
            "cumple": True,
            "falla": "",
            "regla": f"Ficha - extensión {ext.min}-{ext.max} {ext.unidad}",
            "correccion": ""
        })
    
    # 2. Claves válidas
    invalidas = validar_claves(texto, claves_validas)
    if invalidas:
        fallas.append({
            "tipo": "claves_invalidas",
            "cumple": False,
            "falla": f"Claves no verificadas en el texto: {', '.join(sorted(invalidas))}",
            "regla": "Regla no negociable 1: Nunca inventar fuentes. Solo claves verificadas.",
            "correccion": f"Eliminar o reemplazar con claves válidas: {', '.join(sorted(claves_validas))}"
        })
    else:
        fallas.append({
            "tipo": "claves_validas",
            "cumple": True,
            "falla": "",
            "regla": "Regla no negociable 1",
            "correccion": ""
        })
    
    # 3. Párrafos sin cita
    analisis_parrafos = analizar_citas_por_parrafo(texto)
    parrafos_sin_cita = [p for p in analisis_parrafos if not p['tiene_cita']]
    if parrafos_sin_cita:
        fallas.append({
            "tipo": "parrafos_sin_cita",
            "cumple": False,
            "falla": f"{len(parrafos_sin_cita)} párrafo(s) sin cita de {len(analisis_parrafos)} totales",
            "regla": "APA 7, cap. 8: Toda afirmación que requiera respaldo debe tener cita",
            "correccion": "Agregar citas [@clave] a cada párrafo que haga afirmaciones verificables"
        })
    else:
        fallas.append({
            "tipo": "parrafos_con_cita",
            "cumple": True,
            "falla": "",
            "regla": "APA 7, cap. 8",
            "correccion": ""
        })
    
    # 4. Similitud alta con fuentes
    fuentes_para_similitud = [
        {"clave": f.clave, "resumen": f.titulo}  # Usamos título como proxy
        for f in fuentes_disponibles
        if f.clave in claves_validas
    ]
    similitudes = analizar_similitud_seccion(texto, fuentes_para_similitud)
    umbral = config.get("umbral_similitud", 0.15)
    alta_similitud = {k: v for k, v in similitudes.items() if v > umbral}
    
    if alta_similitud:
        detalles = "; ".join([f"{k}: {v:.0%}" for k, v in alta_similitud.items()])
        fallas.append({
            "tipo": "similitud_alta",
            "cumple": False,
            "falla": f"Similitud alta con resúmenes de fuentes: {detalles}",
            "regla": f"Config redaccion.yaml - umbral_similitud: {umbral}",
            "correccion": "Parafrasear en lugar de copiar estructura de frases de las fuentes"
        })
    else:
        fallas.append({
            "tipo": "similitud_ok",
            "cumple": True,
            "falla": "",
            "regla": f"Config redaccion.yaml - umbral_similitud: {umbral}",
            "correccion": ""
        })
    
    return fallas


# ─── Capa LLM (evalúa criterios de la ficha) ────────────────────────

def capa_llm(
    texto: str,
    ficha: FichaSeccion,
    tema: str,
    fuentes_usadas: List[FuenteVerificada],
    claves_usadas: List[str],
    proyecto_id: str
) -> List[EvaluacionCriterio]:
    """Evalúa cada criterio de la ficha con LLM. Una llamada."""
    
    if not ficha.criterios:
        return []
    
    prompt_template = _leer_prompt("src/amauta/agentes/prompts/critico_criterios.md")
    
    criterios_str = _formatear_criterios(ficha.criterios)
    fuentes_str = _formatear_fuentes_usadas(fuentes_usadas, claves_usadas)
    
    prompt = prompt_template.format(
        tema=tema,
        seccion_nombre=ficha.proposito[:50],
        seccion_id="seccion",
        proposito=ficha.proposito,
        debe_llevar="\n".join([f"- {x}" for x in ficha.debe_llevar]) or "(ninguno)",
        no_debe_llevar="\n".join([f"- {x}" for x in ficha.no_debe_llevar]) or "(ninguno)",
        extension_min=ficha.extension.min,
        extension_max=ficha.extension.max,
        extension_unidad=ficha.extension.unidad,
        errores_comunes="\n".join([f"- {x}" for x in ficha.errores_comunes]) or "(ninguno)",
        criterios=criterios_str,
        texto_seccion=texto,
        fuentes_usadas=fuentes_str,
    )
    
    respuesta = call_llm("critica", [{"role": "user", "content": prompt}], proyecto_id)
    
    try:
        data = json.loads(respuesta)
        evaluaciones = []
        for item in data:
            evaluaciones.append(EvaluacionCriterio(**item))
        return evaluaciones
    except Exception as e:
        # Si falla el parsing, devolver evaluaciones vacías con error
        return [
            EvaluacionCriterio(
                criterio_id=str(i),
                cumple=False,
                falla=f"Error parseando respuesta LLM: {e}",
                regla="Error interno",
                correccion="Revisar formato de respuesta del crítico"
            )
            for i in range(len(ficha.criterios))
        ]


# ─── Evaluación completa ─────────────────────────────────────────────

def evaluar(
    seccion_id: str,
    texto: str,
    ficha: FichaSeccion,
    perfil: Dict[str, Any],
    fuentes_disponibles: List[FuenteVerificada],
    claves_usadas: List[str],
    tema: str,
    proyecto_id: str
) -> InformeCritico:
    """Junta capa_codigo y capa_llm en un informe único."""
    
    claves_validas = {f.clave for f in fuentes_disponibles}
    
    # Capa código
    fallas_codigo = capa_codigo(texto, ficha, perfil, claves_validas, fuentes_disponibles)
    
    # Capa LLM
    evaluaciones_llm = capa_llm(texto, ficha, tema, fuentes_disponibles, claves_usadas, proyecto_id)
    
    # Determinar si aprueba: TODAS las fallas de código deben cumplir + TODOS criterios LLM deben cumplir
    codigo_ok = all(f["cumple"] for f in fallas_codigo)
    llm_ok = all(e.cumple for e in evaluaciones_llm)
    aprobada = codigo_ok and llm_ok
    
    # Resumen
    fallas_totales = sum(1 for f in fallas_codigo if not f["cumple"])
    fallas_totales += sum(1 for e in evaluaciones_llm if not e.cumple)
    
    if aprobada:
        resumen = "Sección aprobada: cumple extensión, citas válidas, párrafos con cita, similitud OK y todos los criterios de la ficha."
    else:
        resumen = f"Sección con {fallas_totales} falla(s). Requiere corrección antes de aprobar."
    
    return InformeCritico(
        seccion_id=seccion_id,
        capa_codigo=fallas_codigo,
        capa_llm=evaluaciones_llm,
        resumen=resumen,
        aprobada=aprobada,
    )


# ─── Nodo del grafo ──────────────────────────────────────────────────

def nodo_critico(estado: EstadoMonografia) -> Dict[str, Any]:
    """
    Nodo del grafo: evalúa cada sección redactada con el Crítico.
    Si hay fallas y vueltas < max_vueltas, devuelve feedback para reescritura.
    """
    proyecto_id = estado.proyecto_id
    tema = estado.tema
    fichas = estado.fichas_ap7
    perfil = estado.perfil_institucional
    secciones = estado.secciones
    fuentes_estado = estado.fuentes
    
    config = _cargar_config_redaccion()
    max_vueltas = config.get("max_vueltas", 2)
    
    specs = estado.orden_secciones or armar_orden_secciones(perfil, estado.esquema or {})
    specs_by_id = specs_por_id(specs)
    
    informes = {}
    necesitan_reescritura = {}
    vueltas_por_seccion = estado.correcciones or {}
    
    for seccion_id, seccion_data in secciones.items():
        if getattr(seccion_data, "aprobada", False):
            continue
        
        spec = specs_by_id.get(seccion_id)
        if spec:
            ficha_requerida = spec.get("ficha_requerida") or ""
            clave_capitulo = spec.get("clave_capitulo", seccion_id)
        else:
            # Especificación mínima para secciones sin esquema (pruebas unitarias / fallback)
            ficha_requerida = ""
            clave_capitulo = seccion_id
            for sec in perfil.get("secciones", []):
                if sec.get("nombre") == seccion_id:
                    ficha_requerida = sec.get("ficha_requerida") or ""
                    break
        
        if not ficha_requerida or ficha_requerida not in fichas:
            continue
        
        ficha = FichaSeccion(**fichas[ficha_requerida])
        texto = getattr(seccion_data, "contenido", "")
        claves_usadas = getattr(seccion_data, "citas", [])
        
        # Obtener fuentes disponibles para esta sección
        claves_capitulo = estado.fuentes_por_capitulo.get(clave_capitulo, [])
        fuentes_disponibles = []
        for clave in claves_capitulo:
            fv = fuentes_estado.get(clave)
            if not fv:
                continue
            estado_fv = fv.estado if hasattr(fv, "estado") else fv.get("estado")
            if estado_fv == "verificada":
                fuentes_disponibles.append(fv)
        
        # Evaluar
        informe = evaluar(
            seccion_id=seccion_id,
            texto=texto,
            ficha=ficha,
            perfil=perfil,
            fuentes_disponibles=fuentes_disponibles,
            claves_usadas=claves_usadas,
            tema=tema,
            proyecto_id=proyecto_id,
        )
        
        informes[seccion_id] = informe.model_dump()
        
        vueltas_actuales = vueltas_por_seccion.get(seccion_id, 0)
        
        if not informe.aprobada and vueltas_actuales < max_vueltas:
            # Generar feedback consolidado para reescritura
            feedback_partes = []
            for f in informe.capa_codigo:
                if not f["cumple"]:
                    feedback_partes.append(f"[CÓDIGO] {f['falla']} → {f['correccion']}")
            for e in informe.capa_llm:
                if not e.cumple:
                    feedback_partes.append(f"[CRITERIO {e.criterio_id}] {e.falla} (Regla: {e.regla}) → {e.correccion}")
            
            feedback = "\n\n".join(feedback_partes)
            necesitan_reescritura[seccion_id] = {
                "feedback": feedback,
                "vueltas_actuales": vueltas_actuales,
                "informe": informe.model_dump(),
            }
            
            # Incrementar contador de vueltas
            vueltas_por_seccion[seccion_id] = vueltas_actuales + 1
        elif not informe.aprobada:
            # Agotó vueltas: marcar con observaciones pendientes y forzar avance para evitar bucles
            seccion_obj = secciones[seccion_id]
            seccion_obj.evaluacion_critico = informe.resumen + " [OBSERVACIONES PENDIENTES: agotadas vueltas de corrección]"
            seccion_obj.aprobada = True
        else:
            # Aprobada
            seccion_obj = secciones[seccion_id]
            seccion_obj.evaluacion_critico = informe.resumen
            seccion_obj.aprobada = True
    
    return {
        "secciones": {k: v.model_dump() for k, v in secciones.items()},
        "informes_critico": informes,
        "necesitan_reescritura": necesitan_reescritura,
        "correcciones": vueltas_por_seccion,
    }


def nodo_redactor_critico_ciclo(estado: EstadoMonografia) -> Dict[str, Any]:
    """
    Nodo combinado que maneja el ciclo redactor -> critico -> reescritura.
    Se llama repetidamente hasta que todas las secciones aprueben o agoten vueltas.
    """
    # Primero, si hay secciones que necesitan reescritura, reescribirlas
    necesitan_reescritura = estado.__dict__.get("necesitan_reescritura", {})
    secciones = estado.secciones
    fichas = estado.fichas_ap7
    perfil = estado.perfil_institucional
    
    if necesitan_reescritura:
        from .redactor import redactar_seccion
        config = _cargar_config_redaccion()
        al_final_ids = config.get("al_final", ["resumen", "introduccion", "conclusiones"])
        
        for seccion_id, info in necesitan_reescritura.items():
            ficha_requerida = None
            for sec in perfil.get("secciones", []):
                if sec.get("nombre") == seccion_id:
                    ficha_requerida = sec.get("ficha_requerida")
                    break
            
            if ficha_requerida and ficha_requerida in fichas:
                ficha = FichaSeccion(**fichas[ficha_requerida])
                
                # Reconstruir resumenes_previos de secciones ya redactadas
                resumenes_previos = ""
                for sid, sdata in secciones.items():
                    if sid != seccion_id and sdata.get("contenido"):
                        resumenes_previos += f"\n\n--- {sid} ---\n{sdata['contenido'][:500]}"
                
                # Reescribir con feedback
                resultado = redactar_seccion(
                    seccion_id=seccion_id,
                    seccion_nombre=seccion_id,
                    ficha=ficha,
                    tema=estado.tema,
                    estado=estado,
                    proyecto_id=estado.proyecto_id,
                    resumenes_previos=resumenes_previos,
                    es_al_final=seccion_id in al_final_ids,
                )
                
                # Actualizar sección
                secciones[seccion_id]["contenido"] = resultado["texto"]
                secciones[seccion_id]["citas"] = resultado["claves_usadas"]
                secciones[seccion_id]["aprobada"] = False
        
        # Limpiar flag de reescritura
        return {
            "secciones": secciones,
            "necesitan_reescritura": {},
        }
    
    # Si no hay reescrituras pendientes, evaluar con crítico
    return nodo_critico(estado)