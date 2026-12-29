"""Punto de entrada CLI: `uv run python -m amauta`"""
import sys
import json
import logging
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from .grafo import construir_grafo, cerrar
from .state import EstadoMonografia

app = typer.Typer(
    name="amauta",
    help="Amauta - Generador de monografías universitarias APA 7",
    add_completion=False,
)
console = Console()

# Configurar logging
logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)


def _cargar_estado(proyecto_id: str) -> EstadoMonografia:
    """Carga el estado desde el checkpoint más reciente."""
    from langgraph.checkpoint.sqlite import SqliteSaver
    import sqlite3
    
    proyecto_dir = Path(f"proyectos/{proyecto_id}")
    conn = sqlite3.connect(str(proyecto_dir / "checkpoints.sqlite"), check_same_thread=False)
    checkpointer = SqliteSaver(conn)
    
    # Obtener el último checkpoint
    grafos, _ = construir_grafo(proyecto_id)
    config = {"configurable": {"thread_id": proyecto_id}}
    
    # Obtener estado más reciente
    estado_dict = grafos.get_state(config).values
    if not estado_dict:
        raise ValueError(f"No hay estado guardado para proyecto {proyecto_id}")
    
    estado = EstadoMonografia(**estado_dict)
    cerrar(conn)
    return estado


def _preguntar(prompt: str) -> str:
    return console.input(prompt, markup=False)


def _confirmar(prompt: str) -> bool:
    if "si/no" not in prompt.lower():
        prompt = f"{prompt.rstrip()} (si/no): "
    while True:
        respuesta = _preguntar(prompt).strip().lower()
        if respuesta in {"si", "sí", "s", "y", "yes"}:
            return True
        if respuesta in {"no", "n"}:
            return False
        console.print("Responda si o no.")


def _estado_desde_grafo(grafo, config: dict) -> Optional[EstadoMonografia]:
    valores = grafo.get_state(config).values
    if not valores:
        return None
    return EstadoMonografia(**valores)


def _mostrar_resumen_requisitos(estado: EstadoMonografia):
    """Muestra resumen de requisitos para aprobación."""
    table = Table(title="📋 Requisitos de la Monografía")
    table.add_column("Campo", style="cyan")
    table.add_column("Valor", style="white")
    
    table.add_row("Tema", estado.tema)
    table.add_row("Universidad", estado.universidad)
    table.add_row("Perfil", estado.perfil)
    table.add_row("Permite IA", estado.permite_ia)
    table.add_row("Requisitos", estado.requisitos[:100] + "..." if len(estado.requisitos) > 100 else estado.requisitos)
    
    console.print(table)


def _mostrar_resumen_esquema(estado: EstadoMonografia):
    """Muestra resumen del esquema para aprobación."""
    table = Table(title="📐 Esquema Aprobado")
    table.add_column("Sección", style="cyan")
    table.add_column("Detalle", style="white")
    
    esquema = estado.esquema
    if "capitulos_desarrollo" in esquema:
        for i, cap in enumerate(esquema["capitulos_desarrollo"], 1):
            table.add_row(f"Capítulo {i}", cap["titulo"])
            for sub in cap.get("subpuntos", []):
                table.add_row("  └─", sub)
    
    console.print(table)


def _mostrar_resumen_fuentes(estado: EstadoMonografia):
    """Muestra resumen de fuentes para aprobación."""
    table = Table(title="📚 Fuentes Encontradas")
    table.add_column("Clave", style="cyan")
    table.add_column("Título", style="white")
    table.add_column("Autores", style="yellow")
    table.add_column("Año", style="green")
    table.add_column("Estado", style="magenta")
    
    for clave, fuente in estado.fuentes.items():
        autores = ", ".join([f"{a.family}, {a.given[0]}." for a in (fuente.autores or [])]) if fuente.autores else "—"
        table.add_row(
            clave[:20],
            (fuente.titulo or "—")[:50],
            autores[:40],
            str(fuente.anio or "—"),
            "✅ Verificada" if fuente.estado == "verificada" else "❌ No verificada"
        )
    
    console.print(table)
    
    # Mostrar NO VERIFICADAS
    if estado.no_verificadas:
        table_nv = Table(title="⚠️ Fuentes NO Verificadas")
        table_nv.add_column("Clave", style="cyan")
        table_nv.add_column("Título", style="white")
        table_nv.add_column("Motivo", style="red")
        for nv in estado.no_verificadas:
            table_nv.add_row(nv.get("clave", "—")[:20], nv.get("titulo", "—")[:50], nv.get("motivo", "—")[:50])
        console.print(table_nv)
    
    # Cobertura baja
    if hasattr(estado, "capitulos_cobertura_baja") and estado.capitulos_cobertura_baja:
        console.print(Panel(
            f"⚠️ Capítulos con cobertura baja: {', '.join(estado.capitulos_cobertura_baja)}",
            title="⚠️ Cobertura Baja",
            border_style="yellow"
        ))


@app.command()
def nueva(
    proyecto_id: Optional[str] = typer.Option(None, "--id", "-i", help="ID del proyecto (auto si no se da)"),
):
    """Crea un proyecto nuevo y lanza la entrevista de Requisitos."""
    from .agentes.requisitos import entrevistar, generar_proyecto_id

    if proyecto_id is None:
        proyecto_id = generar_proyecto_id()

    console.print(Panel(f"🆕 Nuevo proyecto: [bold]{proyecto_id}[/bold]", border_style="green"))
    console.print("\n📝 Entrevista de requisitos\n")

    try:
        requisitos_dict = entrevistar(_preguntar, _confirmar, proyecto_id=proyecto_id)
    except KeyboardInterrupt:
        console.print("\n[yellow]Entrevista cancelada por el usuario[/yellow]")
        raise typer.Exit(1)
    except Exception as e:
        console.print(f"[red]Error en entrevista: {e}[/red]")
        raise typer.Exit(1)

    estado = EstadoMonografia(
        proyecto_id=proyecto_id,
        tema=requisitos_dict["tema"],
        universidad=requisitos_dict["universidad"],
        perfil=requisitos_dict["perfil_nombre"],
        requisitos=requisitos_dict["requisitos_texto"],
        permite_ia=requisitos_dict.get("permite_ia", "desconocido"),
        ia_decision=requisitos_dict.get("ia_decision"),
    )

    grafo, conn = construir_grafo(proyecto_id)
    config = {"configurable": {"thread_id": proyecto_id}}
    try:
        grafo.invoke(estado.model_dump(), config=config)
        estado_actual = _estado_desde_grafo(grafo, config) or estado
    except Exception as e:
        console.print(f"[red]Error al iniciar el grafo: {e}[/red]")
        raise typer.Exit(1)
    finally:
        cerrar(conn)

    console.print("\n" + "=" * 50)
    _mostrar_resumen_requisitos(estado_actual)
    console.print(
        f"\n⏸ Pausa 1: requisitos pendientes. "
        f"Ejecute 'uv run python -m amauta continuar {proyecto_id}' para revisar y aprobar."
    )


@app.command()
def continuar(
    proyecto_id: str = typer.Argument(..., help="ID del proyecto a continuar"),
):
    """Retoma el proyecto desde el último checkpoint y pide aprobación."""
    from langgraph.types import Command

    console.print(Panel(f"▶️ Continuando proyecto: [bold]{proyecto_id}[/bold]", border_style="blue"))

    grafo, conn = construir_grafo(proyecto_id)
    config = {"configurable": {"thread_id": proyecto_id}}
    try:
        estado = _estado_desde_grafo(grafo, config)
        if estado is None:
            console.print("[red]No hay estado guardado para este proyecto[/red]")
            raise typer.Exit(1)

        if estado.requisitos_aprobados and estado.esquema_aprobado and estado.fuentes_aprobadas:
            console.print("[green]✅ Proyecto completado. Ejecute 'amauta estado' para ver detalles.[/green]")
            return

        if not estado.requisitos_aprobados:
            console.print("📍 Pausa: Requisitos pendientes")
            _mostrar_resumen_requisitos(estado)
            aprobar = _confirmar("¿Aprueba los requisitos?")
            feedback = "Aprobado por usuario" if aprobar else _preguntar("Feedback para ajustar requisitos: ")
            respuesta = {"accion": "aprobar" if aprobar else "rechazar", "feedback": feedback}
        elif not estado.esquema_aprobado:
            console.print("📍 Pausa: Esquema pendiente")
            _mostrar_resumen_esquema(estado)
            aprobar = _confirmar("¿Aprueba el esquema?")
            feedback = "Aprobado por usuario" if aprobar else _preguntar("Feedback para ajustar el esquema: ")
            respuesta = {"accion": "aprobar" if aprobar else "rechazar", "feedback": feedback}
        elif not estado.fuentes_aprobadas:
            console.print("📍 Pausa: Fuentes pendientes")
            _mostrar_resumen_fuentes(estado)
            aprobar = _confirmar("¿Aprueba las fuentes?")
            feedback = "Aprobado por usuario" if aprobar else _preguntar("Feedback para ajustar las fuentes: ")
            respuesta = {"accion": "aprobar" if aprobar else "rechazar", "feedback": feedback}
        else:
            console.print("[green]✅ Proyecto completado. Ejecute 'amauta estado' para ver detalles.[/green]")
            return

        resultado = grafo.invoke(Command(resume=respuesta), config=config)
        estado_nuevo = _estado_desde_grafo(grafo, config)

        if "__interrupt__" in resultado:
            pregunta = resultado["__interrupt__"][0].value.get("pregunta", "Aprobación pendiente")
            console.print(f"\n⏸ Pausa: {pregunta}")
            console.print(f"Ejecute 'uv run python -m amauta continuar {proyecto_id}' para revisar y aprobar.")
        elif estado_nuevo and estado_nuevo.fuentes_aprobadas and estado_nuevo.docx_path:
            console.print(f"[green]✅ Proyecto completado. DOCX: {estado_nuevo.docx_path}[/green]")
        else:
            console.print("[green]✅ Aprobación registrada. Ejecute 'amauta estado' para ver progreso.[/green]")
    finally:
        cerrar(conn)


@app.command()
def estado(
    proyecto_id: str = typer.Argument(..., help="ID del proyecto a consultar"),
):
    """Muestra en qué pausa está el proyecto y su progreso."""
    console.print(Panel(f"📊 Estado del proyecto: [bold]{proyecto_id}[/bold]", border_style="cyan"))
    
    try:
        estado = _cargar_estado(proyecto_id)
    except Exception as e:
        console.print(f"[red]Error cargando estado: {e}[/red]")
        raise typer.Exit(1)
    
    # Progreso general
    progreso = []
    if estado.requisitos_aprobados:
        progreso.append("✅ Requisitos")
    else:
        progreso.append("⏳ Requisitos")
    
    if estado.esquema_aprobado:
        progreso.append("✅ Esquema")
    else:
        progreso.append("⏳ Esquema")
    
    if estado.fuentes_aprobadas:
        progreso.append("✅ Fuentes")
    else:
        progreso.append("⏳ Fuentes")
    
    if estado.docx_path:
        progreso.append("✅ Maquetado")
    else:
        progreso.append("⏳ Maquetado")
    
    table = Table(title="Progreso")
    table.add_column("Etapa", style="cyan")
    table.add_column("Estado", style="white")
    for p in progreso:
        table.add_row(p.split()[1], p.split()[0])
    console.print(table)
    
    # Detalles según etapa
    if not estado.requisitos_aprobados:
        _mostrar_resumen_requisitos(estado)
    elif not estado.esquema_aprobado:
        _mostrar_resumen_esquema(estado)
    elif not estado.fuentes_aprobadas:
        _mostrar_resumen_fuentes(estado)
    
    # Archivos generados
    if estado.docx_path:
        console.print(f"\n📄 DOCX: {estado.docx_path}")
    if estado.pdf_path:
        console.print(f"📄 PDF: {estado.pdf_path}")


@app.command()
def verificar():
    """Verifica conexiones y configuración (LLM, APIs, Quarto, archivos)."""
    console.print("[BUSCAR] Verificando configuración...\n")
    try:
        from .verificar_conexion import main as verificar_main
        verificar_main()
    except Exception as e:
        console.print(f"[red]Error en verificación: {e}[/red]")
        raise typer.Exit(1)


if __name__ == "__main__":
    app()