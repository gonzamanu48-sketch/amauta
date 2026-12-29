"""Anonimizador reversible con Presidio + spaCy es_core_news_sm."""
import json
import logging
import re
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional
from dataclasses import dataclass, asdict

logger = logging.getLogger(__name__)


@dataclass
class EntidadAnonimizada:
    """Registro de una entidad anonimizada para reversión."""
    original: str
    marcador: str
    tipo: str  # PERSON, EMAIL_ADDRESS, PHONE_NUMBER, DNI, CODIGO_ESTUDIANTE, ORGANIZATION, LOCATION
    inicio: int
    fin: int


class Anonimizador:
    """Anonimizador reversible usando Presidio (configurado) + regex personalizados con prioridad."""
    
    # Entidades que Presidio detecta nativamente (las que nos interesan)
    ENTIDADES_PRESIDIO = ["PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER", "ORGANIZATION"]
    
    # Patrones regex personalizados para datos específicos (prioridad ALTA)
    PATRONES_PERSONALIZADOS = {
        "DNI": r"\b\d{8}\b",  # 8 dígitos (DNI español/peruano)
        "CODIGO_ESTUDIANTE": r"\b\d{6,10}\b",  # 6-10 dígitos (código estudiante)
        "EMAIL": r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
        "PHONE": r"\+?\d{1,3}[\s.-]?\d{1,4}[\s.-]?\d{3,4}[\s.-]?\d{3,4}",
    }
    
    # Instituciones que NO se anonimizan (no son datos personales)
    INSTITUCIONES_PROTEGIDAS = [
        "universidad", "university", "facultad", "faculty", 
        "instituto", "institute", "colegio", "school",
        "ministerio", "ministery", "gobierno", "government",
        "hospital", "hospital", "clínica", "clinic",
    "una puno", "universidad nacional del altiplano",
    "facultad de ingeniería de minas",
    "cuajone", "moquegua", "mina cuajone",
]
    
    def __init__(self, proyecto_id: str):
        self.proyecto_id = proyecto_id
        self.mapa_path = Path(f"proyectos/{proyecto_id}/mapeo_anonimizado.json")
        self.mapa_path.parent.mkdir(parents=True, exist_ok=True)
        
        self._entidades: List[EntidadAnonimizada] = []
        self._contador_marcadores: Dict[str, int] = {}
        self.analyzer = None

    def _asegurar_analyzer(self):
        """Inicializa Presidio solo cuando se necesita anonimizar texto."""
        if self.analyzer is None:
            self._inicializar_presidio()

    def _inicializar_presidio(self):
        """Inicializa el analizador de Presidio con configuración para español."""
        try:
            from presidio_analyzer import AnalyzerEngine
            from presidio_analyzer.nlp_engine import NlpEngineProvider
            
            # Configurar NLP engine para español
            nlp_config = {
                "nlp_engine_name": "spacy",
                "models": [{"lang_code": "es", "model_name": "es_core_news_sm"}],
            }
            provider = NlpEngineProvider(nlp_configuration=nlp_config)
            nlp_engine = provider.create_engine()
            
            # Crear analyzer SIN recognizers problemáticos (email usa tldextract -> red)
            self.analyzer = AnalyzerEngine(
                nlp_engine=nlp_engine, 
                supported_languages=["es"]
            )
            
            # Deshabilitar recognizers que requieren red (email, phone)
            # Los manejaremos con regex personalizados
            recognizers_a_quitar = []
            for rec in self.analyzer.registry.recognizers:
                if rec.name in ["EmailRecognizer", "PhoneRecognizer", "CreditCardRecognizer", "UsBankRecognizer", "UsLicenseRecognizer", "UsPassportRecognizer", "UsItinRecognizer", "UsSsnRecognizer", "NhsRecognizer", "ItDriverLicenseRecognizer", "ItFiscalCodeRecognizer", "ItVatCodeRecognizer", "ItIdentityCardRecognizer", "ItPassportRecognizer", "ItVatCodeRecognizer", "PlPeselRecognizer", "UsItinRecognizer"]:
                    recognizers_a_quitar.append(rec.name)
            
            for name in recognizers_a_quitar:
                try:
                    self.analyzer.registry.remove_recognizer(name)
                except:
                    pass
            
            logger.info("Presidio inicializado correctamente con es_core_news_sm (recognizers de red deshabilitados)")
        except Exception as e:
            logger.error(f"Error inicializando Presidio: {e}")
            raise
    
    def _es_institucion(self, texto: str) -> bool:
        """Verifica si el texto corresponde a una institución protegida."""
        texto_lower = texto.lower().strip()
        for inst in self.INSTITUCIONES_PROTEGIDAS:
            if inst in texto_lower:
                return True
        return False
    
    def _es_entidad_protegida(self, tipo_entidad: str, texto_entidad: str) -> bool:
        """Verifica si una entidad detectada (cualquier tipo) corresponde a una institución protegida."""
        # Proteger instituciones independientemente del tipo que Presidio les asigne
        return self._es_institucion(texto_entidad)
    
    def _generar_marcador(self, tipo: str) -> str:
        """Genera un marcador único para el tipo de entidad."""
        self._contador_marcadores[tipo] = self._contador_marcadores.get(tipo, 0) + 1
        return f"<{tipo}_{self._contador_marcadores[tipo]}>"
    
    def anonimizar(self, texto: str) -> Tuple[str, List[EntidadAnonimizada]]:
        """
        Anonimiza el texto: PRIMERO regex personalizados (prioridad alta), LUEGO Presidio.
        
        El mapeo se acumula entre llamadas para reutilizar marcadores y mantener
        un único mapa reversible por proyecto.

        Returns:
            Tupla (texto_anonimizado, lista_entidades_anonimizadas)
        """
        if not texto:
            return "", []
        
        self._asegurar_analyzer()
        
        # Lista de todas las detecciones: (inicio, fin, tipo, texto_original)
        detecciones: List[Tuple[int, int, str, str]] = []
        
        # 1. PRIMERO: Detectar con regex personalizados (prioridad MÁXIMA)
        for tipo, patron in self.PATRONES_PERSONALIZADOS.items():
            for match in re.finditer(patron, texto):
                inicio, fin = match.start(), match.end()
                # Verificar que no se solape con detecciones previas
                solapado = False
                for ini_prev, fin_prev, _, _ in detecciones:
                    if inicio < fin_prev and fin > ini_prev:
                        solapado = True
                        break
                if not solapado:
                    detecciones.append((inicio, fin, tipo, match.group()))
        
        # 2. LUEGO: Detectar con Presidio (entidades restantes)
        try:
            resultados = self.analyzer.analyze(text=texto, language="es")
            
            for r in resultados:
                entidad_texto = texto[r.start:r.end]
                
                # Filtrar instituciones protegidas (cualquier tipo de entidad)
                if self._es_entidad_protegida(r.entity_type, entidad_texto):
                    logger.debug(f"Institución protegida, no anonimizar: {entidad_texto}")
                    continue
                
                # Verificar solapamiento con regex personalizados (prioridad alta)
                solapado = False
                for ini, fin, _, _ in detecciones:
                    if not (r.end <= ini or r.start >= fin):
                        solapado = True
                        break
                if solapado:
                    continue
                
                detecciones.append((r.start, r.end, r.entity_type, texto[r.start:r.end]))
        except Exception as e:
            logger.warning(f"Error en analizador Presidio: {e}")
        
        # Ordenar por posición (inicio) para procesar en orden
        detecciones.sort(key=lambda x: x[0])
        
        # 3. Construir texto anonimizado y registrar entidades
        texto_anonimizado = ""
        pos_actual = 0
        entidades_texto: List[EntidadAnonimizada] = []
        
        for inicio, fin, tipo, texto_original in detecciones:
            # Añadir texto antes de la entidad
            texto_anonimizado += texto[pos_actual:inicio]
            
            existente = next(
                (e for e in self._entidades if e.original == texto_original),
                None,
            )
            if existente:
                marcador = existente.marcador
                entidad = EntidadAnonimizada(
                    original=existente.original,
                    marcador=existente.marcador,
                    tipo=existente.tipo,
                    inicio=inicio,
                    fin=fin,
                )
            else:
                marcador = self._generar_marcador(tipo)
                entidad = EntidadAnonimizada(
                    original=texto_original,
                    marcador=marcador,
                    tipo=tipo,
                    inicio=inicio,
                    fin=fin,
                )
                self._entidades.append(entidad)
            entidades_texto.append(entidad)
            
            texto_anonimizado += marcador
            pos_actual = fin
        
        # Añadir texto restante
        texto_anonimizado += texto[pos_actual:]
        
        logger.info(
            f"Anonimizadas {len(entidades_texto)} entidades en texto de {len(texto)} chars "
            f"(mapa acumulado: {len(self._entidades)})"
        )
        return texto_anonimizado, entidades_texto
    
    def desanonimizar(self, texto_anonimizado: str) -> str:
        """Revierte la anonimización usando el mapa guardado."""
        if not self._entidades:
            # Cargar mapa si no está en memoria
            self._cargar_mapa()
        
        texto_original = texto_anonimizado
        # Revertir en orden inverso para no afectar posiciones
        for entidad in reversed(self._entidades):
            texto_original = texto_original.replace(entidad.marcador, entidad.original)
        
        logger.info(f"Desanonimizado: {len(self._entidades)} entidades revertidas")
        return texto_original
    
    def _guardar_mapa(self) -> None:
        """Guarda el mapa de anonimización en disco (JSON)."""
        datos = [asdict(e) for e in self._entidades]
        with open(self.mapa_path, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=2)
        logger.info(f"Mapa de anonimización guardado en: {self.mapa_path}")
    
    def _cargar_mapa(self) -> None:
        """Carga el mapa de anonimización desde disco."""
        if self.mapa_path.exists():
            with open(self.mapa_path, "r", encoding="utf-8") as f:
                datos = json.load(f)
            self._entidades = [EntidadAnonimizada(**d) for d in datos]
            self._contador_marcadores = {}
            # Actualizar contadores
            for e in self._entidades:
                tipo = e.tipo
                num = int(e.marcador.split("_")[-1].rstrip(">"))
                self._contador_marcadores[tipo] = max(
                    self._contador_marcadores.get(tipo, 0), num
                )
            logger.info(f"Mapa de anonimización cargado: {len(self._entidades)} entidades")
        else:
            logger.warning(f"No existe mapa de anonimización en {self.mapa_path}")
            self._entidades = []
            self._contador_marcadores = {}


def anonimizar_requisitos(proyecto_id: str, requisitos: str) -> Tuple[str, Dict[str, Any]]:
    """
    Función de conveniencia para anonimizar los requisitos.
    
    Returns:
        Tupla (texto_anonimizado, info_anonimizacion)
    """
    anonimizador = Anonimizador(proyecto_id)
    if anonimizador.mapa_path.exists():
        anonimizador._cargar_mapa()
    texto_anon, entidades = anonimizador.anonimizar(requisitos)
    anonimizador._guardar_mapa()
    
    info = {
        "entidades": [asdict(e) for e in entidades],
        "total": len(entidades),
    }
    return texto_anon, info


def desanonimizar_texto(proyecto_id: str, texto: str) -> str:
    """Revierte la anonimización de un texto usando el mapa del proyecto."""
    anonimizador = Anonimizador(proyecto_id)
    return anonimizador.desanonimizar(texto)