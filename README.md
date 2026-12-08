# Facturas de compra a contabilidad

Script en Python para pequeños negocios sin software de automatización: lee facturas de compra en XML (factura electrónica DIAN) o PDF, genera una tabla en Excel, calcula retenciones según una tabla de reglas y deja un archivo plano con el asiento contable.

> Es una ayuda para digitar menos, no reemplaza la revisión de un profesional contable. Las facturas de ejemplo (`ejemplo_*`) son ficticias.

## Uso

1. Instala Python 3.10 o superior.
2. `python -m pip install -r requirements.txt`
3. Ajusta `config/ajustes.ini` (tu NIT, si eres agente de retención, si eres responsable de IVA).
4. Copia los XML en `data/xml/` y los PDF en `data/` (borra los ejemplos). Si el correo trae un `.zip`, descomprímelo primero.
5. `python src/main.py`

## XML o PDF

- **XML (recomendado):** datos exactos, sin depender del diseño de la factura. Lee la factura suelta o dentro del contenedor `AttachedDocument`.
- **PDF:** para cuando no hay XML.
- Si llegan los dos de la misma factura (mismo NIT y número, o mismo nombre de archivo), manda el XML y el PDF queda como `OMITIDO`.
- El XML debe estar a nombre de tu NIT (`mi_nit`); si no, queda en `REVISAR`.
- No se verifica la firma digital ni el estado de la factura ante la DIAN.

## Qué genera

| Archivo | Contenido |
|---|---|
| `salida/facturas.xlsx`, hoja General | Una fila por producto o servicio |
| hoja Facturas | Totales, retenciones, neto y estado de cada factura |
| hoja Asiento | Débitos y créditos |
| `salida/plano_contable.csv` | Archivo para importar al software contable |

**Regla de seguridad:** solo las facturas en estado `OK` entran al plano. Las que están en `REVISAR` (no cuadran, duplicadas, concepto desconocido, sin texto) se quedan fuera y la columna `observaciones` dice por qué.

## Adaptarlo sin programar (`config/`)

| Archivo | Para qué |
|---|---|
| `reglas_retencion.csv` | Tabla de verdad: palabras clave, base mínima, tarifas y cuentas |
| `proveedores.csv` | Datos que la factura no siempre dice: declarante, tipo de persona, autorretenedor, Régimen Simple, concepto habitual |
| `plano.csv` | Nombres y orden de las columnas del archivo plano |
| `ajustes.ini` | Empresa, UVT, vigencia, cuentas, formato del plano y columnas de la hoja General |

El plano es genérico: compara `plano.csv` con la plantilla de importación de tu software y ajústalo.

## Tarifas incluidas

UVT 2026 ($52.374) y bases del Decreto 572 de 2025, para facturas del 1 de julio al 31 de diciembre de 2026. Se consultaron en fuentes secundarias en diciembre de 2026: **verifícalas contra la norma antes de usarlas**. La demanda de nulidad del decreto seguía en curso. Para 2027 hay que actualizar `uvt`, la vigencia y la tabla.

Las cuentas PUC son de ejemplo.

## Limitaciones conocidas

- En PDF: solo con texto. No lee escaneos ni fotos (no hay OCR).
- En PDF reconoce el diseño `Descripción  Cantidad  V.Unitario  [IVA%]  Total`. Otros diseños quedan en `REVISAR`.
- No lee notas crédito ni débito.
- No contabiliza descuentos, impoconsumo, propinas ni AIU. En aseo y vigilancia la retención va sobre el AIU: revisar a mano.
- La base mínima se evalúa por concepto dentro de cada factura.
- Honorarios de persona natural usa 10 %; si supera los topes del 11 %, cambia la regla.
- ReteIVA (usa las bases de retefuente) y ReteICA (sin base mínima ni actividad) están simplificados y vienen desactivados.

## Privacidad

Todo se procesa en tu equipo. No publiques facturas reales ni datos reales de proveedores; `.gitignore` excluye `data/` y `data/xml/` (salvo los ejemplos) y `salida/`.

## Próximas mejoras

1. Leer directamente los `.zip` del correo.
2. Plantillas listas para Alegra, Siigo y World Office.
3. OCR para facturas escaneadas.
