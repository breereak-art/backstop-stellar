"""Exercise the local runner's fixed action and browser boundaries."""

import requests

origin = "http://127.0.0.1:8088"
headers = {"Origin": origin, "X-Backstop": "testnet"}
for overrides in [
    {"Origin": "https://example.org"},
    {"Host": "example.org"},
    {"X-Backstop": "mainnet"},
]:
    assert (
        requests.post(
            origin + "/status", headers=headers | overrides, timeout=10
        ).status_code
        == 403
    )
assert (
    requests.post(
        origin + "/status", headers=headers, data="other", timeout=10
    ).status_code
    == 403
)
assert requests.get(origin + "/live.py", timeout=10).status_code == 404
print(
    "PASS • cross-origin, wrong host, wrong network header, custom payload, unlisted file rejected"
)
