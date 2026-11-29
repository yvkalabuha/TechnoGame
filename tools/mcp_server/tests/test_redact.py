import pytest

from singularity_mcp.redact import MASK, env_secrets, mask, mask_text


def test_patterns_are_masked() -> None:
    text = "auth Bearer abcdefgh12345 and sk-ABCDEFGH1234 and token=hunter22 and ghp_" + "a" * 24
    out = mask_text(text)
    for leaked in ("abcdefgh12345", "sk-ABCDEFGH1234", "hunter22", "a" * 24):
        assert leaked not in out
    assert MASK in out


@pytest.mark.parametrize("text,leaked", [
    ("password=hunter22", "hunter22"),
    ("token: hunter22", "hunter22"),
    ('{"password": "hunter22"}', "hunter22"),
    ("{'token': 'hunter22'}", "hunter22"),
    ('password="a b c secretpart"', "secretpart"),
    ("api_key='v v hunter22'", "hunter22"),
    ("PASSWORD=hunter22 and Passwd: hunter22", "hunter22"),
    ("SECRET: hunter22", "hunter22"),
    ("apikey=hunter22", "hunter22"),
    ("access_key=hunter22", "hunter22"),
    ('"private_key": "hunter22 more"', "hunter22"),
    ("client_secret=hunter22", "hunter22"),
    ("Authorization: Bearer hunter22xyz", "hunter22xyz"),
    ("authorization=hunter22", "hunter22"),
    ("bearer: hunter22", "hunter22"),
    ("DEEPSEEK_KEY=hunter22", "hunter22"),
    ("deepseek-key: hunter22", "hunter22"),
    ('{"access_token": "hunter22 with space"}', "hunter22"),
])
def test_assignment_forms_are_masked(text: str, leaked: str) -> None:
    out = mask_text(text)
    assert leaked not in out, out
    assert MASK in out


def test_long_input_is_masked_in_linear_time() -> None:
    import time

    t0 = time.time()
    mask_text("x" * 200_000 + " " + "a-b_" * 50_000)
    assert time.time() - t0 < 2.0


def test_json_stays_valid_after_masking() -> None:
    import json

    out = mask_text('{"password": "a b c", "name": "x", "n": 1}')
    assert json.loads(out) == {"password": MASK, "name": "x", "n": 1}


def test_masking_is_idempotent() -> None:
    once = mask_text('password="abc def" token=xyz12345')
    assert mask_text(once) == once


def test_known_values_are_masked_longest_first() -> None:
    out = mask_text("x SECRETVALUE99-long y", {"SECRETVALUE99", "SECRETVALUE99-long"})
    assert out == f"x {MASK} y"


def test_prose_and_field_names_are_kept() -> None:
    assert mask_text("token budget 1500, keywords: bench") == "token budget 1500, keywords: bench"
    assert mask({"keywords": "a", "n": 1}) == {"keywords": "a", "n": 1}


def test_env_secrets_by_name_and_length() -> None:
    env = {"API_KEY": "longvalue123", "SHORT_TOKEN": "x", "HOME": "/home/u", "PW_SECRET": "another-long"}
    assert env_secrets(env) == {"longvalue123", "another-long"}


def test_mask_walks_containers() -> None:
    out = mask({"a": ["Bearer abcdefgh12345", {"b": "sk-ABCDEFGH1234"}]})
    assert "abcdefgh12345" not in str(out) and "ABCDEFGH1234" not in str(out)
