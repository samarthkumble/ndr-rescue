"""Bringing failed deliveries (NDRs) in from the TMS."""
from psycopg.types.json import Jsonb

from . import config, db
from .tms import create_sandbox_tenant, tenant_id


def ensure_tenant(api_key, label):
    tid = tenant_id(api_key)
    db.run("insert into tenants (id, api_key, label) values (%s,%s,%s) on conflict (id) do nothing", tid, api_key, label)
    return tid


def main_tenant():
    """Dellivery's own TMS account: from the environment, or a sandbox one we create once."""
    if config.TMS_API_KEY:
        return ensure_tenant(config.TMS_API_KEY, "main")
    row = db.one("select id from tenants where label='main'")
    return row["id"] if row else ensure_tenant(create_sandbox_tenant(), "main")


def save_ndr(tenant, n):
    """Store one NDR. Returns True only the first time, so a repeated webhook or poll does nothing."""
    cust = n.get("customer") or {}
    row = db.one("""insert into ndrs (tenant_id, ndr_id, awb, brand, reason_code, courier_remark, attempt_no, attempted_at, cod_amount,
                      customer_name, phone, preferred_language, address, items)
                    values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) on conflict (tenant_id, ndr_id) do nothing returning ndr_id""",
                 tenant, n["ndr_id"], n["awb"], n.get("brand", ""), n.get("reason_code", ""), n.get("courier_remark"), n.get("attempt_no"),
                 n.get("attempted_at"), n.get("cod_amount"), cust.get("name"), cust.get("phone"), cust.get("preferred_language"),
                 Jsonb(n.get("address") or {}), Jsonb(n.get("items") or []))
    return row is not None


def load_ndr(tenant, ndr_id):
    return db.one("select * from ndrs where tenant_id=%s and ndr_id=%s", tenant, ndr_id)
