# Recibos de caja en Siigo Nube

Crea los recibos de caja de los pagos de clientes en Siigo Nube a partir del
archivo de pagos (por ejemplo `pagos diciembre 2026.xlsx`).

## Qué hace

1. Lee el archivo de pagos: fecha, NIT o cliente, banco, valor y facturas.
2. Busca el cliente y sus facturas pendientes en Siigo.
3. Elige las facturas:
   - las que indicó el cliente, si vienen en el archivo;
   - si no, las más antiguas pendientes.
4. Revisa que el valor cuadre:
   - **OK**: el pago cuadra con las facturas.
   - **ABONO**: pago parcial; la factura más reciente queda con saldo.
   - **RETENCION**: la diferencia corresponde a una retención configurada
     (retefuente, reteIVA, reteICA). Se deja para registrar con retenciones.
   - **REVISAR**: no cuadra, falta el cliente o el banco, etc.
5. Muestra el plan y **solo crea en Siigo los OK y ABONO después de confirmar**.

## Preparación (una sola vez)

1. **Credenciales de la API de Siigo**: en Siigo Nube, *Configuración → Alianzas
   e integraciones → Credenciales de integración*. Escríbalas en el archivo
   `.env` (no se sube a GitHub) como `SIIGO_USERNAME` (usuario/correo) y
   `SIIGO_ACCESS_KEY` (llave de acceso).
2. `pip install -r requirements.txt`
3. Copie `config.ejemplo.json` a `config.json` y ejecute:

   ```bash
   python recibos_caja.py configurar
   ```

   Ponga en `config.json` el `id` del tipo de recibo de caja (`documento_rc_id`)
   y el `id` de la forma de pago de cada banco, con el nombre del banco tal como
   lo escribe en el archivo de pagos. Ajuste las retenciones y porcentajes que
   le aplican sus clientes.

## Uso diario

```bash
python recibos_caja.py revisar "pagos diciembre 2026.xlsx" --desde 2026-12-10 --hasta 2026-12-10
```

```bash
python recibos_caja.py crear plan_recibos.json
```

## Archivo de pagos

Se reconocen encabezados como: `Fecha`, `NIT`, `Cliente`, `Banco`, `Valor`,
`Facturas`, `Observaciones`. En la columna de facturas se pueden escribir varias:
`FV-1-120, 121`.
