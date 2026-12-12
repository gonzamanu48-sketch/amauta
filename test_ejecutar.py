#!/usr/bin/env python3
from dotenv import load_dotenv
load_dotenv()
from amauta.agentes.storm import ejecutar_storm
from amauta.state import EstadoMonografia

tema = 'Lixiviacion de minerales de cobre'
estado = EstadoMonografia(
    proyecto_id='test-ejecutar-001',
    tema=tema,
    universidad='Universidad Nacional del Altiplano de Puno',
    perfil='una-puno-base',
    requisitos='Monografia sobre lixiviacion de minerales de cobre',
    texto_anonimizado=tema,
)

print('Ejecutando storm...')
try:
    resultado = ejecutar_storm(estado)
    print('OK')
    print('Perspectivas:', len(resultado['perspectivas']))
    print('Preguntas:', len(resultado['preguntas']))
    print('Esquema:', len(resultado['esquema']['capitulos_desarrollo']))
except Exception as e:
    import traceback
    traceback.print_exc()