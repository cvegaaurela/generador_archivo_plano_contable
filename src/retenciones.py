"""Clasifica cada línea, calcula retenciones y arma el asiento contable."""
import re
from collections import defaultdict

from comunes import a_numero, normalizar


def clasificar(descripcion: str, reglas: list[dict], por_defecto: str) -> str:
    """Gana la palabra clave que aparece primero: en "flete de mercancia" manda "flete".

    Si dos empiezan en el mismo punto, gana la más larga. Si nada coincide, usa el concepto del proveedor.
    """
    texto = normalizar(descripcion)
    candidatos = []
    for regla in reglas:
        for clave in map(normalizar, regla["palabras_clave"].split("|")):
            hallazgo = clave and re.search(rf"\b{re.escape(clave)}(?:s|es)?\b", texto)
            if hallazgo:
                candidatos.append((hallazgo.start(), -len(clave), regla["concepto"]))
    return min(candidatos)[2] if candidatos else por_defecto


def _pesos(valor: float) -> int:
    return int(valor + 0.5)


def liquidar(f: dict, reglas: list[dict], proveedores: list[dict], ajustes) -> tuple[list[str], list[str]]:
    """Completa la factura con retenciones. Devuelve (bloqueos, notas)."""
    empresa, imp = ajustes["mi_empresa"], ajustes["impuestos"]
    bloqueos, notas = [], []
    prov = next((p for p in proveedores if p["nit"] == f["nit"]), None)
    if prov is None:
        notas.append("Proveedor nuevo: agrégalo a proveedores.csv (se usaron valores por defecto)")
        prov = {}
    if prov.get("nombre"):
        f["proveedor"] = prov["nombre"]

    declarante = prov.get("declarante", "si" if empresa.getboolean("asumir_declarante") else "no") == "si"
    natural = (prov.get("tipo_persona") or f.get("tipo_persona")) == "natural"
    simple = prov.get("regimen_simple") == "si" or f.get("regimen_simple", False)
    autorretenedor = prov.get("autorretenedor") == "si" or f.get("autorretenedor", False)
    # El texto puede decir "no somos autorretenedores": no se decide solo, se pide confirmar
    if not prov and re.search(r"regimen simple|autorretenedor", f["texto"]):
        bloqueos.append("La factura menciona Régimen Simple o autorretenedor: regístralo en proveedores.csv")
    agente = empresa.getboolean("es_agente_retencion")

    if f["fecha"] and not imp["vigente_desde"] <= f["fecha"] <= imp["vigente_hasta"]:
        bloqueos.append("Fecha fuera de la vigencia de las tarifas configuradas")

    tabla = {r["concepto"]: r for r in reglas}
    base_por_concepto = defaultdict(float)
    for linea in f["lineas"]:
        linea["concepto"] = clasificar(linea["descripcion"], reglas, prov.get("concepto_por_defecto", ""))
        if linea["concepto"] not in tabla:
            linea["concepto"] = "sin_clasificar"
            bloqueos.append(f"Concepto sin clasificar: {linea['descripcion']}")
        base_por_concepto[linea["concepto"]] += linea["base"]

    f["detalle_retencion"] = {}
    for concepto, base in base_por_concepto.items():
        regla = tabla.get(concepto)
        tarifa = 0.0
        if regla:
            minimo = a_numero(regla["base_minima_uvt"]) * imp.getfloat("uvt")
            columna = "tarifa_declarante" if declarante else "tarifa_no_declarante"
            if natural and regla.get("tarifa_persona_natural"):
                columna = "tarifa_persona_natural"
            if not agente:
                notas.append("No eres agente de retención: no se retiene")
            elif simple:
                notas.append("Proveedor en Régimen Simple: sin retefuente")
            elif autorretenedor:
                notas.append("Proveedor autorretenedor: sin retefuente")
            elif base < minimo:
                notas.append(f"{concepto}: no supera la base mínima")
            else:
                tarifa = float(regla[columna].replace(",", "."))
        f["detalle_retencion"][concepto] = {"base": base, "tarifa": tarifa, "valor": _pesos(base * tarifa / 100)}

    for linea in f["lineas"]:
        linea["tarifa_retefuente"] = f["detalle_retencion"][linea["concepto"]]["tarifa"]
        linea["retefuente"] = _pesos(linea["base"] * linea["tarifa_retefuente"] / 100)

    f["retefuente"] = sum(d["valor"] for d in f["detalle_retencion"].values())
    retiene = f["retefuente"] > 0
    iva = sum(l["iva"] for l in f["lineas"])
    base_total = sum(l["base"] for l in f["lineas"])
    # ReteIVA y ReteICA: criterio simplificado, ver README
    f["reteiva"] = _pesos(iva * imp.getfloat("reteiva_porcentaje") / 100) if retiene and imp.getboolean("reteiva_activa") else 0
    f["reteica"] = _pesos(base_total * imp.getfloat("reteica_por_mil") / 1000) if agente else 0
    f["neto_a_pagar"] = round(base_total + iva - f["retefuente"] - f["reteiva"] - f["reteica"], 2)
    return list(dict.fromkeys(bloqueos)), list(dict.fromkeys(notas))


def asiento(f: dict, reglas: list[dict], ajustes, consecutivo: int) -> list[dict]:
    """Partida doble de una factura de compra."""
    cuentas = ajustes["cuentas"]
    tabla = {r["concepto"]: r for r in reglas}
    responsable = ajustes["mi_empresa"].getboolean("responsable_iva")
    filas = []

    def agregar(cuenta, detalle, debito=0, credito=0, base=0):
        if debito or credito:
            filas.append({"comprobante": consecutivo, "fecha": f["fecha"], "numero": f["numero"], "cuenta": cuenta,
                          "nit": f["nit"], "proveedor": f["proveedor"], "detalle": detalle,
                          "debito": round(debito, 2), "credito": round(credito, 2), "base": round(base, 2)})

    for concepto, d in f["detalle_retencion"].items():
        iva_costo = 0 if responsable else sum(l["iva"] for l in f["lineas"] if l["concepto"] == concepto)
        agregar(tabla[concepto]["cuenta_gasto"], concepto, debito=d["base"] + iva_costo)
    if responsable:
        agregar(cuentas["iva_descontable"], "IVA descontable", debito=sum(l["iva"] for l in f["lineas"]))
    for concepto, d in f["detalle_retencion"].items():
        agregar(tabla[concepto]["cuenta_retencion"], f"Retefuente {concepto}", credito=d["valor"], base=d["base"])
    agregar(cuentas["reteiva"], "ReteIVA", credito=f["reteiva"])
    agregar(cuentas["reteica"], "ReteICA", credito=f["reteica"])
    agregar(cuentas["proveedores"], "Neto a pagar", credito=f["neto_a_pagar"])
    return filas
