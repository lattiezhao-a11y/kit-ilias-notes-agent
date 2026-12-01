"""sync_flow.fetch: retry once when PFERD exits non-zero; only a second failure counts as a fetch failure."""
import types
import unittest
from unittest import mock

from isync import sync_flow
from isync.runner import RunResult


def res(kind):
    return RunResult(kind, "" if kind == "ok" else "PFERD 退出码 1", 0 if kind == "ok" else 1, None)


class Retry(unittest.TestCase):
    def cfg(self):
        return types.SimpleNamespace(settings={"pferd": {"version": "x", "redownload": "always-smart"}})

    def test_fails_twice(self):
        with mock.patch.object(sync_flow, "run_pferd", side_effect=[res("exit_nonzero"), res("exit_nonzero")]) as rp:
            info, titles = sync_flow.fetch(self.cfg(), [], None, "rid", types.SimpleNamespace(full_recheck=False))
        self.assertEqual(rp.call_count, 2)
        self.assertEqual(rp.call_args_list[1].args[3], "rid_retry")
        self.assertFalse(info["ok"])
        self.assertIn("已重试一次", info["detail"])
        self.assertIsNone(titles)

    def test_no_retry_for_auth_problems(self):
        with mock.patch.object(sync_flow, "run_pferd", side_effect=[res("keyring_locked")]) as rp:
            info, _ = sync_flow.fetch(self.cfg(), [], None, "rid", types.SimpleNamespace(full_recheck=False))
        self.assertEqual(rp.call_count, 1)
        self.assertEqual(info["failure_kind"], "keyring_locked")


if __name__ == "__main__":
    unittest.main()
