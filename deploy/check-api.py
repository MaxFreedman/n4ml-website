"""Gate the static release on the running API and the public read-only boundary."""
import json
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def check(base, expected):
    root = base.rstrip("/") + "/api/wrtc2030/"
    for path, field, value in [("health", "revision", expected), ("status", "can_edit", False)]:
        with urlopen(root + path, timeout=20) as response:
            actual = json.load(response)[field]
            if type(actual) is not type(value) or actual != value:
                raise ValueError(f"Unexpected {field}: {actual!r}. Check the API installation.")
            for header in ("Strict-Transport-Security", "Content-Security-Policy"):
                if not response.headers.get(header):
                    raise ValueError(f"Missing {header}")
    for path in ("scores/import", "youth/import", "refresh"):
        try:
            with urlopen(Request(root + path, data=b"{"), timeout=20):
                raise ValueError(f"Public POST accepted at {path}")
        except HTTPError as exc:
            if exc.code != 403:
                raise
    print("Verified API revision and public access controls")


if __name__ == "__main__":
    check(*sys.argv[1:])
