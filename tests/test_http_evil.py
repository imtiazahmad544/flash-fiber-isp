"""HTTP-level evil tests: sidebar counts, direct-URL/API denial,
logged-out + CSRF mutations, cross-role action POSTs."""
import http.cookiejar, os, re, subprocess, sys, tempfile, time
import unittest, urllib.error, urllib.parse, urllib.request

BASE = os.path.join(os.path.dirname(__file__), "..")
PORT = 8023
ROOT = f"http://127.0.0.1:{PORT}"


class HttpEvil(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        env = dict(os.environ, FLASHFIBER_DB=os.path.join(cls.tmp, "w.db"),
                   PORT=str(PORT))
        cls.proc = subprocess.Popen([sys.executable, "app.py"], cwd=BASE,
                                    env=env, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL)
        for _ in range(50):
            try:
                urllib.request.urlopen(ROOT + "/login", timeout=1)
                break
            except Exception:
                time.sleep(0.2)

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()

    def client(self, user, pw):
        cj = http.cookiejar.CookieJar()
        op = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(cj))
        html = op.open(ROOT + "/login", urllib.parse.urlencode(
            {"username": user, "password": pw}).encode()).read().decode()
        csrf = re.search(r'name="csrf" value="([^"]+)"', html)
        return op, html, csrf.group(1) if csrf else ""

    def code(self, op, path, data=None):
        try:
            r = op.open(ROOT + path, data)
            r.read(); return r.status
        except urllib.error.HTTPError as e:
            e.read(); return e.code

    def test_sidebar_counts(self):
        for user, pw, n in [("owner", "Flash@123", 17),
                            ("billing", "Billing@123", 11),
                            ("activation", "Activate@123", 9),
                            ("auditor", "Auditor@123", 17),
                            ("reporting", "Report@123", 7),
                            ("reseller1", "Reseller@123", 16),
                            ("field1", "Field@123", 4),
                            ("tech1", "Tech@1234", 5),
                            ("network", "Network@123", 5),
                            ("inventory", "Stock@123", 4)]:
            _, html, _ = self.client(user, pw)
            nav_html = re.search(r'<nav class="nav">(.*?)</nav>', html,
                                 re.S).group(1)
            nav = re.findall(r'href="/([a-z]+)"', nav_html)
            self.assertEqual(len(nav), n, user)

    def test_direct_url_and_api_denial(self):
        op, _, _ = self.client("billing", "Billing@123")
        for path in ("/activation", "/settings", "/companies", "/audit",
                     "/api/activation", "/api/settings"):
            self.assertEqual(self.code(op, path), 403, path)
        op2, _, _ = self.client("activation", "Activate@123")
        for path in ("/billing", "/payments", "/api/payments"):
            self.assertEqual(self.code(op2, path), 403, path)

    def test_logged_out_and_csrf_mutations_denied(self):
        self.assertEqual(self.code(urllib.request.build_opener(),
                                   "/action/payment",
                                   b"invoice_id=1&amount=100"), 401)
        op, _, csrf = self.client("billing", "Billing@123")
        self.assertEqual(self.code(op, "/action/payment",
                                   b"invoice_id=1&amount=100&csrf=wrong"),
                         403)

    def test_billing_activate_post_denied_activation_payment_denied(self):
        op, _, csrf = self.client("billing", "Billing@123")
        html = op.open(ROOT + "/dashboard").read().decode()
        csrf = re.search(r'name="csrf" value="([^"]+)"', html).group(1) \
            if 'name="csrf"' in html else csrf
        # get a csrf from a form page
        html = op.open(ROOT + "/payments").read().decode()
        csrf = re.search(r'name="csrf" value="([^"]+)"', html).group(1)
        r = op.open(ROOT + "/action/activate", urllib.parse.urlencode(
            {"csrf": csrf, "sub_id": 1}).encode())
        self.assertIn("Not permitted", r.read().decode())
        op2, _, _ = self.client("activation", "Activate@123")
        html = op2.open(ROOT + "/activation").read().decode()
        csrf2 = re.search(r'name="csrf" value="([^"]+)"', html).group(1)
        r = op2.open(ROOT + "/action/payment", urllib.parse.urlencode(
            {"csrf": csrf2, "invoice_id": 1, "amount": 100,
             "method": "cash"}).encode())
        self.assertIn("Not permitted", r.read().decode())


if __name__ == "__main__":
    unittest.main(verbosity=2)
