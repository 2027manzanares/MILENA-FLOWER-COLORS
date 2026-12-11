"""Cliente mínimo de la API de Siigo Nube (https://api.siigo.com).

Credenciales: SIIGO_USERNAME y SIIGO_ACCESS_KEY, leídas del archivo .env que está
junto a este script (si ya existen como variables de entorno, se usan esas).
"""
import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

BASE = "https://api.siigo.com"
PARTNER_ID = "MilenaRecibosCaja"


class SiigoError(Exception):
    pass


class Siigo:
    def __init__(self, username=None, access_key=None):
        self.username = username or os.environ.get("SIIGO_USERNAME")
        self.access_key = access_key or os.environ.get("SIIGO_ACCESS_KEY")
        if not self.username or not self.access_key:
            raise SiigoError(
                "Faltan las credenciales: llene SIIGO_USERNAME y SIIGO_ACCESS_KEY "
                "en el archivo .env."
            )
        self._token = None
        self._token_time = 0

    # --- autenticación -------------------------------------------------
    def _auth(self):
        r = requests.post(
            f"{BASE}/auth",
            json={"username": self.username, "access_key": self.access_key},
            headers={"Partner-Id": PARTNER_ID},
            timeout=30,
        )
        if r.status_code != 200:
            raise SiigoError(f"No se pudo iniciar sesión en Siigo ({r.status_code}): {r.text}")
        self._token = r.json()["access_token"]
        self._token_time = time.time()

    def _headers(self):
        # El token dura 24 h; se renueva cada 23 h.
        if not self._token or time.time() - self._token_time > 23 * 3600:
            self._auth()
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
            "Partner-Id": PARTNER_ID,
        }

    def _request(self, method, path, **kw):
        for intento in range(4):
            r = requests.request(method, f"{BASE}{path}", headers=self._headers(), timeout=60, **kw)
            if r.status_code == 429:  # límite de peticiones
                time.sleep(2 ** intento)
                continue
            if r.status_code >= 400:
                raise SiigoError(f"{method} {path} -> {r.status_code}: {r.text}")
            return r.json() if r.content else None
        raise SiigoError(f"{method} {path}: demasiadas peticiones, intente más tarde")

    def get(self, path, **params):
        return self._request("GET", path, params=params)

    def get_all(self, path, **params):
        """Recorre todas las páginas de un listado paginado."""
        page, out = 1, []
        while True:
            data = self.get(path, page=page, page_size=100, **params)
            results = data.get("results", []) if isinstance(data, dict) else data
            out.extend(results)
            total = (data.get("pagination") or {}).get("total_results", len(out)) if isinstance(data, dict) else len(out)
            if not results or len(out) >= total:
                return out
            page += 1

    # --- consultas -----------------------------------------------------
    def tipos_documento_rc(self):
        return self.get("/v1/document-types", type="RC")

    def formas_de_pago_rc(self):
        return self.get("/v1/payment-types", document_type="RC")

    def clientes(self, identification=None):
        if identification:
            return self.get_all("/v1/customers", identification=identification)
        return self.get_all("/v1/customers")

    def facturas_cliente(self, identification):
        return self.get_all("/v1/invoices", customer_identification=identification)

    def recibos(self, **params):
        return self.get_all("/v1/vouchers", **params)

    # --- creación ------------------------------------------------------
    def crear_recibo(self, body):
        return self._request("POST", "/v1/vouchers", json=body)
