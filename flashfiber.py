#!/usr/bin/env python3
"""Flash Fiber ISP Management System - core engine.

Python standard library only (sqlite3). Implements SRS v1.4:
owner/staff/reseller/customer roles with non-collision rules, reseller
tenant isolation, companies/packages/VLANs, subscribers (NIC/router),
billing, cash + online payments with TID/vTID verification, activation
gates, simulated RADIUS adapter, leads, network monitoring, inventory,
complaints/outages, email expiry/renewal alerts, reports, hash-chained
audit, settings and backup/restore.

Honest limits: RADIUS/MikroTik enforcement and payment-provider
verification are adapters. Without a real FreeRADIUS/MikroTik and
merchant API credentials they run in simulated/manual mode and are
labelled as such everywhere. Email sends via SMTP when configured in
Settings, otherwise it is logged as simulated.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import smtplib
import sqlite3
from datetime import datetime, timedelta
from email.message import EmailMessage

APP_NAME = "Flash Fiber ISP"
VERSION = "1.1.0"

# ---------------------------------------------------------------- sections
# The 17 Owner sidebar sections, in SRS Section 3.5 order.
SECTIONS = [
    ("dashboard", "Dashboard", "grid"),
    ("subscribers", "Subscribers", "users"),
    ("leads", "Leads & Installations", "plus"),
    ("packages", "Packages & VLANs", "box"),
    ("companies", "Companies & Upstream", "building"),
    ("billing", "Billing & Invoices", "receipt"),
    ("payments", "Payments & TID", "card"),
    ("activation", "Activation & RADIUS", "bolt"),
    ("network", "Network Monitoring", "signal"),
    ("inventory", "Inventory & CPE", "cube"),
    ("complaints", "Complaints & Outages", "alert"),
    ("resellers", "Resellers", "store"),
    ("email", "Email Alerts", "mail"),
    ("reports", "Reports", "chart"),
    ("audit", "Audit Trail", "shield"),
    ("staff", "Staff & Roles", "id"),
    ("settings", "Settings & Backup", "gear"),
]
SECTION_KEYS = [s[0] for s in SECTIONS]

# Permission-filtered sidebar per role (SRS REQ-206/207).
ROLE_SECTIONS = {
    "owner": SECTION_KEYS[:],                                            # 17
    # Frozen SRS Section 3.5 matrix: Billing 11 (incl. Inventory & CPE
    # view-charges-only + Resellers view-settlements), Activation 9
    # (incl. Reports my-jobs). Do not change these counts.
    "billing": ["dashboard", "subscribers", "leads", "packages", "billing",
                "payments", "inventory", "complaints", "resellers",
                "email", "reports"],                                     # 11
    "activation": ["dashboard", "subscribers", "leads", "packages",
                   "activation", "network", "inventory", "complaints",
                   "reports"],                                            # 9
    "auditor": SECTION_KEYS[:],                                          # 17 read-only
    "reporting": ["dashboard", "billing", "payments", "complaints",
                  "resellers", "email", "reports"],                      # 7 view-only
    "reseller": [k for k in SECTION_KEYS if k != "companies"],           # 16 own tenant
    "reseller_billing": ["dashboard", "subscribers", "leads", "packages",
                         "billing", "payments", "inventory", "complaints",
                         "email", "reports"],
    "reseller_activation": ["dashboard", "subscribers", "leads", "packages",
                            "activation", "network", "inventory", "complaints",
                            "reports"],
    "customer": ["portal"],
    # Field/technical roles (v1.1.0): each sees only its own work area,
    # none of them can take money or change prices/settings.
    "field_worker": ["dashboard", "leads", "inventory", "complaints"],
    "technician": ["dashboard", "subscribers", "network", "inventory",
                   "complaints"],
    "network_officer": ["dashboard", "activation", "network", "complaints",
                        "reports"],
    "inventory_manager": ["dashboard", "subscribers", "inventory", "reports"],
}
READ_ONLY_ROLES = {"auditor", "reporting"}
MAIN_STAFF_ROLES = {"owner", "billing", "activation", "auditor", "reporting",
                    "field_worker", "technician", "network_officer",
                    "inventory_manager"}
RESELLER_ROLES = {"reseller", "reseller_billing", "reseller_activation"}

ROLE_LABELS = {
    "owner": "Owner", "billing": "Cashier (Billing Officer)",
    "field_worker": "Field Worker", "technician": "Technician",
    "network_officer": "Network Monitoring Officer",
    "inventory_manager": "Inventory Manager",
    "activation": "Activation Officer", "auditor": "Auditor",
    "reporting": "Reporting Officer", "reseller": "Reseller (tenant owner)",
    "reseller_billing": "Reseller Billing Staff",
    "reseller_activation": "Reseller Activation Staff",
    "customer": "Customer",
}

# Which roles may perform each mutating action. Read-only roles appear in
# none of these, so auditor/reporting can never mutate anything.
ACTION_ROLES = {
    "subscriber.create": {"owner", "billing", "reseller", "reseller_billing"},
    "subscriber.edit": {"owner", "billing", "reseller", "reseller_billing"},
    "lead.create": {"owner", "billing", "activation", "field_worker",
                    "reseller", "reseller_billing", "reseller_activation"},
    "lead.delete": {"owner", "billing", "reseller", "reseller_billing"},
    "subscriber.delete": {"owner", "reseller"},
    "invoice.unpaid": {"owner"},
    "payment.edit": {"owner", "billing", "reseller", "reseller_billing"},
    "lead.convert": {"owner", "billing", "reseller", "reseller_billing"},
    "package.manage": {"owner"},
    "company.manage": {"owner"},
    "invoice.create": {"owner", "billing", "reseller", "reseller_billing"},
    "payment.record": {"owner", "billing", "reseller", "reseller_billing"},
    "payment.verify": {"owner", "billing", "reseller", "reseller_billing"},
    "payment.reverse": {"owner"},
    "cash.close": {"owner", "billing", "reseller", "reseller_billing"},
    "discount.request": {"owner", "billing", "reseller", "reseller_billing"},
    "discount.approve": {"owner"},
    "service.activate": {"owner", "activation", "reseller", "reseller_activation"},
    "service.suspend": {"owner", "activation", "reseller", "reseller_activation"},
    "inventory.manage": {"owner", "inventory_manager"},
    "inventory.writeoff": {"owner"},
    "inventory.issue": {"owner", "activation", "inventory_manager",
                        "field_worker", "reseller", "reseller_activation"},
    "ticket.create": {"owner", "billing", "activation", "reseller",
                      "reseller_billing", "reseller_activation", "customer"},
    "ticket.resolve": {"owner", "billing", "activation", "technician",
                       "field_worker", "network_officer", "reseller",
                       "reseller_billing", "reseller_activation"},
    "ticket.edit": {"owner", "billing", "activation", "technician",
                    "field_worker", "network_officer", "reseller",
                    "reseller_billing", "reseller_activation"},
    "outage.manage": {"owner", "activation", "network_officer"},
    "network.manage": {"owner", "network_officer"},
    "audit.correct": {"owner"},
    "reseller.manage": {"owner"},
    "staff.manage": {"owner", "reseller"},
    "email.resend": {"owner", "billing", "reseller", "reseller_billing"},
    "email.run": {"owner", "billing"},
    "settings.manage": {"owner"},
    "backup.create": {"owner"},
    "backup.restore": {"owner"},
    "radius.reconcile": {"owner", "activation", "network_officer"},
}

ONLINE_PROVIDERS = ["JazzCash", "Easypaisa", "Raast", "Bank / IBFT",
                    "1Bill", "Card / Gateway"]
ALERT_OFFSETS = [("expiry_2d", timedelta(days=2), "2 days"),
                 ("expiry_1d", timedelta(days=1), "1 day"),
                 ("expiry_4h", timedelta(hours=4), "4 hours")]


class Denied(PermissionError):
    """Permission / isolation denial. Message never confirms existence."""


class Invalid(ValueError):
    pass


def now():
    return datetime.now().replace(microsecond=0)


def iso(dt):
    return dt.isoformat(sep=" ") if isinstance(dt, datetime) else dt


def parse_dt(value):
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).replace("T", " "))


def norm_tid(tid):
    """Normalise a TID/vTID so spacing/hyphen/case variants collide."""
    return re.sub(r"[^A-Z0-9]", "", str(tid or "").upper())


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000)
    return salt, digest.hex()


SCHEMA = """
CREATE TABLE IF NOT EXISTS tenants(
  id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'reseller', territory TEXT DEFAULT '',
  commission_pct REAL NOT NULL DEFAULT 0, wallet INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, display TEXT NOT NULL,
  role TEXT NOT NULL, tenant_id INTEGER REFERENCES tenants(id),
  subscriber_id INTEGER, salt TEXT NOT NULL, pass_hash TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS companies(
  id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, kind TEXT NOT NULL,
  contact TEXT DEFAULT '', contract_end TEXT DEFAULT '',
  capacity_mbps INTEGER DEFAULT 0, status TEXT NOT NULL DEFAULT 'active',
  note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS vlans(
  id INTEGER PRIMARY KEY, vlan_id INTEGER UNIQUE NOT NULL, name TEXT NOT NULL,
  purpose TEXT DEFAULT '', ip_pool TEXT DEFAULT '', policy TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS packages(
  id INTEGER PRIMARY KEY, company_id INTEGER REFERENCES companies(id),
  name TEXT NOT NULL, category TEXT NOT NULL, down_mbps INTEGER NOT NULL,
  up_mbps INTEGER NOT NULL, price INTEGER NOT NULL, cost INTEGER NOT NULL DEFAULT 0,
  vlan_id INTEGER NOT NULL, radius_profile TEXT NOT NULL, qos TEXT DEFAULT 'Standard',
  static_ip INTEGER NOT NULL DEFAULT 0, published INTEGER NOT NULL DEFAULT 1,
  active INTEGER NOT NULL DEFAULT 1,
  floor_price INTEGER NOT NULL DEFAULT 0, ceiling_price INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS subscribers(
  id INTEGER PRIMARY KEY, tenant_id INTEGER NOT NULL REFERENCES tenants(id),
  internet_id TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  nic_hash TEXT NOT NULL, nic_last TEXT NOT NULL,
  phone TEXT NOT NULL, email TEXT DEFAULT '', area TEXT NOT NULL,
  address TEXT DEFAULT '', package_id INTEGER REFERENCES packages(id),
  custom_price INTEGER, router_sn TEXT DEFAULT '', router_mac TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'pending', expiry_at TEXT,
  email_optout INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
  created_by INTEGER);
CREATE TABLE IF NOT EXISTS leads(
  id INTEGER PRIMARY KEY, tenant_id INTEGER NOT NULL, name TEXT NOT NULL,
  phone TEXT NOT NULL, area TEXT NOT NULL, source TEXT DEFAULT 'Walk-in',
  package_id INTEGER, status TEXT NOT NULL DEFAULT 'new',
  survey TEXT DEFAULT '', appointment TEXT DEFAULT '', assigned TEXT DEFAULT '',
  lost_reason TEXT DEFAULT '', converted_id INTEGER, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS invoices(
  id INTEGER PRIMARY KEY, tenant_id INTEGER NOT NULL, serial TEXT UNIQUE NOT NULL,
  subscriber_id INTEGER NOT NULL REFERENCES subscribers(id),
  period TEXT NOT NULL, amount INTEGER NOT NULL, discount INTEGER NOT NULL DEFAULT 0,
  tax INTEGER NOT NULL DEFAULT 0, total INTEGER NOT NULL,
  paid INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'unpaid',
  due_date TEXT NOT NULL, package_snapshot TEXT DEFAULT '',
  created_by INTEGER, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS payments(
  id INTEGER PRIMARY KEY, tenant_id INTEGER NOT NULL,
  receipt_serial TEXT UNIQUE NOT NULL, invoice_id INTEGER NOT NULL,
  subscriber_id INTEGER NOT NULL, amount INTEGER NOT NULL,
  method TEXT NOT NULL, provider TEXT DEFAULT '', merchant TEXT DEFAULT '',
  tid_raw TEXT DEFAULT '', tid_norm TEXT DEFAULT '', payer_masked TEXT DEFAULT '',
  paid_at TEXT NOT NULL, recorded_at TEXT NOT NULL, verified_at TEXT,
  status TEXT NOT NULL DEFAULT 'pending', collector_id INTEGER,
  verifier_id INTEGER, idempotency_key TEXT UNIQUE, note TEXT DEFAULT '');
CREATE UNIQUE INDEX IF NOT EXISTS idx_pay_tid
  ON payments(provider, merchant, tid_norm) WHERE tid_norm <> '';
CREATE TABLE IF NOT EXISTS activation_jobs(
  id INTEGER PRIMARY KEY, tenant_id INTEGER NOT NULL, subscriber_id INTEGER NOT NULL,
  officer_id INTEGER, checklist TEXT DEFAULT '{}', speed_test TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL, completed_at TEXT);
CREATE TABLE IF NOT EXISTS radius_sessions(
  id INTEGER PRIMARY KEY, tenant_id INTEGER, internet_id TEXT NOT NULL,
  nas TEXT DEFAULT 'MikroTik-01 (simulated)', ip TEXT DEFAULT '',
  mac TEXT DEFAULT '', vlan_id INTEGER, profile TEXT DEFAULT '',
  started_at TEXT NOT NULL, stopped_at TEXT,
  status TEXT NOT NULL DEFAULT 'online', note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS inventory(
  id INTEGER PRIMARY KEY, tenant_id INTEGER, serial TEXT UNIQUE NOT NULL,
  mac TEXT UNIQUE NOT NULL, model TEXT NOT NULL, cost INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'in_stock', assigned_sub INTEGER,
  location TEXT DEFAULT 'Main store', updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tickets(
  id INTEGER PRIMARY KEY, tenant_id INTEGER NOT NULL, subscriber_id INTEGER,
  category TEXT NOT NULL, priority TEXT NOT NULL DEFAULT 'Normal',
  status TEXT NOT NULL DEFAULT 'open', subject TEXT NOT NULL,
  assignee_role TEXT NOT NULL, sla_due TEXT NOT NULL,
  resolution TEXT DEFAULT '', created_at TEXT NOT NULL, closed_at TEXT);
CREATE TABLE IF NOT EXISTS outages(
  id INTEGER PRIMARY KEY, area TEXT NOT NULL, vlan_id INTEGER,
  title TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
  started_at TEXT NOT NULL, restored_at TEXT, root_cause TEXT DEFAULT '',
  notice TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS email_alerts(
  id INTEGER PRIMARY KEY, tenant_id INTEGER NOT NULL, subscriber_id INTEGER NOT NULL,
  alert_type TEXT NOT NULL, period_key TEXT NOT NULL,
  idempotency_key TEXT UNIQUE NOT NULL, recipient_masked TEXT DEFAULT '',
  subject TEXT DEFAULT '', scheduled_at TEXT NOT NULL, sent_at TEXT,
  status TEXT NOT NULL DEFAULT 'scheduled', attempts INTEGER NOT NULL DEFAULT 0,
  provider_msg_id TEXT DEFAULT '', template_version TEXT DEFAULT 'v1',
  error TEXT DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY, ts TEXT NOT NULL, user_id INTEGER, username TEXT DEFAULT '',
  role TEXT DEFAULT '', tenant_id INTEGER, action TEXT NOT NULL,
  entity TEXT DEFAULT '', entity_id TEXT DEFAULT '', detail TEXT DEFAULT '',
  prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cash_closings(
  id INTEGER PRIMARY KEY, tenant_id INTEGER, user_id INTEGER, day TEXT NOT NULL,
  expected INTEGER NOT NULL, counted INTEGER NOT NULL, variance INTEGER NOT NULL,
  alert INTEGER NOT NULL DEFAULT 0, note TEXT DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS approvals(
  id INTEGER PRIMARY KEY, tenant_id INTEGER, kind TEXT NOT NULL,
  entity TEXT NOT NULL, entity_id INTEGER, amount INTEGER NOT NULL DEFAULT 0,
  maker_id INTEGER, checker_id INTEGER, status TEXT NOT NULL DEFAULT 'pending',
  reason TEXT DEFAULT '', created_at TEXT NOT NULL, decided_at TEXT);
CREATE TABLE IF NOT EXISTS reseller_requests(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, business TEXT DEFAULT '',
  contact TEXT NOT NULL, email TEXT DEFAULT '',
  estimated_customers INTEGER NOT NULL DEFAULT 0, area TEXT NOT NULL,
  description TEXT DEFAULT '', status TEXT NOT NULL DEFAULT 'pending',
  tenant_id INTEGER, created_at TEXT NOT NULL, decided_at TEXT);
CREATE TABLE IF NOT EXISTS network_nodes(
  id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, kind TEXT NOT NULL,
  area TEXT DEFAULT '', status TEXT NOT NULL DEFAULT 'up',
  utilisation INTEGER NOT NULL DEFAULT 0, last_seen TEXT NOT NULL);
"""


class FlashFiber:
    def __init__(self, db_path):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        self._migrate()
        self.conn.commit()
        if not self.get_setting("nic_secret"):
            self.set_setting("nic_secret", secrets.token_hex(24))
        if not self.get_setting("company_name"):
            self.set_setting("company_name", APP_NAME)
            self.set_setting("tax_pct", "0")
            self.set_setting("smtp_host", "")
            self.set_setting("smtp_port", "587")
            self.set_setting("smtp_user", "")
            self.set_setting("smtp_pass", "")
            self.set_setting("smtp_from", "alerts@flashfiber.pk")
            self.set_setting("radius_mode", "simulated")
            self.set_setting("counter_internet", "1000")
            self.set_setting("counter_invoice", "5000")
            self.set_setting("counter_receipt", "9000")
        self.conn.commit()

    def _migrate(self):
        """Add v1.1.0 columns to databases created by earlier versions."""
        add = {
            "companies": [("deal_price", "INTEGER NOT NULL DEFAULT 0"),
                          ("contact", "TEXT DEFAULT ''")],
            "tenants": [("contact", "TEXT DEFAULT ''"),
                        ("email", "TEXT DEFAULT ''"),
                        ("bandwidth_mbps", "INTEGER NOT NULL DEFAULT 0"),
                        ("deal_price", "INTEGER NOT NULL DEFAULT 0")],
            "users": [("phone", "TEXT DEFAULT ''"),
                      ("area", "TEXT DEFAULT ''"),
                      ("profile", "TEXT DEFAULT '{}'")],
            "leads": [("field_worker", "TEXT DEFAULT ''"),
                      ("result", "TEXT DEFAULT ''")],
            "inventory": [("category", "TEXT NOT NULL DEFAULT 'Router / ONT'"),
                          ("issued_to_type", "TEXT DEFAULT ''"),
                          ("issued_to_name", "TEXT DEFAULT ''"),
                          ("issued_to_contact", "TEXT DEFAULT ''"),
                          ("issued_lead_id", "INTEGER")],
            "tickets": [("technician", "TEXT DEFAULT ''"),
                        ("area", "TEXT DEFAULT ''"),
                        ("contact", "TEXT DEFAULT ''")],
        }
        for table, cols in add.items():
            have = {r[1] for r in self.conn.execute(f"PRAGMA table_info({table})")}
            for name, ddl in cols:
                if name not in have:
                    self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")

    # ------------------------------------------------------------ helpers
    def q(self, sql, args=()):
        return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def one(self, sql, args=()):
        r = self.conn.execute(sql, args).fetchone()
        return dict(r) if r else None

    def get_setting(self, key, default=""):
        r = self.one("SELECT value FROM settings WHERE key=?", (key,))
        return r["value"] if r else default

    def set_setting(self, key, value):
        self.conn.execute(
            "INSERT INTO settings(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)))

    def next_counter(self, key):
        val = int(self.get_setting(key, "1000")) + 1
        self.set_setting(key, str(val))
        return val

    def audit(self, user, action, entity="", entity_id="", detail=""):
        prev = self.one("SELECT hash FROM audit ORDER BY id DESC LIMIT 1")
        prev_hash = prev["hash"] if prev else "GENESIS"
        ts = iso(now())
        payload = "|".join([ts, str(user.get("id") if user else ""),
                            user.get("username", "") if user else "",
                            action, entity, str(entity_id), detail, prev_hash])
        digest = hashlib.sha256(payload.encode()).hexdigest()
        self.conn.execute(
            "INSERT INTO audit(ts,user_id,username,role,tenant_id,action,entity,"
            "entity_id,detail,prev_hash,hash) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (ts, user.get("id") if user else None,
             user.get("username", "") if user else "",
             user.get("role", "") if user else "",
             user.get("tenant_id") if user else None,
             action, entity, str(entity_id), detail, prev_hash, digest))

    def verify_audit_chain(self):
        prev = "GENESIS"
        for row in self.q("SELECT * FROM audit ORDER BY id"):
            if row["prev_hash"] != prev:
                return False
            payload = "|".join([row["ts"], str(row["user_id"] or ""),
                                row["username"], row["action"], row["entity"],
                                row["entity_id"], row["detail"], row["prev_hash"]])
            if hashlib.sha256(payload.encode()).hexdigest() != row["hash"]:
                return False
            prev = row["hash"]
        return True

    # ------------------------------------------------------------ auth
    def create_user(self, actor, username, password, display, role,
                    tenant_id=None, subscriber_id=None, phone="", area="",
                    profile=None):
        if actor is not None:
            self.require(actor, "staff.manage")
            if role == "owner" and actor["role"] != "owner":
                raise Denied("Only the Owner can create another Owner.")
            if actor["role"] == "reseller":
                # Reseller manages own staff only, never main-company staff.
                if role not in ("reseller_billing", "reseller_activation"):
                    raise Denied("Not permitted.")
                tenant_id = actor["tenant_id"]
        if role not in ROLE_SECTIONS:
            raise Invalid("Unknown role.")
        if len(password) < 8:
            raise Invalid("Password must be at least 8 characters.")
        salt, digest = hash_password(password)
        try:
            cur = self.conn.execute(
                "INSERT INTO users(username,display,role,tenant_id,subscriber_id,"
                "salt,pass_hash,created_at,phone,area,profile) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (username.strip().lower(), display, role, tenant_id,
                 subscriber_id, salt, digest, iso(now()), phone, area,
                 json.dumps(profile or {})))
        except sqlite3.IntegrityError:
            raise Invalid("Username already exists.")
        if actor is not None:
            self.audit(actor, "staff.create", "user", cur.lastrowid,
                       f"{username} role={role}")
        self.conn.commit()
        return cur.lastrowid

    def authenticate(self, username, password):
        user = self.one("SELECT * FROM users WHERE username=?",
                        (str(username).strip().lower(),))
        if not user or not user["active"]:
            return None
        _, digest = hash_password(password, user["salt"])
        if not hmac.compare_digest(digest, user["pass_hash"]):
            self.audit(user, "login.failed", "user", user["id"])
            self.conn.commit()
            return None
        self.audit(user, "login.success", "user", user["id"])
        self.conn.commit()
        return self.public_user(user)

    def public_user(self, user):
        out = {k: user[k] for k in
               ("id", "username", "display", "role", "tenant_id", "subscriber_id")}
        for k in ("phone", "area", "profile"):
            out[k] = user.get(k, "") if isinstance(user, dict) else ""
        return out

    def get_user(self, user_id):
        user = self.one("SELECT * FROM users WHERE id=? AND active=1", (user_id,))
        return self.public_user(user) if user else None

    # ------------------------------------------------------------ permissions
    def sections_for(self, user):
        if not user:
            return []
        keys = ROLE_SECTIONS.get(user["role"], [])
        if user["role"] == "customer":
            return [("portal", "My Account", "users")]
        overrides = {
            "billing": {"packages": "Packages (prices)",
                        "inventory": "Inventory & CPE (charges)",
                        "resellers": "Resellers (settlements)",
                        "reports": "My Reports"},
            "activation": {"reports": "Reports (my jobs)"},
            "reporting": {"billing": "All Invoices (view)",
                          "payments": "Payments (view)",
                          "complaints": "Complaint Counts",
                          "resellers": "Reseller Summaries",
                          "email": "Email Counts"},
            "reseller": {"dashboard": "My Dashboard", "subscribers": "My Customers",
                         "leads": "My Leads", "packages": "Packages catalogue",
                         "billing": "My Invoices", "payments": "My Payments",
                         "activation": "Service Requests",
                         "network": "My Service Status",
                         "inventory": "My Allocated Stock",
                         "complaints": "My Complaints",
                         "resellers": "My Earnings", "email": "My Email Alerts",
                         "reports": "My Reports", "audit": "My Activity",
                         "staff": "My Staff", "settings": "My Profile"},
        }.get(user["role"], {})
        return [(k, overrides.get(k, label), icon)
                for k, label, icon in SECTIONS if k in keys]

    def can_section(self, user, section):
        return bool(user) and section in ROLE_SECTIONS.get(user["role"], [])

    def require_section(self, user, section):
        if not user:
            raise Denied("Sign in required.")
        if not self.can_section(user, section):
            self.audit(user, "access.denied", "section", section)
            self.conn.commit()
            raise Denied("Not permitted.")

    def require(self, user, action):
        if not user:
            raise Denied("Sign in required.")
        if user["role"] not in ACTION_ROLES.get(action, set()):
            self.audit(user, "access.denied", "action", action)
            self.conn.commit()
            raise Denied("Not permitted for your role.")

    def tenant_scope(self, user):
        """None = main staff (all tenants). Reseller/customer = own tenant only."""
        if user["role"] in MAIN_STAFF_ROLES:
            return None
        return user["tenant_id"]

    def check_tenant(self, user, tenant_id):
        scope = self.tenant_scope(user)
        if scope is not None and scope != tenant_id:
            self.audit(user, "tenant.denied", "tenant", tenant_id)
            self.conn.commit()
            raise Denied("Record not found.")

    def scoped_where(self, user, alias=""):
        scope = self.tenant_scope(user)
        if scope is None:
            return "", []
        return f" AND {alias}tenant_id=?", [scope]

    # ------------------------------------------------------------ masking
    def mask_nic(self, user, sub):
        if user["role"] == "reporting":
            return "Hidden"
        return f"*****-*******-{sub['nic_last']}"

    def mask_phone(self, user, phone):
        if user["role"] in ("reporting", "auditor"):
            return phone[:4] + "****" + phone[-2:] if len(phone) > 6 else "****"
        return phone

    def mask_email(self, email):
        if not email or "@" not in email:
            return email or "—"
        name, domain = email.split("@", 1)
        return (name[:2] + "***@" + domain) if len(name) > 2 else "***@" + domain

    # ------------------------------------------------------------ companies / packages
    def list_companies(self, user):
        self.require_section(user, "companies") if user["role"] != "reseller" else None
        if user["role"] in RESELLER_ROLES or user["role"] == "customer":
            raise Denied("Not permitted.")
        return self.q("SELECT * FROM companies ORDER BY name")

    def create_company(self, user, name, kind, contact="", capacity=0, note="",
                       deal_price=0, contract_end=""):
        self.require(user, "company.manage")
        if int(capacity or 0) < 0 or int(deal_price or 0) < 0:
            raise Invalid("Capacity and deal price cannot be negative.")
        try:
            cur = self.conn.execute(
                "INSERT INTO companies(name,kind,contact,capacity_mbps,note,"
                "deal_price,contract_end) VALUES(?,?,?,?,?,?,?)",
                (name.strip(), kind, contact, int(capacity or 0), note,
                 int(deal_price or 0), contract_end))
        except sqlite3.IntegrityError:
            raise Invalid("Company already exists.")
        self.audit(user, "company.create", "company", cur.lastrowid, name)
        self.conn.commit()
        return cur.lastrowid

    def update_company(self, user, company_id, name, kind, contact="",
                       capacity=0, deal_price=0, note="", status="active",
                       contract_end=""):
        self.require(user, "company.manage")
        if not self.one("SELECT id FROM companies WHERE id=?", (company_id,)):
            raise Denied("Record not found.")
        if int(capacity or 0) < 0 or int(deal_price or 0) < 0:
            raise Invalid("Capacity and deal price cannot be negative.")
        try:
            self.conn.execute(
                "UPDATE companies SET name=?,kind=?,contact=?,capacity_mbps=?,"
                "deal_price=?,note=?,status=?,contract_end=? WHERE id=?",
                (name.strip(), kind, contact, int(capacity or 0),
                 int(deal_price or 0), note, status, contract_end, company_id))
        except sqlite3.IntegrityError:
            raise Invalid("Company name already exists.")
        self.audit(user, "company.update", "company", company_id,
                   f"{name} capacity={capacity}Mbps deal=PKR {deal_price}")
        self.conn.commit()

    def list_vlans(self, user):
        self.require_section(user, "packages")
        return self.q("SELECT * FROM vlans ORDER BY vlan_id")

    def create_vlan(self, user, vlan_id, name, purpose="", ip_pool="", policy=""):
        self.require(user, "package.manage")
        vlan_id = int(vlan_id)
        if not 1 <= vlan_id <= 4094:
            raise Invalid("VLAN ID must be 1-4094.")
        try:
            cur = self.conn.execute(
                "INSERT INTO vlans(vlan_id,name,purpose,ip_pool,policy) VALUES(?,?,?,?,?)",
                (vlan_id, name, purpose, ip_pool, policy))
        except sqlite3.IntegrityError:
            raise Invalid("VLAN already registered.")
        self.audit(user, "vlan.create", "vlan", vlan_id, name)
        self.conn.commit()
        return cur.lastrowid

    def list_packages(self, user, published_only=False):
        sql = ("SELECT p.*, c.name AS company_name FROM packages p "
               "LEFT JOIN companies c ON c.id=p.company_id WHERE p.active=1")
        if published_only or user["role"] in RESELLER_ROLES:
            sql += " AND p.published=1"
        rows = self.q(sql + " ORDER BY p.category, p.down_mbps, c.name")
        if user["role"] != "owner":
            for r in rows:
                r["cost"] = None  # purchase price: Owner only
        return rows

    def create_package(self, user, company_id, name, category, down, up, price,
                       cost, vlan_id, qos="Standard", static_ip=0, published=1):
        self.require(user, "package.manage")
        down, up, price = int(down), int(up), int(price)
        if not 3 <= down <= 100:
            raise Invalid("Package speed must be between 3 and 100 Mbps.")
        if price <= 0 or int(cost or 0) < 0 or up <= 0 or up > 100:
            raise Invalid("Price/speeds must be positive; cost cannot be negative.")
        if not self.one("SELECT id FROM vlans WHERE vlan_id=?", (int(vlan_id),)):
            raise Invalid("Register the VLAN first.")
        profile = f"FF-{category.replace(' ', '')[:10].upper()}-{down}M-V{int(vlan_id)}"
        floor = int(price * 0.9)
        ceiling = int(price * 1.2)
        cur = self.conn.execute(
            "INSERT INTO packages(company_id,name,category,down_mbps,up_mbps,price,"
            "cost,vlan_id,radius_profile,qos,static_ip,published,floor_price,"
            "ceiling_price) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (company_id, name, category, down, up, price, int(cost or 0),
             int(vlan_id), profile, qos, int(static_ip), int(published),
             floor, ceiling))
        self.audit(user, "package.create", "package", cur.lastrowid,
                   f"{name} {down}/{up}Mbps VLAN {vlan_id} PKR {price}")
        self.conn.commit()
        return cur.lastrowid

    def update_package(self, user, package_id, company_id, name, category,
                       down, up, price, cost, vlan_id, qos="Standard",
                       static_ip=0, published=1, active=1):
        """Edit a package. Purchase price (cost) stays Owner-only; the sale
        price is what invoices and every other screen use."""
        self.require(user, "package.manage")
        pkg = self.get_package(package_id)
        if not pkg:
            raise Denied("Record not found.")
        down, up, price = int(down), int(up), int(price)
        if not 3 <= down <= 100 or up <= 0 or up > 100 or price <= 0:
            raise Invalid("Speed must be 3-100 Mbps and sale price positive.")
        if int(cost or 0) < 0:
            raise Invalid("Purchase price cannot be negative.")
        if not self.one("SELECT id FROM vlans WHERE vlan_id=?", (int(vlan_id),)):
            raise Invalid("Register the VLAN first.")
        profile = f"FF-{category.replace(' ', '')[:10].upper()}-{down}M-V{int(vlan_id)}"
        self.conn.execute(
            "UPDATE packages SET company_id=?,name=?,category=?,down_mbps=?,"
            "up_mbps=?,price=?,cost=?,vlan_id=?,radius_profile=?,qos=?,"
            "static_ip=?,published=?,active=?,floor_price=?,ceiling_price=? "
            "WHERE id=?",
            (company_id, name, category, down, up, price, int(cost or 0),
             int(vlan_id), profile, qos, int(static_ip), int(published),
             int(active), int(price * 0.9), int(price * 1.2), package_id))
        self.audit(user, "package.update", "package", package_id,
                   f"{name} {down}/{up}Mbps VLAN {vlan_id} sale PKR {price}")
        self.conn.commit()

    def update_vlan(self, user, row_id, name, purpose="", ip_pool="",
                    policy=""):
        self.require(user, "package.manage")
        if not self.one("SELECT id FROM vlans WHERE id=?", (row_id,)):
            raise Denied("Record not found.")
        self.conn.execute(
            "UPDATE vlans SET name=?,purpose=?,ip_pool=?,policy=? WHERE id=?",
            (name, purpose, ip_pool, policy, row_id))
        self.audit(user, "vlan.update", "vlan", row_id, name)
        self.conn.commit()

    def get_package(self, package_id):
        return self.one(
            "SELECT p.*, c.name AS company_name FROM packages p "
            "LEFT JOIN companies c ON c.id=p.company_id WHERE p.id=?", (package_id,))

    # ------------------------------------------------------------ subscribers
    def nic_hash(self, nic_digits):
        secret = self.get_setting("nic_secret")
        return hashlib.sha256((secret + ":" + nic_digits).encode()).hexdigest()

    def create_subscriber(self, user, name, nic, phone, area, package_id,
                          email="", address="", router_sn="", router_mac="",
                          custom_price=None, tenant_id=None):
        self.require(user, "subscriber.create")
        scope = self.tenant_scope(user)
        if scope is not None:
            tenant_id = scope
        elif tenant_id is None:
            tenant_id = self.main_tenant_id()
        nic_digits = re.sub(r"\D", "", str(nic or ""))
        if len(nic_digits) != 13:
            raise Invalid("NIC must be 13 digits.")
        if not name.strip() or not phone.strip() or not area.strip():
            raise Invalid("Name, contact and area are required.")
        pkg = self.get_package(package_id)
        if not pkg or not pkg["active"]:
            raise Invalid("Package not found.")
        if user["role"] in RESELLER_ROLES and not pkg["published"]:
            raise Denied("Record not found.")
        if custom_price:
            custom_price = int(custom_price)
            if custom_price <= 0:
                raise Invalid("Custom price must be positive.")
            if user["role"] in RESELLER_ROLES and not (
                    pkg["floor_price"] <= custom_price <= pkg["ceiling_price"]):
                raise Invalid(
                    f"Reseller price must stay between PKR {pkg['floor_price']} "
                    f"and PKR {pkg['ceiling_price']} (Owner floor/ceiling).")
        # Max 2 active connections per NIC (SRS).
        nh = self.nic_hash(nic_digits)
        count = self.one(
            "SELECT COUNT(*) c FROM subscribers WHERE nic_hash=? "
            "AND status IN ('pending','active','suspended')", (nh,))["c"]
        if count >= 2 and user["role"] != "owner":
            raise Invalid("This NIC already has 2 connections. Owner approval required.")
        router_sn = router_sn.strip().upper()
        router_mac = router_mac.strip().upper()
        if router_sn and self.one(
                "SELECT id FROM subscribers WHERE router_sn=? "
                "AND status IN ('pending','active','suspended')", (router_sn,)):
            raise Invalid("Router serial already assigned to another subscriber.")
        if router_mac and self.one(
                "SELECT id FROM subscribers WHERE router_mac=? "
                "AND status IN ('pending','active','suspended')", (router_mac,)):
            raise Invalid("Router MAC already assigned to another subscriber.")
        internet_id = f"FF-{self.next_counter('counter_internet')}"
        cur = self.conn.execute(
            "INSERT INTO subscribers(tenant_id,internet_id,name,nic_hash,nic_last,"
            "phone,email,area,address,package_id,custom_price,router_sn,router_mac,"
            "status,created_at,created_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,"
            "'pending',?,?)",
            (tenant_id, internet_id, name.strip(), nh, nic_digits[-1],
             phone.strip(), email.strip(), area.strip(), address.strip(),
             package_id, custom_price, router_sn, router_mac, iso(now()), user["id"]))
        self.audit(user, "subscriber.create", "subscriber", cur.lastrowid,
                   f"{internet_id} {name} area={area}")
        self.conn.commit()
        return cur.lastrowid

    def main_tenant_id(self):
        row = self.one("SELECT id FROM tenants WHERE kind='main'")
        return row["id"] if row else None

    def get_subscriber(self, user, sub_id):
        sub = self.one(
            "SELECT s.*, p.name AS package_name, p.down_mbps, p.up_mbps, "
            "p.price AS package_price, p.vlan_id, p.category, "
            "c.name AS company_name, t.name AS tenant_name "
            "FROM subscribers s LEFT JOIN packages p ON p.id=s.package_id "
            "LEFT JOIN companies c ON c.id=p.company_id "
            "LEFT JOIN tenants t ON t.id=s.tenant_id WHERE s.id=?", (sub_id,))
        if not sub:
            raise Denied("Record not found.")
        if user["role"] == "customer":
            if user.get("subscriber_id") != sub["id"]:
                raise Denied("Record not found.")
        elif user["role"] == "reporting":
            raise Denied("Record not found.")  # view-only masked invoices only
        else:
            self.check_tenant(user, sub["tenant_id"])
        sub["nic_masked"] = self.mask_nic(user, sub)
        sub["phone_masked"] = self.mask_phone(user, sub["phone"])
        sub["effective_price"] = sub["custom_price"] or sub["package_price"]
        return sub

    def list_areas(self, user):
        where, args = self.scoped_where(user, "s.")
        return [r["area"] for r in self.q(
            "SELECT DISTINCT s.area FROM subscribers s WHERE 1=1" + where +
            " ORDER BY s.area", args)]

    def list_subscribers(self, user, search="", status="", area="",
                         filt=""):
        self.require_section(user, "subscribers")
        where, args = self.scoped_where(user, "s.")
        sql = ("SELECT s.*, p.name AS package_name, p.down_mbps, p.vlan_id, "
               "c.name AS company_name, t.name AS tenant_name "
               "FROM subscribers s LEFT JOIN packages p ON p.id=s.package_id "
               "LEFT JOIN companies c ON c.id=p.company_id "
               "LEFT JOIN tenants t ON t.id=s.tenant_id WHERE 1=1" + where)
        if status:
            sql += " AND s.status=?"
            args.append(status)
        today = now().strftime("%Y-%m-%d")
        if filt == "inactive":
            sql += " AND s.status<>'active'"
        elif filt == "new_today":
            sql += " AND s.created_at LIKE ?"
            args.append(today + "%")
        elif filt == "expired_today":
            sql += (" AND date(s.expiry_at)=? AND s.status IN "
                    "('active','suspended')")
            args.append(today)
        elif filt == "expired":
            sql += " AND s.expiry_at IS NOT NULL AND s.expiry_at<?"
            args.append(iso(now()))
        elif filt == "expiring":
            sql += " AND s.expiry_at BETWEEN ? AND ?"
            args += [iso(now()), iso(now() + timedelta(days=3))]
        elif filt == "pending_actions":
            sql += (" AND (s.status='pending' OR EXISTS(SELECT 1 FROM "
                    "invoices i WHERE i.subscriber_id=s.id AND i.status IN "
                    "('unpaid','partial')) OR (s.expiry_at BETWEEN ? AND ?))")
            args += [iso(now()), iso(now() + timedelta(days=3))]
        if area:
            sql += " AND s.area=?"
            args.append(area)
        if search:
            like = f"%{search}%"
            digits = re.sub(r"\D", "", search)
            sql += (" AND (s.internet_id LIKE ? OR s.name LIKE ? OR s.phone LIKE ? "
                    "OR s.area LIKE ? OR s.router_sn LIKE ? OR s.nic_last=?")
            args += [like] * 5 + [digits[-1:] if digits else ""]
            if len(digits) == 13:
                sql += " OR s.nic_hash=?"
                args.append(self.nic_hash(digits))
            sql += ")"
        rows = self.q(sql + " ORDER BY s.id DESC LIMIT 300", args)
        for r in rows:
            r["nic_masked"] = self.mask_nic(user, r)
            r["phone_masked"] = self.mask_phone(user, r["phone"])
            r["pending_amount"] = self.one(
                "SELECT COALESCE(SUM(total-paid),0) s FROM invoices "
                "WHERE subscriber_id=? AND status IN ('unpaid','partial')",
                (r["id"],))["s"]
            r["latest_invoice_id"] = (self.one(
                "SELECT id FROM invoices WHERE subscriber_id=? "
                "ORDER BY id DESC LIMIT 1", (r["id"],)) or {}).get("id")
        return rows

    def update_subscriber(self, user, sub_id, name, phone, area, email="",
                          address="", router_sn="", router_mac=""):
        self.require(user, "subscriber.edit")
        sub = self.get_subscriber(user, sub_id)
        if not name.strip() or not phone.strip() or not area.strip():
            raise Invalid("Name, contact and area are required.")
        router_sn = router_sn.strip().upper()
        router_mac = router_mac.strip().upper()
        for col, val, label in (("router_sn", router_sn, "serial"),
                                ("router_mac", router_mac, "MAC")):
            if val and self.one(
                    f"SELECT id FROM subscribers WHERE {col}=? AND id<>? "
                    "AND status IN ('pending','active','suspended')",
                    (val, sub_id)):
                raise Invalid(f"Router {label} already assigned to another "
                              "subscriber.")
        self.conn.execute(
            "UPDATE subscribers SET name=?,phone=?,area=?,email=?,address=?,"
            "router_sn=?,router_mac=? WHERE id=?",
            (name.strip(), phone.strip(), area.strip(), email.strip(),
             address.strip(), router_sn, router_mac, sub_id))
        self.audit(user, "subscriber.update", "subscriber", sub_id,
                   sub["internet_id"])
        self.conn.commit()

    def change_package(self, user, sub_id, package_id, custom_price=None):
        self.require(user, "subscriber.edit")
        sub = self.get_subscriber(user, sub_id)
        pkg = self.get_package(package_id)
        if not pkg or not pkg["active"]:
            raise Invalid("Package not found.")
        if user["role"] in RESELLER_ROLES and not pkg["published"]:
            raise Denied("Record not found.")
        if custom_price:
            custom_price = int(custom_price)
            if user["role"] in RESELLER_ROLES and not (
                    pkg["floor_price"] <= custom_price <= pkg["ceiling_price"]):
                raise Invalid("Reseller price must stay within the Owner "
                              "floor/ceiling for this package.")
        self.conn.execute(
            "UPDATE subscribers SET package_id=?,custom_price=? WHERE id=?",
            (package_id, custom_price or None, sub_id))
        self.audit(user, "subscriber.package", "subscriber", sub_id,
                   f"{sub['internet_id']} -> {pkg['name']} "
                   f"{pkg['down_mbps']}Mbps VLAN {pkg['vlan_id']} "
                   f"sale PKR {custom_price or pkg['price']}")
        self.conn.commit()
        if sub["status"] == "active":
            self._radius_connect({**sub, "router_mac": sub["router_mac"]}, pkg)
            self.conn.commit()

    def delete_subscriber(self, user, sub_id, reason=""):
        """Soft delete: record, invoices, payments and audit stay; the
        connection is terminated and the Internet ID is never reused."""
        self.require(user, "subscriber.delete")
        sub = self.get_subscriber(user, sub_id)
        self.conn.execute(
            "UPDATE subscribers SET status='deleted' WHERE id=?", (sub_id,))
        self._radius_disconnect(sub["internet_id"], "deleted")
        self.conn.execute(
            "UPDATE email_alerts SET status='cancelled' WHERE subscriber_id=? "
            "AND status='scheduled'", (sub_id,))
        self.audit(user, "subscriber.delete", "subscriber", sub_id,
                   f"{sub['internet_id']} {reason}".strip())
        self.conn.commit()

    def set_email_optout(self, user, sub_id, optout):
        if not user or user["role"] not in ("owner", "billing", "reseller",
                                            "reseller_billing", "customer"):
            raise Denied("Not permitted for your role.")
        sub = self.get_subscriber(user, sub_id)
        self.conn.execute("UPDATE subscribers SET email_optout=? WHERE id=?",
                          (1 if optout else 0, sub_id))
        self.audit(user, "email.optout" if optout else "email.optin",
                   "subscriber", sub_id, sub["internet_id"])
        self.conn.commit()

    # ------------------------------------------------------------ leads
    def create_lead(self, user, name, phone, area, source="Walk-in",
                    package_id=None, appointment="", assigned=""):
        self.require(user, "lead.create")
        tenant_id = self.tenant_scope(user) or self.main_tenant_id()
        dup = self.one(
            "SELECT id FROM leads WHERE tenant_id=? AND phone=? "
            "AND status NOT IN ('lost','converted')", (tenant_id, phone.strip()))
        if dup:
            raise Invalid("An open lead with this phone already exists.")
        cur = self.conn.execute(
            "INSERT INTO leads(tenant_id,name,phone,area,source,package_id,"
            "appointment,assigned,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (tenant_id, name.strip(), phone.strip(), area.strip(), source,
             package_id, appointment, assigned, iso(now())))
        self.audit(user, "lead.create", "lead", cur.lastrowid, f"{name} {area}")
        self.conn.commit()
        return cur.lastrowid

    def public_packages(self):
        """Homepage-safe package list: published only, no cost/company/
        VLAN/RADIUS internals ever leave the server."""
        return self.q(
            "SELECT id,name,category,down_mbps,up_mbps,price,static_ip "
            "FROM packages WHERE active=1 AND published=1 "
            "ORDER BY category, down_mbps, price")

    def create_public_lead(self, name, phone, area, package_id=None):
        """Website enquiry -> Leads pipeline. Validated + de-duplicated;
        never reveals whether a phone already exists to the visitor."""
        name, phone, area = (str(name or "").strip(),
                             str(phone or "").strip(),
                             str(area or "").strip())
        digits = re.sub(r"\D", "", phone)
        if not (2 <= len(name) <= 80):
            raise Invalid("Please enter your name.")
        if not (10 <= len(digits) <= 15):
            raise Invalid("Please enter a valid phone number.")
        if not (2 <= len(area) <= 80):
            raise Invalid("Please enter your area / mohalla.")
        pid = None
        if package_id:
            row = self.one("SELECT id FROM packages WHERE id=? AND active=1 "
                           "AND published=1", (int(package_id),))
            pid = row["id"] if row else None
        tenant_id = self.main_tenant_id()
        dup = self.one(
            "SELECT id FROM leads WHERE tenant_id=? AND phone=? "
            "AND status NOT IN ('lost','converted')", (tenant_id, phone))
        if dup:
            return dup["id"]  # silently idempotent for the visitor
        cur = self.conn.execute(
            "INSERT INTO leads(tenant_id,name,phone,area,source,package_id,"
            "appointment,assigned,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (tenant_id, name, phone, area, "Website", pid, "", "",
             iso(now())))
        self.audit(None, "lead.create.website", "lead", cur.lastrowid,
                   f"{name} {area}")
        self.conn.commit()
        return cur.lastrowid

    def list_leads(self, user):
        self.require_section(user, "leads")
        where, args = self.scoped_where(user, "l.")
        return self.q(
            "SELECT l.*, p.name AS package_name, t.name AS tenant_name FROM leads l "
            "LEFT JOIN packages p ON p.id=l.package_id "
            "LEFT JOIN tenants t ON t.id=l.tenant_id WHERE 1=1" + where +
            " ORDER BY l.id DESC LIMIT 200", args)

    def update_lead(self, user, lead_id, status, survey="", lost_reason="",
                    field_worker="", appointment="", result=""):
        self.require(user, "lead.create")
        lead = self.one("SELECT * FROM leads WHERE id=?", (lead_id,))
        if not lead:
            raise Denied("Record not found.")
        self.check_tenant(user, lead["tenant_id"])
        if lead["status"] in ("converted", "lost") and status != lead["status"]:
            raise Invalid("Lead is already closed.")
        self.conn.execute(
            "UPDATE leads SET status=?, survey=?, lost_reason=?, "
            "field_worker=?, assigned=?, appointment=?, result=? WHERE id=?",
            (status, survey or lead["survey"], lost_reason,
             field_worker or lead.get("field_worker", ""),
             field_worker or lead["assigned"],
             appointment or lead["appointment"],
             result or lead.get("result", ""), lead_id))
        self.audit(user, "lead.update", "lead", lead_id,
                   status + (f" field_worker={field_worker}" if field_worker
                             else ""))
        self.conn.commit()

    def delete_lead(self, user, lead_id):
        self.require(user, "lead.delete")
        lead = self.one("SELECT * FROM leads WHERE id=?", (lead_id,))
        if not lead:
            raise Denied("Record not found.")
        self.check_tenant(user, lead["tenant_id"])
        if lead["status"] == "converted":
            raise Invalid("A converted lead cannot be deleted.")
        self.conn.execute("DELETE FROM leads WHERE id=?", (lead_id,))
        self.audit(user, "lead.delete", "lead", lead_id,
                   f"{lead['name']} {lead['area']}")
        self.conn.commit()

    def lead_result(self, user, lead_id, outcome, nic="", router_sn="",
                    router_mac="", email="", package_id=None):
        """Result dropdown: convert / unavailable service / no response."""
        if outcome == "convert":
            if package_id:
                lead = self.one("SELECT * FROM leads WHERE id=?", (lead_id,))
                if not lead:
                    raise Denied("Record not found.")
                self.check_tenant(user, lead["tenant_id"])
                self.conn.execute("UPDATE leads SET package_id=? WHERE id=?",
                                  (int(package_id), lead_id))
                self.conn.commit()
            sub_id = self.convert_lead(user, lead_id, nic, router_sn,
                                       router_mac, email=email)
            self.conn.execute("UPDATE leads SET result='Converted to "
                              "Subscriber' WHERE id=?", (lead_id,))
            self.conn.commit()
            return sub_id
        labels = {"unavailable": "Unavailable Service",
                  "no_response": "Customer Did Not Respond"}
        if outcome not in labels:
            raise Invalid("Choose a result.")
        self.update_lead(user, lead_id, "lost", lost_reason=labels[outcome],
                         result=labels[outcome])
        return None

    def convert_lead(self, user, lead_id, nic, router_sn, router_mac="",
                     email="", address=""):
        """Conversion passes the same NIC/router gates as direct creation."""
        self.require(user, "lead.convert")
        lead = self.one("SELECT * FROM leads WHERE id=?", (lead_id,))
        if not lead:
            raise Denied("Record not found.")
        self.check_tenant(user, lead["tenant_id"])
        if lead["status"] in ("converted", "lost"):
            raise Invalid("Lead is already closed.")
        if not lead["package_id"]:
            raise Invalid("Choose a package before conversion.")
        sub_id = self.create_subscriber(
            user, lead["name"], nic, lead["phone"], lead["area"],
            lead["package_id"], email=email, address=address,
            router_sn=router_sn, router_mac=router_mac,
            tenant_id=lead["tenant_id"])
        self.conn.execute(
            "UPDATE leads SET status='converted', converted_id=? WHERE id=?",
            (sub_id, lead_id))
        self.audit(user, "lead.convert", "lead", lead_id, f"subscriber={sub_id}")
        self.conn.commit()
        return sub_id

    # ------------------------------------------------------------ billing
    def create_invoice(self, user, sub_id, period=None, discount=0):
        self.require(user, "invoice.create")
        sub = self.get_subscriber(user, sub_id)
        if sub["status"] == "terminated":
            raise Invalid("Cannot invoice a terminated subscriber.")
        amount = int(sub["effective_price"])
        discount = int(discount or 0)
        if discount < 0 or discount > amount:
            raise Invalid("Invalid discount.")
        tax = int(round((amount - discount) *
                        float(self.get_setting("tax_pct", "0")) / 100))
        total = amount - discount + tax
        period = period or now().strftime("%Y-%m")
        if self.one("SELECT id FROM invoices WHERE subscriber_id=? AND period=?",
                    (sub_id, period)):
            raise Invalid(f"Invoice for period {period} already exists "
                          "(duplicate generation blocked).")
        serial = f"INV-{self.next_counter('counter_invoice')}"
        due = iso(now() + timedelta(days=7))[:10]
        snapshot = (f"{sub['package_name']} {sub['down_mbps']}Mbps "
                    f"VLAN {sub['vlan_id']} ({sub['company_name']})")
        cur = self.conn.execute(
            "INSERT INTO invoices(tenant_id,serial,subscriber_id,period,amount,"
            "discount,tax,total,due_date,package_snapshot,created_by,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (sub["tenant_id"], serial, sub_id, period, amount, discount, tax,
             total, due, snapshot, user["id"], iso(now())))
        self.audit(user, "invoice.create", "invoice", cur.lastrowid,
                   f"{serial} {sub['internet_id']} PKR {total}")
        self.conn.commit()
        return cur.lastrowid

    def generate_monthly_invoices(self, user, period=None):
        self.require(user, "invoice.create")
        period = period or now().strftime("%Y-%m")
        where, args = self.scoped_where(user, "s.")
        subs = self.q(
            "SELECT s.id FROM subscribers s WHERE s.status IN ('active','suspended')"
            + where, args)
        created = 0
        for s in subs:
            exists = self.one(
                "SELECT id FROM invoices WHERE subscriber_id=? AND period=?",
                (s["id"], period))
            if not exists:
                self.create_invoice(user, s["id"], period)
                created += 1
        return created

    def list_invoices(self, user, search=""):
        self.require_section(user, "billing")
        where, args = self.scoped_where(user, "i.")
        sql = ("SELECT i.*, s.internet_id, s.name AS sub_name, s.phone, s.area, "
               "t.name AS tenant_name, u.display AS created_by_name "
               "FROM invoices i JOIN subscribers s ON s.id=i.subscriber_id "
               "LEFT JOIN tenants t ON t.id=i.tenant_id "
               "LEFT JOIN users u ON u.id=i.created_by WHERE 1=1" + where)
        if search:
            like = f"%{search}%"
            sql += " AND (i.serial LIKE ? OR s.internet_id LIKE ? OR s.name LIKE ?)"
            args += [like] * 3
        rows = self.q(sql + " ORDER BY i.id DESC LIMIT 300", args)
        for r in rows:
            r["phone_masked"] = self.mask_phone(user, r["phone"])
            r["balance"] = r["total"] - r["paid"]
        return rows

    def get_invoice(self, user, invoice_id):
        inv = self.one(
            "SELECT i.*, s.internet_id, s.name AS sub_name FROM invoices i "
            "JOIN subscribers s ON s.id=i.subscriber_id WHERE i.id=?", (invoice_id,))
        if not inv:
            raise Denied("Record not found.")
        if user["role"] == "customer":
            if inv["subscriber_id"] != user.get("subscriber_id"):
                raise Denied("Record not found.")
        else:
            self.check_tenant(user, inv["tenant_id"])
        inv["balance"] = inv["total"] - inv["paid"]
        return inv

    def billing_search(self, user, query, limit=12):
        """Real-time billing search. A hash index maps every normalised
        token (Internet ID, name words, phone, area, NIC last digit) to
        subscriber ids, so exact-token lookup is O(1); a substring pass
        over the same scoped set covers partial typing."""
        self.require_section(user, "billing")
        subs = self.list_subscribers(user)
        index = {}
        for r in subs:
            tokens = [r["internet_id"], r["phone"], r["area"],
                      r["nic_masked"][-1:]] + r["name"].split()
            for tok in tokens:
                key = hashlib.sha256(
                    re.sub(r"[^a-z0-9]", "", str(tok).lower()).encode()
                ).hexdigest()
                index.setdefault(key, set()).add(r["id"])
        q = str(query or "").strip().lower()
        if not q:
            return []
        hit_ids = set()
        for word in q.split():
            key = hashlib.sha256(
                re.sub(r"[^a-z0-9]", "", word).encode()).hexdigest()
            hit_ids |= index.get(key, set())
        digits = re.sub(r"\D", "", q)
        out = []
        for r in subs:
            hay = (f"{r['internet_id']} {r['name']} {r['phone']} {r['area']} "
                   f"{r['router_sn']}").lower()
            if r["id"] in hit_ids or q in hay or (
                    len(digits) == 13
                    and r["nic_hash"] == self.nic_hash(digits)):
                out.append({
                    "id": r["id"], "internet_id": r["internet_id"],
                    "name": r["name"], "area": r["area"],
                    "phone": r["phone_masked"], "status": r["status"],
                    "package": f"{r['package_name']} {r['down_mbps']}Mbps",
                    "pending_amount": r["pending_amount"]})
            if len(out) >= limit:
                break
        return out

    def subscriber_bills(self, user, sub_id):
        sub = self.get_subscriber(user, sub_id)
        rows = self.q(
            "SELECT i.*, u.display AS created_by_name FROM invoices i "
            "LEFT JOIN users u ON u.id=i.created_by "
            "WHERE i.subscriber_id=? ORDER BY i.id DESC", (sub_id,))
        for r in rows:
            r["balance"] = r["total"] - r["paid"]
        outstanding = sum(r["balance"] for r in rows
                          if r["status"] in ("unpaid", "partial"))
        return sub, rows, outstanding

    def mark_invoice_unpaid(self, user, invoice_id, reason=""):
        """Owner-only: reopen a paid/partial invoice. Verified payments
        against it are reversed (records and TIDs stay consumed) and the
        reversal is audit-logged; expiry is not silently rolled back."""
        self.require(user, "invoice.unpaid")
        inv = self.get_invoice(user, invoice_id)
        if inv["status"] not in ("paid", "partial"):
            raise Invalid("Only a paid or partial invoice can be made unpaid.")
        pays = self.q("SELECT id FROM payments WHERE invoice_id=? "
                      "AND status='verified'", (invoice_id,))
        for pay in pays:
            self.conn.execute(
                "UPDATE payments SET status='reversed', note=? WHERE id=?",
                ("Invoice made unpaid by Owner. " + reason, pay["id"]))
        self.conn.execute(
            "UPDATE invoices SET paid=0, status='unpaid' WHERE id=?",
            (invoice_id,))
        self.audit(user, "invoice.unpaid", "invoice", invoice_id,
                   f"{inv['serial']} reopened; {len(pays)} payment(s) "
                   f"reversed. {reason}".strip())
        self.conn.commit()

    def checkout(self, user, sub_id, amount, advance=0, method="cash",
                 provider="", merchant="", tid="", payer=""):
        """Collect outstanding (full/partial amount chosen by cashier) plus
        an optional advance. Advance creates the next period invoice at
        the activated package sale price and pays against it, so renewal
        and the renewal email follow the normal verified-payment path."""
        self.require(user, "payment.record")
        sub, bills, outstanding = self.subscriber_bills(user, sub_id)
        amount, advance = int(amount or 0), int(advance or 0)
        if amount < 0 or advance < 0 or amount + advance <= 0:
            raise Invalid("Enter an amount to collect.")
        if amount > outstanding:
            raise Invalid(f"Amount exceeds total outstanding PKR "
                          f"{outstanding}. Use the advance section for "
                          "extra money.")
        targets = []  # (invoice_id, take)
        left = amount
        for inv in sorted((b for b in bills
                           if b["status"] in ("unpaid", "partial")),
                          key=lambda b: b["id"]):
            if left <= 0:
                break
            take = min(left, inv["balance"])
            targets.append((inv["id"], take))
            left -= take
        if advance:
            price = int(sub["effective_price"])
            months = max(1, round(advance / price)) if price else 1
            base = now()
            made = 0
            for m in range(1, 25):
                if made >= months:
                    break
                y = base.year + (base.month - 1 + m) // 12
                mo = (base.month - 1 + m) % 12 + 1
                period = f"{y:04d}-{mo:02d}"
                if self.one("SELECT id FROM invoices WHERE subscriber_id=? "
                            "AND period=?", (sub_id, period)):
                    continue
                inv_id = self.create_invoice(user, sub_id, period)
                total = self.get_invoice(user, inv_id)["total"]
                targets.append((inv_id, min(total, advance - sum(
                    t for _, t in targets[-(made):]) if made else advance)))
                made += 1
            # Normalise advance takes so they sum exactly to advance.
            adv_targets = targets[len(targets) - made:] if made else []
            fixed, run = [], 0
            for inv_id, _take in adv_targets:
                total = self.get_invoice(user, inv_id)["total"]
                take = min(total, advance - run)
                if take > 0:
                    fixed.append((inv_id, take))
                    run += take
            targets = targets[:len(targets) - made] + fixed
            if run < advance:
                raise Invalid("Advance is larger than the next 24 monthly "
                              "invoices can hold.")
        # One TID settles one payment: an online checkout covering several
        # invoices records the TID on the first and links the rest by note
        # only when there is a single target; multi-invoice online money
        # must be recorded per invoice to keep TID uniqueness honest.
        if method == "online" and len(targets) > 1:
            raise Invalid("Online payment with one TID settles one invoice. "
                          "Collect cash here, or record the online payment "
                          "against a single invoice in Payments & TID.")
        receipts = []
        for inv_id, take in targets:
            if take <= 0:
                continue
            pid = self.record_payment(
                user, inv_id, take, method=method, provider=provider,
                merchant=merchant, tid=tid, payer=payer)
            receipts.append(pid)
        self.audit(user, "billing.checkout", "subscriber", sub_id,
                   f"{sub['internet_id']} collected PKR {amount} "
                   f"advance PKR {advance} via {method}")
        self.conn.commit()
        return receipts

    # ------------------------------------------------------------ payments
    def record_payment(self, user, invoice_id, amount, method="cash",
                       provider="", merchant="", tid="", payer="",
                       paid_at=None, idempotency_key=None):
        """Cash settles immediately with a receipt serial. Online money is
        Pending Verification until verified; one normalised TID settles one
        payment globally, across every tenant."""
        self.require(user, "payment.record")
        inv = self.get_invoice(user, invoice_id)
        amount = int(amount)
        if amount <= 0:
            raise Invalid("Amount must be positive.")
        if inv["status"] == "paid":
            raise Invalid("Invoice is already fully paid.")
        if amount > inv["total"] - inv["paid"]:
            raise Invalid("Amount exceeds invoice balance PKR "
                          f"{inv['total'] - inv['paid']}. Record advance "
                          "against the next invoice instead.")
        if idempotency_key:
            existing = self.one(
                "SELECT id FROM payments WHERE idempotency_key=?", (idempotency_key,))
            if existing:
                return existing["id"]
        paid_at = iso(parse_dt(paid_at)) if paid_at else iso(now())
        tid_norm = ""
        status = "verified"
        verified_at = iso(now())
        if method == "online":
            if provider not in ONLINE_PROVIDERS:
                raise Invalid("Choose a valid online provider.")
            if not merchant.strip():
                raise Invalid("Receiving merchant/business account is required.")
            tid_norm = norm_tid(tid)
            if len(tid_norm) < 6:
                raise Invalid("A valid TID / transaction ID (vTID) is required.")
            dup = self.one(
                "SELECT id FROM payments WHERE provider=? AND merchant=? "
                "AND tid_norm=?", (provider, merchant.strip(), tid_norm))
            if dup:
                # Never reveal the first customer or tenant.
                self.audit(user, "payment.duplicate_tid", "invoice", invoice_id,
                           f"{provider} TID blocked")
                self.conn.commit()
                raise Invalid("This TID has already been used. Duplicate blocked.")
            status = "pending"
            verified_at = None
        elif method == "cash":
            if tid:
                raise Invalid("Cash uses a receipt serial, never a TID.")
            provider = "Cash"
        else:
            raise Invalid("Payment method must be cash or online.")
        receipt = f"RCPT-{self.next_counter('counter_receipt')}"
        try:
            cur = self.conn.execute(
                "INSERT INTO payments(tenant_id,receipt_serial,invoice_id,"
                "subscriber_id,amount,method,provider,merchant,tid_raw,tid_norm,"
                "payer_masked,paid_at,recorded_at,verified_at,status,collector_id,"
                "verifier_id,idempotency_key) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (inv["tenant_id"], receipt, invoice_id, inv["subscriber_id"],
                 amount, method, provider, merchant.strip(), str(tid or ""),
                 tid_norm, payer, paid_at, iso(now()), verified_at, status,
                 user["id"], user["id"] if status == "verified" else None,
                 idempotency_key))
        except sqlite3.IntegrityError:
            raise Invalid("This TID has already been used. Duplicate blocked.")
        self.audit(user, "payment.record", "payment", cur.lastrowid,
                   f"{receipt} PKR {amount} {provider} status={status}")
        self.conn.commit()
        if status == "verified":
            self._apply_verified_payment(cur.lastrowid)
        return cur.lastrowid

    def _apply_verified_payment(self, payment_id):
        pay = self.one("SELECT * FROM payments WHERE id=?", (payment_id,))
        inv = self.one("SELECT * FROM invoices WHERE id=?", (pay["invoice_id"],))
        paid = min(inv["total"], inv["paid"] + pay["amount"])
        status = "paid" if paid >= inv["total"] else "partial"
        self.conn.execute("UPDATE invoices SET paid=?, status=? WHERE id=?",
                          (paid, status, inv["id"]))
        self.conn.commit()
        if status == "paid":
            self._renew_subscription(pay["subscriber_id"], pay)

    def _renew_subscription(self, sub_id, pay):
        """Extend expiry 30 days, cancel stale reminders, queue renewal email
        and reschedule 2d/1d/4h reminders from the new expiry (REQ-192+)."""
        sub = self.one("SELECT * FROM subscribers WHERE id=?", (sub_id,))
        base = now()
        if sub["expiry_at"]:
            old = parse_dt(sub["expiry_at"])
            if old > base:
                base = old
        new_expiry = base + timedelta(days=30)
        self.conn.execute("UPDATE subscribers SET expiry_at=? WHERE id=?",
                          (iso(new_expiry), sub_id))
        self.conn.commit()
        self.schedule_alerts(sub_id, renewal_payment=pay)

    def verify_payment(self, user, payment_id, approve=True, note=""):
        self.require(user, "payment.verify")
        pay = self.one("SELECT * FROM payments WHERE id=?", (payment_id,))
        if not pay:
            raise Denied("Record not found.")
        self.check_tenant(user, pay["tenant_id"])
        if pay["status"] != "pending":
            raise Invalid("Only pending payments can be verified.")
        if pay["collector_id"] == user["id"]:  # maker is never checker, Owner too
            raise Denied("Maker cannot verify own payment. Another officer must check.")
        new_status = "verified" if approve else "rejected"
        self.conn.execute(
            "UPDATE payments SET status=?, verifier_id=?, verified_at=?, note=? "
            "WHERE id=?", (new_status, user["id"], iso(now()), note, payment_id))
        self.audit(user, "payment." + new_status, "payment", payment_id,
                   f"{pay['provider']} PKR {pay['amount']}")
        self.conn.commit()
        if approve:
            self._apply_verified_payment(payment_id)

    def reverse_payment(self, user, payment_id, reason):
        self.require(user, "payment.reverse")
        if not reason.strip():
            raise Invalid("Reversal reason is required.")
        pay = self.one("SELECT * FROM payments WHERE id=?", (payment_id,))
        if not pay or pay["status"] != "verified":
            raise Invalid("Only verified payments can be reversed.")
        inv = self.one("SELECT * FROM invoices WHERE id=?", (pay["invoice_id"],))
        paid = max(0, inv["paid"] - pay["amount"])
        status = "paid" if paid >= inv["total"] else ("partial" if paid else "unpaid")
        self.conn.execute("UPDATE payments SET status='reversed', note=? WHERE id=?",
                          (reason, payment_id))
        self.conn.execute("UPDATE invoices SET paid=?, status=? WHERE id=?",
                          (paid, status, inv["id"]))
        # TID stays consumed forever (unique index keeps the row).
        self.audit(user, "payment.reversed", "payment", payment_id, reason)
        self.conn.commit()

    def edit_payment(self, user, payment_id, amount=None, provider=None,
                     merchant=None, tid=None, payer=None, paid_at=None,
                     note=None, new_status=None):
        """Edit payment details/status with integrity: verified-money edits
        are Owner-only and recalculate the invoice; status changes go
        through verify/reject/reverse, never a raw status write; a TID
        can never be moved onto another payment."""
        self.require(user, "payment.edit")
        pay = self.one("SELECT * FROM payments WHERE id=?", (payment_id,))
        if not pay:
            raise Denied("Record not found.")
        self.check_tenant(user, pay["tenant_id"])
        if pay["status"] == "verified" and user["role"] != "owner":
            raise Denied("Only the Owner can edit a verified payment.")
        if pay["status"] in ("reversed", "rejected") and (
                amount is not None or tid):
            raise Invalid("A reversed/rejected payment keeps its amount "
                          "and TID forever; record a new payment instead.")
        fields, args = [], []
        if amount is not None and int(amount) != pay["amount"]:
            if int(amount) <= 0:
                raise Invalid("Amount must be positive.")
            fields.append("amount=?")
            args.append(int(amount))
        for col, val in (("provider", provider), ("merchant", merchant),
                         ("payer_masked", payer), ("note", note)):
            if val is not None and str(val) != str(pay[col] or ""):
                fields.append(f"{col}=?")
                args.append(str(val))
        if paid_at:
            fields.append("paid_at=?")
            args.append(iso(parse_dt(paid_at)))
        if tid:
            tid_norm = norm_tid(tid)
            if len(tid_norm) < 6:
                raise Invalid("A valid TID / transaction ID (vTID) is required.")
            dup = self.one(
                "SELECT id FROM payments WHERE provider=? AND merchant=? "
                "AND tid_norm=? AND id<>?",
                (provider or pay["provider"], merchant or pay["merchant"],
                 tid_norm, payment_id))
            if dup:
                raise Invalid("This TID has already been used. "
                              "Duplicate blocked.")
            fields += ["tid_raw=?", "tid_norm=?"]
            args += [str(tid), tid_norm]
        if fields:
            self.conn.execute(
                f"UPDATE payments SET {','.join(fields)} WHERE id=?",
                args + [payment_id])
            self.audit(user, "payment.edit", "payment", payment_id,
                       ",".join(f.split("=")[0] for f in fields))
            self.conn.commit()
            if pay["status"] == "verified":
                inv = self.one("SELECT * FROM invoices WHERE id=?",
                               (pay["invoice_id"],))
                paid = self.one(
                    "SELECT COALESCE(SUM(amount),0) s FROM payments "
                    "WHERE invoice_id=? AND status='verified'",
                    (inv["id"],))["s"]
                paid = min(inv["total"], paid)
                status = ("paid" if paid >= inv["total"]
                          else "partial" if paid else "unpaid")
                self.conn.execute(
                    "UPDATE invoices SET paid=?,status=? WHERE id=?",
                    (paid, status, inv["id"]))
                self.conn.commit()
        if new_status and new_status != pay["status"]:
            if new_status == "verified":
                self.verify_payment(user, payment_id, approve=True)
            elif new_status == "rejected":
                self.verify_payment(user, payment_id, approve=False)
            elif new_status == "reversed":
                self.reverse_payment(user, payment_id,
                                     note or "Reversed from payment edit")
            else:
                raise Invalid("Status can move to verified, rejected or "
                              "reversed only.")

    def list_payments(self, user, status=""):
        self.require_section(user, "payments")
        where, args = self.scoped_where(user, "p.")
        sql = ("SELECT p.*, s.internet_id, s.name AS sub_name, i.serial AS inv_serial, "
               "t.name AS tenant_name, u.display AS collector_name "
               "FROM payments p JOIN subscribers s ON s.id=p.subscriber_id "
               "JOIN invoices i ON i.id=p.invoice_id "
               "LEFT JOIN tenants t ON t.id=p.tenant_id "
               "LEFT JOIN users u ON u.id=p.collector_id WHERE 1=1" + where)
        if status:
            sql += " AND p.status=?"
            args.append(status)
        return self.q(sql + " ORDER BY p.id DESC LIMIT 300", args)

    def invoice_print_data(self, user, invoice_id):
        inv = self.get_invoice(user, invoice_id)
        sub = self.get_subscriber(user, inv["subscriber_id"]) \
            if user["role"] != "reporting" else None
        pays = self.q("SELECT * FROM payments WHERE invoice_id=? "
                      "ORDER BY id", (invoice_id,))
        return inv, sub, pays

    def cash_closing(self, user, counted, note=""):
        self.require(user, "cash.close")
        tenant_id = self.tenant_scope(user)
        day = now().strftime("%Y-%m-%d")
        sql = ("SELECT COALESCE(SUM(amount),0) s FROM payments WHERE method='cash' "
               "AND status='verified' AND collector_id=? AND recorded_at LIKE ?")
        expected = self.one(sql, (user["id"], day + "%"))["s"]
        counted = int(counted)
        if counted < 0:
            raise Invalid("Counted cash cannot be negative.")
        variance = counted - expected
        alert = 1 if abs(variance) > 500 else 0
        cur = self.conn.execute(
            "INSERT INTO cash_closings(tenant_id,user_id,day,expected,counted,"
            "variance,alert,note,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (tenant_id, user["id"], day, expected, counted, variance, alert,
             note, iso(now())))
        self.audit(user, "cash.close", "cash_closing", cur.lastrowid,
                   f"expected={expected} counted={counted} variance={variance}"
                   + (" ALERT>500" if alert else ""))
        self.conn.commit()
        return {"expected": expected, "counted": counted,
                "variance": variance, "alert": bool(alert)}

    def request_discount(self, user, invoice_id, amount, reason):
        self.require(user, "discount.request")
        inv = self.get_invoice(user, invoice_id)
        if int(amount) <= 0 or int(amount) > inv["total"] - inv["paid"]:
            raise Invalid("Discount must be positive and within the balance.")
        cur = self.conn.execute(
            "INSERT INTO approvals(tenant_id,kind,entity,entity_id,amount,maker_id,"
            "reason,created_at) VALUES(?,?,?,?,?,?,?,?)",
            (inv["tenant_id"], "discount", "invoice", invoice_id, int(amount),
             user["id"], reason, iso(now())))
        self.audit(user, "discount.request", "invoice", invoice_id,
                   f"PKR {amount}: {reason}")
        self.conn.commit()
        return cur.lastrowid

    def decide_approval(self, user, approval_id, approve=True):
        self.require(user, "discount.approve")
        ap = self.one("SELECT * FROM approvals WHERE id=?", (approval_id,))
        if not ap or ap["status"] != "pending":
            raise Invalid("Approval not pending.")
        if ap["maker_id"] == user["id"]:
            raise Denied("Maker cannot approve own request.")
        status = "approved" if approve else "rejected"
        self.conn.execute(
            "UPDATE approvals SET status=?, checker_id=?, decided_at=? WHERE id=?",
            (status, user["id"], iso(now()), approval_id))
        if approve and ap["kind"] == "discount":
            inv = self.one("SELECT * FROM invoices WHERE id=?", (ap["entity_id"],))
            discount = inv["discount"] + ap["amount"]
            total = max(0, inv["total"] - ap["amount"])
            st = "paid" if inv["paid"] >= total else inv["status"]
            self.conn.execute(
                "UPDATE invoices SET discount=?, total=?, status=? WHERE id=?",
                (discount, total, st, inv["id"]))
        self.audit(user, "approval." + status, ap["entity"], ap["entity_id"],
                   f"{ap['kind']} PKR {ap['amount']}")
        self.conn.commit()

    # ------------------------------------------------------------ activation / RADIUS
    def activation_gates(self, sub):
        """Return list of (gate, passed, detail)."""
        paid_invoice = self.one(
            "SELECT id FROM invoices WHERE subscriber_id=? AND status='paid' "
            "ORDER BY id DESC LIMIT 1", (sub["id"],))
        pkg = self.get_package(sub["package_id"]) if sub["package_id"] else None
        return [
            ("NIC recorded", bool(sub["nic_hash"]), "masked on screen"),
            ("Router serial unique", bool(sub["router_sn"]),
             sub["router_sn"] or "missing"),
            ("Package + VLAN assigned", bool(pkg),
             f"VLAN {pkg['vlan_id']} / {pkg['radius_profile']}" if pkg else "missing"),
            ("First payment verified & invoice paid", bool(paid_invoice),
             "pending TID does not count" if not paid_invoice else "cleared"),
        ]

    def activate(self, user, sub_id, speed_test="", checklist=None):
        self.require(user, "service.activate")
        sub = self.get_subscriber(user, sub_id)
        if sub["status"] == "active":
            raise Invalid("Subscriber is already active.")
        if sub["status"] == "terminated":
            raise Invalid("Terminated subscriber cannot be activated.")
        failed = [g for g, ok, _ in self.activation_gates(sub) if not ok]
        if failed:
            self.audit(user, "activation.blocked", "subscriber", sub_id,
                       "; ".join(failed))
            self.conn.commit()
            raise Invalid("Activation blocked — gates failed: " + "; ".join(failed))
        pkg = self.get_package(sub["package_id"])
        expiry = sub["expiry_at"]
        if not expiry or parse_dt(expiry) <= now():
            expiry = iso(now() + timedelta(days=30))
        self.conn.execute(
            "UPDATE subscribers SET status='active', expiry_at=? WHERE id=?",
            (expiry, sub_id))
        cur = self.conn.execute(
            "INSERT INTO activation_jobs(tenant_id,subscriber_id,officer_id,"
            "checklist,speed_test,status,created_at,completed_at) "
            "VALUES(?,?,?,?,?,'complete',?,?)",
            (sub["tenant_id"], sub_id, user["id"],
             json.dumps(checklist or {"fiber": True, "router_scan": True,
                                      "pppoe_test": True}),
             speed_test, iso(now()), iso(now())))
        self._radius_connect(sub, pkg)
        self.audit(user, "service.activate", "subscriber", sub_id,
                   f"{sub['internet_id']} VLAN {pkg['vlan_id']} "
                   f"profile {pkg['radius_profile']} (RADIUS simulated)")
        self.conn.commit()
        self.schedule_alerts(sub_id)
        return cur.lastrowid

    def _radius_connect(self, sub, pkg):
        """Simulated RADIUS adapter. Real FreeRADIUS/MikroTik needs server
        credentials; until configured sessions are labelled simulated."""
        self.conn.execute(
            "UPDATE radius_sessions SET status='stopped', stopped_at=? "
            "WHERE internet_id=? AND status='online'", (iso(now()), sub["internet_id"]))
        self.conn.execute(
            "INSERT INTO radius_sessions(tenant_id,internet_id,ip,mac,vlan_id,"
            "profile,started_at,status,note) VALUES(?,?,?,?,?,?,?,'online',?)",
            (sub["tenant_id"], sub["internet_id"],
             f"100.64.{sub['id'] % 200 + 1}.{sub['id'] % 250 + 2}",
             sub["router_mac"], pkg["vlan_id"], pkg["radius_profile"],
             iso(now()), "simulated adapter"))

    def _radius_disconnect(self, internet_id, reason):
        self.conn.execute(
            "UPDATE radius_sessions SET status='kicked', stopped_at=?, note=? "
            "WHERE internet_id=? AND status='online'",
            (iso(now()), reason, internet_id))

    def suspend(self, user, sub_id, reason="Non-payment"):
        self.require(user, "service.suspend")
        sub = self.get_subscriber(user, sub_id)
        if sub["status"] != "active":
            raise Invalid("Only active subscribers can be suspended.")
        self.conn.execute("UPDATE subscribers SET status='suspended' WHERE id=?",
                          (sub_id,))
        self._radius_disconnect(sub["internet_id"], "suspended: " + reason)
        self.audit(user, "service.suspend", "subscriber", sub_id, reason)
        self.conn.commit()

    def terminate(self, user, sub_id, reason=""):
        self.require(user, "service.suspend")
        sub = self.get_subscriber(user, sub_id)
        self.conn.execute("UPDATE subscribers SET status='terminated' WHERE id=?",
                          (sub_id,))
        self._radius_disconnect(sub["internet_id"], "terminated")
        self.audit(user, "service.terminate", "subscriber", sub_id,
                   reason + " Internet ID never reused")
        self.conn.commit()

    def radius_reconcile(self, user=None):
        """Kick online sessions that should not be online (suspended,
        terminated, expired or unknown). Returns drift list."""
        if user is not None:
            self.require(user, "radius.reconcile")
        drift = []
        for sess in self.q("SELECT * FROM radius_sessions WHERE status='online'"):
            sub = self.one("SELECT * FROM subscribers WHERE internet_id=?",
                           (sess["internet_id"],))
            reason = None
            if not sub:
                reason = "unknown user online"
            elif sub["status"] != "active":
                reason = f"subscriber is {sub['status']}"
            elif sub["expiry_at"] and parse_dt(sub["expiry_at"]) <= now():
                reason = "subscription expired"
            if reason:
                self._radius_disconnect(sess["internet_id"], "drift: " + reason)
                drift.append({"internet_id": sess["internet_id"], "reason": reason})
        if user is not None:
            self.audit(user, "radius.reconcile", "radius", "",
                       f"{len(drift)} drift session(s) kicked (simulated)")
        self.conn.commit()
        return drift

    def list_sessions(self, user):
        self.require_section(user, "activation")
        where, args = self.scoped_where(user, "r.")
        return self.q(
            "SELECT r.*, s.name AS sub_name, s.status AS sub_status "
            "FROM radius_sessions r LEFT JOIN subscribers s "
            "ON s.internet_id=r.internet_id WHERE 1=1" + where +
            " ORDER BY r.id DESC LIMIT 200", args)

    # ------------------------------------------------------------ email alerts
    def schedule_alerts(self, sub_id, renewal_payment=None):
        """(Re)schedule 2d/1d/4h reminders from current expiry; cancel stale
        unsent reminders; optionally queue the renewal-confirmation email.
        Idempotency keys make re-runs duplicate-free."""
        sub = self.one("SELECT * FROM subscribers WHERE id=?", (sub_id,))
        if not sub or not sub["expiry_at"]:
            return
        expiry = parse_dt(sub["expiry_at"])
        period_key = expiry.strftime("%Y%m%d%H%M")
        # Cancel unsent reminders belonging to any older expiry.
        self.conn.execute(
            "UPDATE email_alerts SET status='cancelled', "
            "error='superseded by renewal/new expiry' WHERE subscriber_id=? "
            "AND alert_type LIKE 'expiry_%' AND status='scheduled' "
            "AND period_key<>?", (sub_id, period_key))
        pkg = self.get_package(sub["package_id"]) if sub["package_id"] else {}
        for alert_type, offset, label in ALERT_OFFSETS:
            when = expiry - offset
            key = f"{sub['tenant_id']}:{sub_id}:{period_key}:{alert_type}"
            status = "scheduled"
            error = ""
            if when <= now() - timedelta(minutes=1) and expiry > now():
                # Reminder point already passed but not yet due-processed:
                # keep scheduled so the runner sends it once, unless the
                # whole window is stale (handled by runner stale check).
                pass
            self.conn.execute(
                "INSERT OR IGNORE INTO email_alerts(tenant_id,subscriber_id,"
                "alert_type,period_key,idempotency_key,recipient_masked,subject,"
                "scheduled_at,status,error,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (sub["tenant_id"], sub_id, alert_type, period_key, key,
                 self.mask_email(sub["email"]),
                 f"Flash Fiber: your internet expires in {label} "
                 f"({iso(expiry)}) — {sub['internet_id']}",
                 iso(when), status, error, iso(now())))
        if renewal_payment:
            key = f"{sub['tenant_id']}:{sub_id}:renewal:{renewal_payment['id']}"
            self.conn.execute(
                "INSERT OR IGNORE INTO email_alerts(tenant_id,subscriber_id,"
                "alert_type,period_key,idempotency_key,recipient_masked,subject,"
                "scheduled_at,status,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (sub["tenant_id"], sub_id, "renewal", period_key, key,
                 self.mask_email(sub["email"]),
                 f"Flash Fiber: subscription renewed — new expiry {iso(expiry)} "
                 f"({sub['internet_id']})",
                 iso(now()), "scheduled", iso(now())))
        self.conn.commit()

    def _send_email(self, sub, alert):
        """SMTP when configured, else simulated log. Returns (ok, msg_id, error)."""
        host = self.get_setting("smtp_host")
        if not sub["email"]:
            return False, "", "no email address on subscriber"
        if not host:
            return True, "simulated-" + secrets.token_hex(4), ""
        try:
            msg = EmailMessage()
            msg["Subject"] = alert["subject"]
            msg["From"] = self.get_setting("smtp_from")
            msg["To"] = sub["email"]
            msg.set_content(
                f"Assalam-o-Alaikum {sub['name']},\n\n{alert['subject']}\n"
                f"Internet ID: {sub['internet_id']}\n"
                f"Package expiry: {sub['expiry_at']}\n\n"
                "Please renew before expiry to avoid disconnection. "
                "— Flash Fiber ISP")
            with smtplib.SMTP(host, int(self.get_setting("smtp_port", "587")),
                              timeout=15) as smtp:
                smtp.starttls()
                if self.get_setting("smtp_user"):
                    smtp.login(self.get_setting("smtp_user"),
                               self.get_setting("smtp_pass"))
                smtp.send_message(msg)
            return True, "smtp-" + secrets.token_hex(4), ""
        except Exception as exc:  # delivery failure never blocks billing
            return False, "", str(exc)[:200]

    def run_email_scheduler(self, user=None, at=None):
        """Send every due alert exactly once. Safe to run repeatedly."""
        if user is not None:
            self.require(user, "email.run")
        at = at or now()
        due = self.q(
            "SELECT * FROM email_alerts WHERE status='scheduled' "
            "AND scheduled_at<=? ORDER BY scheduled_at", (iso(at),))
        sent = skipped = failed = 0
        for alert in due:
            sub = self.one("SELECT * FROM subscribers WHERE id=?",
                           (alert["subscriber_id"],))
            if not sub:
                continue
            # Stale reminder: expiry moved or already passed.
            if alert["alert_type"].startswith("expiry_"):
                expiry = parse_dt(sub["expiry_at"]) if sub["expiry_at"] else None
                if not expiry or expiry.strftime("%Y%m%d%H%M") != alert["period_key"]:
                    self.conn.execute(
                        "UPDATE email_alerts SET status='cancelled', "
                        "error='stale: expiry changed' WHERE id=?", (alert["id"],))
                    skipped += 1
                    continue
                if sub["email_optout"]:
                    self.conn.execute(
                        "UPDATE email_alerts SET status='opted_out' WHERE id=?",
                        (alert["id"],))
                    skipped += 1
                    continue
            ok, msg_id, error = self._send_email(sub, alert)
            if ok:
                simulated = msg_id.startswith("simulated-")
                self.conn.execute(
                    "UPDATE email_alerts SET status=?, sent_at=?, attempts=attempts+1, "
                    "provider_msg_id=?, error='' WHERE id=?",
                    ("sent_simulated" if simulated else "sent",
                     iso(at), msg_id, alert["id"]))
                sent += 1
            else:
                attempts = alert["attempts"] + 1
                status = "failed" if attempts >= 3 else "scheduled"
                retry_at = iso(at + timedelta(minutes=15 * attempts))
                self.conn.execute(
                    "UPDATE email_alerts SET status=?, attempts=?, error=?, "
                    "scheduled_at=? WHERE id=?",
                    (status, attempts, error,
                     retry_at if status == "scheduled" else alert["scheduled_at"],
                     alert["id"]))
                failed += 1
        if user is not None:
            self.audit(user, "email.scheduler", "email_alerts", "",
                       f"sent={sent} skipped={skipped} failed={failed}")
        self.conn.commit()
        return {"sent": sent, "skipped": skipped, "failed": failed}

    def list_email_alerts(self, user):
        self.require_section(user, "email")
        where, args = self.scoped_where(user, "e.")
        return self.q(
            "SELECT e.*, s.internet_id, s.name AS sub_name, s.email_optout, "
            "t.name AS tenant_name FROM email_alerts e "
            "JOIN subscribers s ON s.id=e.subscriber_id "
            "LEFT JOIN tenants t ON t.id=e.tenant_id WHERE 1=1" + where +
            " ORDER BY e.scheduled_at DESC LIMIT 300", args)

    def resend_email(self, user, alert_id):
        self.require(user, "email.resend")
        alert = self.one("SELECT * FROM email_alerts WHERE id=?", (alert_id,))
        if not alert:
            raise Denied("Record not found.")
        self.check_tenant(user, alert["tenant_id"])
        if alert["status"] not in ("failed", "scheduled"):
            raise Invalid("Only failed/scheduled alerts can be resent.")
        self.conn.execute(
            "UPDATE email_alerts SET status='scheduled', attempts=0, "
            "scheduled_at=? WHERE id=?", (iso(now()), alert_id))
        self.audit(user, "email.resend", "email_alert", alert_id, alert["alert_type"])
        self.conn.commit()

    # ------------------------------------------------------------ inventory
    INVENTORY_CATEGORIES = ["Router / ONT", "Android Box", "Remote",
                            "PowerBeam", "LiteBeam", "Steel Wire",
                            "Fiber Cable", "Other"]

    def add_inventory(self, user, serial, mac, model, cost=0, tenant_id=None,
                      location="Main store", category="Router / ONT"):
        self.require(user, "inventory.manage")
        if int(cost or 0) < 0:
            raise Invalid("Purchase price cannot be negative.")
        if category not in self.INVENTORY_CATEGORIES:
            raise Invalid("Choose a device category.")
        serial = serial.strip().upper() or \
            f"FF-{category.replace(' ', '')[:6].upper()}-{secrets.token_hex(3).upper()}"
        mac = mac.strip().upper() or \
            "FF:" + ":".join(secrets.token_hex(1).upper() for _ in range(5))
        try:
            cur = self.conn.execute(
                "INSERT INTO inventory(tenant_id,serial,mac,model,cost,location,"
                "updated_at,category) VALUES(?,?,?,?,?,?,?,?)",
                (tenant_id, serial, mac, model,
                 int(cost or 0),
                 location, iso(now()), category))
        except sqlite3.IntegrityError:
            raise Invalid("Serial or MAC already in inventory.")
        self.audit(user, "inventory.add", "inventory", cur.lastrowid,
                   f"{category} {serial}")
        self.conn.commit()
        return cur.lastrowid

    def list_inventory(self, user):
        self.require_section(user, "inventory")
        scope = self.tenant_scope(user)
        sql = ("SELECT i.*, s.internet_id FROM inventory i "
               "LEFT JOIN subscribers s ON s.id=i.assigned_sub WHERE 1=1")
        args = []
        if scope is not None:
            sql += " AND (i.tenant_id=? OR i.assigned_sub IN "
            sql += "(SELECT id FROM subscribers WHERE tenant_id=?))"
            args += [scope, scope]
        rows = self.q(sql + " ORDER BY i.id DESC LIMIT 300", args)
        if user["role"] != "owner":
            for r in rows:
                r["cost"] = None  # purchase price: Owner only
        return rows

    def issue_inventory(self, user, item_id, sub_id=None, to_type="subscriber",
                        to_name="", to_contact="", lead_id=None):
        """Issue to a subscriber, a new customer (lead), a walk-in
        customer, or a field worker carrying stock for a new connection."""
        self.require(user, "inventory.issue")
        item = self.one("SELECT * FROM inventory WHERE id=?", (item_id,))
        if not item:
            raise Denied("Record not found.")
        scope = self.tenant_scope(user)
        if scope is not None and item["tenant_id"] not in (None, scope) \
                and user["role"] != "field_worker":
            raise Denied("Record not found.")  # allocated stock only
        if item["status"] == "issued":
            raise Invalid("Device already issued.")
        if item["status"] in ("written_off", "faulty"):
            raise Invalid(f"Device is {item['status']} and cannot be issued.")
        label = ""
        if to_type == "subscriber":
            sub = self.get_subscriber(user, sub_id)
            label = sub["internet_id"]
            self.conn.execute(
                "UPDATE subscribers SET router_sn=?, router_mac=? WHERE id=?",
                (item["serial"], item["mac"], sub_id))
        elif to_type == "lead":
            lead = self.one("SELECT * FROM leads WHERE id=?", (lead_id,))
            if not lead:
                raise Denied("Record not found.")
            self.check_tenant(user, lead["tenant_id"])
            label = f"new customer {lead['name']}"
            to_name, to_contact = lead["name"], lead["phone"]
        elif to_type in ("walk_in", "field_worker"):
            if not to_name.strip():
                raise Invalid("Name is required for walk-in / field worker "
                              "issue.")
            label = ("walk-in " if to_type == "walk_in"
                     else "field worker ") + to_name
        else:
            raise Invalid("Choose who the device is issued to.")
        self.conn.execute(
            "UPDATE inventory SET status='issued', assigned_sub=?, "
            "issued_to_type=?, issued_to_name=?, issued_to_contact=?, "
            "issued_lead_id=?, updated_at=? WHERE id=?",
            (sub_id if to_type == "subscriber" else None, to_type,
             to_name, to_contact, lead_id if to_type == "lead" else None,
             iso(now()), item_id))
        self.audit(user, "inventory.issue", "inventory", item_id,
                   f"{item['serial']} -> {label}")
        self.conn.commit()

    def return_inventory(self, user, item_id, status="in_stock"):
        self.require(user, "inventory.issue")
        if status not in ("in_stock", "faulty", "repair"):
            raise Invalid("Invalid return status.")
        item = self.one("SELECT * FROM inventory WHERE id=?", (item_id,))
        if not item:
            raise Denied("Record not found.")
        scope = self.tenant_scope(user)
        if scope is not None and item["tenant_id"] != scope:
            raise Denied("Record not found.")
        self.conn.execute(
            "UPDATE inventory SET status=?, assigned_sub=NULL, "
            "issued_to_type='', issued_to_name='', issued_to_contact='', "
            "issued_lead_id=NULL, updated_at=? WHERE id=?",
            (status, iso(now()), item_id))
        self.audit(user, "inventory.return", "inventory", item_id, status)
        self.conn.commit()

    def writeoff_inventory(self, user, item_id, reason):
        self.require(user, "inventory.writeoff")  # Owner only
        self.conn.execute(
            "UPDATE inventory SET status='written_off', assigned_sub=NULL, "
            "updated_at=? WHERE id=?", (iso(now()), item_id))
        self.audit(user, "inventory.writeoff", "inventory", item_id, reason)
        self.conn.commit()

    # ------------------------------------------------------------ complaints / outages
    TICKET_ROUTING = {"Billing": "billing", "No internet": "activation",
                      "Slow speed": "activation", "Router": "activation",
                      "Shifting": "activation", "Package change": "billing"}
    SLA_HOURS = {"Urgent": 4, "High": 8, "Normal": 24, "Low": 48}

    def create_ticket(self, user, sub_id, category, subject, priority="Normal"):
        self.require(user, "ticket.create")
        if user["role"] == "customer":
            sub_id = user["subscriber_id"]
        sub = self.get_subscriber(user, sub_id)
        assignee = self.TICKET_ROUTING.get(category, "activation")
        sla = iso(now() + timedelta(hours=self.SLA_HOURS.get(priority, 24)))
        cur = self.conn.execute(
            "INSERT INTO tickets(tenant_id,subscriber_id,category,priority,subject,"
            "assignee_role,sla_due,created_at) VALUES(?,?,?,?,?,?,?,?)",
            (sub["tenant_id"], sub_id, category, priority, subject, assignee,
             sla, iso(now())))
        self.audit(user, "ticket.create", "ticket", cur.lastrowid,
                   f"{category} -> {assignee}")
        self.conn.commit()
        return cur.lastrowid

    def list_tickets(self, user):
        self.require_section(user, "complaints")
        where, args = self.scoped_where(user, "t.")
        rows = self.q(
            "SELECT t.*, s.internet_id, s.name AS sub_name, s.area "
            "FROM tickets t LEFT JOIN subscribers s ON s.id=t.subscriber_id "
            "WHERE 1=1" + where + " ORDER BY t.id DESC LIMIT 300", args)
        for r in rows:
            r["sla_breached"] = (r["status"] != "closed"
                                 and parse_dt(r["sla_due"]) < now())
        return rows

    def _ticket_family_check(self, user, ticket):
        role_family = {"billing": "billing", "reseller_billing": "billing",
                       "activation": "activation",
                       "reseller_activation": "activation",
                       "technician": "activation",
                       "field_worker": "activation",
                       "network_officer": "activation"}
        family = role_family.get(user["role"])
        if family and family != ticket["assignee_role"]:
            raise Denied("This ticket category belongs to another officer.")

    def edit_ticket(self, user, ticket_id, subject=None, category=None,
                    priority=None, status=None, technician="", area="",
                    contact="", resolution=""):
        self.require(user, "ticket.edit")
        ticket = self.one("SELECT * FROM tickets WHERE id=?", (ticket_id,))
        if not ticket:
            raise Denied("Record not found.")
        self.check_tenant(user, ticket["tenant_id"])
        self._ticket_family_check(user, ticket)
        fields, args = [], []
        for col, val in (("subject", subject), ("category", category),
                         ("priority", priority), ("technician", technician),
                         ("area", area), ("contact", contact)):
            if val:
                fields.append(f"{col}=?")
                args.append(val)
        if category:
            fields.append("assignee_role=?")
            args.append(self.TICKET_ROUTING.get(category, "activation"))
        if status:
            if status not in ("open", "in_progress", "resolved", "closed"):
                raise Invalid("Choose a ticket status.")
            fields.append("status=?")
            args.append(status)
            if status in ("resolved", "closed"):
                fields += ["resolution=?", "closed_at=?"]
                args += [resolution or ticket["resolution"], iso(now())]
        if fields:
            self.conn.execute(
                f"UPDATE tickets SET {','.join(fields)} WHERE id=?",
                args + [ticket_id])
            self.audit(user, "ticket.edit", "ticket", ticket_id,
                       status or "details")
            self.conn.commit()

    def resolve_ticket(self, user, ticket_id, resolution,
                       technician="", area="", contact=""):
        self.require(user, "ticket.resolve")
        ticket = self.one("SELECT * FROM tickets WHERE id=?", (ticket_id,))
        if not ticket:
            raise Denied("Record not found.")
        self.check_tenant(user, ticket["tenant_id"])
        # Non-collision: billing tickets close by Billing, technical by
        # Activation. Owner/reseller tenant-owner may close either in scope.
        role_family = {"billing": "billing", "reseller_billing": "billing",
                       "activation": "activation",
                       "reseller_activation": "activation",
                       "technician": "activation",
                       "field_worker": "activation",
                       "network_officer": "activation"}
        family = role_family.get(user["role"])
        if family and family != ticket["assignee_role"]:
            self.audit(user, "ticket.close_denied", "ticket", ticket_id,
                       f"{user['role']} tried {ticket['category']}")
            self.conn.commit()
            raise Denied("This ticket category belongs to another officer.")
        self.conn.execute(
            "UPDATE tickets SET status='closed', resolution=?, closed_at=?, "
            "technician=?, area=?, contact=? WHERE id=?",
            (resolution, iso(now()), technician, area, contact, ticket_id))
        self.audit(user, "ticket.resolve", "ticket", ticket_id,
                   resolution + (f" by {technician}" if technician else ""))
        self.conn.commit()

    def create_outage(self, user, area, title, vlan_id=None, notice=""):
        self.require(user, "outage.manage")
        cur = self.conn.execute(
            "INSERT INTO outages(area,vlan_id,title,started_at,notice) "
            "VALUES(?,?,?,?,?)", (area, vlan_id, title, iso(now()), notice))
        self.audit(user, "outage.create", "outage", cur.lastrowid, f"{area}: {title}")
        self.conn.commit()
        return cur.lastrowid

    def restore_outage(self, user, outage_id, root_cause):
        self.require(user, "outage.manage")
        self.conn.execute(
            "UPDATE outages SET status='restored', restored_at=?, root_cause=? "
            "WHERE id=?", (iso(now()), root_cause, outage_id))
        self.audit(user, "outage.restore", "outage", outage_id, root_cause)
        self.conn.commit()

    def list_outages(self, user):
        self.require_section(user, "complaints")
        return self.q("SELECT * FROM outages ORDER BY id DESC LIMIT 100")

    # ------------------------------------------------------------ resellers
    def create_reseller(self, user, code, name, territory="", commission_pct=10,
                        username=None, password=None, contact="", email="",
                        bandwidth_mbps=0, deal_price=0):
        self.require(user, "reseller.manage")
        if not 0 <= float(commission_pct) <= 100:
            raise Invalid("Commission must be between 0 and 100%.")
        try:
            cur = self.conn.execute(
                "INSERT INTO tenants(code,name,kind,territory,commission_pct,"
                "created_at,contact,email,bandwidth_mbps,deal_price) "
                "VALUES(?,?,'reseller',?,?,?,?,?,?,?)",
                (code.strip().upper(), name.strip(), territory,
                 float(commission_pct), iso(now()), contact, email,
                 int(bandwidth_mbps or 0), int(deal_price or 0)))
        except sqlite3.IntegrityError:
            raise Invalid("Reseller code already exists.")
        tenant_id = cur.lastrowid
        self.audit(user, "reseller.create", "tenant", tenant_id, name)
        self.conn.commit()
        if username and password:
            self.create_user(user, username, password, name + " (Reseller)",
                             "reseller", tenant_id=tenant_id)
        return tenant_id

    def list_resellers(self, user):
        self.require_section(user, "resellers")
        scope = self.tenant_scope(user)
        sql = ("SELECT t.*, "
               "(SELECT COUNT(*) FROM subscribers s WHERE s.tenant_id=t.id "
               " AND s.status='active') AS active_customers, "
               "(SELECT COALESCE(SUM(p.amount),0) FROM payments p "
               " WHERE p.tenant_id=t.id AND p.status='verified') AS collected "
               "FROM tenants t WHERE t.kind='reseller'")
        args = []
        if scope is not None:
            sql += " AND t.id=?"
            args.append(scope)
        rows = self.q(sql + " ORDER BY t.name", args)
        for r in rows:
            r["commission_earned"] = int(r["collected"] * r["commission_pct"] / 100)
        return rows

    def update_reseller(self, user, tenant_id, name, territory="",
                        commission_pct=10, contact="", email="",
                        bandwidth_mbps=0, deal_price=0, status="active"):
        self.require(user, "reseller.manage")
        row = self.one("SELECT * FROM tenants WHERE id=? AND kind='reseller'",
                       (tenant_id,))
        if not row:
            raise Denied("Record not found.")
        if not 0 <= float(commission_pct) <= 100:
            raise Invalid("Commission must be between 0 and 100%.")
        if int(bandwidth_mbps or 0) < 0 or int(deal_price or 0) < 0:
            raise Invalid("Bandwidth and deal price cannot be negative.")
        self.conn.execute(
            "UPDATE tenants SET name=?,territory=?,commission_pct=?,contact=?,"
            "email=?,bandwidth_mbps=?,deal_price=?,status=? WHERE id=?",
            (name.strip(), territory, float(commission_pct), contact, email,
             int(bandwidth_mbps or 0), int(deal_price or 0), status, tenant_id))
        self.conn.execute("UPDATE users SET active=? WHERE tenant_id=?",
                          (0 if status == "suspended" else 1, tenant_id))
        self.audit(user, "reseller.update", "tenant", tenant_id,
                   f"{name} bandwidth={bandwidth_mbps}Mbps "
                   f"deal=PKR {deal_price} commission={commission_pct}%")
        self.conn.commit()

    def create_reseller_request(self, name, contact, estimated_customers,
                                area, business="", email="", description=""):
        """Homepage reselling request. Creates no account; the Owner
        reviews it in Resellers and approves or rejects."""
        name, contact, area = (str(name or "").strip(),
                               str(contact or "").strip(),
                               str(area or "").strip())
        digits = re.sub(r"\D", "", contact)
        if not (2 <= len(name) <= 80):
            raise Invalid("Please enter your name.")
        if not (10 <= len(digits) <= 15):
            raise Invalid("Please enter a valid contact number.")
        if not (2 <= len(area) <= 80):
            raise Invalid("Please enter your area.")
        try:
            est = int(estimated_customers)
        except (TypeError, ValueError):
            raise Invalid("Estimated customers must be a number.")
        if not 0 <= est <= 100000:
            raise Invalid("Estimated customers looks wrong.")
        dup = self.one(
            "SELECT id FROM reseller_requests WHERE contact=? "
            "AND status='pending'", (contact,))
        if dup:
            return dup["id"]  # silently idempotent for the visitor
        cur = self.conn.execute(
            "INSERT INTO reseller_requests(name,business,contact,email,"
            "estimated_customers,area,description,created_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (name, business.strip()[:80], contact, email.strip()[:80], est,
             area, description.strip()[:500], iso(now())))
        self.audit(None, "reseller.request", "reseller_request",
                   cur.lastrowid, f"{name} {area} est={est}")
        self.conn.commit()
        return cur.lastrowid

    def list_reseller_requests(self, user):
        self.require(user, "reseller.manage")
        return self.q("SELECT * FROM reseller_requests "
                      "ORDER BY id DESC LIMIT 100")

    def decide_reseller_request(self, user, request_id, approve,
                                commission_pct=10, username=None,
                                password=None):
        self.require(user, "reseller.manage")
        req = self.one("SELECT * FROM reseller_requests WHERE id=?",
                       (request_id,))
        if not req or req["status"] != "pending":
            raise Invalid("Request is not pending.")
        tenant_id = None
        if approve:
            code = "RSL-" + re.sub(r"[^A-Z0-9]", "",
                                   req["area"].upper())[:6] +                    f"-{request_id}"
            tenant_id = self.create_reseller(
                user, code, req["business"] or req["name"], req["area"],
                commission_pct, username, password, contact=req["contact"],
                email=req["email"])
        self.conn.execute(
            "UPDATE reseller_requests SET status=?, tenant_id=?, "
            "decided_at=? WHERE id=?",
            ("approved" if approve else "rejected", tenant_id, iso(now()),
             request_id))
        self.audit(user, "reseller.request." +
                   ("approved" if approve else "rejected"),
                   "reseller_request", request_id, req["name"])
        self.conn.commit()
        return tenant_id

    def suspend_reseller(self, user, tenant_id, suspend=True):
        self.require(user, "reseller.manage")
        status = "suspended" if suspend else "active"
        self.conn.execute("UPDATE tenants SET status=? WHERE id=? AND kind='reseller'",
                          (status, tenant_id))
        self.conn.execute(
            "UPDATE users SET active=? WHERE tenant_id=?",
            (0 if suspend else 1, tenant_id))
        self.audit(user, "reseller." + status, "tenant", tenant_id, "")
        self.conn.commit()

    # ------------------------------------------------------------ network
    def list_nodes(self, user):
        self.require_section(user, "network")
        return self.q("SELECT * FROM network_nodes ORDER BY name")

    def upsert_node(self, user, name, kind, area="", status="up",
                    utilisation=0):
        self.require(user, "network.manage")
        if status not in ("up", "degraded", "down"):
            raise Invalid("Node status must be up, degraded or down.")
        self.conn.execute(
            "INSERT INTO network_nodes(name,kind,area,status,utilisation,"
            "last_seen) VALUES(?,?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET "
            "kind=excluded.kind, area=excluded.area, status=excluded.status, "
            "utilisation=excluded.utilisation, last_seen=excluded.last_seen",
            (name.strip(), kind, area, status,
             max(0, min(100, int(utilisation or 0))), iso(now())))
        self.audit(user, "network.node", "network_node", name,
                   f"{status} {utilisation}%")
        self.conn.commit()

    def vlan_utilisation(self, user):
        self.require_section(user, "network")
        where, args = self.scoped_where(user, "s.")
        return self.q(
            "SELECT p.vlan_id, p.category, COUNT(s.id) AS subscribers, "
            "SUM(CASE WHEN s.status='active' THEN 1 ELSE 0 END) AS active "
            "FROM packages p LEFT JOIN subscribers s ON s.package_id=p.id "
            "AND s.status<>'terminated'" + where.replace(" AND ", " AND ", 1) +
            " GROUP BY p.vlan_id, p.category ORDER BY p.vlan_id", args)

    # ------------------------------------------------------------ reports / dashboard
    def dashboard(self, user):
        scope = self.tenant_scope(user)
        where, args = ("", [])
        if scope is not None:
            where, args = " WHERE tenant_id=?", [scope]
        today = now().strftime("%Y-%m-%d")
        data = {}
        data["active_subscribers"] = self.one(
            "SELECT COUNT(*) c FROM subscribers" + where +
            (" AND" if where else " WHERE") + " status='active'", args)["c"]
        data["total_subscribers"] = self.one(
            "SELECT COUNT(*) c FROM subscribers" + where, args)["c"]
        data["collected_today"] = self.one(
            "SELECT COALESCE(SUM(amount),0) s FROM payments WHERE status='verified' "
            "AND recorded_at LIKE ?" + (" AND tenant_id=?" if scope else ""),
            [today + "%"] + args)["s"]
        data["collected_month"] = self.one(
            "SELECT COALESCE(SUM(amount),0) s FROM payments WHERE status='verified' "
            "AND recorded_at LIKE ?" + (" AND tenant_id=?" if scope else ""),
            [today[:7] + "%"] + args)["s"]
        data["pending_tid"] = self.one(
            "SELECT COUNT(*) c FROM payments WHERE status='pending'" +
            (" AND tenant_id=?" if scope else ""), args)["c"]
        data["outstanding"] = self.one(
            "SELECT COALESCE(SUM(total-paid),0) s FROM invoices "
            "WHERE status IN ('unpaid','partial')" +
            (" AND tenant_id=?" if scope else ""), args)["s"]
        data["open_tickets"] = self.one(
            "SELECT COUNT(*) c FROM tickets WHERE status<>'closed'" +
            (" AND tenant_id=?" if scope else ""), args)["c"]
        data["online_sessions"] = self.one(
            "SELECT COUNT(*) c FROM radius_sessions WHERE status='online'" +
            (" AND tenant_id=?" if scope else ""), args)["c"]
        data["new_today"] = self.one(
            "SELECT COUNT(*) c FROM subscribers WHERE created_at LIKE ?" +
            (" AND tenant_id=?" if scope else ""), [today + "%"] + args)["c"]
        data["expired_today"] = self.one(
            "SELECT COUNT(*) c FROM subscribers WHERE date(expiry_at)=? "
            "AND status IN ('active','suspended')" +
            (" AND tenant_id=?" if scope else ""), [today] + args)["c"]
        data["inactive_subscribers"] = self.one(
            "SELECT COUNT(*) c FROM subscribers WHERE status<>'active'" +
            (" AND tenant_id=?" if scope else ""), args)["c"]
        data["pending_actions"] = self.one(
            "SELECT COUNT(*) c FROM subscribers s WHERE (s.status='pending' "
            "OR EXISTS(SELECT 1 FROM invoices i WHERE i.subscriber_id=s.id "
            "AND i.status IN ('unpaid','partial')))" +
            (" AND s.tenant_id=?" if scope else ""), args)["c"]
        data["expiring_48h"] = self.one(
            "SELECT COUNT(*) c FROM subscribers WHERE status='active' "
            "AND expiry_at BETWEEN ? AND ?" + (" AND tenant_id=?" if scope else ""),
            [iso(now()), iso(now() + timedelta(hours=48))] + args)["c"]
        # Collections last 14 days (chart)
        chart = []
        for i in range(13, -1, -1):
            day = (now() - timedelta(days=i)).strftime("%Y-%m-%d")
            val = self.one(
                "SELECT COALESCE(SUM(amount),0) s FROM payments "
                "WHERE status='verified' AND recorded_at LIKE ?" +
                (" AND tenant_id=?" if scope else ""), [day + "%"] + args)["s"]
            chart.append({"day": day[5:], "amount": val})
        data["chart"] = chart
        data["by_company"] = [] if scope is not None else self.q(
            "SELECT c.name, COUNT(s.id) AS users FROM companies c "
            "LEFT JOIN packages p ON p.company_id=c.id "
            "LEFT JOIN subscribers s ON s.package_id=p.id AND s.status='active'" +
            (" AND s.tenant_id=?" if scope else "") +
            " GROUP BY c.name ORDER BY users DESC", args)
        data["alerts"] = []
        if data["pending_tid"]:
            data["alerts"].append(
                f"{data['pending_tid']} online payment(s) waiting TID verification")
        if data["expiring_48h"]:
            data["alerts"].append(
                f"{data['expiring_48h']} subscription(s) expire within 48 hours")
        variance = self.one(
            "SELECT COUNT(*) c FROM cash_closings WHERE alert=1 AND day=?", (today,))
        if variance and variance["c"] and user["role"] in MAIN_STAFF_ROLES:
            data["alerts"].append("Cash variance above PKR 500 today — Auditor alert")
        return data

    def report_summary(self, user):
        self.require_section(user, "reports")
        if user["role"] in ("activation", "reseller_activation"):
            # Reports (my jobs): own activation work only, no money data.
            jobs = self.q(
                "SELECT status, COUNT(*) n FROM activation_jobs "
                "WHERE officer_id=? GROUP BY status", (user["id"],))
            recent = self.q(
                "SELECT j.*, s.internet_id, s.name AS sub_name "
                "FROM activation_jobs j JOIN subscribers s "
                "ON s.id=j.subscriber_id WHERE j.officer_id=? "
                "ORDER BY j.id DESC LIMIT 50", (user["id"],))
            return {"my_jobs": jobs, "recent_jobs": recent,
                    "dashboard": self.dashboard(user)}
        scope = self.tenant_scope(user)
        where, args = (" AND tenant_id=?", [scope]) if scope else ("", [])
        own = " AND collector_id=?" if user["role"] == "billing" else ""
        by_method = self.q(
            "SELECT provider, COUNT(*) n, COALESCE(SUM(amount),0) total "
            "FROM payments WHERE status='verified'" + where + own +
            " GROUP BY provider ORDER BY total DESC",
            args + ([user["id"]] if own else []))
        by_status = self.q(
            "SELECT status, COUNT(*) n FROM subscribers WHERE 1=1" + where +
            " GROUP BY status", args)
        by_area = self.q(
            "SELECT area, COUNT(*) n FROM subscribers WHERE status='active'" +
            where + " GROUP BY area ORDER BY n DESC LIMIT 15", args)
        by_package = self.q(
            "SELECT p.category, p.down_mbps, COUNT(s.id) n FROM packages p "
            "LEFT JOIN subscribers s ON s.package_id=p.id AND s.status='active'" +
            (where.replace("tenant_id", "s.tenant_id") if scope else "") +
            " GROUP BY p.category, p.down_mbps ORDER BY n DESC LIMIT 15", args)
        return {"by_method": by_method, "by_status": by_status,
                "by_area": by_area, "by_package": by_package,
                "dashboard": self.dashboard(user)}

    # ------------------------------------------------------------ staff / audit / settings
    def list_staff(self, user):
        self.require_section(user, "staff")
        if user["role"] == "reseller":
            return self.q(
                "SELECT id,username,display,role,tenant_id,active,created_at "
                "FROM users WHERE tenant_id=? ORDER BY role", (user["tenant_id"],))
        return self.q(
            "SELECT u.id,u.username,u.display,u.role,u.tenant_id,u.active,"
            "u.created_at,t.name AS tenant_name FROM users u "
            "LEFT JOIN tenants t ON t.id=u.tenant_id ORDER BY u.role, u.username")

    def list_audit(self, user, limit=300, filt=""):
        self.require_section(user, "audit")
        scope = self.tenant_scope(user)
        sql = "SELECT * FROM audit WHERE 1=1"
        args = []
        if scope is not None:
            sql += " AND tenant_id=?"
            args.append(scope)
        if filt == "suspicious":
            sql += (" AND (action LIKE '%denied%' OR action LIKE "
                    "'%duplicate%' OR action LIKE '%blocked%' OR detail "
                    "LIKE '%ALERT%')")
        elif filt == "failed":
            sql += (" AND (action LIKE '%failed%' OR action LIKE "
                    "'%denied%' OR action LIKE '%rejected%')")
        elif filt == "double":
            sql += (" AND (action LIKE '%duplicate%' OR id IN (SELECT "
                    "MIN(id) FROM audit GROUP BY action, entity, entity_id, "
                    "substr(ts,1,16) HAVING COUNT(*)>1) OR id IN (SELECT "
                    "MAX(id) FROM audit GROUP BY action, entity, entity_id, "
                    "substr(ts,1,16) HAVING COUNT(*)>1))")
        rows = self.q(sql + " ORDER BY id DESC LIMIT ?", args + [limit])
        marks = {}
        for r in self.q("SELECT action, entity_id, detail FROM audit "
                        "WHERE action LIKE 'audit.%'"):
            marks.setdefault(str(r["entity_id"]), []).append(
                r["action"].split(".")[-1])
        for r in rows:
            r["corrections"] = marks.get(str(r["id"]), [])
        return rows

    def audit_correction(self, user, audit_id, kind, note=""):
        """Edit/reverse/delete an audit entry WITHOUT breaking the hash
        chain: the original row is never changed or removed; a linked
        correction entry is appended and shown on the original."""
        self.require(user, "audit.correct")
        if kind not in ("edit", "reverse", "delete"):
            raise Invalid("Choose edit, reverse or delete.")
        row = self.one("SELECT * FROM audit WHERE id=?", (audit_id,))
        if not row:
            raise Denied("Record not found.")
        self.audit(user, f"audit.{kind}", "audit", audit_id,
                   (note or f"{kind} of entry #{audit_id} "
                            f"({row['action']})")[:300])
        self.conn.commit()

    def list_field_workers(self, user):
        self.require_section(user, "staff")
        scope = self.tenant_scope(user)
        sql = ("SELECT id,username,display,role,phone,area,active,created_at "
               "FROM users WHERE role IN ('field_worker','technician')")
        args = []
        if scope is not None:
            sql += " AND tenant_id=?"
            args.append(scope)
        return self.q(sql + " ORDER BY display", args)

    def update_staff(self, user, user_id, display=None, username=None,
                     password=None, phone=None, area=None, active=None):
        """Owner edits any account; every user can edit own username,
        password, display name, phone and area from Settings."""
        target = self.one("SELECT * FROM users WHERE id=?", (user_id,))
        if not target:
            raise Denied("Record not found.")
        own = user["id"] == user_id
        if not own:
            self.require(user, "staff.manage")
            if user["role"] == "reseller" and \
                    target["tenant_id"] != user["tenant_id"]:
                raise Denied("Record not found.")
        fields, args = [], []
        if display:
            fields.append("display=?"); args.append(display.strip())
        if phone is not None:
            fields.append("phone=?"); args.append(phone.strip())
        if area is not None:
            fields.append("area=?"); args.append(area.strip())
        if username and username.strip().lower() != target["username"]:
            fields.append("username=?")
            args.append(username.strip().lower())
        if password:
            if len(password) < 8:
                raise Invalid("Password must be at least 8 characters.")
            salt, digest = hash_password(password)
            fields += ["salt=?", "pass_hash=?"]
            args += [salt, digest]
        if active is not None and not own:
            fields.append("active=?"); args.append(1 if active else 0)
        if not fields:
            return
        try:
            self.conn.execute(
                f"UPDATE users SET {','.join(fields)} WHERE id=?",
                args + [user_id])
        except sqlite3.IntegrityError:
            raise Invalid("Username already exists.")
        self.audit(user, "staff.update", "user", user_id,
                   ",".join(f.split("=")[0] for f in fields))
        self.conn.commit()

    def update_settings(self, user, values):
        self.require(user, "settings.manage")
        for key, value in values.items():
            if key in ("nic_secret",):
                continue
            old = self.get_setting(key)
            if key in ("smtp_pass",) and value == "":
                continue  # blank keeps existing secret; never displayed back
            self.set_setting(key, value)
            shown_old = "•••" if "pass" in key else old
            shown_new = "•••" if "pass" in key else value
            self.audit(user, "settings.update", "settings", key,
                       f"{shown_old} -> {shown_new}")
        self.conn.commit()

    def public_settings(self, user):
        keys = ["company_name", "tax_pct", "smtp_host", "smtp_port", "smtp_user",
                "smtp_from", "radius_mode", "support_phone", "support_email",
                "office_address", "grace_days", "session_minutes",
                "radius_host", "radius_secret_set"]
        out = {k: self.get_setting(k) for k in keys}
        out["smtp_pass_set"] = bool(self.get_setting("smtp_pass"))
        out["radius_secret_set"] = bool(self.get_setting("radius_secret"))
        out.setdefault("session_minutes", "45")
        return out

    # ------------------------------------------------------------ backup / restore
    def create_backup(self, user, dest_dir):
        self.require(user, "backup.create")
        os.makedirs(dest_dir, exist_ok=True)
        stamp = now().strftime("%Y%m%d-%H%M%S")
        dest = os.path.join(dest_dir, f"flash-fiber-backup-{stamp}.db")
        self.conn.commit()
        src = sqlite3.connect(self.db_path)
        dst = sqlite3.connect(dest)
        src.backup(dst)
        dst.close()
        src.close()
        digest = hashlib.sha256(open(dest, "rb").read()).hexdigest()
        self.set_setting("last_backup", f"{os.path.basename(dest)} sha256={digest[:16]}…")
        self.audit(user, "backup.create", "backup", os.path.basename(dest), digest[:16])
        self.conn.commit()
        return dest, digest

    def restore_backup(self, user, backup_path, confirmation, reason):
        self.require(user, "backup.restore")
        if confirmation.strip() != "RESTORE":
            raise Invalid("Type RESTORE to confirm.")
        if not reason.strip():
            raise Invalid("Restore reason is required.")
        if not os.path.exists(backup_path):
            raise Invalid("Backup file not found.")
        # Validate the candidate before touching the live database.
        try:
            probe = sqlite3.connect(f"file:{backup_path}?mode=ro", uri=True)
            ok = probe.execute("PRAGMA integrity_check").fetchone()[0]
            tables = {r[0] for r in probe.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            probe.close()
        except sqlite3.Error:
            raise Invalid("Backup file is not a valid database. Live data untouched.")
        if ok != "ok" or not {"users", "subscribers", "payments", "audit"} <= tables:
            raise Invalid("Backup failed integrity/table check. Live data untouched.")
        # Safety backup of current live DB first, so restore is reversible.
        safety_dir = os.path.join(os.path.dirname(os.path.abspath(self.db_path)),
                                  "backups")
        safety_path, _ = self.create_backup(user, safety_dir)
        self.conn.commit()
        self.conn.close()
        tmp_path = self.db_path + ".restore-tmp"
        shutil.copyfile(backup_path, tmp_path)
        os.replace(tmp_path, self.db_path)
        for suffix in ("-wal", "-shm"):
            try:
                os.remove(self.db_path + suffix)
            except OSError:
                pass
        self.__init__(self.db_path)
        # Restored data must never resurrect unpaid/suspended users online.
        drift = self.radius_reconcile()
        self.audit(user, "backup.restore", "backup", os.path.basename(backup_path),
                   f"{reason}; safety backup {os.path.basename(safety_path)}; "
                   f"reconciliation kicked {len(drift)} session(s)")
        self.conn.commit()
        return drift

    def delete_payment(self, user, payment_id):
        raise Denied("Payments and audit records can never be deleted. "
                     "Use an Owner reversal with reason.")

    # ------------------------------------------------------------ initial data
    def seed_initial(self):
        """Starting operational data: companies, VLANs, packages, staff
        and subscribers so every screen works from the first login. The
        Owner edits prices, staff and subscribers to match the real
        business."""
        if self.one("SELECT id FROM users LIMIT 1"):
            return False
        t = now()
        cur = self.conn.execute(
            "INSERT INTO tenants(code,name,kind,territory,commission_pct,created_at) "
            "VALUES('MAIN','Flash Fiber (Main Company)','main','Layyah HQ',0,?)",
            (iso(t),))
        main_id = cur.lastrowid
        self.conn.commit()
        owner_id = self.create_user(None, "owner", "Flash@123", "Imtiaz Ahmad",
                                    "owner", tenant_id=main_id)
        owner = self.get_user(owner_id)
        self.create_user(owner, "billing", "Billing@123", "Billing Officer",
                         "billing", tenant_id=main_id)
        self.create_user(owner, "activation", "Activate@123", "Activation Officer",
                         "activation", tenant_id=main_id)
        self.create_user(owner, "auditor", "Auditor@123", "Auditor",
                         "auditor", tenant_id=main_id)
        self.create_user(owner, "reporting", "Report@123", "Reporting Officer",
                         "reporting", tenant_id=main_id)
        self.create_user(owner, "field1", "Field@123", "Field Worker One",
                         "field_worker", tenant_id=main_id,
                         phone="0300-1111111", area="Layyah City")
        self.create_user(owner, "tech1", "Tech@1234", "Technician One",
                         "technician", tenant_id=main_id,
                         phone="0300-2222222", area="Layyah City")
        self.create_user(owner, "network", "Network@123",
                         "Network Monitoring Officer", "network_officer",
                         tenant_id=main_id)
        self.create_user(owner, "inventory", "Stock@123", "Inventory Manager",
                         "inventory_manager", tenant_id=main_id)
        r1 = self.create_reseller(owner, "RSL-01", "Layyah City Reseller",
                                  "Layyah City", 12, "reseller1", "Reseller@123")
        r2 = self.create_reseller(owner, "RSL-02", "Kot Sultan Reseller",
                                  "Kot Sultan", 10, "reseller2", "Reseller@123")

        companies = {}
        for name, kind, cap, note in [
                ("Transworld", "Bandwidth provider", 2000, "Primary upstream"),
                ("PTCL", "Bandwidth provider", 1000, ""),
                ("Connect", "Bandwidth provider", 800, ""),
                ("Zalpro", "Dealer panel", 0,
                 "Dealer/reseller panel — not a bandwidth provider unless "
                 "direct contract proves otherwise"),
                ("Jazz", "Bandwidth provider", 500, "Backup upstream"),
                ("Zong", "Bandwidth provider", 500, "Backup upstream")]:
            companies[name] = self.create_company(owner, name, kind, "", cap, note)
        for vlan_id, name, purpose, pool, policy in [
                (101, "Home", "Home packages", "100.64.0.0/18", "Standard QoS"),
                (201, "Marketplace", "Facebook Marketplace Seller",
                 "100.64.64.0/19", "Priority upload queue"),
                (202, "Online Working", "Online Working users",
                 "100.64.96.0/19", "Low contention, priority support"),
                (301, "Business", "Business / static IP", "Public/static pool",
                 "SLA, static IP"),
                (401, "Hotspot", "Hotspot / voucher (Phase 2)", "10.50.0.0/18",
                 "Captive portal"),
                (900, "Management", "Routers/OLT/switches only", "10.90.0.0/24",
                 "No subscribers")]:
            self.create_vlan(owner, vlan_id, name, purpose, pool, policy)

        pkgs = {}
        catalogue = [
            ("Transworld", "Home 10", "Home", 10, 10, 1800, 900, 101),
            ("Transworld", "Home 20", "Home", 20, 20, 2500, 1200, 101),
            ("Transworld", "Home 50", "Home", 50, 50, 4500, 2200, 101),
            ("Transworld", "Home 100", "Home", 100, 100, 7000, 3500, 101),
            ("PTCL", "Home 3", "Home", 3, 1, 1000, 500, 101),
            ("PTCL", "Home 5", "Home", 5, 2, 1300, 650, 101),
            ("PTCL", "Home 10", "Home", 10, 5, 1700, 850, 101),
            ("Connect", "Home 20", "Home", 20, 10, 2300, 1100, 101),
            ("Connect", "Home 30", "Home", 30, 15, 3200, 1600, 101),
            ("Zalpro", "Panel Home 10", "Home", 10, 10, 1900, 1000, 101),
            ("Transworld", "Marketplace Seller 20/20", "Marketplace", 20, 20, 3500, 1700, 201),
            ("Transworld", "Marketplace Seller 50/50", "Marketplace", 50, 50, 6000, 3000, 201),
            ("Connect", "Online Working 20/20", "Online Working", 20, 20, 4000, 1900, 202),
            ("Transworld", "Online Working 50/50", "Online Working", 50, 50, 7000, 3400, 202),
            ("Transworld", "Online Working 100/100", "Online Working", 100, 100, 11000, 5500, 202),
            ("PTCL", "Business 50", "Business", 50, 50, 8000, 4000, 301),
            ("Transworld", "Business 100", "Business", 100, 100, 13000, 6500, 301),
        ]
        for comp, name, cat, down, up, price, cost, vlan in catalogue:
            qos = "Priority" if vlan in (201, 202, 301) else "Standard"
            pkgs[name] = self.create_package(
                owner, companies[comp], name, cat, down, up, price, cost, vlan,
                qos=qos, static_ip=1 if cat == "Business" else 0)

        billing = self.public_user(self.one(
            "SELECT * FROM users WHERE username='billing'"))
        activation = self.public_user(self.one(
            "SELECT * FROM users WHERE username='activation'"))
        reseller1 = self.public_user(self.one(
            "SELECT * FROM users WHERE username='reseller1'"))
        reseller2 = self.public_user(self.one(
            "SELECT * FROM users WHERE username='reseller2'"))

        areas = ["Layyah City", "Kot Sultan", "Chowk Azam", "Fateh Pur",
                 "Karor Lal Esan", "Nawan Kot"]
        names = ["Muhammad Aslam", "Ali Raza", "Fatima Bibi", "Usman Ghani",
                 "Ayesha Khan", "Bilal Ahmed", "Hassan Javed", "Zainab Tariq",
                 "Omar Farooq", "Sana Iqbal", "Ahmed Nawaz", "Maryam Shahid",
                 "Khalid Mehmood", "Iqra Aslam", "Hamza Sheikh", "Noor Fatima",
                 "Shahid Iqbal", "Rabia Anwar", "Tariq Aziz", "Mehwish Rani",
                 "Adnan Khalid", "Saima Batool", "Waqas Ali", "Hira Shah"]
        pkg_cycle = ["Home 20", "Home 10", "Marketplace Seller 20/20",
                     "Online Working 20/20", "Home 50", "Home 30",
                     "Online Working 50/50", "Home 5"]
        sub_ids = []
        for i, name in enumerate(names):
            if i < 14:
                actor, tenant = billing, main_id
            elif i < 19:
                actor, tenant = reseller1, r1
            else:
                actor, tenant = reseller2, r2
            sub_id = self.create_subscriber(
                actor, name, f"32202{1000000 + i * 137:07d}{i % 10}",
                f"0300{1000000 + i * 7919:07d}"[:11], areas[i % len(areas)],
                pkgs[pkg_cycle[i % len(pkg_cycle)]],
                email=f"customer{i + 1}@flashfiber.pk",
                address=f"House {i + 3}, Street {i % 9 + 1}",
                router_sn=f"FFRTR{10000 + i}", router_mac=f"AA:BB:CC:00:{i:02X}:01",
                tenant_id=tenant)
            sub_ids.append(sub_id)
            inv = self.create_invoice(actor, sub_id)
            # Most pay cash/online verified; a few stay pending/unpaid.
            if i % 7 == 5:
                self.record_payment(
                    actor, inv, self.get_invoice(actor, inv)["total"],
                    method="online", provider="JazzCash",
                    merchant="Flash Fiber JazzCash 0300-0000000",
                    tid=f"JC{88000000 + i}", payer="0300****12")
            elif i % 7 != 6:
                if i % 3 == 0:
                    pay = self.record_payment(
                        actor, inv, self.get_invoice(actor, inv)["total"],
                        method="online", provider="Easypaisa",
                        merchant="Flash Fiber Easypaisa 0345-0000000",
                        tid=f"EP{77000000 + i}", payer="0345****34")
                    self.verify_payment(owner, pay, approve=True)
                else:
                    self.record_payment(
                        actor, inv, self.get_invoice(actor, inv)["total"],
                        method="cash")
                self.activate(activation if tenant == main_id else actor,
                              sub_id, speed_test=f"{18 + i % 30} Mbps down")
        # Expiry spread so the 2d/1d/4h alert schedule is populated.
        for sub_id, hours in [(sub_ids[0], 47), (sub_ids[1], 23),
                              (sub_ids[2], 3.5), (sub_ids[3], 24 * 20)]:
            self.conn.execute("UPDATE subscribers SET expiry_at=? WHERE id=?",
                              (iso(t + timedelta(hours=hours)), sub_id))
            self.conn.commit()
            self.schedule_alerts(sub_id)
        # One suspended and one terminated connection.
        self.suspend(activation, sub_ids[4], "Non-payment")
        self.terminate(activation, sub_ids[6], "Shifted house")

        for name, phone, area, source, pkg in [
                ("Imran Shah", "03211234567", "Layyah City", "Facebook Marketplace enquiry", "Marketplace Seller 20/20"),
                ("Nadia Aslam", "03339876543", "Chowk Azam", "Walk-in", "Home 20"),
                ("Faisal Raza", "03007654321", "Kot Sultan", "Referral", "Online Working 20/20"),
                ("Shazia Bibi", "03451239876", "Fateh Pur", "Phone", "Home 10")]:
            self.create_lead(billing, name, phone, area, source, pkgs[pkg])
        stock = [("Router / ONT", "Huawei HG8546M ONT", 8200),
                 ("Router / ONT", "TP-Link Archer C6", 6500),
                 ("Android Box", "Android TV Box 4K", 7500),
                 ("Remote", "Android Box Remote", 600),
                 ("PowerBeam", "Ubiquiti PowerBeam 5AC", 18500),
                 ("LiteBeam", "Ubiquiti LiteBeam 5AC", 12500),
                 ("Steel Wire", "Steel Wire Roll 100m", 4500),
                 ("Fiber Cable", "Fiber Cable 1km Drum", 22000)]
        for i in range(16):
            cat, model, cost = stock[i % len(stock)]
            self.add_inventory(owner, f"STOCK{20000 + i}",
                               f"DD:EE:FF:00:{i:02X}:02", model, cost,
                               tenant_id=r1 if i >= 13 else None,
                               category=cat)
        self.create_reseller_request(
            "Shahid Mehmood", "0300-7654321", 120, "Chowk Azam",
            business="Shahid Internet", description="Shop on main bazaar road.")
        survey_lead = self.one("SELECT id FROM leads ORDER BY id LIMIT 1")
        if survey_lead:
            self.update_lead(billing, survey_lead["id"], "survey",
                             field_worker="Field Worker One")
        self.create_ticket(billing, sub_ids[0], "Billing",
                           "Invoice amount question", "Normal")
        self.create_ticket(billing, sub_ids[1], "Slow speed",
                           "Speed slow in evening", "High")
        self.create_ticket(reseller1, sub_ids[14], "No internet",
                           "Red LOS light on ONT", "Urgent")
        self.create_outage(activation, "Chowk Azam", "Fiber cut near main road",
                           101, "Team dispatched; restoration expected in 3 hours.")
        for name, kind, area, status, util in [
                ("MikroTik-01 CCR2116", "NAS/BNG", "Layyah HQ", "up", 62),
                ("OLT-01 Huawei MA5800", "OLT", "Layyah City", "up", 71),
                ("OLT-02", "OLT", "Kot Sultan", "up", 44),
                ("Node Chowk Azam", "Node", "Chowk Azam", "degraded", 88),
                ("Node Fateh Pur", "Node", "Fateh Pur", "up", 39)]:
            self.conn.execute(
                "INSERT INTO network_nodes(name,kind,area,status,utilisation,"
                "last_seen) VALUES(?,?,?,?,?,?)",
                (name, kind, area, status, util, iso(t)))
        # Customer portal login linked to first subscriber.
        self.create_user(owner, "customer", "Customer@123", names[0],
                         "customer", tenant_id=main_id, subscriber_id=sub_ids[0])
        self.audit(owner, "system.seed", "system", "", "Initial data created")
        self.conn.commit()
        # Process due alerts once so the delivery log shows real states.
        self.run_email_scheduler()
        return True


def open_db(path, seed=True):
    db = FlashFiber(path)
    if seed:
        db.seed_initial()
    return db
