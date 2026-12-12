from pydantic import BaseModel, Field, field_validator
from typing import Literal, Optional
from typing_extensions import Annotated


class Margenes(BaseModel):
    model_config = {"extra": "forbid"}

    superior: float = Field(..., gt=0)
    inferior: float = Field(..., gt=0)
    izquierdo: float = Field(..., gt=0)
    derecho: float = Field(..., gt=0)


class FormatoPerfil(BaseModel):
    model_config = {"extra": "forbid"}

    fuente: str = Field(..., min_length=1)
    tamaño: int = Field(..., gt=0)
    interlineado: float = Field(..., gt=0)
    margenes: Margenes
    sangrias: float = Field(..., ge=0)
    logos: dict[str, str] = Field(default_factory=dict)


class Extension(BaseModel):
    model_config = {"extra": "forbid"}

    min: int = Field(..., ge=0)
    max: int = Field(..., ge=0)
    unidad: Literal["paginas", "palabras"] = "paginas"

    @field_validator("max")
    @classmethod
    def max_ge_min(cls, v: int, info) -> int:
        if "min" in info.data and v < info.data["min"]:
            raise ValueError("extension.max debe ser >= extension.min")
        return v


class SeccionPerfil(BaseModel):
    model_config = {"extra": "forbid"}

    nombre: str = Field(..., min_length=1, pattern=r"^[a-zA-Z0-9_\-]+$")
    titulo: str = Field(..., min_length=1)
    tipo: Literal["fija", "desarrollo"] = "fija"
    extension: Extension
    ficha_requerida: str = Field(..., min_length=1, pattern=r"^[a-zA-Z0-9_\-]+$")


class PerfilInstitucional(BaseModel):
    model_config = {"extra": "forbid"}

    universidad: str = Field(..., min_length=1)
    facultad: str = Field(..., min_length=1)
    tipo_trabajo: str = Field(..., min_length=1)
    idioma: str = Field(..., min_length=1)
    permite_ia: Literal["si", "no", "desconocido"] = "desconocido"
    secciones: list[SeccionPerfil] = Field(..., min_length=1)
    extension_total: Extension
    min_fuentes: int = Field(..., ge=0)
    formato: FormatoPerfil

    @field_validator("secciones")
    @classmethod
    def secciones_sin_duplicados(cls, v: list) -> list:
        nombres = [s.nombre for s in v]
        if len(nombres) != len(set(nombres)):
            duplicados = [n for n in nombres if nombres.count(n) > 1]
            raise ValueError(f"Secciones duplicadas en perfil: {set(duplicados)}")
        return v


# Para forward references
SeccionPerfil.model_rebuild()
Extension.model_rebuild()