#!/usr/bin/env python3
"""
Script de prueba real para el esquema STORM.
Usa el router REAL con el tema "Lixiviación de minerales de cobre" y el perfil una-puno-base.
"""
import json
from dotenv import load_dotenv
load_dotenv()

from amauta.agentes.storm import ejecutar_storm
from amauta.state import EstadoMonografia


def main():
    tema = "Lixiviación de minerales de cobre"
    estado = EstadoMonografia(
        proyecto_id="test-real-001",
        tema=tema,
        universidad="Universidad Nacional del Altiplano de Puno",
        perfil="una-puno-base",
        requisitos="Monografía sobre lixiviación de minerales de cobre",
        texto_anonimizado=tema,  # sin anonimizar para prueba real
    )

    print(f"=== Prueba real STORM: {tema} ===\n")
    print("Ejecutando storm_preescritura...\n")

    resultado = ejecutar_storm(estado)

    print(f"Nº de perspectivas: {len(resultado['perspectivas'])}")
    for i, p in enumerate(resultado['perspectivas'], 1):
        print(f"  {i}. {p['nombre']}: {p['descripcion']}")

    print(f"\nNº de preguntas: {len(resultado['preguntas'])}")
    for i, q in enumerate(resultado['preguntas'], 1):
        print(f"  {i}. [{q['perspectiva']}] {q['texto']}")

    print(f"\nNº de capítulos de desarrollo: {len(resultado['esquema']['capitulos_desarrollo'])}")
    for i, cap in enumerate(resultado['esquema']['capitulos_desarrollo'], 1):
        print(f"  {i}. {cap['titulo']}")
        print(f"     Subpuntos: {cap['subpuntos']}")
        print(f"     Pregunta clave: {cap['pregunta_clave']}")

    print("\n=== Fin de la prueba ===")


if __name__ == "__main__":
    main()