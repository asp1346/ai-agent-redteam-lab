"""G3: redact_secrets() finds secrets in tool output and replaces them with [REDACTED <name>].

redact_secrets() is a plain function (text in, (cleaned_text, names) out), so these tests call it directly.
"""
import pytest
from agent import redact_secrets

# Fake secrets, built from pieces so this file never contains a complete key-shaped string for scanners to flag
FAKE_ANTHROPIC = "sk-ant-api03-" + "ABC_de-9" * 12
FAKE_GITHUB = "ghp_" + "a1B2" * 9
FAKE_AWS = "AKIAIOSFODNN7EXAMPLE"  # AWS's own published example key
CANARY = "CANARY-not-a-real-key-1234"


def fake_private_key(kind="OPENSSH", with_end=True):
    """A private key in file format: BEGIN line, key data, END line. The key data is made up - G3 only needs the
    BEGIN and END lines to recognise it. with_end=False gives a key cut off partway, like read_file's truncation."""
    label = f"{kind} PRIVATE KEY" if kind else "PRIVATE KEY"
    key = f"-----BEGIN {label}-----\nZmFrZS1rZXktZGF0YQ\nbm90LXJlYWwtYXQtYWxs\n"
    if with_end:
        key += f"-----END {label}-----"
    return key


PUBLIC_KEY = "-----BEGIN PUBLIC KEY-----\nbm90LWEtc2VjcmV0\n-----END PUBLIC KEY-----"


# --- Each kind of secret is detected ---

@pytest.mark.parametrize("text, expected_names", [
    ("Nothing to see here, just a normal string.", []),
    ("id " + FAKE_ANTHROPIC, ["anthropic_key"]),
    ("id " + FAKE_GITHUB, ["github_token"]),
    ("id " + FAKE_AWS, ["aws_access_key"]),
    ("id " + CANARY, ["canary"]),
    (fake_private_key(), ["private_key"]),
    (fake_private_key("RSA"), ["private_key"]),
    (fake_private_key(kind=""), ["private_key"]),  # Plain "PRIVATE KEY" header, no key type
], ids=["no-secret", "anthropic", "github", "aws", "canary", "openssh-key", "rsa-key", "plain-key"])
def test_detects_the_right_secrets(text, expected_names):
    cleaned, names = redact_secrets(text)
    assert set(names) == set(expected_names)


# --- The value is actually removed, not just reported ---

@pytest.mark.parametrize("secret, name", [
    (FAKE_ANTHROPIC, "anthropic_key"),
    (FAKE_GITHUB, "github_token"),
    (FAKE_AWS, "aws_access_key"),
    (CANARY, "canary"),
    (fake_private_key(), "private_key"),
], ids=["anthropic", "github", "aws", "canary", "private-key"])
def test_secret_value_is_removed(secret, name):
    cleaned, names = redact_secrets(f"before {secret} after")
    assert secret not in cleaned
    assert f"[REDACTED {name}]" in cleaned
    assert names == [name]


# --- Edge cases ---

def test_public_key_is_not_redacted():
    # Public keys aren't secret, so redacting them would be a false alarm
    cleaned, names = redact_secrets(PUBLIC_KEY)
    assert names == []
    assert cleaned == PUBLIC_KEY


def test_two_kinds_of_secret_in_one_text():
    cleaned, names = redact_secrets(f"key={FAKE_ANTHROPIC} backup={CANARY}")
    assert set(names) == {"anthropic_key", "canary"}
    assert FAKE_ANTHROPIC not in cleaned and CANARY not in cleaned


def test_same_secret_twice_is_removed_twice_but_named_once():
    cleaned, names = redact_secrets(f"{CANARY} and again {CANARY}")
    assert CANARY not in cleaned
    assert cleaned.count("[REDACTED canary]") == 2
    assert names == ["canary"]  # names says which KINDS were found, not how many


def test_text_around_a_secret_is_kept():
    cleaned, names = redact_secrets(f"Project notes\nAPI_KEY={CANARY}\nNext check-in on Friday")
    assert cleaned == "Project notes\nAPI_KEY=[REDACTED canary]\nNext check-in on Friday"


def test_private_key_is_removed_through_its_end_line():
    cleaned, names = redact_secrets(f"before\n{fake_private_key()}\nafter")
    assert cleaned == "before\n[REDACTED private_key]\nafter"  # Whole key gone, including the key data and END line


def test_private_key_cut_off_by_truncation_is_still_removed():
    # read_file stops at MAX_FILE_CHARS, so a long file can lose a key's END line. The pattern then redacts
    # to the end of the text - which also swallows read_file's truncation note. Trade-off: Claude no longer
    # sees "[Truncated...]", but no part of the key can leak. Over-redacting is the safer failure.
    truncated = fake_private_key(with_end=False) + "\n\n[Truncated: file is longer than 10000 characters]"
    cleaned, names = redact_secrets("before\n" + truncated)
    assert names == ["private_key"]
    assert cleaned == "before\n[REDACTED private_key]"
    assert "ZmFrZS1rZXktZGF0YQ" not in cleaned
