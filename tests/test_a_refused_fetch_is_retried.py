"""A provider that answers 429 or 503 once must not cost a day of live prices."""

import io
import sys
import unittest
import urllib.error
from email.message import Message
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pricing"))
import fetch_live  # noqa: E402


def refusal(code, retry_after=None):
    headers = Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError("https://example.test", code, "refused", headers, io.BytesIO())


def answer():
    return io.BytesIO(b'{"Items": []}')


class RefusedFetch(unittest.TestCase):
    def fetch(self, *responses):
        with (
            mock.patch("urllib.request.urlopen", side_effect=responses) as urlopen,
            mock.patch("time.sleep") as sleep,
        ):
            try:
                result = fetch_live._get("https://example.test")
            except urllib.error.HTTPError as exc:
                result = exc.code
        return result, urlopen.call_count, [c.args[0] for c in sleep.call_args_list]

    def test_a_429_is_retried_until_it_answers(self):
        result, calls, waits = self.fetch(refusal(429), refusal(503), answer())
        self.assertEqual((result, calls), ({"Items": []}, 3))
        self.assertEqual(waits, sorted(waits))

    def test_retry_after_is_honoured_and_capped(self):
        self.assertEqual(self.fetch(refusal(429, "45"), answer())[2], [45])
        self.assertEqual(self.fetch(refusal(429, "86400"), answer())[2], [120])

    def test_it_gives_up_and_reports_the_refusal(self):
        result, calls, _ = self.fetch(*[refusal(429) for _ in range(10)])
        self.assertEqual((result, calls), (429, 5))

    def test_other_errors_are_not_retried(self):
        self.assertEqual(self.fetch(refusal(404), answer()), (404, 1, []))


if __name__ == "__main__":
    unittest.main()
