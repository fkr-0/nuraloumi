"""Synthetic GitHub fixtures are never real remote or physical evidence."""
import copy
import unittest
from scripts.verify_sl101_github_artifacts import check

SHA = "a" * 40
NAME = "nurabrowser-wpe-musl-qualified-" + SHA


def fixture():
    def run(ident, name):
        return {"id": ident, "name": name, "head_sha": SHA, "status": "completed",
                "conclusion": "success", "repository": {"full_name": "fkr-0/nuraloumi"}}
    rust = run(1, "CI")
    wpe = run(2, "NuraBrowser WPE ARMv7 musl candidate")
    listing = {"artifacts": [{"id": 3, "name": NAME, "expired": False,
                "size_in_bytes": 123, "digest": "sha256:" + "b" * 64,
                "workflow_run": {"id": 2, "head_sha": SHA}}]}
    return rust, wpe, listing


class MetadataTests(unittest.TestCase):
    def test_positive_is_not_qualification(self):
        self.assertEqual(check(SHA, *fixture(), NAME)["verdict"],
                         "GITHUB_METADATA_CONSISTENT_QUALIFICATION_REQUIRED")

    def test_falsification(self):
        cases = (
            ("wrong_sha", lambda r, w, a: w.update(head_sha="c" * 40)),
            ("rust_red", lambda r, w, a: r.update(conclusion="failure")),
            ("workflow", lambda r, w, a: w.update(name="other")),
            ("repo", lambda r, w, a: r["repository"].update(full_name="other/repo")),
            ("missing", lambda r, w, a: a.update(artifacts=[])),
            ("duplicate", lambda r, w, a: a["artifacts"].append(copy.deepcopy(a["artifacts"][0]))),
            ("digest", lambda r, w, a: a["artifacts"][0].update(digest=None)),
            ("artifact_sha", lambda r, w, a: a["artifacts"][0]["workflow_run"].update(head_sha="c" * 40)),
            ("expired", lambda r, w, a: a["artifacts"][0].update(expired=True)),
        )
        for label, mutate in cases:
            with self.subTest(label=label):
                r, w, a = fixture()
                mutate(r, w, a)
                with self.assertRaises(ValueError):
                    check(SHA, r, w, a, NAME)

    def test_unqualified_candidate(self):
        r, w, a = fixture()
        name = "nurabrowser-wpe-musl-unqualified-" + SHA
        a["artifacts"][0]["name"] = name
        with self.assertRaisesRegex(ValueError, "unqualified-artifact"):
            check(SHA, r, w, a, name)


if __name__ == "__main__":
    unittest.main()
