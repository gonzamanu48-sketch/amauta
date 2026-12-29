"""Punto de entrada CLI: `uv run python -m amauta`"""
import sys
import json
import logging
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.prompt import Prompt, Confirm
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


def _guardar_estado(estado: EstadoMonografia):
    """Guarda el estado actual (se hace automáticamente por LangGraph)."""
    pass  # LangGraph guarda automáticamente en cada paso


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
    from .agentes.requisitos import entrevistar, cargar_normativo, generar_proyecto_id
    
    if proyecto_id is None:
        proyecto_id = generar_proyecto_id()
    
    console.print(Panel(f"🆕 Nuevo proyecto: [bold]{proyecto_id}[/bold]", border_style="green"))
    
    # Cargar normativo base
    console.print("📚 Cargando normativo base...")
    try:
        perfil = cargar_normativo("normas")
    except Exception as e:
        console.print(f"[red]Error cargando normativo: {e}[/red]")
        raise typer.Exit(1)
    
    # Entrevista de requisitos
    console.print("\n📝 Entrevista de requisitos\n")
    try:
        requisitos_dict = entrevistar(perfil, console)
    except KeyboardInterrupt:
        console.print("\n[yellow]Entrevista cancelada por el usuario[/yellow]")
        raise typer.Exit(1)
    except Exception as e:
        console.print(f"[red]Error en entrevista: {e}[/red]")
        raise typer.Exit(1)
    
    # Guardar requisitos y crear estado inicial
    from .state import EstadoMonografia
    from .grafo import construir_grafo
    
    estado = EstadoMonografia(
        proyecto_id=proyecto_id,
        tema=requisitos_dict["tema"],
        universidad=requisitos_dict["universidad"],
        perfil=requisitos_dict["perfil"],
        requisitos=requisitos_dict["requisitos"],
        archivos_adjuntos=requisitos_dict.get("archivos_adjuntos", []),
        permite_ia=requisitos_dict.get("permite_ia", "desconocido"),
    )
    
    # Guardar perfil y consigna
    from .agentes.requisitos import guardar_perfil, guardar_consigna
    guardar_perfil(proyecto_id, perfil)
    guardar_consigna(proyecto_id, requisitos_dict["consigna"])
    
    # Iniciar grafo
    grafo, conn = construir_grafo(proyecto_id)
    config = {"configurable": {"thread_id": proyecto_id}}
    
    # Ejecutar hasta primera pausa (requisitos)
    estado = grafo.invoke(estado.model_dump(), config=config)
    estado = EstadoMonografia(**estado)
    cerrar(conn)
    
    # Mostrar resumen y pedir aprobación
    console.print("\n" + "="*50)
    _mostrar_resumen_requisitos(estado)
    console.print("\n")
    
    if Confirm.ask("¿Aprueba los requisitos?", default=True):
        # Reanudar grafo con aprobación
        grafo, conn = construir_grafo(proyecto_id)
        config = {"configurable": {"thread_id": proyecto_id}}
        estado = grafo.invoke(
            {"accion": "aprobar", "feedback": "Aprobado por usuario"},
            config=config
        )
        estado = EstadoMonografia(**estado)
        cerrar(conn)
        console.print("[green]✅ Requisitos aprobados. Ejecute 'amauta continuar' para seguir.[/green]")
    else:
        feedback = Prompt.ask("Feedback para ajustar requisitos")
        grafo, conn = construir_grafo(proyecto_id)
        config = {"configurable": {"thread_id": proyecto_id}}
        estado = grafo.invoke(
            {"accion": "rechazar", "feedback": feedback},
            config=config
        )
        estado = EstadoMonografia(**estado)
        cerrar(conn)
        console.print("[yellow]↩️ Requisitos rechazados. Ejecute 'amauta nueva' para reintentar.[/yellow]")


@app.command()
def continuar(
    proyecto_id: str = typer.Argument(..., help="ID del proyecto a continuar"),
):
    """Retoma el proyecto desde el último checkpoint."""
    console.print(Panel(f"▶️ Continuando proyecto: [bold]{proyecto_id}[/bold]", border_style="blue"))
    
    grafo, conn = construir_grafo(proyecto_id)
    config = {"configurable": {"thread_id": proyecto_id}}
    
    # Obtener estado actual
    estado_dict = grafo.get_state(config).values
    if not estado_dict:
        console.print("[red]No hay estado guardado para este proyecto[/red]")
        cerrar(conn)
        raise typer.Exit(1)
    
    estado = EstadoMonografia(**estado_dict)
    
    # Determinar en qué pausa estamos
    if not estado.requisitos_aprobados:
        console.print("📍 Pausa: Requisitos pendientes")
        _mostrar_resumen_requisitos(EstadoMonografia(**estado_dict))
    elif not estado.esquema_aprobado:
        console.print("📍 Pausa: Esquema pendiente")
        _mostrar_resumen_esquema(EstadoMonografia(**estado_dict))
    elif not estado.fuentes_aprobadas:
        console.print("📍 Pausa: Fuentes pendientes")
        _mostrar_resumen_fuentes(EstadoMonografia(**estado_dict))
    else:
        console.print("[green]✅ Proyecto completado. Ejecute 'amauta estado' para ver detalles.[/green]")
        cerrar(conn)
        return
    
    # Reanudar grafo (simula aprobación automática para demo)
    console.print("\n[dim]En modo interactivo, aquí pediría aprobación. En demo, auto-apruebo.[/dim]\n")
    
    if not estado.requisitos_aprobados:
        estado = grafo.invoke({"accion": "aprobar", "feedback": "Auto-aprobado demo"}, config=config)
    elif not estado.esquema_aprobado:
        estado = grafo.invoke({"accion": "aprobar", "feedback": "Auto-aprobado demo"}, config=config)
    elif not estado.fuentes_aprobadas:
        estado = grafo.invoke({"accion": "aprobar", "feedback": "Auto-aprobado demo"}, config=config)
    
    estado = EstadoMonografia(**estado)
    cerrar(conn)
    
    console.print("[green]✅ Continuación completada. Ejecute 'amauta estado' para ver progreso.[/green]")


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
def demo(
    tema: str = typer.Option("Lixiviación de cobre en minerales oxidados", "--tema", "-t", help="Tema de la monografía demo"),
    proyecto_id: Optional[str] = typer.Option(None, "--id", "-i", help="ID del proyecto demo (auto si no se da)"),
):
    """Ejecuta una demo completa sin red (mocks) para probar el pipeline completo."""
    from .agentes.requisitos import generar_proyecto_id
    
    if proyecto_id is None:
        proyecto_id = f"demo-{generar_proyecto_id()}"
    
    console.print(Panel(f"[DEMO] Demo: [bold]{tema}[/bold] (ID: {proyecto_id})", border_style="magenta"))
    console.print("[dim]Modo demo: sin llamadas reales a LLM ni APIs externas[/dim]\n")
    
    # Configurar mocks globales para demo
    import os
    os.environ["DEMO_MODE"] = "1"
    
    from .agentes.requisitos import cargar_normativo, entrevistar, guardar_perfil, guardar_consigna
    from .state import EstadoMonografia
    from .grafo import construir_grafo
    
    # Cargar normativo
    console.print("[LIBRO] Cargando normativo base...")
    from amauta.agentes.requisitos import NORMAS_BASE_PATH
    perfil = cargar_normativo(NORMAS_BASE_PATH)
    
    # Entrevista simulada
    requisitos_dict = {
        "tema": tema,
        "universidad": "Universidad Nacional del Altiplano de Puno",
        "perfil": "una-puno-base",
        "requisitos": f"Monografía sobre {tema} siguiendo normas APA 7",
        "autor": "Estudiante Demo",
        "curso": "Metodología de la Investigación",
        "docente": "Dr. Demo",
        "fecha_entrega": "2024-12-31",
        "permite_ia": "sí",
        "consigna": f"Elabore una monografía sobre {tema}",
        "archivos_adjuntos": [],
    }
    
    # Estado inicial
    estado = EstadoMonografia(
        proyecto_id=proyecto_id,
        tema=tema,
        universidad=requisitos_dict["universidad"],
        perfil=requisitos_dict["perfil"],
        requisitos=requisitos_dict["requisitos"],
        archivos_adjuntos=[],
        permite_ia="sí",
    )
    
    guardar_perfil(perfil, "Metodología de la Investigación", "2024-2")
    guardar_consigna(proyecto_id, requisitos_dict["consigna"])
    
    # Ejecutar grafo completo con mocks
    console.print("\n[INICIO] Ejecutando pipeline completo (con mocks)...\n")
    
    grafo, conn = construir_grafo(proyecto_id)
    config = {"configurable": {"thread_id": proyecto_id}}
    
    # Configurar mocks para LLM y APIs
    import os
    os.environ["MOCK_MODE"] = "1"
    
    # Ejecutar hasta el final (en demo auto-aprobamos todo)
    estado = grafo.invoke(estado.model_dump(), config=config)
    estado = EstadoMonografia(**estado)
    
    # Auto-aprobar pausas
    for pausa in ["requisitos", "esquema", "fuentes"]:
        if pausa == "requisitos" and not estado.requisitos_aprobados:
            estado = grafo.invoke({"accion": "aprobar", "feedback": "Demo auto-aprobado"}, config=config)
            estado = EstadoMonografia(**estado)
        elif pausa == "esquema" and not estado.esquema_aprobado:
            estado = grafo.invoke({"accion": "aprobar", "feedback": "Demo auto-aprobado"}, config=config)
            estado = EstadoMonografia(**estado)
        elif pausa == "fuentes" and not estado.fuentes_aprobadas:
            estado = grafo.invoke({"accion": "aprobar", "feedback": "Demo auto-aprobado"}, config=config)
            estado = EstadoMonografia(**estado)
    
    # Verificar resultado
    estado = grafo.get_state({"configurable": {"thread_id": proyecto_id}}).values
    estado = EstadoMonografia(**estado)
    
    cerrar(conn)
    
    if estado.docx_path:
        console.print(f"\n[green][OK] Demo completada![/green]")
        console.print(f"[DOC] DOCX: {estado.docx_path}")
        if estado.pdf_path:
            console.print(f"[DOC] PDF: {estado.pdf_path}")
        console.print(f"[GRAFICO] Informe: {estado.informe_path}")
    else:
        console.print("\n[yellow][AVISO] Demo completada pero sin DOCX final (revisar logs)[/yellow]")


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