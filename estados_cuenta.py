"""Estados de cuenta por cliente a partir de las facturas pendientes de Siigo.

Genera, para cada cliente con saldo a la fecha de corte:
  - un PDF con el detalle de facturas pendientes, y
  - el texto HTML del correo con el resumen.

Uso:
  python estados_cuenta.py pendientes.json clientes.json --corte 2026-12-15 --salida estados/
"""
import argparse
import collections
import datetime as dt
import html
import re
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

EXCLUIR_NITS = {"222222222222"}  # Consumidor final

# Correos que no son del cliente: la propia empresa, Siigo, buzones de factura electrónica.
CORREOS_EXCLUIDOS = re.compile(r"(flowerco(lo)?rscolombia|@siigo\.com|facturaenlinea|factura(s)?e@|recepcion.*factura)", re.I)

EMPRESA = {
    "nombre": "Flower Colors Colombia",
    "nit": "",
    "contacto": "",
}


def pesos(v, moneda="COP"):
    if moneda == "USD":
        return "USD " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return "$" + f"{v:,.0f}".replace(",", ".")


def totales(estado, campo):
    """Totales por moneda, p. ej. '$1.000 + USD 50,00'."""
    por = collections.defaultdict(float)
    for x in estado["facturas"]:
        if campo == "saldo" or x["dias_mora"] > 0:
            por[x["moneda"]] += x["saldo"]
    return " + ".join(pesos(v, m) for m, v in sorted(por.items())) or pesos(0)


def vencimiento(f):
    fechas = [p.get("due_date") for p in f.get("payments") or [] if p.get("due_date")]
    return max(fechas) if fechas else f["date"]


def agrupar(facturas, clientes, corte):
    por_nit = {c["identification"]: c for c in clientes}
    grupos = collections.defaultdict(list)
    for f in facturas:
        nit = f["customer"]["identification"]
        if nit in EXCLUIR_NITS or f["date"] > corte.isoformat():
            continue
        if float(f.get("balance") or 0) <= 0.5:
            continue
        grupos[nit].append(f)
    estados = []
    for nit, fs in grupos.items():
        c = por_nit.get(nit, {})
        correos = sorted({(x.get("email") or "").strip().lower() for x in c.get("contacts") or []
                          if x.get("email") and not CORREOS_EXCLUIDOS.search(x["email"])})
        filas = []
        for f in sorted(fs, key=lambda f: (f["date"], f["number"])):
            venc = dt.date.fromisoformat(vencimiento(f))
            mora = max((corte - venc).days, 0)
            filas.append({
                "factura": f["name"], "fecha": f["date"], "vence": venc.isoformat(), "dias_mora": mora,
                "total": float(f["total"]), "saldo": float(f["balance"]),
                "moneda": ((f.get("currency") or {}).get("code") or "COP"), "url": f.get("public_url"),
            })
        estados.append({
            "nit": nit, "nombre": " ".join(c.get("name") or []) or nit, "correos": correos,
            "facturas": filas, "saldo": sum(x["saldo"] for x in filas),
            "vencido": sum(x["saldo"] for x in filas if x["dias_mora"] > 0),
        })
    estados.sort(key=lambda e: -e["saldo"])
    return estados


def pdf(estado, corte, ruta):
    st = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(ruta), pagesize=letter, leftMargin=1.6 * cm, rightMargin=1.6 * cm,
                            topMargin=1.5 * cm, bottomMargin=1.5 * cm, title=f"Estado de cuenta {estado['nombre']}")
    el = []
    if EMPRESA["nombre"]:
        el.append(Paragraph(f"<b>{html.escape(EMPRESA['nombre'])}</b>" + (f" &nbsp; NIT {EMPRESA['nit']}" if EMPRESA["nit"] else ""), st["Normal"]))
    el.append(Paragraph(f"Estado de cuenta con corte al {corte.strftime('%d/%m/%Y')}", st["Title"]))
    el.append(Paragraph(f"<b>Cliente:</b> {html.escape(estado['nombre'])} &nbsp;&nbsp; <b>NIT/CC:</b> {estado['nit']}", st["Normal"]))
    el.append(Spacer(1, 10))
    datos = [["Factura", "Fecha", "Vence", "Días mora", "Valor factura", "Saldo"]]
    for x in estado["facturas"]:
        datos.append([x["factura"], x["fecha"], x["vence"], str(x["dias_mora"]) if x["dias_mora"] else "-",
                      pesos(x["total"], x["moneda"]), pesos(x["saldo"], x["moneda"])])
    datos.append(["", "", "", "", "Total vencido", totales(estado, "vencido")])
    datos.append(["", "", "", "", "Total saldo", totales(estado, "saldo")])
    t = Table(datos, colWidths=[3.2 * cm, 2.4 * cm, 2.4 * cm, 2 * cm, 3.4 * cm, 3.4 * cm], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4e79")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (3, 0), (-1, -1), "RIGHT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -3), [colors.white, colors.HexColor("#f2f5f9")]),
        ("LINEBELOW", (0, 0), (-1, -3), 0.25, colors.HexColor("#c8d1dc")),
        ("FONTNAME", (4, -2), (-1, -1), "Helvetica-Bold"),
    ]))
    el.append(t)
    el.append(Spacer(1, 14))
    el.append(Paragraph("Si ya realizó el pago de alguna de estas facturas, por favor envíenos el soporte "
                        "para aplicarlo. Ante cualquier diferencia, con gusto la revisamos.", st["Normal"]))
    if EMPRESA["contacto"]:
        el.append(Spacer(1, 6))
        el.append(Paragraph(html.escape(EMPRESA["contacto"]), st["Normal"]))
    doc.build(el)


def correo_html(estado, corte):
    filas = "".join(
        f"<tr><td style='padding:4px 8px'>{x['factura']}</td><td style='padding:4px 8px'>{x['fecha']}</td>"
        f"<td style='padding:4px 8px'>{x['vence']}</td>"
        f"<td style='padding:4px 8px;text-align:right'>{x['dias_mora'] or '-'}</td>"
        f"<td style='padding:4px 8px;text-align:right'>{pesos(x['saldo'], x['moneda'])}</td></tr>"
        for x in estado["facturas"])
    firma = f"<p>{html.escape(EMPRESA['contacto'])}</p>" if EMPRESA["contacto"] else ""
    return (
        f"<p>Señores <b>{html.escape(estado['nombre'])}</b>,</p>"
        f"<p>Reciban un cordial saludo. Les compartimos su estado de cuenta con corte al "
        f"<b>{corte.strftime('%d/%m/%Y')}</b>:</p>"
        f"<table style='border-collapse:collapse;font-size:13px' border='1' bordercolor='#c8d1dc'>"
        f"<tr style='background:#1f4e79;color:#fff'><th style='padding:4px 8px'>Factura</th><th style='padding:4px 8px'>Fecha</th>"
        f"<th style='padding:4px 8px'>Vence</th><th style='padding:4px 8px'>Días mora</th><th style='padding:4px 8px'>Saldo</th></tr>"
        f"{filas}"
        f"<tr><td colspan='4' style='padding:4px 8px;text-align:right'><b>Total vencido</b></td><td style='padding:4px 8px;text-align:right'><b>{totales(estado, 'vencido')}</b></td></tr>"
        f"<tr><td colspan='4' style='padding:4px 8px;text-align:right'><b>Total saldo</b></td><td style='padding:4px 8px;text-align:right'><b>{totales(estado, 'saldo')}</b></td></tr>"
        f"</table>"
        f"<p>Adjuntamos el detalle en PDF. Si ya realizaron el pago de alguna de estas facturas, "
        f"por favor envíennos el soporte para aplicarlo.</p>"
        f"<p>Cordialmente,</p>{firma}"
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pendientes")
    ap.add_argument("clientes")
    ap.add_argument("--corte", default=dt.date.today().isoformat())
    ap.add_argument("--salida", default="estados")
    ap.add_argument("--solo", help="generar solo para este NIT")
    a = ap.parse_args()
    corte = dt.date.fromisoformat(a.corte)
    estados = agrupar(json.load(open(a.pendientes)), json.load(open(a.clientes)), corte)
    if a.solo:
        estados = [e for e in estados if e["nit"] == a.solo]
    out = Path(a.salida)
    out.mkdir(parents=True, exist_ok=True)
    for e in estados:
        e["pdf"] = str((out / f"Estado de cuenta {e['nit']}.pdf").resolve())
        pdf(e, corte, e["pdf"])
        e["html"] = correo_html(e, corte)
    json.dump(estados, open(out / "estados.json", "w"), ensure_ascii=False, indent=1)
    con = sum(1 for e in estados if e["correos"])
    print(f"{len(estados)} clientes con saldo, {con} con correo, {len(estados) - con} sin correo. "
          f"Saldo total COP {pesos(sum(x['saldo'] for e in estados for x in e['facturas'] if x['moneda'] == 'COP'))}")


if __name__ == "__main__":
    main()
