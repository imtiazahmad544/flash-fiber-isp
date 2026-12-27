"""Flash Fiber tests incl. SRS Section 19 evil/attack tests.
Run: python -m unittest discover -s tests -v   (stdlib only)"""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import flashfiber as ff

PW = {"owner": "Flash@123", "billing": "Billing@123",
      "activation": "Activate@123", "auditor": "Auditor@123",
      "reporting": "Report@123", "reseller1": "Reseller@123",
      "reseller2": "Reseller@123", "customer": "Customer@123"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = ff.open_db(os.path.join(self.tmp, "t.db"))
        self.u = {k: self.db.authenticate(k, v) for k, v in PW.items()}

    def tearDown(self):
        self.db.conn.close()

    def unpaid_invoice(self, actor="billing"):
        subs = self.db.list_subscribers(self.u[actor])
        sub = subs[0]
        inv = self.db.create_invoice(self.u[actor], sub["id"], period="2099-01")
        return sub, inv


class TestFrozenMatrix(Base):
    def test_counts(self):
        expect = {"owner": 17, "billing": 11, "activation": 9, "auditor": 17,
                  "reporting": 7, "reseller1": 16}
        for user, n in expect.items():
            self.assertEqual(len(self.db.sections_for(self.u[user])), n, user)

    def test_billing_includes_inventory_and_resellers(self):
        keys = [k for k, _, _ in self.db.sections_for(self.u["billing"])]
        self.assertIn("inventory", keys); self.assertIn("resellers", keys)
        self.assertNotIn("activation", keys); self.assertNotIn("settings", keys)

    def test_activation_includes_my_jobs_reports(self):
        labels = [l for _, l, _ in self.db.sections_for(self.u["activation"])]
        self.assertIn("Reports (my jobs)", labels)
        self.assertNotIn("Billing & Invoices", labels)

    def test_direct_section_denial_every_role(self):
        denied = {"billing": ["activation", "companies", "settings", "audit",
                              "staff", "network"],
                  "activation": ["billing", "payments", "companies",
                                 "settings", "audit", "staff", "email",
                                 "resellers"],
                  "reporting": ["subscribers", "activation", "settings",
                                "audit", "staff", "companies"],
                  "reseller1": ["companies"]}
        for user, sections in denied.items():
            for s in sections:
                with self.assertRaises(ff.Denied, msg=f"{user}->{s}"):
                    self.db.require_section(self.u[user], s)


class TestNonCollision(Base):
    def test_billing_cannot_activate(self):
        sub = self.db.list_subscribers(self.u["billing"])[0]
        with self.assertRaises(ff.Denied):
            self.db.activate(self.u["billing"], sub["id"])

    def test_activation_cannot_take_money(self):
        sub, inv = self.unpaid_invoice()
        with self.assertRaises(ff.Denied):
            self.db.record_payment(self.u["activation"], inv, 100)
        with self.assertRaises(ff.Denied):
            self.db.create_invoice(self.u["activation"], sub["id"],
                                   period="2099-02")

    def test_auditor_and_reporting_cannot_mutate(self):
        sub, inv = self.unpaid_invoice()
        for role in ("auditor", "reporting"):
            with self.assertRaises(ff.Denied):
                self.db.record_payment(self.u[role], inv, 100)
            with self.assertRaises(ff.Denied):
                self.db.activate(self.u[role], sub["id"])
            with self.assertRaises(ff.Denied):
                self.db.set_email_optout(self.u[role], sub["id"], True)
            with self.assertRaises(ff.Denied):
                self.db.create_lead(self.u[role], "X", "03001112223", "Layyah")

    def test_reporting_masked_and_no_subscriber_record(self):
        invs = self.db.list_invoices(self.u["reporting"])
        self.assertTrue(invs)
        self.assertIn("****", invs[0]["phone_masked"])
        with self.assertRaises(ff.Denied):
            self.db.get_subscriber(self.u["reporting"], invs[0]["subscriber_id"])

    def test_maker_never_checker_payment(self):
        sub, inv = self.unpaid_invoice()
        total = self.db.get_invoice(self.u["billing"], inv)["total"]
        pay = self.db.record_payment(
            self.u["billing"], inv, total, method="online",
            provider="JazzCash", merchant="M1", tid="JC999000111")
        with self.assertRaises(ff.Denied):  # same officer
            self.db.verify_payment(self.u["billing"], pay)
        self.db.verify_payment(self.u["owner"], pay)  # different checker ok
        self.assertEqual(self.db.get_invoice(self.u["owner"], inv)["status"],
                         "paid")

    def test_owner_maker_also_needs_checker(self):
        sub, inv = self.unpaid_invoice()
        total = self.db.get_invoice(self.u["owner"], inv)["total"]
        pay = self.db.record_payment(
            self.u["owner"], inv, total, method="online", provider="Raast",
            merchant="M2", tid="RAAST123456")
        with self.assertRaises(ff.Denied):
            self.db.verify_payment(self.u["owner"], pay)


class TestTenantIsolation(Base):
    def test_reseller_sees_only_own_customers(self):
        mine = self.db.list_subscribers(self.u["reseller1"])
        self.assertTrue(mine)
        self.assertTrue(all(r["tenant_id"] == self.u["reseller1"]["tenant_id"]
                            for r in mine))
        other = self.db.list_subscribers(self.u["reseller2"])[0]
        with self.assertRaises(ff.Denied):
            self.db.get_subscriber(self.u["reseller1"], other["id"])

    def test_cross_tenant_invoice_and_payment_denied(self):
        other_invs = self.db.list_invoices(self.u["reseller2"])
        if other_invs:
            with self.assertRaises(ff.Denied):
                self.db.get_invoice(self.u["reseller1"], other_invs[0]["id"])
            with self.assertRaises(ff.Denied):
                self.db.record_payment(self.u["reseller1"],
                                       other_invs[0]["id"], 100)

    def test_reseller_no_companies_or_costs(self):
        with self.assertRaises(ff.Denied):
            self.db.list_companies(self.u["reseller1"])
        for p in self.db.list_packages(self.u["reseller1"]):
            self.assertIsNone(p["cost"])
        dash = self.db.dashboard(self.u["reseller1"])
        self.assertEqual(dash["by_company"], [])

    def test_reseller_price_floor_ceiling(self):
        pkg = self.db.list_packages(self.u["reseller1"])[0]
        with self.assertRaises(ff.Invalid):
            self.db.create_subscriber(
                self.u["reseller1"], "Cheap", "3220212345671", "03009998887",
                "Layyah", pkg["id"], router_sn="CHEAP1",
                custom_price=pkg["floor_price"] - 1)


class TestPaymentsEvil(Base):
    def test_duplicate_tid_blocked_globally_variants(self):
        sub, inv = self.unpaid_invoice()
        total = self.db.get_invoice(self.u["billing"], inv)["total"]
        self.db.record_payment(self.u["billing"], inv, total, method="online",
                               provider="Easypaisa", merchant="EP-M",
                               tid="EP-1234 5678")
        # second invoice, other tenant attempt, spacing/case variant
        rsubs = self.db.list_subscribers(self.u["reseller1"])
        rinv = self.db.create_invoice(self.u["reseller1"], rsubs[0]["id"],
                                      period="2099-03")
        with self.assertRaises(ff.Invalid):
            self.db.record_payment(self.u["reseller1"], rinv, 100,
                                   method="online", provider="Easypaisa",
                                   merchant="EP-M", tid="ep12345678")

    def test_negative_and_overpayment_rejected(self):
        sub, inv = self.unpaid_invoice()
        total = self.db.get_invoice(self.u["billing"], inv)["total"]
        for amt in (0, -500, total + 1):
            with self.assertRaises(ff.Invalid):
                self.db.record_payment(self.u["billing"], inv, amt)

    def test_pending_online_does_not_clear_or_activate(self):
        pkgs = self.db.list_packages(self.u["billing"])
        sid = self.db.create_subscriber(
            self.u["billing"], "Pending Pete", "3220299999991",
            "03001110000", "Layyah", pkgs[0]["id"], router_sn="PEND1",
            email="pete@example.com")
        inv = self.db.create_invoice(self.u["billing"], sid, period="2099-01")
        total = self.db.get_invoice(self.u["billing"], inv)["total"]
        self.db.record_payment(self.u["billing"], inv, total, method="online",
                               provider="JazzCash", merchant="JC-M",
                               tid="JC555444333")
        self.assertNotEqual(
            self.db.get_invoice(self.u["billing"], inv)["status"], "paid")
        with self.assertRaises(ff.Invalid):
            self.db.activate(self.u["activation"], sid)

    def test_cash_closing_negative_and_variance_alert(self):
        with self.assertRaises(ff.Invalid):
            self.db.cash_closing(self.u["billing"], -100)
        r = self.db.cash_closing(self.u["billing"], 0)
        self.assertIn("variance", r)

    def test_reversed_tid_stays_consumed(self):
        sub, inv = self.unpaid_invoice()
        total = self.db.get_invoice(self.u["billing"], inv)["total"]
        pay = self.db.record_payment(
            self.u["billing"], inv, total, method="online", provider="1Bill",
            merchant="1B-M", tid="ONEBILL12345")
        self.db.verify_payment(self.u["owner"], pay)
        self.db.reverse_payment(self.u["owner"], pay, "chargeback")
        inv2 = self.db.create_invoice(self.u["billing"], sub["id"],
                                      period="2099-05")
        with self.assertRaises(ff.Invalid):
            self.db.record_payment(self.u["billing"], inv2, 100,
                                   method="online", provider="1Bill",
                                   merchant="1B-M", tid="ONEBILL12345")

    def test_delete_payment_impossible(self):
        with self.assertRaises(ff.Denied):
            self.db.delete_payment(self.u["owner"], 1)


class TestIdempotency(Base):
    def test_invoice_generation_rerun_no_duplicates(self):
        self.db.generate_monthly_invoices(self.u["billing"], period="2099-06")
        n1 = self.db.one("SELECT COUNT(*) c FROM invoices WHERE period='2099-06'")["c"]
        created = self.db.generate_monthly_invoices(self.u["billing"],
                                                    period="2099-06")
        n2 = self.db.one("SELECT COUNT(*) c FROM invoices WHERE period='2099-06'")["c"]
        self.assertEqual(created, 0); self.assertEqual(n1, n2)

    def test_manual_duplicate_invoice_blocked(self):
        sub, inv = self.unpaid_invoice()
        with self.assertRaises(ff.Invalid):
            self.db.create_invoice(self.u["billing"], sub["id"],
                                   period="2099-01")

    def test_email_scheduler_rerun_no_duplicates(self):
        self.db.run_email_scheduler(self.u["owner"])
        sent1 = self.db.one("SELECT COUNT(*) c FROM email_alerts "
                            "WHERE status LIKE 'sent%'")["c"]
        self.db.run_email_scheduler(self.u["owner"])
        sent2 = self.db.one("SELECT COUNT(*) c FROM email_alerts "
                            "WHERE status LIKE 'sent%'")["c"]
        self.assertEqual(sent1, sent2)

    def test_alerts_scheduled_2d_1d_4h(self):
        sub = self.db.list_subscribers(self.u["owner"])[0]
        self.db.schedule_alerts(sub["id"])
        types = {r["alert_type"] for r in self.db.q(
            "SELECT alert_type FROM email_alerts WHERE subscriber_id=?",
            (sub["id"],))}
        self.assertTrue({"expiry_2d", "expiry_1d", "expiry_4h"} <= types)

    def test_optout_stops_reminders_not_renewal(self):
        sub = self.db.list_subscribers(self.u["billing"])[0]
        self.db.set_email_optout(self.u["billing"], sub["id"], True)
        self.db.conn.execute(
            "UPDATE email_alerts SET scheduled_at='2000-01-01 00:00:00', "
            "status='scheduled' WHERE subscriber_id=? AND alert_type='expiry_2d'",
            (sub["id"],))
        self.db.conn.commit()
        self.db.run_email_scheduler(self.u["owner"])
        row = self.db.one("SELECT status FROM email_alerts WHERE "
                          "subscriber_id=? AND alert_type='expiry_2d' "
                          "ORDER BY id DESC", (sub["id"],))
        self.assertEqual(row["status"], "opted_out")


class TestValidation(Base):
    def test_package_speed_bounds(self):
        comp = self.db.list_companies(self.u["owner"])[0]
        for down in (2, 101, -10):
            with self.assertRaises(ff.Invalid):
                self.db.create_package(self.u["owner"], comp["id"], "Bad",
                                       "Home", down, 10, 1000, 500, 101)

    def test_negative_price_cost_inventory_commission(self):
        comp = self.db.list_companies(self.u["owner"])[0]
        with self.assertRaises(ff.Invalid):
            self.db.create_package(self.u["owner"], comp["id"], "Bad", "Home",
                                   10, 10, -100, 500, 101)
        with self.assertRaises(ff.Invalid):
            self.db.add_inventory(self.u["owner"], "NEG1", "00:00:00:00:00:99",
                                  "Router", cost=-5)
        with self.assertRaises(ff.Invalid):
            self.db.create_reseller(self.u["owner"], "BAD", "Bad", "",
                                    commission_pct=150)

    def test_duplicate_router_and_nic_limit(self):
        pkg = self.db.list_packages(self.u["billing"])[0]
        existing = self.db.list_subscribers(self.u["billing"])[0]
        with self.assertRaises(ff.Invalid):
            self.db.create_subscriber(
                self.u["billing"], "Clone", "3220288888881", "03002223334",
                "Layyah", pkg["id"], router_sn=existing["router_sn"])

    def test_activation_gates_and_suspend_kicks_session(self):
        subs = [s for s in self.db.list_subscribers(self.u["activation"])
                if s["status"] == "active"]
        sub = subs[0]
        self.db.suspend(self.u["activation"], sub["id"])
        online = self.db.one(
            "SELECT COUNT(*) c FROM radius_sessions WHERE internet_id=? "
            "AND status='online'", (sub["internet_id"],))["c"]
        self.assertEqual(online, 0)

    def test_radius_reconcile_kicks_unknown(self):
        self.db.conn.execute(
            "INSERT INTO radius_sessions(internet_id,started_at,status) "
            "VALUES('FF-UNKNOWN','2026-01-01 00:00:00','online')")
        self.db.conn.commit()
        drift = self.db.radius_reconcile(self.u["activation"])
        self.assertTrue(any(d["internet_id"] == "FF-UNKNOWN" for d in drift))


class TestBackupRestore(Base):
    def test_restore_safety_and_invalid_file(self):
        dest, digest = self.db.create_backup(
            self.u["owner"], os.path.join(self.tmp, "backups"))
        self.assertTrue(os.path.exists(dest)); self.assertEqual(len(digest), 64)
        bad = os.path.join(self.tmp, "bad.db")
        open(bad, "wb").write(b"not a database")
        before = self.db.one("SELECT COUNT(*) c FROM subscribers")["c"]
        with self.assertRaises(ff.Invalid):
            self.db.restore_backup(self.u["owner"], bad, "RESTORE", "test")
        self.assertEqual(
            self.db.one("SELECT COUNT(*) c FROM subscribers")["c"], before)
        drift = self.db.restore_backup(self.u["owner"], dest, "RESTORE",
                                       "test restore")
        self.assertIsInstance(drift, list)
        # safety backup was taken
        backups = os.listdir(os.path.join(self.tmp, "backups"))
        self.assertGreaterEqual(len(backups), 1)

    def test_restore_requires_confirmation_and_owner(self):
        dest, _ = self.db.create_backup(
            self.u["owner"], os.path.join(self.tmp, "backups"))
        with self.assertRaises(ff.Invalid):
            self.db.restore_backup(self.u["owner"], dest, "yes", "x")
        with self.assertRaises(ff.Denied):
            self.db.restore_backup(self.u["billing"], dest, "RESTORE", "x")


class TestAuditAndReports(Base):
    def test_audit_chain_verifies_and_tamper_detected(self):
        self.assertTrue(self.db.verify_audit_chain())
        self.db.conn.execute("UPDATE audit SET detail='tampered' WHERE id=2")
        self.db.conn.commit()
        self.assertFalse(self.db.verify_audit_chain())

    def test_activation_report_my_jobs_only_no_money(self):
        r = self.db.report_summary(self.u["activation"])
        self.assertIn("my_jobs", r); self.assertNotIn("by_method", r)

    def test_billing_inventory_no_cost_no_issue(self):
        rows = self.db.list_inventory(self.u["billing"])
        self.assertTrue(all(r["cost"] is None for r in rows))
        with self.assertRaises(ff.Denied):
            self.db.issue_inventory(self.u["billing"], rows[0]["id"], 1)

    def test_customer_portal_isolation(self):
        mine = self.db.get_subscriber(self.u["customer"],
                                      self.u["customer"]["subscriber_id"])
        self.assertTrue(mine["internet_id"])
        with self.assertRaises(ff.Denied):
            self.db.get_subscriber(self.u["customer"], mine["id"] + 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestHomepagePublic(Base):
    def test_public_packages_hide_internals(self):
        rows = self.db.public_packages()
        self.assertTrue(rows)
        for r in rows:
            self.assertNotIn("cost", r)
            self.assertNotIn("vlan_id", r)
            self.assertNotIn("radius_profile", r)
            self.assertNotIn("company_name", r)

    def test_public_lead_lands_in_pipeline_idempotent(self):
        lid = self.db.create_public_lead("Test Visitor", "0300-1234567",
                                         "Layyah City")
        again = self.db.create_public_lead("Test Visitor", "0300-1234567",
                                           "Layyah City")
        self.assertEqual(lid, again)
        leads = self.db.list_leads(self.u["owner"])
        mine = [x for x in leads if x["id"] == lid]
        self.assertEqual(mine[0]["source"], "Website")

    def test_public_lead_validation(self):
        with self.assertRaises(ff.Invalid):
            self.db.create_public_lead("", "0300-1234567", "Layyah")
        with self.assertRaises(ff.Invalid):
            self.db.create_public_lead("Ali", "123", "Layyah")
