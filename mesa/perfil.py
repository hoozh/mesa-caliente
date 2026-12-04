"""Resumen sugerido de una personalidad (pedido de Hoozh, 4 dic 2026; reemplaza a Gemini).

Se dispara desde el administrador («Sugerir resumen») con el flujo «Resumen de perfil». Lee solo lo que Mesa
Caliente ya tiene sobre la persona —registro de noticias, noticias publicadas y, si está el repositorio privado,
el archivo de resultados— y hace una sola llamada a Claude Haiku, sin búsqueda web, para escribir 2 o 3
oraciones. Si no hay datos suficientes lo dice y no inventa nada (sin menciones, ni siquiera llama al modelo).

La sugerencia no se publica: queda en un archivo que el administrador lee para llenar el campo editable; Hoozh
la corrige y guarda. Va al repositorio privado (personalidades/sugerencias/<id>.json) porque puede usar el
archivo de resultados; sin repositorio privado, va a data/perfiles_sugeridos/<id>.json y solo usa datos públicos.
Costo en data/costos.json con tipo «perfil», fuera del tope diario del barrido.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from . import dolares, modelo
from .registro import leer_jsonl
from .util import RAIZ, escribir_json, leer_json

MAX_LINEAS = 40
MAX_CARACTERES = 9000

SISTEMA_PERFIL = """Usted escribe el resumen público de una personalidad del poker para Mesa Caliente, en español neutro.

Recibe todo lo que Mesa Caliente registró sobre esa persona: titulares, bajadas y textos de noticias, y resultados de torneos. No tiene otra información y no debe usar lo que sepa por su cuenta.

Devuelva solo JSON: {"suficiente": true, "resumen": "..."} o {"suficiente": false, "motivo": "..."}

- "resumen": 2 o 3 oraciones que digan quién es en el poker y qué hizo según los textos (resultados, cargos, polémicas, récords), con fechas o cifras solo si están en los textos.
- Nunca invente ni complete: ni nacionalidad, ni edad, ni premios, ni equipos, ni apodos que no estén en los textos. Si un dato no está, no lo mencione y no diga que falta.
- No hable de "los textos", "el registro" ni "la información disponible": escriba el resumen directamente.
- Si los textos no alcanzan para decir con seguridad quién es (por ejemplo, solo una mención al pasar o datos que podrían ser de otra persona), devuelva {"suficiente": false, "motivo": "..."} explicando en una oración qué falta.
- Dólares con "$" pegado y coma de miles ("$110,938"); cantidades con punto de miles ("2.310 inscripciones").
"""


def _norm(t: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFD", t or "")
    return re.sub(r"\s+", " ", "".join(c for c in t if unicodedata.category(c) != "Mn").lower()).strip()


def _menciona(texto: str, nombres: list[str]) -> bool:
    t = f" {_norm(re.sub(r'[^\w$]+', ' ', texto))} "
    return any(n and f" {n} " in t for n in nombres)


def reunir(raiz: Path, privado: Path | None, nombre: str, alias: list[str]) -> dict:
    """Todo lo que Mesa Caliente tiene sobre la persona, de más reciente a más antiguo."""
    raiz = Path(raiz)
    nombres = [_norm(re.sub(r"[^\w$]+", " ", n)) for n in [nombre, *alias] if n and n.strip()]
    lineas, fuentes_usadas = [], set()
    textos = {t.get("id"): t for t in (leer_json(raiz / "docs" / "datos" / "tarjetas.json", {}) or {}).get("tarjetas", [])}
    for h in leer_jsonl(raiz / "data" / "registro" / "hechos.jsonl"):
        jug = " ".join(j.get("nombre", "") for j in h.get("jugadores", []))
        t = textos.get(h.get("id"), {})
        cuerpo = " ".join(x for x in (t.get("bajada") or t.get("resumen") or "", t.get("cuerpo") or "") if x)
        if _menciona(f"{h.get('titulo', '')} {jug} {cuerpo}", nombres):
            lineas.append({"fecha": h.get("fecha", ""), "origen": "noticia publicada", "texto": " ".join(x for x in (h.get("titulo", ""), cuerpo) if x)})
            fuentes_usadas.add("registro")
    if privado:
        for a in leer_jsonl(Path(privado) / "resultados" / "archivo.jsonl"):
            texto = " ".join(x for x in (a.get("titulo", ""), a.get("resumen", "")) if x)
            if _menciona(texto, nombres):
                lineas.append({"fecha": a.get("fecha", ""), "origen": "resultado archivado", "texto": texto})
                fuentes_usadas.add("archivo privado")
    lineas.sort(key=lambda x: x["fecha"], reverse=True)
    return {"lineas": lineas[:MAX_LINEAS], "total": len(lineas), "fuentes": sorted(fuentes_usadas)}


def _numeros(t: str) -> set[str]:
    return {re.sub(r"[.,]", "", n) for n in re.findall(r"\d[\d.,]*\d|\d", t or "")}


def sugerir(raiz: Path, privado: Path | None, pid: str, nombre: str = "", llamar=None,
            ahora: datetime | None = None) -> dict:
    raiz = Path(raiz)
    ahora = ahora or datetime.now(timezone.utc)
    ajustes = leer_json(raiz / "config" / "ajustes.json", {}) or {}
    persona = next((p for p in (leer_json(raiz / "config" / "personalidades.json", {}) or {}).get("personalidades", [])
                    if p.get("id") == pid), None)
    nombre = (persona or {}).get("nombre") or nombre.strip()
    if not nombre:
        raise SystemExit(f"No está la personalidad {pid} y no se indicó un nombre.")
    datos = reunir(raiz, privado, nombre, (persona or {}).get("alias", []))
    salida = {"id": pid, "nombre": nombre, "fecha": ahora.strftime("%Y-%m-%d %H:%M UTC"), "menciones": datos["total"],
              "fuentes": datos["fuentes"], "suficiente": False, "resumen": "", "motivo": "", "avisos": [], "costo_usd": 0.0}
    if not datos["lineas"]:
        salida["motivo"] = "Mesa Caliente no tiene noticias ni resultados con este nombre: no hay datos para un resumen."
        return salida
    material = "\n".join(f"- {x['fecha']} ({x['origen']}): {x['texto']}" for x in datos["lineas"])[:MAX_CARACTERES]
    mensaje = f"Personalidad: {nombre}\n\nLo que Mesa Caliente registró ({datos['total']} menciones):\n{material}"
    nombre_modelo = modelo.modelo_configurado(ajustes)
    texto, uso = (llamar or modelo.llamar_anthropic)(SISTEMA_PERFIL, mensaje, nombre_modelo, ajustes.get("max_tokens_perfil", 400))
    salida["costo_usd"] = modelo.costo_estimado(nombre_modelo, uso.get("tokens_entrada", 0), uso.get("tokens_salida", 0), ajustes)
    salida["uso"] = {"modelo": nombre_modelo, "tokens_entrada": uso.get("tokens_entrada", 0), "tokens_salida": uso.get("tokens_salida", 0)}
    try:
        r = modelo._extraer_json(texto)
    except Exception:
        salida["motivo"] = "La respuesta del modelo no se pudo leer. Pruebe de nuevo."
        return salida
    resumen = dolares.normalizar(re.sub(r"\s+", " ", str(r.get("resumen") or "")).strip())
    if not r.get("suficiente") or not resumen:
        salida["motivo"] = str(r.get("motivo") or "No hay datos suficientes para un resumen fiable.").strip()
        return salida
    # Control sin modelo: cada número del resumen tiene que estar en el material.
    sueltos = sorted(_numeros(resumen) - _numeros(material))
    if sueltos:
        salida["avisos"].append("Cifras que no están en los datos de Mesa Caliente: " + ", ".join(sueltos) + ". Revíselas o quítelas.")
    salida.update(suficiente=True, resumen=resumen)
    return salida


def guardar(raiz: Path, privado: Path | None, salida: dict, pedido: str = "") -> Path:
    salida = {**salida, "pedido": pedido}
    destino = (Path(privado) / "personalidades" / "sugerencias" if privado else Path(raiz) / "data" / "perfiles_sugeridos") / f"{salida['id']}.json"
    escribir_json(destino, salida)
    if salida.get("uso"):
        ruta = Path(raiz) / "data" / "costos.json"
        costos = leer_json(ruta, {"corridas": []}) or {"corridas": []}
        costos["corridas"].append({"fecha": salida["fecha"][:10], "id": f"perfil-{salida['id']}-{salida['fecha'][11:16].replace(':', '')}",
                                   "tipo": "perfil", **salida["uso"], "costo_usd": salida["costo_usd"], "estado": "ok"})
        escribir_json(ruta, costos)
    return destino


def main() -> None:
    ap = argparse.ArgumentParser(description="Sugiere el resumen público de una personalidad con lo que Mesa Caliente ya tiene.")
    ap.add_argument("--id", required=True)
    ap.add_argument("--nombre", default="")
    ap.add_argument("--pedido", default="")
    a = ap.parse_args()
    privado = os.environ.get("MESA_DIR_PRIVADO", "").strip()
    privado = Path(privado) if privado and Path(privado).exists() else None
    salida = sugerir(RAIZ, privado, a.id, a.nombre)
    destino = guardar(RAIZ, privado, salida, a.pedido)
    print(f"Resumen de {salida['nombre']}: {'listo' if salida['suficiente'] else 'sin datos suficientes'}; "
          f"{salida['menciones']} menciones; US$ {salida['costo_usd']:.4f}; guardado en {destino.name}.")


if __name__ == "__main__":
    main()
