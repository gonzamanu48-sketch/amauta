#!/usr/bin/env python3
"""
Script de prueba real para el investigador + verificador.
Usa el router REAL con el tema "Lixiviación de minerales de cobre" y APIs reales.
"""
import json
import os
import sys
from pathlib import Path

# Asegurar que .env se carga
from dotenv import load_dotenv
load_dotenv()

from amauta.agentes.storm import ejecutar_storm
from amauta.agentes.investigador import ejecutar_investigador
from amauta.agentes.verificador import verificar_fuentes
from amauta.state import EstadoMonografia


def main():
    tema = "Lixiviación de minerales de cobre"
    proyecto_id = "test-real-inv-001"
    
    # Esquema fijo de 5 capítulos (basado en prueba anterior)
    esquema = {
        "perspectivas": [
            {"nombre": "Perspectiva termodinámico-cinética", "descripcion": "Modelado matemático de las reacciones de disolución y difusión..."},
            {"nombre": "Perspectiva de evaluación del ciclo de vida (ECV)", "descripcion": "Cuantificación de impactos ambientales..."},
            {"nombre": "Perspectiva geo-metalúrgica integrada", "descripcion": "Vinculación de la mineralogía, textura y geoquímica..."},
            {"nombre": "Perspectiva de economía circular y relaves", "descripcion": "Análisis técnico-económico de la re-lixiviación de relaves históricos..."},
        ],
        "preguntas": [
            {"texto": "¿Cómo afecta la formación de capas pasivantes...", "perspectiva": "Perspectiva termodinámico-cinética"},
            {"texto": "¿Qué modelo matemático acoplado...", "perspectiva": "Perspectiva termodinámico-cinética"},
            {"texto": "¿Cuál es la contribución relativa del consumo de ácido sulfúrico...", "perspectiva": "Perspectiva de evaluación del ciclo de vida (ECV)"},
            {"texto": "¿Cómo varía la huella hídrica...", "perspectiva": "Perspectiva de evaluación del ciclo de vida (ECV)"},
            {"texto": "¿Cómo la distribución espacial de arcillas...", "perspectiva": "Perspectiva geo-metalúrgica integrada"},
            {"texto": "¿Qué índice geo-metalúrgico compuesto...", "perspectiva": "Perspectiva geo-metalúrgica integrada"},
            {"texto": "¿Cuál es el punto de corte económico...", "perspectiva": "Perspectiva de economía circular y relaves"},
            {"texto": "¿Qué eficiencia de extracción de cobre...", "perspectiva": "Perspectiva de economía circular y relaves"},
        ],
        "capitulos_desarrollo": [
            {"titulo": "Fundamentos termodinámico-cinéticos de la lixiviación de calcopirita",
             "subpuntos": ["Mecanismos de pasivación por jarosita y azufre elemental a alta temperatura",
                          "Efecto sinérgico de cloruros y oxidantes fuertes en la energía de activación",
                          "Cinética de disolución en medios sulfuricos presurizados"],
             "pregunta_clave": "¿Cómo afecta la formación de capas pasivantes de jarosita y azufre elemental sobre la superficie de la calcopirita a la cinética de disolución en medios sulfuricos a alta temperatura (>80°C)?"},
            {"titulo": "Caracterización geo-metalúrgica y modelado de dominios de lixiviación",
             "subpuntos": ["Índice compuesto para clasificación de bloques en dominios de lixiviabilidad",
                          "Control mineralógico de la permeabilidad y cinética en testigos no perturbados",
                          "Impacto de arcillas hinchables y finos en la hidrodinámica de pilas de óxidos lateríticos"],
             "pregunta_clave": "¿Qué índice geo-metalúrgico compuesto (mineralogía cuantitativa + porosidad accesible + dureza) permite clasificar bloques de un modelo de bloques en dominios de 'lixiviación rápida', 'lixiviación lenta' y 'no lixiviable' para planificación de pilas?"},
            {"titulo": "Modelado matemático acoplado y escalamiento de reactores a pilas industriales",
             "subpuntos": ["Modelos acoplados superficie-química y difusión por capa de producto",
                          "Simulación de gradientes de potencial redox y pH en columnas de lixiviación",
                          "Correlación de parámetros cinéticos entre lecho fluidizado y pilas dinámicas"],
             "pregunta_clave": "¿Qué modelo matemático acoplado (superficie-química + difusión por capa de producto) predice con mayor precisión la extracción de cobre en columnas de lixiviación en pilas considerando gradientes de potencial redox y pH?"},
            {"titulo": "Evaluación del ciclo de vida (ECV) de la ruta hidrometalúrgica SX-EW",
             "subpuntos": ["Contribución de ácido sulfúrico y residuos sólidos a la ecotoxicidad terrestre",
                          "Huella hídrica azul y gris: agua de mar sin desalar vs recirculación en clima húmedo",
                          "Escenarios de descarbonización en electrowinning: red, fotovoltaico e hidrógeno verde",
                          "Comparativa ambiental: lixiviación en pilas de baja ley vs flotación-fundición con co-productos"],
             "pregunta_clave": "¿Es la lixiviación en pilas de minerales de baja ley (<0.3% Cu) ambientalmente más favorable que la concentración por flotación + fundición/conversión cuando se asignan cargas ambientales por co-productos (molibdeno, oro, ácido sulfúrico)?"},
            {"titulo": "Economía circular: Valorización de relaves y escorias mediante lixiviación avanzada",
             "subpuntos": ["Punto de corte económico para re-lixiviación de relaves históricos de flotación",
                          "Bio-lixiviación termófila en columnas de relaves piríticos de alta salinidad",
                          "Viabilidad técnica de lixiviación clorurada a presión en autoclave para escorias de reverbero",
                          "Diseño de circuito integrado Lix-SX-EW para recuperación simultánea Cu-Co según geometalurgia de relaves"],
             "pregunta_clave": "¿Qué configuración de circuito hidrometalúrgico (lixiviación en vatios vs pilas dinámicas vs agitación) optimiza el VAN (Valor Actual Neto) de un proyecto de reprocesamiento de relaves integrando la venta de créditos de carbono por remediación de pasivos ambientales?"},
        ],
        "secciones": ["introduccion"] + [c["titulo"] for c in [
            {"titulo": "Fundamentos termodinámico-cinéticos de la lixiviación de calcopirita",
             "subpuntos": ["Mecanismos de pasivación por jarosita y azufre elemental a alta temperatura",
                          "Efecto sinérgico de cloruros y oxidantes fuertes en la energía de activación",
                          "Cinética de disolución en medios sulfuricos presurizados"],
             "pregunta_clave": "¿Cómo afecta la formación de capas pasivantes de jarosita y azufre elemental sobre la superficie de la calcopirita a la cinética de disolución en medios sulfuricos a alta temperatura (>80°C)?"},
            {"titulo": "Caracterización geo-metalúrgica y modelado de dominios de lixiviación",
             "subpuntos": ["Índice compuesto para clasificación de bloques en dominios de lixiviabilidad",
                          "Control mineralógico de la permeabilidad y cinética en testigos no perturbados",
                          "Impacto de arcillas hinchables y finos en la hidrodinámica de pilas de óxidos lateríticos"],
             "pregunta_clave": "¿Qué índice geo-metalúrgico compuesto (mineralogía cuantitativa + porosidad accesible + dureza) permite clasificar bloques de un modelo de bloques en dominios de 'lixiviación rápida', 'lixiviación lenta' y 'no lixiviable' para planificación de pilas?"},
            {"titulo": "Modelado matemático acoplado y escalamiento de reactores a pilas industriales",
             "subpuntos": ["Modelos acoplados superficie-química y difusión por capa de producto",
                          "Simulación de gradientes de potencial redox y pH en columnas de lixiviación",
                          "Correlación de parámetros cinéticos entre lecho fluidizado y pilas dinámicas"],
             "pregunta_clave": "¿Qué modelo matemático acoplado (superficie-química + difusión por capa de producto) predice con mayor precisión la extracción de cobre en columnas de lixiviación en pilas considerando gradientes de potencial redox y pH?"},
            {"titulo": "Evaluación del ciclo de vida (ECV) de la ruta hidrometalúrgica SX-EW",
             "subpuntos": ["Contribución de ácido sulfúrico y residuos sólidos a la ecotoxicidad terrestre",
                          "Huella hídrica azul y gris: agua de mar sin desalar vs recirculación en clima húmedo",
                          "Escenarios de descarbonización en electrowinning: red, fotovoltaico e hidrógeno verde",
                          "Comparativa ambiental: lixiviación en pilas de baja ley vs flotación-fundición con co-productos"],
             "pregunta_clave": "¿Es la lixiviación en pilas de minerales de baja ley (<0.3% Cu) ambientalmente más favorable que la concentración por flotación + fundición/conversión cuando se asignan cargas ambientales por co-productos (molibdeno, oro, ácido sulfúrico)?"},
            {"titulo": "Economía circular: Valorización de relaves y escorias mediante lixiviación avanzada",
             "subpuntos": ["Punto de corte económico para re-lixiviación de relaves históricos de flotación",
                          "Bio-lixiviación termófila en columnas de relaves piríticos de alta salinidad",
                          "Viabilidad técnica de lixiviación clorurada a presión en autoclave para escorias de reverbero",
                          "Diseño de circuito integrado Lix-SX-EW para recuperación simultánea Cu-Co según geometalurgia de relaves"],
             "pregunta_clave": "¿Qué configuración de circuito hidrometalúrgico (lixiviación en vatios vs pilas dinámicas vs agitación) optimiza el VAN (Valor Actual Neto) de un proyecto de reprocesamiento de relaves integrando la venta de créditos de carbono por remediación de pasivos ambientales?"},
        ]] + ["conclusiones", "referencias"],
    }
    
    estado = EstadoMonografia(
        proyecto_id=proyecto_id,
        tema=tema,
        universidad="Universidad Nacional del Altiplano de Puno",
        perfil="una-puno-base",
        requisitos="Monografía sobre lixiviación de minerales de cobre",
        texto_anonimizado=tema,
        esquema_aprobado=True,
        esquema=esquema,
        perfil_institucional={"min_fuentes": 3},
    )

    print(f"=== Prueba real INVESTIGADOR + VERIFICADOR: {tema} ===\n")
    print(f"Proyecto: {proyecto_id}")
    print(f"Tema: {tema}")
    print(f"Capítulos: {len(esquema['capitulos_desarrollo'])}")
    print(f"Min fuentes (perfil): {estado.perfil_institucional.get('min_fuentes', 'N/A')}\n")

    # 1. Ejecutar investigador
    print(">>> EJECUTANDO INVESTIGADOR...")
    resultado_inv = ejecutar_investigador(estado)
    
    fuentes_candidatas_raw = resultado_inv.get("fuentes_candidatas", [])
    # Convertir dicts a objetos FuenteVerificada
    from amauta.state import FuenteVerificada
    fuentes_candidatas = [FuenteVerificada(**fc) for fc in fuentes_candidatas_raw]
    fuentes_por_capitulo = resultado_inv.get("fuentes_por_capitulo", {})
    api_calls = resultado_inv.get("api_calls_usadas", {})
    tope_alcanzado = resultado_inv.get("tope_alcanzado", False)
    
    print(f"\nFuentes candidatas totales: {len(fuentes_candidatas)}")
    print(f"Llamadas API usadas: {api_calls}")
    print(f"Tope alcanzado: {tope_alcanzado}")
    
    print("\n--- Por capítulo ---")
    for cap, claves in fuentes_por_capitulo.items():
        print(f"  {cap}: {len(claves)} candidatas")
    
    # 2. Ejecutar verificador
    print("\n>>> EJECUTANDO VERIFICADOR...")
    estado.fuentes_candidatas = fuentes_candidatas
    resultado_ver = verificar_fuentes(estado)
    
    fuentes_verificadas = resultado_ver.get("fuentes", {})
    no_verificadas = resultado_ver.get("no_verificadas", [])
    
    print(f"\nFuentes verificadas: {len(fuentes_verificadas)}")
    print(f"Fuentes no verificadas: {len(no_verificadas)}")
    
    # Mostrar 3 títulos verificados con año, DOI y nivel_lectura
    print("\n--- Ejemplos de fuentes VERIFICADAS (máx. 3) ---")
    count = 0
    for clave, fv in fuentes_verificadas.items():
        if fv.get("estado") == "verificada" and count < 3:
            print(f"  {count+1}. {fv.get('titulo', 'Sin título')}")
            print(f"     Año: {fv.get('anio', 'N/A')}")
            print(f"     DOI: {fv.get('doi', 'N/A')}")
            print(f"     Nivel lectura: {fv.get('nivel_lectura', 'N/A')}")
            print(f"     Método: {fv.get('metodo_verificacion', 'N/A')}")
            count += 1
    
    # Mostrar no verificadas
    if no_verificadas:
        print("\n--- Fuentes NO VERIFICADAS ---")
        for nv in no_verificadas:
            if nv:
                titulo = nv.get('titulo') or 'Sin título'
                print(f"  - {nv.get('clave', 'N/A')}: {nv.get('motivo', 'N/A')} - {titulo[:80]}")
    
    # Resumen
    total_llamadas = sum(api_calls.values()) if isinstance(api_calls, dict) else 0
    print(f"\n=== RESUMEN ===")
    print(f"Total llamadas HTTP: {total_llamadas}")
    print(f"Tope API alcanzado: {tope_alcanzado}")
    print(f"Candidatas: {len(fuentes_candidatas)}")
    print(f"Verificadas: {len([v for v in fuentes_verificadas.values() if v.get('estado') == 'verificada'])}")
    print(f"No verificadas: {len(no_verificadas)}")
    
    # Guardar resultados en JSON para inspección
    output = {
        "proyecto_id": proyecto_id,
        "tema": tema,
        "api_calls_usadas": api_calls,
        "tope_alcanzado": tope_alcanzado,
        "fuentes_candidatas": len(fuentes_candidatas),
        "fuentes_por_capitulo": {k: len(v) for k, v in fuentes_por_capitulo.items()},
        "verificadas": len([v for v in fuentes_verificadas.values() if v.get("estado") == "verificada"]),
        "no_verificadas": len(no_verificadas),
        "detalle_verificadas": [
            {"titulo": fv.get("titulo"), "anio": fv.get("anio"), "doi": fv.get("doi"), 
             "nivel_lectura": fv.get("nivel_lectura"), "metodo": fv.get("metodo_verificacion")}
            for fv in fuentes_verificadas.values() if fv.get("estado") == "verificada"
        ],
        "detalle_no_verificadas": no_verificadas,
    }
    
    output_path = Path(f"proyectos/{proyecto_id}/resultado_real.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"\nResultados guardados en: {output_path}")


if __name__ == "__main__":
    main()