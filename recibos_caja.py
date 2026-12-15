"""Recibos de caja en Siigo Nube a partir del archivo de pagos.

Uso:
  python recibos_caja.py configurar
      Muestra los tipos de recibo de caja y las formas de pago (bancos) de Siigo
      para llenar config.json.

  python recibos_caja.py revisar "pagos diciembre 2026.xlsx" [--desde 2026-12-01] [--hasta 2026-12-31]
      Lee los pagos, busca cliente y facturas en Siigo, revisa que los valores
      cuadren (incluidas retenciones) y guarda el plan en plan_recibos.json.
      NO crea nada en Siigo.

  python recibos_caja.py crear plan_recibos.json
      Crea en Siigo SOLO los recibos con estado OK o ABONO del plan, después de
      confirmar.
"""
import argparse
import datetime as dt
import itertools
import json
import re
import sys
import unicodedata
from pathlib import Path

import openpyxl

from siigo_api import Siigo, SiigoError

AQUI = Path(__file__).parent
CONFIG = AQUI / "config.json"

# Palabras con las que se reconoce cada columna del Excel.
COLUMNAS = {
    "fecha": ["fecha"],
    "nit": ["nit", "identificacion", "cedula", "documento"],
    "cliente": ["cliente", "razon social", "nombre", "tercero"],
    "banco": ["banco", "cuenta", "forma de pago"],
    "valor": ["valor", "monto", "pago", "ingreso", "consignacion"],
    "facturas": ["factura", "facturas", "fv"],
    "observaciones": ["observacion", "nota", "comentario"],
}


def normalizar(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s.lower()).strip()


def solo_digitos(s):
    return re.sub(r"\D", "", str(s or "").split("-")[0])


def cargar_config():
    if not CONFIG.exists():
        sys.exit("No existe config.json. Copie config.ejemplo.json a config.json y llénelo "
                 "(use 'python recibos_caja.py configurar').")
    return json.loads(CONFIG.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- Excel
def leer_pagos(ruta):
    wb = openpyxl.load_workbook(ruta, data_only=True)
    pagos = []
    for ws in wb.worksheets:
        filas = list(ws.iter_rows(values_only=True))
        # Buscar la fila de encabezados en las primeras 15 filas.
        for i, fila in enumerate(filas[:15]):
            mapa = mapear_encabezados(fila)
            if "valor" in mapa and ("nit" in mapa or "cliente" in mapa):
                break
        else:
            continue
        for n, fila in enumerate(filas[i + 1:], start=i + 2):
            reg = {k: fila[c] if c < len(fila) else None for k, c in mapa.items()}
            if reg.get("valor") in (None, "") or not (reg.get("nit") or reg.get("cliente")):
                continue
            reg["hoja"], reg["fila"] = ws.title, n
            pagos.append(reg)
    if not pagos:
        sys.exit("No encontré pagos en el archivo. Revise que tenga encabezados como "
                 "Fecha, Cliente/NIT, Banco, Valor, Facturas.")
    return pagos


def mapear_encabezados(fila):
    mapa = {}
    for c, celda in enumerate(fila):
        h = normalizar(celda)
        if not h:
            continue
        for campo, claves in COLUMNAS.items():
            if campo not in mapa and any(h == k or h.startswith(k) or k in h.split() for k in claves):
                mapa[campo] = c
                break
    return mapa


def a_fecha(v):
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = str(v or "").strip()
    for f in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y"):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def a_numero(v):
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d,.\-]", "", str(v or ""))
    # Formato colombiano: 1.234.567,89
    if "," in s and s.rfind(",") > s.rfind("."):
        s = s.replace(".", "").replace(",", ".")
    elif "," not in s and re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")  # 975.000 -> 975000
    else:
        s = s.replace(",", "")
    return float(s) if s else 0.0


def numeros_factura(v):
    """'FV-1-120, 121 y 125' -> [120, 121, 125]"""
    s = str(v or "")
    if not s.strip():
        return []
    s = re.sub(r"[A-Za-z]+-\d+-", "", s)  # quitar prefijos tipo FV-1-
    return [int(x) for x in re.findall(r"\d+", s)]


# ---------------------------------------------------------------- Siigo
class Datos:
    def __init__(self, siigo):
        self.siigo = siigo
        self._clientes = None
        self._facturas = {}

    def buscar_cliente(self, nit, nombre):
        nit = solo_digitos(nit)
        if nit:
            r = self.siigo.clientes(identification=nit)
            if r:
                return r[0]
        if nombre:
            if self._clientes is None:
                self._clientes = self.siigo.clientes()
            buscado = normalizar(nombre)
            candidatos = [c for c in self._clientes if buscado in normalizar(" ".join(c.get("name") or []))]
            if len(candidatos) == 1:
                return candidatos[0]
        return None

    def facturas_pendientes(self, nit):
        if nit not in self._facturas:
            fs = self.siigo.facturas_cliente(nit)
            fs = [f for f in fs if float(f.get("balance") or 0) > 0.5 and not f.get("annulled")]
            fs.sort(key=lambda f: (f.get("date") or "", f.get("number") or 0))
            self._facturas[nit] = fs
        return self._facturas[nit]


def base_factura(f):
    """Subtotal antes de impuestos (base para retenciones)."""
    base = 0.0
    for it in f.get("items") or []:
        base += float(it.get("price") or 0) * float(it.get("quantity") or 1) - float(it.get("discount") or 0)
    return base or float(f.get("total") or 0)


def iva_factura(f):
    iva = 0.0
    for it in f.get("items") or []:
        for t in it.get("taxes") or []:
            if "iva" in normalizar(t.get("type") or t.get("name")):
                iva += float(t.get("value") or 0)
    return iva


def explicar_retencion(diferencia, facturas, cfg):
    """Busca una combinación de retenciones configuradas que explique la diferencia."""
    tol = cfg.get("tolerancia_pesos", 1000)
    base = sum(base_factura(f) for f in facturas)
    iva = sum(iva_factura(f) for f in facturas)
    opciones = []
    for r in cfg.get("retenciones", []):
        sobre = iva if r.get("sobre") == "iva" else base
        opciones.append((r["nombre"], round(sobre * r["porcentaje"] / 100)))
    for k in range(1, len(opciones) + 1):
        for combo in itertools.combinations(opciones, k):
            if abs(sum(v for _, v in combo) - diferencia) <= tol:
                return [{"nombre": n, "valor": v} for n, v in combo]
    return None


def armar_plan(pago, datos, cfg):
    tol = cfg.get("tolerancia_pesos", 1000)
    p = {
        "origen": f"{pago['hoja']} fila {pago['fila']}",
        "fecha": None, "cliente": None, "nit": None, "banco": str(pago.get("banco") or "").strip(),
        "valor": a_numero(pago.get("valor")), "facturas": [], "retenciones": [],
        "estado": "OK", "motivo": "", "observaciones": str(pago.get("observaciones") or "").strip(),
    }

    def revisar(motivo):
        p["estado"], p["motivo"] = "REVISAR", motivo
        return p

    fecha = a_fecha(pago.get("fecha"))
    if not fecha:
        return revisar("Fecha vacía o no reconocida")
    p["fecha"] = fecha.isoformat()

    bancos = {normalizar(k): v for k, v in cfg.get("bancos", {}).items()}
    if normalizar(p["banco"]) not in bancos:
        return revisar(f"Banco '{p['banco']}' no está en config.json")
    p["forma_pago_id"] = bancos[normalizar(p["banco"])]

    cli = datos.buscar_cliente(pago.get("nit"), pago.get("cliente"))
    if not cli:
        return revisar(f"Cliente no encontrado en Siigo: {pago.get('nit') or ''} {pago.get('cliente') or ''}")
    p["nit"] = cli["identification"]
    p["sucursal"] = cli.get("branch_office", 0)
    p["cliente"] = " ".join(cli.get("name") or [])

    pendientes = datos.facturas_pendientes(p["nit"])
    if not pendientes:
        return revisar("El cliente no tiene facturas pendientes en Siigo")

    pedidas = numeros_factura(pago.get("facturas"))
    if pedidas:
        por_numero = {f.get("number"): f for f in pendientes}
        faltan = [n for n in pedidas if n not in por_numero]
        if faltan:
            return revisar(f"Facturas no pendientes o inexistentes: {faltan}")
        elegidas = [por_numero[n] for n in pedidas]
        p["regla"] = "facturas indicadas por el cliente"
    else:
        elegidas, acumulado = [], 0.0
        for f in pendientes:
            elegidas.append(f)
            acumulado += float(f["balance"])
            if acumulado >= p["valor"] - tol:
                break
        p["regla"] = "facturas más antiguas"

    saldo = sum(float(f["balance"]) for f in elegidas)
    diferencia = round(saldo - p["valor"])
    # El prefijo del documento va en el nombre (FV-1-12270 -> FV-1); el campo "prefix" trae el prefijo electrónico.
    asignado = [{"factura": f.get("name"), "prefijo": (f.get("name") or "").rsplit("-", 1)[0] or f.get("prefix"), "numero": f.get("number"),
                 "fecha_factura": f.get("date"), "centro_costo": f.get("cost_center"), "saldo": float(f["balance"]), "valor": float(f["balance"])}
                for f in elegidas]
    p["facturas"] = asignado

    if abs(diferencia) <= tol:
        dif = round(saldo - p["valor"], 2)
        if dif > 0:
            p["motivo"] = f"Valor cuadra; ${dif:,.2f} de menos van a descuentos comerciales condicionados"
        elif dif < 0:
            return revisar(f"El pago supera las facturas en ${-dif:,.2f}: registrar con ajuste al peso "
                           "(la API no lo admite en este tipo de recibo)")
        else:
            p["motivo"] = "Valor cuadra con las facturas"
        return p
    if diferencia < 0:
        return revisar(f"El pago supera las facturas en ${-diferencia:,.0f} (¿anticipo u otra factura?)")

    ret = explicar_retencion(diferencia, elegidas, cfg)
    if ret:
        p["retenciones"] = ret
        p["estado"] = "RETENCION"
        p["motivo"] = (f"Diferencia ${diferencia:,.0f} = "
                       + " + ".join(f"{r['nombre']} ${r['valor']:,.0f}" for r in ret)
                       + ". Registrar con retenciones.")
        return p

    if not pedidas:
        # Abono parcial: la última factura queda con saldo.
        sobrante = p["valor"] - sum(a["saldo"] for a in asignado[:-1])
        asignado[-1]["valor"] = round(sobrante, 2)
        p["estado"] = "ABONO"
        p["motivo"] = f"Abono parcial a {asignado[-1]['factura']} (queda saldo ${diferencia:,.0f})"
        return p

    return revisar(f"Faltan ${diferencia:,.0f} y no corresponde a las retenciones configuradas")


# ---------------------------------------------------------------- Comandos
def cmd_configurar(_):
    s = Siigo()
    print("\nTipos de recibo de caja (use el 'id' en config.json -> documento_rc_id):")
    for d in s.tipos_documento_rc():
        print(f"  id={d.get('id'):<8} {d.get('name')}  activo={d.get('active')}")
    print("\nFormas de pago / bancos para recibos de caja (use el 'id' en config.json -> bancos):")
    for f in s.formas_de_pago_rc():
        print(f"  id={f.get('id'):<8} {f.get('name')}  ({f.get('type')})")


def cmd_revisar(a):
    cfg = cargar_config()
    pagos = leer_pagos(a.archivo)
    desde = dt.date.fromisoformat(a.desde) if a.desde else None
    hasta = dt.date.fromisoformat(a.hasta) if a.hasta else None
    datos = Datos(Siigo())
    plan = []
    for pago in pagos:
        f = a_fecha(pago.get("fecha"))
        if f and ((desde and f < desde) or (hasta and f > hasta)):
            continue
        try:
            plan.append(armar_plan(pago, datos, cfg))
        except SiigoError as e:
            plan.append({"origen": f"{pago['hoja']} fila {pago['fila']}", "estado": "REVISAR",
                         "motivo": f"Error consultando Siigo: {e}", "valor": a_numero(pago.get("valor")),
                         "cliente": pago.get("cliente"), "facturas": []})
    salida = Path(a.salida)
    salida.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    imprimir_plan(plan)
    print(f"\nPlan guardado en {salida}. Para crear los recibos OK/ABONO: python recibos_caja.py crear {salida}")


def imprimir_plan(plan):
    for i, p in enumerate(plan, 1):
        facts = ", ".join(f"{x['factura']} (${x['valor']:,.0f})" for x in p.get("facturas", []))
        print(f"\n{i}. [{p['estado']}] {p.get('fecha') or '?'}  {p.get('cliente') or '?'}  NIT {p.get('nit') or '?'}")
        print(f"   Banco: {p.get('banco') or '?'}   Valor: ${p.get('valor', 0):,.0f}   ({p.get('origen')})")
        if facts:
            print(f"   Facturas ({p.get('regla', '')}): {facts}")
        print(f"   {p.get('motivo')}")
    conteo = {}
    for p in plan:
        conteo[p["estado"]] = conteo.get(p["estado"], 0) + 1
    print("\nResumen: " + ", ".join(f"{k}: {v}" for k, v in conteo.items()))


def items_recibo(p, cfg):
    """Ítems del recibo. Si el cliente pagó de menos (dentro de la tolerancia), la diferencia va como
    descuento comercial condicionado sobre la última factura, para que ninguna quede con centavos."""
    items = [{"due": {"prefix": x["prefijo"], "consecutive": x["numero"], "quote": 1, "date": x["fecha_factura"]},
              "value": round(x["valor"], 2)} for x in p["facturas"]]
    falta = round(sum(x["valor"] for x in p["facturas"]) - p["valor"], 2)
    if p["estado"] == "OK" and falta > 0:
        items[-1]["discounts"] = [{"id": cfg.get("descuento_condicionado_id", 19036), "value": falta}]
    return items


def cuerpo_recibo(p, cfg):
    return {
        "document": {"id": cfg["documento_rc_id"]},
        "date": p["fecha"],
        "type": "DebtPayment",
        # El tipo de recibo exige centro de costo: se usa el de config.json o el de la primera factura.
        "cost_center": cfg.get("centro_costo") or next((x.get("centro_costo") for x in p["facturas"] if x.get("centro_costo")), None),
        "customer": {"identification": p["nit"], "branch_office": p.get("sucursal", 0)},
        "items": items_recibo(p, cfg),
        "payment": {"id": p["forma_pago_id"], "value": round(p["valor"], 2)},
        "observations": (p.get("observaciones") or f"Pago {p['banco']} {p['fecha']}")[:4000],
    }


def cmd_crear(a):
    cfg = cargar_config()
    plan = json.loads(Path(a.plan).read_text(encoding="utf-8"))
    listos = [p for p in plan if p["estado"] in ("OK", "ABONO")]
    otros = len(plan) - len(listos)
    if not listos:
        sys.exit("No hay recibos listos para crear (estado OK o ABONO).")
    imprimir_plan(listos)
    print(f"\nSe crearán {len(listos)} recibos de caja en Siigo. {otros} quedan pendientes de revisión.")
    if not a.si and input("¿Crear ahora? (si/no): ").strip().lower() not in ("si", "sí", "s"):
        sys.exit("Cancelado. No se creó nada.")
    s = Siigo()
    for p in listos:
        try:
            r = s.crear_recibo(cuerpo_recibo(p, cfg))
            p["estado"], p["recibo"] = "CREADO", r.get("name") or r.get("id")
            print(f"  ✔ {p['cliente']} ${p['valor']:,.0f} -> {p['recibo']}")
        except SiigoError as e:
            p["estado"], p["motivo"] = "ERROR", str(e)
            print(f"  ✘ {p['cliente']} ${p['valor']:,.0f}: {e}")
    Path(a.plan).write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="Recibos de caja en Siigo Nube")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("configurar").set_defaults(f=cmd_configurar)
    r = sub.add_parser("revisar")
    r.add_argument("archivo")
    r.add_argument("--desde")
    r.add_argument("--hasta")
    r.add_argument("--salida", default="plan_recibos.json")
    r.set_defaults(f=cmd_revisar)
    c = sub.add_parser("crear")
    c.add_argument("plan")
    c.add_argument("--si", action="store_true", help="no pedir confirmación")
    c.set_defaults(f=cmd_crear)
    a = ap.parse_args()
    try:
        a.f(a)
    except SiigoError as e:
        sys.exit(f"Error: {e}")


if __name__ == "__main__":
    main()
