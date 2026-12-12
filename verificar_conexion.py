"""Verifica que Amauta puede conectarse a cada servicio. Solo usa la librería estándar.
Uso:  uv run python verificar_conexion.py
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def cargar_env(ruta=".env"):
    p = Path(ruta)
    if not p.exists():
        print("ERROR: no existe .env (copia .env.example como .env y pega tus claves)")
        return
    for linea in p.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#") and "=" in linea:
            k, v = linea.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def probar(nombre, url, headers=None, obligatorio=False, clave=None):
    if clave is not None and not os.environ.get(clave):
        estado = "FALTA CLAVE" if obligatorio else "omitido (sin clave)"
        print(f"[{'XX' if obligatorio else '--'}] {nombre}: {estado} ({clave})")
        return not obligatorio
    req = urllib.request.Request(url, headers={"User-Agent": "Amauta/0.1", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            json.loads(r.read().decode("utf-8"))
            print(f"[OK] {nombre}")
            return True
    except urllib.error.HTTPError as e:
        if e.code == 429:
            print(f"[OK] {nombre}: responde, pero con límite de uso (429). Normal sin clave.")
            return True
        print(f"[{'XX' if obligatorio else '!!'}] {nombre}: error HTTP {e.code} (¿clave incorrecta?)")
    except Exception as e:  # red, DNS, timeout
        print(f"[{'XX' if obligatorio else '!!'}] {nombre}: sin conexión ({e})")
    return not obligatorio


def main():
    cargar_env()
    env = os.environ.get
    mail = urllib.parse.quote(env("CONTACTO_EMAIL", "") or "")
    oa_key = f"&api_key={env('OPENALEX_API_KEY')}" if env("OPENALEX_API_KEY") else ""
    s2_h = {"x-api-key": env("SEMANTIC_SCHOLAR_API_KEY")} if env("SEMANTIC_SCHOLAR_API_KEY") else {}

    print("== Modelos ==")
    r = [
        probar("NVIDIA NIM", "https://integrate.api.nvidia.com/v1/models",
               {"Authorization": f"Bearer {env('NVIDIA_API_KEY', '')}"}, True, "NVIDIA_API_KEY"),
        probar("Groq", "https://api.groq.com/openai/v1/models",
               {"Authorization": f"Bearer {env('GROQ_API_KEY', '')}"}, False, "GROQ_API_KEY"),
        probar("Gemini", f"https://generativelanguage.googleapis.com/v1beta/models?key={env('GEMINI_API_KEY', '')}",
               None, False, "GEMINI_API_KEY"),
    ]
    print("== Fuentes ==")
    r += [
        probar("Crossref", f"https://api.crossref.org/works?query=educacion&rows=1&mailto={mail}", obligatorio=True),
        probar("OpenAlex", f"https://api.openalex.org/works?search=educacion&per-page=1&mailto={mail}{oa_key}", obligatorio=True),
        probar("Semantic Scholar", "https://api.semanticscholar.org/graph/v1/paper/search?query=education&limit=1", s2_h),
        probar("Zotero (web)", f"https://api.zotero.org/users/{env('ZOTERO_USER_ID', '')}/items?limit=1",
               {"Zotero-API-Key": env("ZOTERO_API_KEY", "")}, False, "ZOTERO_API_KEY"),
    ]
    print("== Archivos ==")
    for f in ["csl/apa.csl", "_extensions/wjschne/apaquarto"]:
        ok = Path(f).exists()
        r.append(ok)
        print(f"[{'OK' if ok else 'XX'}] {f}")

    print("\nTODO LISTO para la Fase 1." if all(r) else "\nCorrige las líneas marcadas con XX y vuelve a ejecutar.")


if __name__ == "__main__":
    main()
