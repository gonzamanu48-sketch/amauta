#!/usr/bin/env python3
"""
Verificacion manual de fuentes reales contra APIs.
Uso: uv run python scripts/prueba_real_fuentes.py

Requiere .env con CONTACTO_EMAIL (obligatorio para Crossref/OpenAlex).
NO usa claves de LLM.
"""
import os
import sys
from pathlib import Path

# Forzar UTF-8 en stdout
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# Anadir src al path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from amauta.fuentes import ClienteCrossref, ClienteOpenAlex, ClienteSemanticScholar, ErrorFuente


# DOIs reales conocidos para prueba
DOIS_REALES = [
    "10.1038/nature12373",   # Paper clasico de Nature
    "10.1109/5.771073",      # Paper clasico de IEEE
]

DOI_INVENTADO = "10.9999/inventado12345"

DOI_TITULO_EQUIVOCADO = "10.1038/nature12373"  # Usaremos este con titulo equivocado para test


def probar_doi(cliente, nombre: str, doi: str, titulo_esperado: str = None):
    print(f"\n=== {nombre} ===")
    print(f"DOI: {doi}")
    try:
        meta = cliente.obtener_metadatos_doi(doi)
        if meta is None:
            print(f"  Estado: NO ENCONTRADO (404)")
            return {"estado": "no_encontrado", "motivo": "404"}
        print(f"  Titulo API: {meta.get('titulo')}")
        print(f"  Autores: {meta.get('autores')}")
        print(f"  Ano: {meta.get('anio')}")
        print(f"  Revista: {meta.get('revista')}")
        print(f"  DOI: {meta.get('doi')}")
        print(f"  URL: {meta.get('url')}")
        
        if titulo_esperado:
            from amauta.agentes.verificador import _similitud_titulo
            similitud = _similitud_titulo(titulo_esperado, meta.get('titulo', ''))
            print(f"  Similitud con titulo esperado: {similitud:.2f}")
            if similitud >= 0.85:
                print(f"  -> VERIFICADA")
            else:
                print(f"  -> TITULO NO COINCIDE (similitud={similitud:.2f})")
        
        return {"estado": "ok", "meta": meta}
    except ErrorFuente as e:
        print(f"  Error reintentable: {e} (codigo={e.codigo})")
        return {"estado": "error", "motivo": str(e), "reintentable": e.reintentable}
    except Exception as e:
        print(f"  Error: {e}")
        return {"estado": "error", "motivo": str(e)}


def main():
    print("=" * 60)
    print("PRUEBA REAL DE FUENTES ACADEMICAS")
    print("=" * 60)
    
    # Verificar .env
    from dotenv import load_dotenv
    load_dotenv()
    
    email = os.environ.get("CONTACTO_EMAIL")
    if not email:
        print("ERROR: CONTACTO_EMAIL no configurado en .env")
        sys.exit(1)
    # NO imprimir el email
    
    # Inicializar clientes
    crossref = ClienteCrossref()
    openalex = ClienteOpenAlex()
    semantic = ClienteSemanticScholar()
    
    print("\nClientes inicializados:")
    print(f"  Crossref: email={'configurado' if crossref.email else 'sin email'}")
    print(f"  OpenAlex: email={'configurado' if openalex.email else 'sin email'}, api_key={'si' if openalex.api_key else 'no'}")
    print(f"  Semantic Scholar: api_key={'si' if semantic.api_key else 'no'}")
    
    # Probar DOIs reales
    resultados = {}
    
    print("\n" + "=" * 60)
    print("DOIS REALES CONOCIDOS")
    print("=" * 60)
    
    for doi in DOIS_REALES:
        # Probar con Crossref primero
        r = probar_doi(crossref, "Crossref", doi)
        resultados[f"crossref:{doi}"] = r
        
        # Probar con OpenAlex
        r = probar_doi(openalex, "OpenAlex", doi)
        resultados[f"openalex:{doi}"] = r
        
        # Probar con Semantic Scholar
        r = probar_doi(semantic, "Semantic Scholar", doi)
        resultados[f"semantic:{doi}"] = r
    
    # DOI inventado
    print("\n" + "=" * 60)
    print("DOI INVENTADO (debe fallar)")
    print("=" * 60)
    
    for cliente, nombre in [(crossref, "Crossref"), (openalex, "OpenAlex"), (semantic, "Semantic Scholar")]:
        r = probar_doi(cliente, nombre, DOI_INVENTADO)
        resultados[f"{nombre}:{DOI_INVENTADO}"] = r
    
    # DOI real con titulo equivocado
    print("\n" + "=" * 60)
    print("DOI REAL CON TITULO EQUIVOCADO (debe dar titulo_no_coincide)")
    print("=" * 60)
    
    # Usamos un titulo completamente diferente
    titulo_falso = "Este titulo no tiene nada que ver con el articulo real"
    for cliente, nombre in [(crossref, "Crossref"), (openalex, "OpenAlex"), (semantic, "Semantic Scholar")]:
        print(f"\n--- {nombre} ---")
        print(f"DOI: {DOIS_REALES[0]}")
        print(f"Titulo citado (falso): {titulo_falso}")
        try:
            meta = cliente.obtener_metadatos_doi(DOIS_REALES[0])
            if meta:
                from amauta.agentes.verificador import _similitud_titulo
                similitud = _similitud_titulo(titulo_falso, meta.get('titulo', ''))
                print(f"  Titulo API: {meta.get('titulo')}")
                print(f"  Similitud: {similitud:.2f}")
                if similitud >= 0.85:
                    print(f"  -> VERIFICADA (inesperado!)")
                else:
                    print(f"  -> TITULO NO COINCIDE (similitud={similitud:.2f})")
            else:
                print(f"  No encontrado (404)")
        except Exception as e:
            print(f"  Error: {e}")
    
    # Resumen
    print("\n" + "=" * 60)
    print("RESUMEN")
    print("=" * 60)
    for key, val in resultados.items():
        estado = val.get("estado", "desconocido")
        motivo = val.get("motivo", "")
        print(f"  {key}: {estado} {motivo}")


if __name__ == "__main__":
    main()