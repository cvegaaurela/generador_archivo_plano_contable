"""Lee la factura electrónica DIAN (UBL 2.1), suelta o dentro de un AttachedDocument."""
import xml.etree.ElementTree as ET
from pathlib import Path

NS = {
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
}


def _abrir(contenido: bytes) -> ET.Element:
    # Una factura legítima no trae DOCTYPE; así se evitan XML maliciosos
    if b"<!DOCTYPE" in contenido:
        raise ValueError("XML con DOCTYPE: se rechaza por seguridad")
    return ET.fromstring(contenido)


def _tipo(nodo: ET.Element) -> str:
    return nodo.tag.split("}")[-1]


def _factura_interna(raiz: ET.Element) -> ET.Element:
    """La DIAN suele entregar un contenedor con la factura como texto adentro."""
    if _tipo(raiz) != "AttachedDocument":
        return raiz
    for nodo in raiz.findall("cac:Attachment/cac:ExternalReference/cbc:Description", NS):
        texto = (nodo.text or "").strip()
        if texto:
            # El texto ya está decodificado: se quita la declaración antes de releerlo
            if texto.startswith("<?xml"):
                texto = texto.split("?>", 1)[1].strip()
            return _abrir(texto.encode("utf-8"))
    raise ValueError("El contenedor no trae la factura adentro")


def _texto(nodo: ET.Element, ruta: str) -> str:
    return (nodo.findtext(ruta, "", NS) or "").strip()


def _numero(nodo: ET.Element, ruta: str) -> float | None:
    valor = _texto(nodo, ruta)
    return float(valor) if valor else None


def _impuestos(nodo: ET.Element):
    """(código, porcentaje, valor) de cada impuesto del nodo. 01 = IVA."""
    for sub in nodo.findall("cac:TaxTotal/cac:TaxSubtotal", NS):
        yield (
            _texto(sub, "cac:TaxCategory/cac:TaxScheme/cbc:ID"),
            _numero(sub, "cac:TaxCategory/cbc:Percent") or 0.0,
            _numero(sub, "cbc:TaxAmount") or 0.0,
        )


def leer_factura_xml(ruta: Path, mi_nit: str) -> dict:
    doc = _factura_interna(_abrir(ruta.read_bytes()))
    if _tipo(doc) != "Invoice":
        raise ValueError(f"No es una factura de venta ({_tipo(doc)})")

    emisor = doc.find("cac:AccountingSupplierParty", NS)
    if emisor is None:
        raise ValueError("La factura no identifica al emisor")
    fiscal = "cac:Party/cac:PartyTaxScheme/"
    responsabilidades = _texto(emisor, fiscal + "cbc:TaxLevelCode").split(";")
    totales = "cac:LegalMonetaryTotal/"

    factura = {
        "archivo": ruta.name,
        "origen": "xml",
        "texto": "",
        "lineas": [],
        "numero": _texto(doc, "cbc:ID"),
        "fecha": _texto(doc, "cbc:IssueDate"),
        "cufe": _texto(doc, "cbc:UUID"),
        "nit": _texto(emisor, fiscal + "cbc:CompanyID"),
        "proveedor": _texto(emisor, fiscal + "cbc:RegistrationName"),
        "tipo_persona": "natural" if _texto(emisor, "cbc:AdditionalAccountID") == "2" else "juridica",
        "autorretenedor": "O-15" in responsabilidades,
        "regimen_simple": "O-47" in responsabilidades,
        "subtotal": _numero(doc, totales + "cbc:LineExtensionAmount"),
        "total": _numero(doc, totales + "cbc:PayableAmount"),
        "iva": sum(valor for codigo, _, valor in _impuestos(doc) if codigo == "01"),
    }

    problemas = []
    cliente = _texto(doc, "cac:AccountingCustomerParty/" + fiscal + "cbc:CompanyID")
    if cliente != mi_nit:
        problemas.append(f"La factura está a nombre del NIT {cliente}, no del tuyo (ver mi_nit en ajustes.ini)")
    if _texto(doc, "cbc:DocumentCurrencyCode") not in ("", "COP"):
        problemas.append("Factura en moneda extranjera")
    if any(codigo != "01" and valor for codigo, _, valor in _impuestos(doc)):
        problemas.append("Tiene impuestos distintos de IVA (ej. impoconsumo): registrar a mano")
    if _numero(doc, totales + "cbc:AllowanceTotalAmount") or _numero(doc, totales + "cbc:ChargeTotalAmount"):
        problemas.append("Tiene descuentos o cargos globales: registrar a mano")
    factura["problemas_xml"] = problemas

    for item in doc.findall("cac:InvoiceLine", NS):
        ivas = [(pct, valor) for codigo, pct, valor in _impuestos(item) if codigo == "01"]
        factura["lineas"].append({
            "descripcion": " ".join(_texto(item, "cac:Item/cbc:Description").split()),
            "cantidad": _numero(item, "cbc:InvoicedQuantity") or 0.0,
            "valor_unitario": _numero(item, "cac:Price/cbc:PriceAmount") or 0.0,
            "base": _numero(item, "cbc:LineExtensionAmount") or 0.0,
            "iva_pct": ivas[0][0] if ivas else 0.0,
            "iva": sum(valor for _, valor in ivas),
        })
    return factura
