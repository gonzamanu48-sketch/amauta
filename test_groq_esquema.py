#!/usr/bin/env python3
from dotenv import load_dotenv
load_dotenv()
from amauta.llm.router import _llamar_proveedor, ProveedorLLM

groq_config = {
    'nombre': 'groq',
    'base_url': 'https://api.groq.com/openai/v1',
    'api_key_env': 'GROQ_API_KEY',
    'modelos': [
        {'nombre': 'openai/gpt-oss-120b', 'tarea': ['esquema'], 'temperature': 0.1, 'max_tokens': 4096}
    ]
}

import os
groq = ProveedorLLM(groq_config)

# Large prompt similar to esquema
prompt = """Genera el ESQUEMA DE CAPITULOS DE DESARROLLO para una monografia sobre: "Lixiviacion de minerales de cobre".

RANGO OBLIGATORIO: 3 a 6 capitulos (basado en extension perfil/ficha).
Preguntas de investigacion disponibles:
- (Perspectiva termodinamico-cinetica) Como afecta la formacion de capas pasivantes de jarosita y azufre elemental sobre la superficie de la calcopirita a la cinetica de disolucion en medios clorados a temperaturas superiores a 80C?
- (Perspectiva termodinamico-cinetica) Que modelo matematico acoplado (superficie-quimica + difusion por capa de producto) predice con mayor precision la extraccion de cobre en columnas de lixiviacion en pilas considerando la variabilidad del tamano de particula y la humectacion?
- (Perspectiva termodinamico-cinetica) Cual es el efecto sinergico del potencial redox (Eh) y la concentracion de cloruros sobre la tasa de disolucion de la bornita versus la calcopirita en lixiviacion a presion?
- (Perspectiva termodinamico-cinetica) Como se puede optimizar el modelo de reactor de lecho movil para simular la hidrodinamica y la cinetica de reaccion en pilas de lixiviacion de minerales de oxido de cobre con alta arcillosidad?
- (Perspectiva de evaluacion del ciclo de vida (ECV)) Cual es la contribucion relativa del consumo de acido sulfurico y la generacion de vapor en la huella de carbono total de un proceso SX-EW comparado con la fundicion-conversion-refinacion para un concentrado de cobre con 0,5% de arsenico?
- (Perspectiva de evaluacion del ciclo de vida (ECV)) Como impacta la escasez hidrica regional (factor de estres hidrico AWARE) en la comparativa de impacto ambiental entre lixiviacion en pilas con agua de mar sin desalar versus lixiviacion en pilas con agua continental recirculada al 80%?
- (Perspectiva de evaluacion del ciclo de vida (ECV)) Que diferencia en la categoria de ecotoxicidad dulceacuicola existe entre los relaves generados por lixiviacion en pilas de oxidos (con lavado) y escorias de fundicion (enfriadas al aire) bajo condiciones de lixiviacion acida simulada (TCLP/SPLP)?
- (Perspectiva de evaluacion del ciclo de vida (ECV)) Como varia el balance energetico neto y la intensidad de emisiones de GEI al integrar energia solar fotovoltaica para la electrowinning en una operacion SX-EW en el desierto de Atacama versus la red electrica nacional?
- (Perspectiva geo-metalurgica integrada) De que manera la distribucion textural del cobre (grano libre vs. inclusiones en pirita vs. adsorbido en arcillas) en un yacimiento de porfido supergenico controla la cinetica de lixiviacion en botella rodante a escala de laboratorio?
- (Perspectiva geo-metalurgica integrada) Es posible definir dominios geo-metalurgicos de lixiviabilidad mediante el analisis de imagenes de microscopia electronica (MLA/QEMSCAN) combinado con datos geoquimicos de perforacion (Cu total, Cu soluble, Fe, As, arcillas) para un deposito de oxidos mixtos?
- (Perspectiva geo-metalurgica integrada) Como influye la mineralogia de ganga (especialmente la presencia de silicatos magnesianos vs. carbonatos) en el consumo de acido y la permeabilidad hidraulica en columnas de lixiviacion a escala piloto de mineral de porfido de cobre?
- (Perspectiva geo-metalurgica integrada) Que correlacion estadistica existe entre el indice de alteracion propilitica/argilica medido en testigos de diamantina y la recuperacion de cobre en pilas dinamicas operativas a 180 dias?
- (Perspectiva de economia circular y residuos) Cual es la factibilidad tecnico-economica de aplicar lixiviacion en pilas con curado y reposo forzado para recuperar cobre de relaves historicos de flotacion (contenido 0,15-0,25% Cu, alta pirita) en clima arido?
- (Perspectiva de economia circular y residuos) Como afecta la pre-concentracion por separacion densa o sensor-based sorting a la ley de cabeza y la cinetica de lixiviacion acida de escorias de reverbero historicas (contenido Cu 0,8-1,2%)?
- (Perspectiva de economia circular y residuos) Que eficiencia de extraccion selectiva de cobre se logra mediante lixiviacion con amoniaco/amoniaco-carbonato en placas de circuito impreso (PCBs) trituradas <2mm, minimizando la co-disolucion de estanio y plomo?
- (Perspectiva de economia circular y residuos) Cual es el Valor Actual Neto (VAN) y la Tasa Interna de Retorno (TIR) de un proyecto integrado de reprocesamiento de relaves que combina lixiviacion de cobre residual con recuperacion de agua y estabilizacion geoquimica del residuo final (paste backfill)?

REGLAS ESTRICTAS:
- Cada capitulo: titulo, 2-4 subpuntos, UNA pregunta clave.
- SOLO titulos y subpuntos (NO texto, NO datos, NO cifras, NO citas, NO DOIs, NO URLs).
- Numero de capitulos DENTRO del rango 3-6.
- Si el JSON tiene contenido prohibido (DOI, URL, cifras, citas autor-ano), se rechazara.

Responde SOLO con JSON valido:
{
  "capitulos_desarrollo": [
    {"titulo": "Titulo del capitulo 1", "subpuntos": ["Subpunto 1", "Subpunto 2"], "pregunta_clave": "Pregunta asociada"},
    {"titulo": "Titulo del capitulo 2", "subpuntos": ["Subpunto 1", "Subpunto 3"], "pregunta_clave": "Pregunta asociada"}
  ]
}"""

print('Testing Groq with large prompt...')
try:
    contenido, tokens = _llamar_proveedor(groq, 'openai/gpt-oss-120b', [{'role': 'user', 'content': prompt}], 0.1, 4096)
    print('Success:', contenido[:500].encode('utf-8', errors='replace').decode('utf-8'))
except Exception as e:
    import traceback
    traceback.print_exc()