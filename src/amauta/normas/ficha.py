from pydantic import BaseModel, Field, field_validator
from typing import Literal, Optional
from typing_extensions import Annotated


class Criterio(BaseModel):
    model_config = {"extra": "forbid"}

    descripcion: str = Field(..., min_length=1)
    fuente: Literal["APA7", "PERFIL"]
    referencia: str = Field(..., min_length=1)

    @field_validator("referencia")
    @classmethod
    def ref_no_vacia(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("referencia no puede estar vacia")
        return v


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


class FichaSeccion(BaseModel):
    model_config = {"extra": "forbid"}

    proposito: str = Field(..., min_length=1)
    debe_llevar: list[str] = Field(default_factory=list)
    no_debe_llevar: list[str] = Field(default_factory=list)
    extension: Extension
    errores_comunes: list[str] = Field(default_factory=list)
    criterios: list["Criterio"] = Field(default_factory=list)

    @field_validator("criterios")
    @classmethod
    def criterios_tienen_fuente(cls, v: list) -> list:
        for c in v:
            if not c.fuente or not c.referencia.strip():
                raise ValueError("Cada criterio debe tener fuente y referencia no vacia")
        return v


# Para que la forward reference funcione
FichaSeccion.model_rebuild()