"""v1.1.0 page-by-page update tests (core level, attack-minded)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import flashfiber as ff


class Updates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = ff.open_db(os.path.join(self.tmp, "t.db"), seed=True)
        self.owner = self.db.authenticate("owner", "Flash@123")
        self.billing = self.db.authenticate("billing", "Billing@123")
        self.activation = self.db.authenticate("activation", "Activate@123")
        self.auditor = self.db.authenticate("auditor", "Auditor@123")
        self.field = self.db.authenticate("field1", "Field@123")
        self.tech = self.db.authenticate("tech1", "Tech@1234")
        self.network = self.db.authenticate("network", "Network@123")
        self.stock = self.db.authenticate("inventory", "Stock@123")
        self.reseller = self.db.authenticate("reseller1", "Reseller@123")

    def test_new_roles_non_collision(self):
        for user, sections in ((self.field, 4), (self.tech, 5),
                               (self.network, 5), (self.stock, 4)):
            self.assertEqual(len(self.db.sections_for(user)), sections)
        # Field/technical roles can never take money or edit prices.
        for user in (self.field, self.tech, self.network, self.stock):
            with self.assertRaises(ff.Denied):
                self.db.record_payment(user, 1, 100, method="cash")
            with self.assertRaises(ff.Denied):
                self.db.update_package(user, 1, 1, "X", "Home", 10, 10,
                                       100, 50, 101)
        # Inventory manager adds stock but cannot write off (Owner only).
        item = self.db.add_inventory(self.stock, "ATV1", "AA:01", "Android Box",
                                     7000, category="Android Box")
        with self.assertRaises(ff.Denied):
            self.db.writeoff_inventory(self.stock, item, "x")
        # Network officer reconciles but cannot activate.
        self.db.radius_reconcile(self.network)
        sub = self.db.list_subscribers(self.owner, status="pending")[0]
        with self.assertRaises(ff.Denied):
            self.db.activate(self.network, sub["id"])

    def test_purchase_price_owner_only(self):
        for user in (self.billing, self.auditor, self.activation,
                     self.reseller):
            for pkg in self.db.list_packages(user):
                self.assertIsNone(pkg["cost"])
        self.assertTrue(all(p["cost"] for p in
                            self.db.list_packages(self.owner)))

    def test_reseller_request_flow(self):
        rid = self.db.create_reseller_request(
            "Test Person", "0300-9998887", 80, "Fateh Pur",
            business="Test Internet", description="Shop on main road")
        # Duplicate pending request is idempotent.
        self.assertEqual(rid, self.db.create_reseller_request(
            "Test Person", "0300-9998887", 80, "Fateh Pur"))
        with self.assertRaises(ff.Invalid):
            self.db.create_reseller_request("X", "123", 5, "Area")
        tenant = self.db.decide_reseller_request(self.owner, rid, True)
        self.assertTrue(tenant)
        row = [r for r in self.db.list_resellers(self.owner)
               if r["id"] == tenant][0]
        self.assertEqual(row["contact"], "0300-9998887")
        # Reseller cannot see requests or other resellers.
        with self.assertRaises(ff.Denied):
            self.db.list_reseller_requests(self.reseller)

    def test_lead_survey_result_delete(self):
        pkg = self.db.list_packages(self.owner)[0]
        lead = self.db.create_lead(self.billing, "Lead One", "03219998877",
                                   "Layyah City", "Walk-in", pkg["id"])
        self.db.update_lead(self.field, lead, "survey",
                            field_worker="Field Worker One")
        row = [r for r in self.db.list_leads(self.owner)
               if r["id"] == lead][0]
        self.assertEqual(row["status"], "survey")
        self.assertEqual(row["field_worker"], "Field Worker One")
        self.db.lead_result(self.billing, lead, "no_response")
        row = [r for r in self.db.list_leads(self.owner)
               if r["id"] == lead][0]
        self.assertEqual(row["result"], "Customer Did Not Respond")
        lead2 = self.db.create_lead(self.billing, "Lead Two", "03219998876",
                                    "Layyah City", "Walk-in", pkg["id"])
        self.db.update_lead(self.billing, lead2, "survey",
                            field_worker="Field Worker One")
        sub = self.db.lead_result(self.billing, lead2, "convert",
                                  nic="3220212345678", router_sn="RTRNEW1")
        self.assertTrue(sub)
        with self.assertRaises(ff.Invalid):
            self.db.delete_lead(self.billing, lead2)
        lead3 = self.db.create_lead(self.billing, "Lead Three",
                                    "03219998875", "Layyah City", "Walk-in",
                                    pkg["id"])
        self.db.delete_lead(self.billing, lead3)
        self.assertFalse([r for r in self.db.list_leads(self.owner)
                          if r["id"] == lead3])

    def test_subscriber_edit_package_delete_filters(self):
        sub = self.db.list_subscribers(self.owner, status="active")[0]
        self.db.update_subscriber(self.billing, sub["id"], "Edited Name",
                                  sub["phone"], "New Area")
        row = self.db.get_subscriber(self.owner, sub["id"])
        self.assertEqual((row["name"], row["area"]), ("Edited Name", "New Area"))
        self.assertTrue(self.db.list_subscribers(self.owner, area="New Area"))
        self.assertTrue(self.db.list_subscribers(
            self.owner, search="Edited"))
        self.assertTrue(self.db.list_subscribers(
            self.owner, filt="new_today"))
        pkg = [p for p in self.db.list_packages(self.owner)
               if p["id"] != sub["package_id"]][0]
        self.db.change_package(self.billing, sub["id"], pkg["id"])
        self.assertEqual(self.db.get_subscriber(self.owner, sub["id"])
                         ["package_id"], pkg["id"])
        with self.assertRaises(ff.Denied):
            self.db.delete_subscriber(self.billing, sub["id"])
        self.db.delete_subscriber(self.owner, sub["id"], "test")
        self.assertEqual(self.db.get_subscriber(self.owner, sub["id"])
                         ["status"], "deleted")

    def test_billing_search_checkout_advance_unpaid(self):
        # A subscriber with an unpaid invoice.
        rows = self.db.list_subscribers(self.owner, filt="pending_actions")
        target = [r for r in rows if r["pending_amount"] > 0][0]
        hits = self.db.billing_search(self.billing, target["internet_id"])
        self.assertTrue(any(h["id"] == target["id"]
                            and h["pending_amount"] > 0 for h in hits))
        sub, bills, outstanding = self.db.subscriber_bills(
            self.billing, target["id"])
        price = int(sub["effective_price"])
        receipts = self.db.checkout(self.billing, target["id"], outstanding,
                                    advance=price, method="cash")
        self.assertGreaterEqual(len(receipts), 2)
        _, bills2, outstanding2 = self.db.subscriber_bills(
            self.billing, target["id"])
        self.assertEqual(outstanding2, 0)
        # Advance created a paid next-month invoice.
        self.assertTrue(any(b["status"] == "paid" for b in bills2))
        # Overpaying outstanding is blocked; advance is the only path.
        with self.assertRaises(ff.Invalid):
            self.db.checkout(self.billing, target["id"], 500, method="cash")
        # Make unpaid: Owner only, payments reversed, TID stays consumed.
        paid_inv = [b for b in bills2 if b["status"] == "paid"][0]
        with self.assertRaises(ff.Denied):
            self.db.mark_invoice_unpaid(self.billing, paid_inv["id"])
        self.db.mark_invoice_unpaid(self.owner, paid_inv["id"], "correction")
        inv = self.db.get_invoice(self.owner, paid_inv["id"])
        self.assertEqual((inv["status"], inv["paid"]), ("unpaid", 0))

    def test_payment_edit_integrity(self):
        pend = [p for p in self.db.list_payments(self.owner)
                if p["status"] == "pending"][0]
        self.db.edit_payment(self.billing, pend["id"], amount=pend["amount"],
                             note="checked")
        verified = [p for p in self.db.list_payments(self.owner)
                    if p["status"] == "verified"
                    and p["method"] == "online"][0]
        with self.assertRaises(ff.Denied):
            self.db.edit_payment(self.billing, verified["id"], amount=1)
        # Moving another payment's TID onto this one is blocked.
        other = [p for p in self.db.list_payments(self.owner)
                 if p["status"] == "pending" and p["id"] != pend["id"]]
        if other:
            with self.assertRaises(ff.Invalid):
                self.db.edit_payment(self.owner, pend["id"],
                                     tid=other[0]["tid_raw"],
                                     provider=other[0]["provider"],
                                     merchant=other[0]["merchant"])

    def test_inventory_issue_targets(self):
        item = self.db.add_inventory(self.stock, "PB1", "BB:01",
                                     "PowerBeam 5AC", 18500,
                                     category="PowerBeam")
        self.db.issue_inventory(self.stock, item, to_type="field_worker",
                                to_name="Field Worker One",
                                to_contact="0300-1111111")
        row = [r for r in self.db.list_inventory(self.owner)
               if r["id"] == item][0]
        self.assertEqual(row["issued_to_type"], "field_worker")
        with self.assertRaises(ff.Invalid):
            self.db.issue_inventory(self.stock, item, to_type="walk_in",
                                    to_name="Walk In")
        self.db.return_inventory(self.stock, item)
        self.db.issue_inventory(self.stock, item, to_type="walk_in",
                                to_name="Walk In Customer",
                                to_contact="0300-5554443")
        wire = self.db.add_inventory(self.stock, "", "", "Steel Wire Roll",
                                     4500, category="Steel Wire")
        self.assertTrue(wire)

    def test_complaint_resolve_edit_status(self):
        sub = self.db.list_subscribers(self.owner, status="active")[0]
        tid = self.db.create_ticket(self.billing, sub["id"], "No internet",
                                    "No light", "High")
        # Cashier cannot close a technical ticket; technician can.
        with self.assertRaises(ff.Denied):
            self.db.resolve_ticket(self.billing, tid, "done")
        self.db.edit_ticket(self.tech, tid, status="in_progress",
                            technician="Technician One", area=sub["area"],
                            contact="0300-2222222")
        self.db.resolve_ticket(self.tech, tid, "Replaced drop cable",
                               technician="Technician One",
                               area=sub["area"], contact="0300-2222222")
        row = [t for t in self.db.list_tickets(self.owner)
               if t["id"] == tid][0]
        self.assertEqual((row["status"], row["technician"]),
                         ("closed", "Technician One"))

    def test_company_package_reseller_edits(self):
        comp = self.db.list_companies(self.owner)[0]
        self.db.update_company(self.owner, comp["id"], comp["name"],
                               comp["kind"], "0300-0000000", 2500, 900000,
                               comp["note"], "active", "2027-12-31")
        row = [c for c in self.db.list_companies(self.owner)
               if c["id"] == comp["id"]][0]
        self.assertEqual((row["capacity_mbps"], row["deal_price"]),
                         (2500, 900000))
        res = self.db.list_resellers(self.owner)[0]
        self.db.update_reseller(self.owner, res["id"], res["name"],
                                res["territory"], 15, "0300-1231231",
                                "r@flashfiber.pk", 500, 250000, "active")
        row = [r for r in self.db.list_resellers(self.owner)
               if r["id"] == res["id"]][0]
        self.assertEqual((row["bandwidth_mbps"], row["deal_price"]),
                         (500, 250000))

    def test_audit_filters_and_correction_chain(self):
        # Generate a denied + duplicate event.
        with self.assertRaises(ff.Denied):
            self.db.require_section(self.billing, "settings")
        self.assertTrue(self.db.list_audit(self.owner, filt="suspicious"))
        self.assertTrue(self.db.list_audit(self.owner, filt="failed"))
        self.db.list_audit(self.owner, filt="double")
        entry = self.db.list_audit(self.owner)[0]
        with self.assertRaises(ff.Denied):
            self.db.audit_correction(self.billing, entry["id"], "delete")
        self.db.audit_correction(self.owner, entry["id"], "reverse",
                                 "entered twice")
        self.assertTrue(self.db.verify_audit_chain())
        row = [r for r in self.db.list_audit(self.owner)
               if r["id"] == entry["id"]][0]
        self.assertIn("reverse", row["corrections"])

    def test_staff_and_profile_edit(self):
        uid = self.db.create_user(
            self.owner, "field2", "Field@123", "Field Two", "field_worker",
            tenant_id=self.db.main_tenant_id(), phone="0300-3333333",
            area="Kot Sultan", profile={"vehicle_opt": "Bike"})
        workers = self.db.list_field_workers(self.owner)
        self.assertTrue(any(w["id"] == uid for w in workers))
        user = self.db.authenticate("field2", "Field@123")
        self.db.update_staff(user, uid, username="fieldtwo",
                             password="NewField@123")
        self.assertIsNone(self.db.authenticate("field2", "Field@123"))
        self.assertTrue(self.db.authenticate("fieldtwo", "NewField@123"))
        # Owner creation by non-owner is denied.
        with self.assertRaises(ff.Denied):
            self.db.create_user(self.billing, "evil", "Evil@12345", "Evil",
                                "owner",
                                tenant_id=self.db.main_tenant_id())

    def test_dashboard_metrics(self):
        d = self.db.dashboard(self.owner)
        for key in ("new_today", "expired_today", "inactive_subscribers",
                    "pending_actions"):
            self.assertIn(key, d)
        self.assertGreater(d["new_today"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)


class HttpUpdates(unittest.TestCase):
    """Logout/back-button, idle session, homepage form, billing search."""
    PORT = 8024
    ROOT = f"http://127.0.0.1:{PORT}"

    @classmethod
    def setUpClass(cls):
        import subprocess, time
        cls.tmp = tempfile.mkdtemp()
        env = dict(os.environ, FLASHFIBER_DB=os.path.join(cls.tmp, "w.db"),
                   PORT=str(cls.PORT))
        cls.proc = subprocess.Popen(
            [sys.executable, "app.py"],
            cwd=os.path.join(os.path.dirname(__file__), ".."), env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        import urllib.request
        for _ in range(60):
            try:
                urllib.request.urlopen(cls.ROOT + "/login", timeout=1)
                break
            except Exception:
                time.sleep(0.2)

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()

    def client(self, user, pw):
        import http.cookiejar, urllib.parse, urllib.request
        cj = http.cookiejar.CookieJar()
        op = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(cj))
        html = op.open(self.ROOT + "/login", urllib.parse.urlencode(
            {"username": user, "password": pw}).encode()).read().decode()
        return op, html

    def test_homepage_and_login_clean(self):
        import urllib.request
        home = urllib.request.urlopen(self.ROOT + "/").read().decode()
        for text in ("Send Reselling Request", "estimated_customers",
                     "Become a Reseller", 'id="reseller-request"'):
            self.assertIn(text, home)
        for banned in ("Demo catalogue", "(sample)", "sample prices"):
            self.assertNotIn(banned, home)
        login = urllib.request.urlopen(self.ROOT + "/login").read().decode()
        self.assertNotIn("Flash@123", login)
        self.assertNotIn("DEMO MODE", login)

    def test_reseller_request_post_and_billing_search(self):
        import json, urllib.parse, urllib.request
        data = urllib.parse.urlencode({
            "name": "HTTP Person", "contact": "0300-1212121",
            "estimated_customers": "60", "area": "Karor Lal Esan",
            "description": "Shop"}).encode()
        html = urllib.request.urlopen(
            self.ROOT + "/reseller-request", data).read().decode()
        self.assertIn("Flash Fiber", html)
        op, _ = self.client("billing", "Billing@123")
        rows = json.loads(op.open(
            self.ROOT + "/api/billing-search?q=FF-").read())
        self.assertTrue(rows and "pending_amount" in rows[0])
        op2, _ = self.client("activation", "Activate@123")
        try:
            op2.open(self.ROOT + "/api/billing-search?q=FF-")
            self.fail("activation must not use billing search")
        except Exception as exc:
            self.assertEqual(getattr(exc, "code", None), 403)

    def test_logout_back_button_and_no_store(self):
        op, html = self.client("owner", "Flash@123")
        resp = op.open(self.ROOT + "/dashboard")
        self.assertIn("no-store", resp.headers.get("Cache-Control", ""))
        resp.read()
        op.open(self.ROOT + "/logout").read()
        # Browser Back re-requests the page: server must demand sign-in,
        # never return the logged-in dashboard.
        try:
            body = op.open(self.ROOT + "/dashboard").read().decode()
            self.assertIn("Sign in", body)
            self.assertNotIn("New subscribers today", body)
        except Exception as exc:
            self.assertEqual(getattr(exc, "code", None), 401)

    def test_idle_session_expires(self):
        import re, time, urllib.parse
        op, html = self.client("owner", "Flash@123")
        html = op.open(self.ROOT + "/settings").read().decode()
        csrf = re.search(r'name="csrf" value="([^"]+)"', html).group(1)
        # Owner shortens idle window to 0 minutes for the test, then the
        # next request after a pause must be signed out.
        op.open(self.ROOT + "/action/settings", urllib.parse.urlencode({
            "csrf": csrf, "company_name": "Flash Fiber ISP", "tax_pct": "0",
            "smtp_port": "587", "smtp_from": "alerts@flashfiber.pk",
            "session_minutes_opt": "0.01", "radius_mode": "simulated"}).encode()
            ).read()
        time.sleep(1.2)
        try:
            body = op.open(self.ROOT + "/dashboard").read().decode()
            self.assertIn("Sign in", body)
        except Exception as exc:
            self.assertEqual(getattr(exc, "code", None), 401)
        # Restore 45 for other tests sharing this server.
        op2, _ = self.client("owner", "Flash@123")
        html = op2.open(self.ROOT + "/settings").read().decode()
        csrf = re.search(r'name="csrf" value="([^"]+)"', html).group(1)
        op2.open(self.ROOT + "/action/settings", urllib.parse.urlencode({
            "csrf": csrf, "company_name": "Flash Fiber ISP", "tax_pct": "0",
            "smtp_port": "587", "smtp_from": "alerts@flashfiber.pk",
            "session_minutes_opt": "45", "radius_mode": "simulated"}).encode()
            ).read()
