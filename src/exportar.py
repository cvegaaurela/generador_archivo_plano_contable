"""Escribe el Excel y el archivo plano."""
import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill


def _seguro(valor):
    """Evita que un texto del PDF se ejecute como fórmula en Excel."""
    if isinstance(valor, str) and valor.startswith(("=", "+", "-", "@")):
        return "'" + valor
    return valor


def _hoja(wb: Workbook, titulo: str, columnas: list[str], filas: list[dict]) -> None:
    ws = wb.create_sheet(titulo)
    ws.append(columnas)
    for fila in filas:
        ws.append([_seguro(fila.get(c, "")) for c in columnas])
    for celda in ws[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="1F4E78")
    for columna in ws.columns:
        for celda in columna[1:]:
            if isinstance(celda.value, float) or (isinstance(celda.value, int) and abs(celda.value) >= 1000):
                celda.number_format = "#,##0.00"
        ancho = max(len(str(c.value or "")) for c in columna)
        ws.column_dimensions[columna[0].column_letter].width = min(max(ancho + 3, 10), 60)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def excel(ruta: Path, hojas: list[tuple[str, list[str], list[dict]]]) -> None:
    wb = Workbook()
    wb.remove(wb.active)
    for titulo, columnas, filas in hojas:
        _hoja(wb, titulo, columnas, filas)
    wb.save(ruta)


def plano(ruta: Path, filas: list[dict], diseno: list[dict], ajustes) -> None:
    """Columnas y orden salen de config/plano.csv."""
    opciones = ajustes["plano"]
    decimal = opciones.get("decimal", ",")
    with ruta.open("w", newline="", encoding=opciones.get("codificacion", "utf-8-sig")) as archivo:
        escritor = csv.writer(archivo, delimiter=opciones.get("delimitador", ";"))
        escritor.writerow([d["columna"] for d in diseno])
        for fila in filas:
            salida = []
            for d in diseno:
                valor = fila.get(d["campo"], "")
                if d["campo"] in ("debito", "credito", "base"):
                    valor = f"{valor:.2f}".replace(".", decimal)
                salida.append(_seguro(valor))
            escritor.writerow(salida)
