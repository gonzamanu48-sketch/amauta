from pydantic import BaseModel, Field
from typing import Optional, Literal, Union
from datetime import datetime


class Autor(BaseModel):
    family: Optional[str] = None
    given: Optional[str] = None
    literal: Optional[str] = None  # para instituciones


class FuenteCandidata(BaseModel):
    clave: str
    doi: Optional[str] = None
    url: Optional[str] = None
    titulo_citado: str


class FuenteVerificada(BaseModel):
    clave: str
    clave_origen: Optional[str] = None
    estado: Literal["verificada", "no_verificado"]
    motivo: Optional[str] = None
    titulo: Optional[str] = None
    autores: Optional[list[Autor]] = None
    anio: Optional[int] = None
    revista: Optional[str] = None
    tipo: Literal["article-journal", "webpage"] = "article-journal"
    metodo_verificacion: Literal["doi_api", "url"] = "doi_api"
    nivel_lectura: Optional[str] = None
    doi: Optional[str] = None
    url: Optional[str] = None


class SeccionRedactada(BaseModel):
    clave: str
    contenido: str
    citas: list[str] = []
    evaluacion_critico: Optional[str] = None
    aprobada: bool = False


class EstadoMonografia(BaseModel):
    proyecto_id: str
    tema: str
    universidad: str
    perfil: str
    requisitos: str
    archivos_adjuntos: list[str] = []

    requisitos_aprobados: bool = False
    feedback_requisitos: str = ""
    tema_anonimizado: str = ""
    consigna_anonimizada: str = ""
    texto_anonimizado: str = ""
    mapeo_presidio_path: str = ""

    permite_ia: str = "desconocido"
    ia_decision: Optional[str] = None

    fichas_ap7: dict = {}
    perfil_institucional: dict = {}

    esquema: dict = {}
    esquema_aprobado: bool = False
    feedback_esquema: str = ""
    orden_secciones: list[dict] = []

    fuentes_candidatas: list[FuenteVerificada] = []
    fuentes_por_capitulo: dict[str, list[str]] = {}
    capitulos_cobertura_baja: list[str] = []
    fuentes: dict[str, FuenteVerificada] = {}
    fuentes_aprobadas: bool = False
    feedback_fuentes: str = ""
    tope_api_alcanzado: bool = False
    no_verificadas: list[dict] = []
    api_calls_usadas: dict[str, int] = Field(default_factory=lambda: {"busqueda": 0, "verificacion": 0})

    secciones: dict[str, SeccionRedactada] = {}
    correcciones: dict[str, int] = {}
    seccion_actual: str = ""
    max_iteraciones: int = 2
    informes_critico: dict = {}
    necesitan_reescritura: dict = {}

    docx_path: str = ""
    pdf_path: str = ""
    bib_path: str = ""
    ris_path: str = ""
    informe_path: str = ""