from singularity_mcp.redact import MASK, env_secrets, mask, mask_text


def test_patterns_are_masked() -> None:
    text = "auth Bearer abcdefgh12345 and sk-ABCDEFGH1234 and token=hunter22 and ghp_" + "a" * 24
    out = mask_text(text)
    for leaked in ("abcdefgh12345", "sk-ABCDEFGH1234", "hunter22", "a" * 24):
        assert leaked not in out
    assert MASK in out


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
