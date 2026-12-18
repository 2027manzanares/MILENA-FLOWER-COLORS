---
name: recibos-caja-occired-siigo
description: Crear recibos de caja en Siigo Nube a partir de los créditos de la cuenta corriente del Banco de Occidente consultados en OcciRed, con resumen en Excel mensual.
---

# Recibos de caja: OcciRed → Siigo Nube (Flower Colors SAS)

## Reglas que nunca cambian
- En OcciRed SOLO se consulta. Nunca pagos, transferencias, aprobaciones, autorizaciones ni cambios.
- Ningún recibo de caja se crea en Siigo sin aprobación del usuario. Solo se crean los de pagos identificados; los "sin identificar" esperan a que el usuario confirme el cliente.
- No escribir contraseñas ni claves. Si OcciRed o Siigo piden iniciar sesión, pedirle al usuario que entre y escriba "listo".

## 1. Leer los créditos en OcciRed (pestaña de Chrome)
1. Consultas → Movimientos → **Detalles de movimientos**.
2. Tipo Producto: Cuenta Corriente. Nombre Producto: CTE5739.
3. Período: en el calendario elegir **Personalizado**, luego el día pedido dos veces (inicio y fin) y Confirmar. Consultar.
4. **Registros por página = 50** (o más) y leer el texto de la página. Quedarse con las filas con Créditos > 0.
5. Abrir el Detalle de cada crédito para el número de documento. Los ACH y QR no traen el nombre del pagador (Referencias N/A).
6. Consultas → **Transferencias recibidas AVAL** del mismo día: trae Nombre Originador y NIT.

## 2. Cruzar con Siigo Nube (pestaña de Chrome)
1. Reportes → **Cuentas por cobrar/pagar detallada por documento** (Saldos por cobrar, COP). Items por página = 100 y recorrer todas las páginas para tener toda la cartera.
2. Pago con nombre/NIT: buscar sus facturas pendientes; usar las que el cliente indicó o, si no, las más antiguas.
3. Pago sin nombre: buscar clientes cuyas facturas (una, la suma de las más antiguas, o combinaciones de 2-3) den el valor exacto o con diferencia explicable por retención o centavos. Listar los 2-3 mejores candidatos.
4. Diferencias entre el pago y las facturas:
   - Centavos de MÁS (pagó más): se registran abajo en el recibo como **ajuste al peso**.
   - Centavos de MENOS (pagó menos): se registran en la factura como **descuento comercial condicionado** (Impuestos y descuentos, botón +), para que la factura quede en cero.
   - Diferencia de **$1.000 o más**: revisar si a alguna de las facturas que se están pagando le falta aplicar una retención (renta, ICA, IVA). Si no es retención, estado "Revisar" y consultar al usuario.
5. Verificar que las facturas sigan pendientes y que el cliente no tenga saldo a favor (indicio de recibo ya hecho).
6. Anotar el centro de costos de cada factura. Si alguna NO es de PINTURAS, consultarle al usuario antes de crear ese recibo.

## 3. Excel resumen mensual
Un archivo por mes en **Z:\DESARROLLO ACELERADO DIC 2027\Recibos de caja\**, llamado "NN mes AAAA recibos de caja.xlsx" (número del mes con dos dígitos, sin punto, mes en minúsculas, año): 12 diciembre 2026 recibos de caja.xlsx, 01 enero 2027 recibos de caja.xlsx… Si el archivo del mes no existe, crearlo.
- Una sola hoja, solo 4 columnas: Fecha | Valor banco | Cliente | Posibles facturas
- Cliente identificado: "NOMBRE CLIENTE (NIT xxx)" y sus facturas con valores. Cuando se cree el recibo, agregar " – Recibo RC-1-xxxx".
- Sin identificar: "Sin identificar – posibles clientes: A, B, C" y en Posibles facturas cada candidato con sus facturas y el valor con que coincide.
- Color de toda la fila según el estado: **VERDE** = recibo de caja ya creado; **AMARILLO** = cliente identificado, falta el recibo; **ROJO** = pago sin identificar. Al cambiar el estado, cambiar el color.
- Cada día nuevo se agrega al final del archivo de su mes, con el total al final. Fuente Arial.
- Si la carpeta no está conectada, pedir al usuario conectarla en la app de escritorio (+ → Agregar carpeta).

## 4. Crear los recibos (solo los aprobados)
Crear → Recibo de caja → "Pago o abono a deuda":
- Fecha elaboración: la fecha del pago en el banco.
- Tipo de documento: **RC-1 - Recibo de caja**.
- Cliente: buscar por NIT.
- Forma de pago: **Ingreso Banco Occidente - 11100503 Banco de Occidente Corriente 480-55573-9**.
- Centro de costos (obligatorio): el MISMO de la factura que se paga. Casi siempre es **0001-1 - PINTURAS**. Si es otro centro de costos, consultar al usuario antes de crear el recibo.
- Ingresa el valor recibido: el valor del banco. En Abonos o pagos, poner el pago de cada factura, aplicando las reglas de diferencias del paso 2.4 (ajuste al peso abajo / descuento comercial condicionado en la factura).
- Observaciones y adjuntos: banco, fecha, descripción y número de documento del banco (ej. A201068).
- Guardar, reportar el número del recibo (RC-1-xxxx) y pasar la fila del Excel a verde.
