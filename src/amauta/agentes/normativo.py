import yaml
from pathlib import Path
from typing import Optional
from ..normas.ficha import FichaSeccion
from ..normas.perfil import PerfilInstitucional
from ..state import EstadoMonografia


class ErrorNormativo(Exception):
    def __init__(self, mensaje: str, faltantes: Optional[list[str]] = None):
        self.faltantes = faltantes or []
        super().__init__(mensaje)


class Normativo:
    def __init__(self, perfil_nombre: str, base_path: Optional[Path] = None):
        self.perfil_nombre = perfil_nombre
        self.base_path = base_path or Path("normas")

    def _cargar_perfil(self) -> PerfilInstitucional:
        perfil_path = self.base_path / "perfiles" / f"{self.perfil_nombre}.yaml"
        if not perfil_path.exists():
            raise ErrorNormativo(f"Perfil no encontrado: {perfil_path}")
        with open(perfil_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if not data:
            raise ErrorNormativo(f"Perfil vacio: {perfil_path}")
        try:
            return PerfilInstitucional(**data)
        except Exception as e:
            raise ErrorNormativo(f"Error validando perfil {self.perfil_nombre}: {e}")

    def _cargar_ficha(self, ficha_id: str) -> FichaSeccion:
        ficha_path = self.base_path / "apa7" / "secciones" / f"{ficha_id}.yaml"
        if not ficha_path.exists():
            raise ErrorNormativo(
                f"Ficha no encontrada: {ficha_path}",
                faltantes=[ficha_id]
            )
        with open(ficha_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if not data:
            raise ErrorNormativo(f"Ficha vacia: {ficha_path}")
        try:
            return FichaSeccion(**data)
        except Exception as e:
            raise ErrorNormativo(f"Error validando ficha {ficha_id}: {e}")

    def cargar(self) -> dict:
        perfil = self._cargar_perfil()
        
        fichas = {}
        faltantes = []
        for seccion in perfil.secciones:
            ficha_id = seccion.ficha_requerida
            try:
                ficha = self._cargar_ficha(ficha_id)
                fichas[ficha_id] = ficha
            except ErrorNormativo as e:
                if e.faltantes:
                    faltantes.extend(e.faltantes)
                else:
                    raise
        
        if faltantes:
            raise ErrorNormativo(
                f"Faltan {len(faltantes)} fichas requeridas para el perfil {self.perfil_nombre}",
                faltantes=faltantes
            )
        
        secciones_ordenadas = [s.nombre for s in perfil.secciones]
        
        return {
            "perfil": perfil,
            "fichas": fichas,
            "secciones_ordenadas": secciones_ordenadas
        }


def cargar_normativo(perfil_nombre: str, estado: Optional[EstadoMonografia] = None, base_path: Optional[Path] = None) -> dict:
    normativo = Normativo(perfil_nombre, base_path=base_path)
    resultado = normativo.cargar()
    
    if estado:
        estado.fichas_ap7 = {k: v.model_dump() for k, v in resultado["fichas"].items()}
        estado.perfil_institucional = resultado["perfil"].model_dump()
        estado.esquema = {"secciones": resultado["secciones_ordenadas"]}
    
    return resultado