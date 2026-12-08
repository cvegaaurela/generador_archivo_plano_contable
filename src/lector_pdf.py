"""Extrae encabezado, líneas y totales de una factura PDF con texto."""
import re
from datetime import datetime
from pathlib import Path

from pypdf import PdfReader

from comunes import a_numero, normalizar

MONTO = r"\$?\s*(\d[\d.,]*)"
LINEA = re.compile(
    r"^\s*(?P<desc>\S.*?)\s{2,}(?P<cant>\d+(?:[.,]\d+)?)\s+" + MONTO.replace("(", "(?P<unit>", 1)
    + r"\s+(?:(?P<iva>\d{1,2})\s*%\s+)?" + MONTO.replace("(", "(?P<total>", 1) + r"\s*$"
)


def _buscar(patron: str, texto: str) -> str:
    m = re.search(patron, texto, re.IGNORECASE | re.MULTILINE)
    return m.group(1).strip() if m else ""


def _fecha(texto: str) -> str:
    cruda = _buscar(r"fecha(?:\s+de)?(?:\s+(?:emisi[oó]n|expedici[oó]n|factura))?\s*:?\s*(\d{1,4}[/-]\d{1,2}[/-]\d{1,4})", texto)
    for formato in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(cruda, formato).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return ""


def _total(etiqueta: str, texto: str) -> float | None:
    valor = _buscar(rf"^\s*(?:.*\s{{2,}})?(?:{etiqueta})(?:\s*\(?\d{{1,2}}\s*%\)?)?\s*:?\s*{MONTO}\s*$", texto)
    return a_numero(valor) if valor else None


def leer_factura(ruta: Path, mi_nit: str) -> dict:
    paginas = PdfReader(ruta).pages
    texto = "\n".join(p.extract_text(extraction_mode="layout") or "" for p in paginas)
    factura = {"archivo": ruta.name, "origen": "pdf", "lineas": [], "texto": normalizar(texto)}

    nits = [re.sub(r"\D", "", n) for n in re.findall(r"NIT\.?\s*:?\s*([\d.]{6,15})", texto, re.IGNORECASE)]
    factura["nit"] = next((n for n in nits if n != mi_nit), "")
    primera = next((l.strip() for l in texto.splitlines() if l.strip()), "")
    factura["proveedor"] = _buscar(r"(?:proveedor|raz[oó]n social|emisor)\s*:\s*(.+?)(?:\s{2,}|$)", texto) or primera
    factura["numero"] = _buscar(r"factura(?:\s+electr[oó]nica)?(?:\s+de\s+venta)?\s*(?:no\.?|n[°º]|#|:)\s*:?\s*([A-Z]{0,6}[- ]?\d+)", texto)
    factura["fecha"] = _fecha(texto)
    factura["subtotal"] = _total("sub ?total", texto)
    factura["iva"] = _total("(?:total )?iva", texto)
    factura["total"] = _total("total a pagar|total factura|valor total|total", texto)

    for renglon in texto.splitlines():
        m = LINEA.match(renglon)
        if not m:
            continue
        base = a_numero(m["total"])
        iva_pct = float(m["iva"] or 0)
        factura["lineas"].append({
            "descripcion": re.sub(r"\s+", " ", m["desc"]),
            "cantidad": a_numero(m["cant"]),
            "valor_unitario": a_numero(m["unit"]),
            "base": base,
            "iva_pct": iva_pct,
            "iva": round(base * iva_pct / 100, 2),
        })
    return factura


def validar(f: dict) -> list[str]:
    """Devuelve los problemas encontrados. Lista vacía = la factura cuadra."""
    if f["origen"] == "pdf" and len(f["texto"]) < 20:
        return ["PDF sin texto (escaneado o foto): digitar a mano"]
    problemas = [f"No se encontró {c}" for c in ("nit", "numero", "fecha") if not f[c]]
    problemas += f.get("problemas_xml", [])
    if not f["lineas"]:
        return problemas + ["No se reconocieron líneas de detalle"]
    for l in f["lineas"]:
        if abs(l["cantidad"] * l["valor_unitario"] - l["base"]) > 1:
            problemas.append(f"Cantidad x unitario no da el total: {l['descripcion']}")
    suma_base = sum(l["base"] for l in f["lineas"])
    suma_iva = sum(l["iva"] for l in f["lineas"])
    for nombre, leido, calculado in (
        ("subtotal", f["subtotal"], suma_base),
        ("IVA", f["iva"], suma_iva),
        ("total", f["total"], suma_base + suma_iva),
    ):
        if leido is None:
            problemas.append(f"No se encontró el {nombre} de la factura")
        elif abs(leido - calculado) > 2:
            problemas.append(f"{nombre} no cuadra: factura {leido:,.0f} vs líneas {calculado:,.0f}")
    return problemas
