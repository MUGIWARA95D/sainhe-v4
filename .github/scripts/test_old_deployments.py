"""python test_old_deployments.py: the rule of old_deployments.py, on invented versions, without network."""
import io
import json
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from unittest import mock

import old_deployments as od

NOW = datetime(2026, 12, 25, 20, tzinfo=timezone.utc)


def version(name, days, env="production", branch="main"):
    return {"id": name, "environment": env, "created_on": (NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.123456Z"),
            "deployment_trigger": {"metadata": {"branch": branch}}}


def ids(found):
    return [d["id"] for d in found]


class Rule(unittest.TestCase):
    def test_only_what_is_older_than_seven_days_goes(self):
        some = [version("live", 0), version("six", 6.99), version("eight", 7.01), version("old", 30, "preview", "night")]
        self.assertEqual(ids(od.to_delete(some, "live", NOW)), ["old", "eight"])

    def test_the_served_version_stays_whatever_its_age(self):
        self.assertEqual(ids(od.to_delete([version("live", 90), version("old", 91)], "live", NOW)), ["old"])

    def test_nothing_goes_when_the_served_version_is_unknown(self):
        for live in (None, "", "elsewhere"):
            with self.assertRaises(SystemExit):
                od.to_delete([version("a", 90)], live, NOW)

    def run_main(self, delete, refuse=()):
        now = datetime.now(timezone.utc)
        made = [version(f"v{i}", 0) for i in range(30)]
        for i, d in enumerate(made):
            d["created_on"] = (now - timedelta(days=i)).strftime("%Y-%m-%dT%H:%M:%SZ")
        gone = []

        def call(path, method="GET"):
            if method == "DELETE":
                name = path.split("/")[2].split("?")[0]
                if name in refuse:
                    raise urllib.error.HTTPError("", 400, "", {}, io.BytesIO(json.dumps({"errors": [{"code": 1, "message": "no"}]}).encode()))
                return gone.append(name)
            if path == "":
                return {"result": {"canonical_deployment": {"id": "v0"}}}
            page = int(path.split("page=")[1].split("&")[0])
            return {"result": made[(page - 1) * od.PER_PAGE: page * od.PER_PAGE]}

        with mock.patch.object(od, "call", call), mock.patch.object(od.time, "sleep"), mock.patch("sys.stdout", io.StringIO()) as out:
            code = od.main(delete)
        return code, gone, out.getvalue()

    def test_the_list_deletes_nothing(self):
        code, gone, out = self.run_main(False)
        self.assertEqual((code, gone), (0, []))
        self.assertIn("30 versions", out)      # both pages were read

    def test_delete(self):
        code, gone, out = self.run_main(True)
        self.assertEqual((code, len(gone)), (0, 23))
        self.assertNotIn("v0", gone)
        self.assertNotIn("pages.dev", out)

    def test_a_refusal_is_said_and_fails(self):
        code, gone, out = self.run_main(True, refuse=("v20",))
        self.assertEqual((code, len(gone)), (1, 22))
        self.assertIn("not deleted", out)


if __name__ == "__main__":
    unittest.main()
