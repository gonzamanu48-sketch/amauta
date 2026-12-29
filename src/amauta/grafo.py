import json
import logging
import re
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
from .privacidad.anonimizador import Anonimizador

logger = logging.getLogger(__name__)


# === REGLA DE ANONIMIZACIÓN ===
# Tras nodo "anonimizador", los nodos con LLM (storm_preescritura, investigador,
# verificador, redactor, critico, maquetador) SOLO reciben una copia saneada
# (tema/consigna anonimizados) o leen tema_anonimizado/consigna_anonimizada.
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


def _abrir_anonimizador(estado: EstadoMonografia) -> Anonimizador:
    anonimizador = Anonimizador(estado.proyecto_id)
    if estado.mapeo_presidio_path:
        ruta = Path(estado.mapeo_presidio_path)
        if ruta.exists():
            anonimizador.mapa_path = ruta
    if anonimizador.mapa_path.exists():
        anonimizador._cargar_mapa()
    return anonimizador


def _anonimizar_feedback(estado: EstadoMonografia, feedback: str) -> str:
    if not feedback:
        return feedback
    anonimizador = _abrir_anonimizador(estado)
    feedback_anon, _ = anonimizador.anonimizar(feedback)
    anonimizador._guardar_mapa()
    estado.mapeo_presidio_path = str(anonimizador.mapa_path)
    return feedback_anon


def _estado_para_llm(estado: EstadoMonografia) -> EstadoMonografia:
    tema_llm = estado.tema_anonimizado or estado.texto_anonimizado
    return estado.model_copy(update={
        "tema": tema_llm,
        "requisitos": estado.consigna_anonimizada,
        "archivos_adjuntos": [],
    })


def _normas_dir() -> Path:
    local = Path("normas")
    if local.exists():
        return local
    return Path(__file__).resolve().parents[2] / "normas"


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
    anonimizador = _abrir_anonimizador(estado)
    tema_anon, _ = anonimizador.anonimizar(estado.tema)
    consigna_anon, _ = anonimizador.anonimizar(estado.requisitos)
    if estado.feedback_requisitos:
        feedback_anon, _ = anonimizador.anonimizar(estado.feedback_requisitos)
        estado.feedback_requisitos = feedback_anon
    anonimizador._guardar_mapa()
    estado.tema_anonimizado = tema_anon
    estado.consigna_anonimizada = consigna_anon
    estado.texto_anonimizado = f"[ANONIMIZADO] {tema_anon}\n{consigna_anon}"
    estado.mapeo_presidio_path = str(anonimizador.mapa_path)
    return estado


def _nodo_normativo(estado: EstadoMonografia) -> EstadoMonografia:
    from .agentes.normativo import cargar_normativo
    cargar_normativo(estado.perfil, estado=estado, base_path=_normas_dir())
    return estado


def _nodo_storm_preescritura(estado: EstadoMonografia) -> EstadoMonografia:
    feedback = estado.feedback_esquema or ""
    if feedback:
        feedback = _anonimizar_feedback(estado, feedback)
        estado.feedback_esquema = ""
    resultado = ejecutar_storm(_estado_para_llm(estado))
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
    feedback = _anonimizar_feedback(estado, resultado.get("feedback", ""))
    if accion == "aprobar":
        estado.esquema_aprobado = True
        estado.feedback_esquema = feedback
        return Command(goto="investigador", update=estado)
    else:
        estado.esquema_aprobado = False
        estado.feedback_esquema = feedback
        return Command(goto="storm_preescritura", update=estado)


def _nodo_investigador(estado: EstadoMonografia) -> EstadoMonografia:
    from .state import FuenteVerificada
    resultado = ejecutar_investigador(_estado_para_llm(estado))
    estado.fuentes_candidatas = [
        f if isinstance(f, FuenteVerificada) else FuenteVerificada(**f)
        for f in resultado.get("fuentes_candidatas", [])
    ]
    estado.fuentes_por_capitulo = resultado.get("fuentes_por_capitulo", {})
    estado.api_calls_usadas = resultado.get("api_calls_usadas", estado.api_calls_usadas)
    estado.tope_api_alcanzado = resultado.get("tope_alcanzado", False)
    estado.capitulos_cobertura_baja = resultado.get("capitulos_cobertura_baja", [])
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
            "capitulos_cobertura_baja": estado.capitulos_cobertura_baja,
            "api_calls_usadas": estado.api_calls_usadas,
        }
    })
    accion = resultado.get("accion", "rechazar")
    feedback = _anonimizar_feedback(estado, resultado.get("feedback", "")[:500])
    if accion == "aprobar":
        estado.fuentes_aprobadas = True
        estado.feedback_fuentes = feedback
        return Command(goto="redactor", update=estado)
    else:
        estado.fuentes_aprobadas = False
        estado.feedback_fuentes = feedback
        return Command(goto="investigador", update=estado)


def _nodo_redactor(estado: EstadoMonografia) -> EstadoMonografia:
    """Nodo redactor: redacta las secciones del documento.
    Cuerpo primero (capítulos), luego introducción/conclusiones.
    Si hay feedback de crítico pendiente, reescribe esas secciones de verdad.
    """
    estado_llm = _estado_para_llm(estado)
    # Pasar feedback pendiente a la copia del LLM y limpiarlo en el estado original:
    # el redactor lo consume y el crítico vuelve a evaluar después.
    estado_llm.necesitan_reescritura = dict(estado.necesitan_reescritura or {})
    estado.necesitan_reescritura = {}
    
    resultado = nodo_redactor_real(estado_llm)
    if resultado.get("orden_secciones"):
        estado.orden_secciones = resultado["orden_secciones"]
    
    # Convertir a objetos con atributos
    from .state import SeccionRedactada
    estado.secciones = {k: SeccionRedactada(**v) for k, v in resultado["secciones"].items()}
    if resultado.get("correcciones"):
        estado.correcciones = {**estado.correcciones, **resultado["correcciones"]}
    return estado


def _nodo_critico(estado: EstadoMonografia) -> Command[Literal["redactor", "desanonimizar"]]:
    """Nodo crítico: evalúa secciones y pide reescritura con feedback si es necesario."""
    resultado = nodo_critico_real(_estado_para_llm(estado))
    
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
    
    # Decidir siguiente paso: reescribir de verdad con feedback o avanzar a desanonimización
    if estado.necesitan_reescritura:
        return Command(goto="redactor", update=estado)
    return Command(goto="desanonimizar", update=estado)


def _nodo_desanonimizar(estado: EstadoMonografia) -> EstadoMonografia:
    if not estado.secciones and not estado.esquema and not estado.orden_secciones:
        return estado
    anonimizador = _abrir_anonimizador(estado)
    if not anonimizador.mapa_path.exists():
        return estado
    for seccion in estado.secciones.values():
        if getattr(seccion, "contenido", ""):
            seccion.contenido = anonimizador.desanonimizar(seccion.contenido)
    if estado.esquema:
        estado.esquema = _desanonimizar_estructura(estado.esquema, anonimizador)
    if estado.orden_secciones:
        estado.orden_secciones = _desanonimizar_estructura(estado.orden_secciones, anonimizador)
    return estado


def _desanonimizar_estructura(valor, anonimizador: Anonimizador):
    if isinstance(valor, str):
        return anonimizador.desanonimizar(valor)
    if isinstance(valor, list):
        return [_desanonimizar_estructura(v, anonimizador) for v in valor]
    if isinstance(valor, dict):
        return {k: _desanonimizar_estructura(v, anonimizador) for k, v in valor.items()}
    return valor


def _raiz_repo() -> Path:
    return Path(__file__).resolve().parents[2]


def _nodo_maquetador(estado: EstadoMonografia) -> EstadoMonografia:
    from .render.qmd import construir_qmd, guardar_qmd
    from .render.caratula import generar_caratula
    from .render.maquetar import maquetar_completo
    from .fuentes.exportar import exportar_referencias

    estado.docx_path = ""
    estado.pdf_path = ""
    estado.bib_path = ""
    estado.ris_path = ""
    estado.informe_path = ""

    proyecto_dir = Path("proyectos") / estado.proyecto_id
    entrega_dir = proyecto_dir / "entrega"
    entrega_dir.mkdir(parents=True, exist_ok=True)

    marcador = re.compile(r"<[A-Z][A-Z0-9_]*_\d+>")
    for seccion in estado.secciones.values():
        if marcador.search(getattr(seccion, "contenido", "") or ""):
            raise RuntimeError(
                f"La sección {seccion.clave} aún contiene marcadores de anonimización"
            )

    requisitos_locales = {}
    requisitos_path = proyecto_dir / "requisitos.json"
    if requisitos_path.exists():
        requisitos_locales = json.loads(requisitos_path.read_text(encoding="utf-8"))

    perfil = estado.perfil_institucional or {}
    perfil_id = estado.perfil or "una-puno-base"

    csl_path, ris_path, bib_path, informe_no_verificadas = exportar_referencias(
        estado.fuentes, entrega_dir
    )
    informe_path = entrega_dir / "informe.md"
    if informe_no_verificadas.exists() and informe_no_verificadas != informe_path:
        informe_no_verificadas.replace(informe_path)

    qmd = construir_qmd(
        estado.model_dump(),
        perfil_id=perfil_id,
        recursos_dir=_raiz_repo(),
        bibliography_path=bib_path,
    )
    if marcador.search(qmd):
        raise RuntimeError("El QMD aún contiene marcadores de anonimización")
    qmd_path = proyecto_dir / "monografia.qmd"
    guardar_qmd(qmd, qmd_path)

    caratula_path = proyecto_dir / "caratula.docx"
    generar_caratula(
        estado.model_dump(),
        perfil,
        requisitos_locales,
        caratula_path,
    )

    resultado = maquetar_completo(
        qmd_path,
        caratula_path,
        entrega_dir,
    )

    if bib_path.exists():
        estado.bib_path = str(bib_path)
    if ris_path.exists():
        estado.ris_path = str(ris_path)
    if informe_path.exists():
        estado.informe_path = str(informe_path)

    docx_path = resultado.get("docx")
    if not docx_path or not Path(docx_path).exists():
        raise RuntimeError("No se generó el DOCX final")
    estado.docx_path = str(docx_path)

    pdf_path = resultado.get("pdf")
    if pdf_path and Path(pdf_path).exists():
        estado.pdf_path = str(pdf_path)

    logger.info(
        "Maquetación completada: DOCX=%s PDF=%s BIB=%s INFORME=%s",
        estado.docx_path,
        estado.pdf_path or "(no generado)",
        estado.bib_path or "(no generado)",
        estado.informe_path or "(no generado)",
    )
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