"""Menú «Preparar»: opciones independientes que se piden por noticia desde el administrador.

Método portable: este paquete no nombra sitios, cuentas ni personas. Lo que depende de cada instalación
(documentos de voz, revisor, conversor a .docx, modelos, topes y precios) está en config/preparar.json.

Cada opción:
- se pide sola (el administrador marca paquetes/<id>.json → opciones.<opcion>.estado = "pedida");
- deja su resultado en el repositorio privado y su estado en el mismo campo;
- no publica nada.

Para sumar una opción: una entrada en config/preparar.json (estado «propuesta» mientras no esté hecha) y un
módulo mesa/preparar/<id>.py con `preparar(raiz, privado, nid, llamar=None) -> dict`. El flujo de Actions y el
administrador no cambian.
"""

from __future__ import annotations

from pathlib import Path

from ..util import leer_json

ESTADOS = ("pedida", "lista", "con_errores", "fallida")


def configuracion(raiz: Path) -> dict:
    return leer_json(Path(raiz) / "config" / "preparar.json", {}) or {}


def opcion(raiz: Path, oid: str) -> dict | None:
    return next((o for o in configuracion(raiz).get("opciones", []) if o.get("id") == oid), None)


def activas(raiz: Path) -> list[str]:
    return [o["id"] for o in configuracion(raiz).get("opciones", []) if o.get("estado") == "activa"]
