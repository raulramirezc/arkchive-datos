# ARKCHIVE · Datos

Mapas y catálogos oficiales de México, preparados para usarse sin internet en la app ARKCHIVE. Aquí no hay código de la app ni datos de personas.

Los paquetes están en la publicación [`datos`](../../releases/tag/datos). `catalogo.json` lista cada archivo con su edición, tamaño y huella SHA-256.

| Paquete | Origen | Licencia o condiciones |
|---|---|---|
| `salud` | Catálogo CLUES, Dirección General de Información en Salud (Secretaría de Salud) | Libre uso MX, se cita la fuente |
| `calles_XX`, `sitios_XX`, `emergencia` | Directorio Estadístico Nacional de Unidades Económicas (DENUE), INEGI | Términos de libre uso de la información del INEGI |
| `caminos_XX`, `caminos_mx`, `via` | Red Nacional de Caminos, INEGI, SICT e IMT | Términos de libre uso de la información del INEGI |
| `elevacion15_XX` | Continuo de Elevaciones Mexicano 4.0, INEGI; complemento Copernicus | Términos de libre uso de la información del INEGI |
| `elevacion30_XX` | Copernicus DEM GLO-30 © DLR e.V. 2010-2014 y © Airbus Defence and Space GmbH 2014-2018, Unión Europea y ESA | Licencia de Copernicus DEM |
| `mapa_XX` | © Colaboradores de OpenStreetMap, preparado por Protomaps | ODbL 1.0 |
| `agua`, `refugios` | © Colaboradores de OpenStreetMap | ODbL 1.0 |
| `gas` | Precios vigentes de gasolinas y diésel, Comisión Nacional de Energía | Datos abiertos |

`XX` es la clave de la entidad federativa en el Marco Geoestadístico (01 a 32).

## Cómo se arma

El flujo «Datos» se ejecuta el día 21 de cada mes y también a mano (Actions › Datos › Run workflow). Se elige qué armar y para qué entidades. Los programas están en `programas/`.

Los datos se transforman, se recortan y se resumen. Para fines oficiales consulte siempre la fuente original.
