# Flower Colors SAS: recibos de caja, cartera y Siigo

Proyecto para registrar en Siigo Nube los pagos de clientes que entran al
Banco de Occidente, y para la cartera (estados de cuenta). Responder siempre en español,
con pasos simples: la usuaria no es programadora.

## Reglas que nunca cambian
- En OcciRed (Banco de Occidente) SOLO se consulta. Nunca pagos, transferencias,
  aprobaciones ni cambios.
- Ningún recibo de caja, factura o correo se crea o envía sin aprobación expresa de la usuaria.
  Primero se muestra un resumen en tabla.
- Facturas: se crean SIN enviar a la DIAN ni al correo del cliente, salvo que ella lo pida.
- No escribir ni pedir en el chat contraseñas, tokens ni la llave de Siigo.
- Antes de crear un recibo, verificar que no exista ya (mismo cliente, fecha y valor; facturas
  ya en cero o saldo a favor = probablemente ya registrado).

## Proceso diario de recibos de caja
Seguir la skill `.claude/skills/recibos-caja-occired-siigo/SKILL.md` (`/recibos-caja-occired-siigo`).
Necesita Claude in Chrome (sesión local con `/chrome`) para leer OcciRed. El cruce con
facturas y la creación de recibos se puede hacer por la API de Siigo (más rápido) o en
Siigo Nube por Chrome.

## Datos fijos de Siigo
| Dato | Valor |
| --- | --- |
| Tipo de recibo de caja | RC-1 "1 - Recibo" (document id 16138) |
| Forma de pago Banco Occidente | Ingreso Banco Occidente (id 7116) |
| Pagos en dólares | Caja USD Pintura (id 8153) |
| Otras formas de pago | Bancolombia 415 (7115), Bancolombia 259 (8092), Itaú (7114), Davivienda (8102) |
| Factura de venta pinturas | FV-1 (document id 16139), centro de costos 0001-1 PINTURAS (id 535) |
| Forma de pago de facturas a crédito | Crédito Nacional (id 3719) |

## API de Siigo
- Código: `siigo_api.py` (cliente), `recibos_caja.py` (cruce y creación de recibos),
  `estados_cuenta.py` (estados de cuenta en PDF + correo).
- Credenciales: `SIIGO_USERNAME` y `SIIGO_ACCESS_KEY`, del archivo `.env` (sesión local) o de
  las variables del entorno de nube `milena-flower-colors`. Si Siigo responde 401
  "Incorrect username or password", la llave cambió: pedirle que copie la llave actual de
  Siigo (Configuración → Alianzas e integraciones → Credenciales de integración) en el `.env`
  o en las variables del entorno. En la nube, hay que abrir una conversación nueva.
- `config.json` (no está en git): copiar de `config.ejemplo.json` con `documento_rc_id` 16138 y
  `"Ingreso Banco Occidente": 7116`.

## Reglas de cruce de pagos
1. Facturas que indicó el cliente; si no, las más antiguas pendientes.
2. Diferencias: centavos de más → ajuste al peso; centavos de menos → descuento comercial
   condicionado en la factura; $1.000 o más → revisar retención (renta, ICA, IVA); si no es
   retención, estado Revisar.
3. Pago sin nombre: buscar clientes cuyas facturas pendientes sumen el valor; dar 2-3 candidatos.
4. Si una factura no es del centro de costos PINTURAS, consultar antes.

## Precios al facturar
Usar el precio que ya se le ha facturado a ese cliente por ese producto (historial de
facturas). Se factura por total de kilos.

## Estados de cuenta
`estados_cuenta.py` genera PDF + correo por cliente con saldo. Excluir consumidor final,
empresas relacionadas (Cultivos Manzanares, Constructora San Esteban, Agricolombia: confirmar)
y correos que no son del cliente (flowercolorscolombia, @siigo.com, buzones de factura
electrónica). Mostrar un ejemplo y pedir aprobación antes de enviar.

## Pendientes
Los pendientes del día van en `PENDIENTES.local.md` (local, no se sube a GitHub).
