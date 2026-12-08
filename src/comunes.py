"""Utilidades compartidas: números, texto y lectura de configuración."""
import configparser
import csv
import re
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes, para comparar textos."""
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sin_tildes.lower()).strip()


def a_numero(texto: str) -> float | None:
    """Entiende 1.234.567,89 / 1,234,567.89 / 523.740 / 12,5."""
    t = re.sub(r"[^\d.,-]", "", texto or "")
    if not re.search(r"\d", t):
        return None
    if "." in t and "," in t:
        decimal = "." if t.rfind(".") > t.rfind(",") else ","
        t = t.replace("," if decimal == "." else ".", "").replace(decimal, ".")
    else:
        for sep in ".,":
            if sep in t:
                partes = t.split(sep)
                es_miles = len(partes) > 2 or len(partes[-1]) == 3
                t = t.replace(sep, "" if es_miles else ".")
    try:
        return float(t)
    except ValueError:
        return None


def leer_ajustes() -> configparser.ConfigParser:
    ajustes = configparser.ConfigParser()
    ajustes.BOOLEAN_STATES = {"si": True, "sí": True, "no": False}
    if not ajustes.read(RAIZ / "config" / "ajustes.ini", encoding="utf-8-sig"):
        raise SystemExit("Falta config/ajustes.ini")
    return ajustes


def leer_tabla(nombre: str) -> list[dict]:
    ruta = RAIZ / "config" / nombre
    if not ruta.exists():
        raise SystemExit(f"Falta config/{nombre}")
    with ruta.open(encoding="utf-8-sig", newline="") as f:
        muestra = f.readline()
        f.seek(0)
        # Excel guarda con ; o , según la configuración regional
        sep = ";" if muestra.count(";") >= muestra.count(",") else ","
        return [{k: (v or "").strip() for k, v in fila.items() if k} for fila in csv.DictReader(f, delimiter=sep)]
