from pathlib import Path
from typing import Literal
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import interrupt, Command

from .state import EstadoMonografia
from .agentes.storm import ejecutar_storm
from .agentes.investigador import ejecutar_investigador
from .agentes.verificador import verificar_fuentes
from .agentes.redactor import nodo_redactor as nodo_redactor_real
from .agentes.critico import nodo_critico as nodo_critico_real, nodo_redactor_critico_ciclo


# === REGLA DE ANONIMIZACIÓN ===
# Tras nodo "anonimizador", los nodos con LLM (storm_preescritura, investigador,
# verificador, redactor, critico, maquetador) SOLO leen estado.texto_anonimizado.
# NUNCA leen: tema, requisitos, archivos_adjuntos, ni datos personales.
# Código antes de cada interrupt() debe ser IDEMPOTENTE (re-entrable sin efectos secundarios).

NODOS = [
    "requisitos",
    "aprobar_requisitos",
    "anonimizador",
    "normativo",
    "storm_preescritura",
    "aprobar_esquema",
    "investigador",
    "verificador",
    "aprobar_fuentes",
    "redactor",
    "critico",
    "desanonimizar",
    "maquetador",
    "entrega",
]


def _nodo_vacio(estado: EstadoMonografia) -> EstadoMonografia:
    return estado


def _nodo_requisitos(estado: EstadoMonografia) -> EstadoMonografia:
    return estado


def _nodo_aprobar_requisitos(estado: EstadoMonografia) -> Command[Literal["anonimizador", "requisitos"]]:
    resultado = interrupt({
        "pregunta": "¿Aprueba los requisitos?",
        "estado_actual": {
            "tema": estado.tema,
            "requisitos": estado.requisitos,
        }
    })
    accion = resultado.get("accion", "rechazar")
    feedback = resultado.get("feedback", "")
    if accion == "aprobar":
        estado.requisitos_aprobados = True
        estado.feedback_requisitos = feedback
        return Command(goto="anonimizador", update=estado)
    else:
        estado.requisitos_aprobados = False
        estado.feedback_requisitos = feedback
        return Command(goto="requisitos", update=estado)


def _nodo_anonimizador(estado: EstadoMonografia) -> EstadoMonografia:
    estado.texto_anonimizado = f"[ANONIMIZADO] {estado.requisitos}"
    estado.mapeo_presidio_path = f"proyectos/{estado.proyecto_id}/mapeo.json"
    return estado


def _nodo_normativo(estado: EstadoMonografia) -> EstadoMonografia:
    estado.fichas_ap7 = {"introduccion": {}, "marco_teorico": {}, "metodologia": {}, "resultados": {}, "conclusiones": {}}
    estado.perfil_institucional = {"universidad": estado.universidad, "perfil": estado.perfil}
    return estado


def _nodo_storm_preescritura(estado: EstadoMonografia) -> EstadoMonografia:
    feedback = estado.feedback_esquema or ""
    if feedback:
        estado.feedback_esquema = ""
    resultado = ejecutar_storm(estado)
    if feedback:
        for cap in resultado["esquema"]["capitulos_desarrollo"]:
            cap["pregunta_clave"] += f" (feedback: {feedback[:100]})"
    estado.esquema = {
        "perspectivas": resultado["perspectivas"],
        "preguntas": resultado["preguntas"],
        "capitulos_desarrollo": resultado["esquema"]["capitulos_desarrollo"],
        "secciones": ["introduccion"] + [c["titulo"] for c in resultado["esquema"]["capitulos_desarrollo"]] + ["conclusiones", "referencias"],
    }
    return estado


def _nodo_aprobar_esquema(estado: EstadoMonografia) -> Command[Literal["investigador", "storm_preescritura"]]:
    resultado = interrupt({
        "pregunta": "¿Aprueba el esquema?",
        "estado_actual": {"esquema": estado.esquema}
    })
    accion = resultado.get("accion", "rechazar")
    feedback = resultado.get("feedback", "")
    if accion == "aprobar":
        estado.esquema_aprobado = True
        estado.feedback_esquema = feedback
        return Command(goto="investigador", update=estado)
    else:
        estado.esquema_aprobado = False
        estado.feedback_esquema = feedback
        return Command(goto="storm_preescritura", update=estado)


def _nodo_investigador(estado: EstadoMonografia) -> EstadoMonografia:
    resultado = ejecutar_investigador(estado)
    estado.fuentes_candidatas = resultado["fuentes_candidatas"]
    estado.fuentes_por_capitulo = resultado["fuentes_por_capitulo"]
    estado.tope_api_alcanzado = resultado.get("tope_alcanzado", False)
    return estado


def _nodo_verificador(estado: EstadoMonografia) -> EstadoMonografia:
    from .agentes.verificador import verificar_fuentes
    resultado = verificar_fuentes(estado)
    estado.fuentes = resultado["fuentes"]
    estado.no_verificadas = resultado.get("no_verificadas", [])
    return estado


def _nodo_aprobar_fuentes(estado: EstadoMonografia) -> Command[Literal["redactor", "investigador"]]:
    verificadas = [v for v in estado.fuentes.values() if getattr(v, "estado", None) == "verificada"]
    min_fuentes = estado.perfil_institucional.get("min_fuentes", 6)
    aviso_extra = ""
    if len(verificadas) < min_fuentes:
        aviso_extra = f"\n\n⚠ ADVERTENCIA: Solo {len(verificadas)} fuentes verificadas de {min_fuentes} mínimas requeridas. El trabajo NO se completará con fuentes dudosas. Puede rechazar para buscar más o aprobar asumiendo la limitación."
    
    # Info de topes alcanzados
    busqueda_alcanzada = getattr(estado, "tope_api_alcanzado", False)
    tope_busqueda = 60
    tope_verificacion = 60
    tope_info = f"\n\n📊 Topes API: búsqueda {estado.api_calls_usadas.get('busqueda', 0)}/{tope_busqueda} ({'ALCANZADO' if busqueda_alcanzada else 'OK'}) | verificación {estado.api_calls_usadas.get('verificacion', 0)}/{tope_verificacion}"
    
    resultado = interrupt({
        "pregunta": "¿Aprueba las fuentes?",
        "estado_actual": {
            "fuentes_verificadas": {k: v for k, v in estado.fuentes.items() if getattr(v, "estado", None) == "verificada"},
            "fuentes_no_verificadas": {k: v for k, v in estado.fuentes.items() if getattr(v, "estado", None) == "no_verificado"},
            "total_verificadas": len(verificadas),
            "min_fuentes_perfil": min_fuentes,
        }
    })
    accion = resultado.get("accion", "rechazar")
    feedback = resultado.get("feedback", "")[:500]
    if accion == "aprobar":
        estado.fuentes_aprobadas = True
        estado.feedback_fuentes = feedback
        return Command(goto="redactor", update=estado)
    else:
        estado.fuentes_aprobadas = False
        estado.feedback_fuentes = feedback
        return Command(goto="investigador", update=estado)


def _nodo_redactor(estado: EstadoMonografia) -> EstadoMonografia:
    """Nodo redactor: redacta todas las secciones de una vez (cuerpo primero, luego al_final)."""
    if not estado.secciones:
        resultado = nodo_redactor_real(estado)
        estado.secciones = {k: type('obj', (object,), v)() for k, v in resultado["secciones"].items()}
        # Convertir a objetos con atributos
        from .state import SeccionRedactada
        estado.secciones = {k: SeccionRedactada(**v) for k, v in resultado["secciones"].items()}
        estado.correcciones = {k: 0 for k in estado.secciones.keys()}
    return estado


def _nodo_critico(estado: EstadoMonografia) -> Command[Literal["redactor", "desanonimizar"]]:
    """Nodo crítico: evalúa secciones y maneja ciclo de reescritura."""
    # Verificar si hay secciones pendientes de reescritura
    necesita_reescritura = getattr(estado, 'necesitan_reescritura', {})
    
    if necesita_reescritura:
        # Hay feedback del crítico, volver a redactor para reescribir
        return Command(goto="redactor", update=estado)
    
    # Si no hay reescrituras pendientes, evaluar con crítico
    resultado = nodo_critico_real(estado)
    
    # Actualizar estado con resultados
    if "secciones" in resultado:
        from .state import SeccionRedactada
        estado.secciones = {k: SeccionRedactada(**v) for k, v in resultado["secciones"].items()}
    if "informes_critico" in resultado:
        estado.informes_critico = resultado["informes_critico"]
    if "necesitan_reescritura" in resultado:
        estado.necesitan_reescritura = resultado["necesitan_reescritura"]
    if "correcciones" in resultado:
        estado.correcciones = resultado["correcciones"]
    
    # Decidir siguiente paso
    if resultado.get("necesitan_reescritura"):
        return Command(goto="redactor", update=estado)
    else:
        return Command(goto="desanonimizar", update=estado)


def _nodo_desanonimizar(estado: EstadoMonografia) -> EstadoMonografia:
    return estado


def _nodo_maquetador(estado: EstadoMonografia) -> EstadoMonografia:
    estado.docx_path = f"proyectos/{estado.proyecto_id}/monografia.docx"
    estado.pdf_path = f"proyectos/{estado.proyecto_id}/monografia.pdf"
    estado.bib_path = f"proyectos/{estado.proyecto_id}/referencias.bib"
    estado.ris_path = f"proyectos/{estado.proyecto_id}/referencias.ris"
    estado.informe_path = f"proyectos/{estado.proyecto_id}/informe.md"
    return estado


def _nodo_entrega(estado: EstadoMonografia) -> EstadoMonografia:
    return estado


def construir_grafo(proyecto_id: str):
    """Crea y compila el grafo con checkpoint SQLite en proyectos/<id>/checkpoints.sqlite"""
    proyecto_dir = Path(f"proyectos/{proyecto_id}")
    proyecto_dir.mkdir(parents=True, exist_ok=True)
    
    import sqlite3
    conn = sqlite3.connect(str(proyecto_dir / "checkpoints.sqlite"), check_same_thread=False)
    checkpointer = SqliteSaver(conn)
    graph = StateGraph(EstadoMonografia)
    
    graph.add_node("requisitos", _nodo_requisitos)
    graph.add_node("aprobar_requisitos", _nodo_aprobar_requisitos)
    graph.add_node("anonimizador", _nodo_anonimizador)
    graph.add_node("normativo", _nodo_normativo)
    graph.add_node("storm_preescritura", _nodo_storm_preescritura)
    graph.add_node("aprobar_esquema", _nodo_aprobar_esquema)
    graph.add_node("investigador", _nodo_investigador)
    graph.add_node("verificador", _nodo_verificador)
    graph.add_node("aprobar_fuentes", _nodo_aprobar_fuentes)
    graph.add_node("redactor", _nodo_redactor)
    graph.add_node("critico", _nodo_critico)
    graph.add_node("desanonimizar", _nodo_desanonimizar)
    graph.add_node("maquetador", _nodo_maquetador)
    graph.add_node("entrega", _nodo_entrega)
    
    graph.add_edge("requisitos", "aprobar_requisitos")
    graph.add_edge("anonimizador", "normativo")
    graph.add_edge("normativo", "storm_preescritura")
    graph.add_edge("storm_preescritura", "aprobar_esquema")
    graph.add_edge("investigador", "verificador")
    graph.add_edge("verificador", "aprobar_fuentes")
    graph.add_edge("redactor", "critico")
    graph.add_edge("desanonimizar", "maquetador")
    graph.add_edge("maquetador", "entrega")
    graph.add_edge("entrega", END)
    
    graph.set_entry_point("requisitos")
    
    compiled = graph.compile(checkpointer=checkpointer)
    return compiled, conn


def cerrar(conn):
    """Cierra la conexión SQLite del checkpoint."""
    if conn:
        conn.close()