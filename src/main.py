"""Lee las facturas (XML en data/xml/ y PDF en data/) y genera el Excel y el archivo plano en salida/."""
import re
from pathlib import Path

import exportar
from comunes import RAIZ, leer_ajustes, leer_tabla
from lector_pdf import leer_factura, validar
from lector_xml import leer_factura_xml
from retenciones import asiento, liquidar


def _archivos(carpeta: Path, extension: str) -> list[Path]:
    if not carpeta.is_dir():
        return []
    return sorted(p for p in carpeta.iterdir() if p.suffix.lower() == extension)


def _clave(f: dict) -> tuple[str, str]:
    """Identifica una factura aunque el PDF escriba PE-1001 y el XML PE1001."""
    return f.get("nit", ""), re.sub(r"[^A-Z0-9]", "", f.get("numero", "").upper())


def main() -> None:
    ajustes = leer_ajustes()
    reglas = leer_tabla("reglas_retencion.csv")
    proveedores = leer_tabla("proveedores.csv")
    diseno = leer_tabla("plano.csv")
    # Los XML van primero: si una factura llega en los dos formatos, manda el XML
    archivos = _archivos(RAIZ / "data" / "xml", ".xml") + _archivos(RAIZ / "data", ".pdf")
    if not archivos:
        raise SystemExit("No hay facturas: pon los PDF en data/ y los XML en data/xml/")

    general, resumen, asientos, vistas = [], [], [], set()
    claves_xml, nombres_xml = set(), set()
    for ruta in archivos:
        es_xml = ruta.suffix.lower() == ".xml"
        lector = leer_factura_xml if es_xml else leer_factura
        try:
            f = lector(ruta, ajustes["mi_empresa"]["mi_nit"])
        except Exception as error:  # un PDF dañado no debe frenar el lote
            resumen.append({"archivo": ruta.name, "estado": "REVISAR", "observaciones": f"No se pudo abrir: {error}"})
            continue

        if es_xml:
            claves_xml.add(_clave(f))
            nombres_xml.add(ruta.stem.lower())
        elif ruta.stem.lower() in nombres_xml or _clave(f) in claves_xml:
            resumen.append({**f, "retefuente": "", "estado": "OMITIDO", "observaciones": "Ya se leyó desde el XML"})
            continue

        problemas = validar(f)
        notas = []
        if f["lineas"]:
            bloqueos, notas = liquidar(f, reglas, proveedores, ajustes)
            problemas += bloqueos
        clave = _clave(f)
        if all(clave) and clave in vistas:
            problemas.append("Factura duplicada (mismo NIT y número)")
        vistas.add(clave)

        estado = "REVISAR" if problemas else "OK"
        resumen.append({**f, "estado": estado, "observaciones": " | ".join(problemas + notas)})
        for linea in f["lineas"]:
            general.append({**f, **linea, "total": linea["base"] + linea["iva"], "estado": estado})
        # Solo lo que cuadra llega al archivo plano
        if estado == "OK":
            filas = asiento(f, reglas, ajustes, len({a["comprobante"] for a in asientos}) + 1)
            assert abs(sum(x["debito"] - x["credito"] for x in filas)) < 3, f"Asiento descuadrado: {ruta.name}"
            asientos += filas

    salida = RAIZ / "salida"
    salida.mkdir(exist_ok=True)
    columnas = [c.strip() for c in ajustes["general"]["columnas"].split(",")]
    columnas_resumen = ["archivo", "origen", "numero", "fecha", "nit", "proveedor", "subtotal", "iva", "total",
                        "retefuente", "reteiva", "reteica", "neto_a_pagar", "estado", "observaciones", "cufe"]
    try:
        exportar.excel(salida / "facturas.xlsx", [
            ("General", columnas, general),
            ("Facturas", columnas_resumen, resumen),
            ("Asiento", [d["campo"] for d in diseno], asientos),
        ])
        exportar.plano(salida / "plano_contable.csv", asientos, diseno, ajustes)
    except PermissionError:
        raise SystemExit("Cierra los archivos de salida/ en Excel y vuelve a ejecutar.")

    buenas = sum(r["estado"] == "OK" for r in resumen)
    omitidas = sum(r["estado"] == "OMITIDO" for r in resumen)
    revisar = len(resumen) - buenas - omitidas
    print(f"Archivos leídos: {len(resumen)} | OK: {buenas} | Por revisar: {revisar} | PDF repetidos de un XML: {omitidas}")
    for r in resumen:
        if r["estado"] == "REVISAR":
            print(f"  - {r['archivo']}: {r['observaciones']}")
    print(f"Resultados en: {salida}")


if __name__ == "__main__":
    main()
