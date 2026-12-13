# -*- coding: utf-8 -*-
"""邀请码参与者：生成、兑换、同意时间、撤销与重复进入。"""
from backend.participants import ParticipantStore


def test_create_and_redeem(tmp_path):
    store = ParticipantStore(tmp_path)
    rows = store.create(3, channel="campus", label_prefix="C")
    assert len(rows) == 3
    assert len({row["code"] for row in rows}) == 3
    assert rows[0]["channel"] == "campus"
    assert rows[0]["label"] == "C01"

    participant = store.redeem(rows[0]["code"].lower(), consent=True)
    assert participant is not None
    assert participant["id"] == rows[0]["id"]
    assert participant["consent_at"]
    assert participant["redeemed_at"]
    store.close()


def test_redeem_allows_hyphens_and_reentry(tmp_path):
    store = ParticipantStore(tmp_path)
    code = store.create(1)[0]["code"]
    pretty = f"{code[:4]}-{code[4:]}"
    first = store.redeem(pretty, consent=True)
    second = store.redeem(code, consent=True)
    assert first["id"] == second["id"]
    store.close()


def test_invalid_and_revoked_codes_are_rejected(tmp_path):
    store = ParticipantStore(tmp_path)
    code = store.create(1)[0]["code"]
    assert store.redeem("NOT-A-CODE") is None
    assert store.revoke(code) is True
    assert store.redeem(code) is None
    store.close()


def test_consent_is_recorded_only_when_true(tmp_path):
    store = ParticipantStore(tmp_path)
    code = store.create(1)[0]["code"]
    participant = store.redeem(code, consent=False)
    assert participant["consent_at"] is None
    store.close()
