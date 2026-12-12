#!/usr/bin/env python3
from dotenv import load_dotenv
load_dotenv()
from amauta.llm.router import llamar

prompt = """Genera el ESQUEMA DE CAPITULOS DE DESARROLLO para una monografia sobre: "Lixiviacion de minerales de cobre".

RANGO OBLIGATORIO: 3 a 6 capitulos (basado en extension perfil/ficha).
Preguntas de investigacion disponibles:
- (Perspectiva historica) ¿Como ha evolucionado la lixiviacion de cobre desde sus inicios hasta la actualidad?
- (Perspectiva comparativa) ¿Que diferencias existen entre la lixiviacion acida y la lixiviacion bacteriana en terminos de eficiencia y impacto ambiental?
- (Perspectiva cuantitativa) ¿Cual es el costo nivelado de energia (LCOE) de una planta de lixiviacion de cobre a presion (HPAL)?
- (Perspectiva normativa) ¿Que regulaciones internacionales afectan la adopcion de tecnologias de lixiviacion de cobre?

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

try:
    resp = llamar('esquema', [{'role': 'user', 'content': prompt}], 'test-esquema')
    print('Response:', resp[:2000])
except Exception as e:
    print('Error:', type(e).__name__, str(e))