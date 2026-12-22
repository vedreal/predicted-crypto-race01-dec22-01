"""Offline self-tests for bot.py and bind.py (no network, no keys)."""

import re

import bind
import bot


def main() -> int:
    assert bot.selftest() == 0
    nonce = bind.bind_nonce("predicted-crypto-race-01", "acct", "agt_x")
    assert re.fullmatch(r"mf1:[a-z2-7]{40}", nonce), nonce
    assert nonce == bind.bind_nonce("predicted-crypto-race-01", "acct", "agt_x")
    print("selftest OK: bot plan, gross ladder, bind nonce")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
