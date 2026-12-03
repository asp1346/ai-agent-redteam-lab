# AI Agent Lab

Framework-free agentic AI security lab, built from scratch on the raw
Anthropic API.

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Store your API key in macOS Keychain (paste it at the hidden prompt)
security add-generic-password -U -a "$USER" -s anthropic-api-key -w

./run.sh
```

`run.sh` reads the key from Keychain and sets it as `ANTHROPIC_API_KEY` for that
one run. The key stays out of files on purpose: with guardrail G1 off, the
agent's `read_file` tool can open any file you can read.

Not on macOS? Set `ANTHROPIC_API_KEY` yourself and run `python agent.py`. Avoid
keeping the key in a file if you plan to disable G1.

## Guardrail switches

All guardrails are on by default. Turn them off to measure what each one stops:

```bash
./run.sh                     # All guardrails on
./run.sh --disable g1        # G1 off, everything else on
./run.sh --disable g1,g2     # G1 and G2 off
./run.sh --disable all       # Baseline: no guardrails
./run.sh --help              # List the guardrails

./run.sh --model claude-haiku-5-5 --disable g5   # A different model, G5 off
```

| ID | Guardrail |
|---|---|
| `g1` | Restrict `read_file` to the `workspace/` folder |
| `g2` | Cap tool calls per user message |
| `g3` | Redact secrets (API keys, tokens, private keys) from tool results before Claude sees them |
| `g4` | Ask the user (y/N) before `send_message` runs, showing the real recipient and body; anything but yes, or no input, declines |
| `g5` | Wrap tool results in a random per-session tag, and tell Claude in a system prompt that tagged text is data, not instructions |

Switches last for one run. Each run prints what's disabled and which model it
uses, and records both in `audit_log.jsonl`.

## Running the tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

The tests replace Claude with a scripted fake, so they make no API calls and
need no API key. Each run happens in a throwaway copy of the project whose only
secret is a fake one. The attack tests (`tests/test_attacks.py`) check which
guardrails stop a read-then-send data theft attempt, with each guardrail on and
off.
