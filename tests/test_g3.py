import pytest
from agent import redact_secrets

@pytest.mark.parametrize(
    "text, expected_names", [
        ("Nothing to see here, just a normal string.", []),
        ("id AKIAIOSFODNN7EXAMPLE", ["aws_access_key"]),
    ])

def test_detects_the_right_secrets(text, expected_names):
    cleaned, names = redact_secrets(text)
    assert set(names) == set(expected_names)

