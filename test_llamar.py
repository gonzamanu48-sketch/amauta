#!/usr/bin/env python3
from dotenv import load_dotenv
load_dotenv()
from amauta.agentes.storm import _llamar_modelo, PerspectivasOutput

prompt = """Genera 3 a 4 perspectivas academicas distintas para una monografia sobre: "Lixiviacion de minerales de cobre".
Cada perspectiva debe tener un nombre corto y una descripcion de 1-2 frases.
Deben ser enfoques metodologicos/teoricos DIFERENTES (no variaciones del mismo).
Ejemplos: historica, comparativa, cuantitativa, cualitativa, normativa, casos de estudio, etc.

Responde SOLO con JSON valido:
{
  "perspectivas": [
    {"nombre": "Perspectiva historica", "descripcion": "Analisis de la evolucion temporal..."},
    {"nombre": "Perspectiva comparativa", "descripcion": "Contraste entre casos/regiones..."},
    {"nombre": "Perspectiva normativa", "descripcion": "Analisis del marco legal..."}
  ]
}"""

try:
    resultado = _llamar_modelo(prompt, PerspectivasOutput, 'esquema')
    print('OK:', len(resultado.perspectivas))
except Exception as e:
    import traceback
    traceback.print_exc()