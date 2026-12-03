"""G4: tools in NEEDS_APPROVAL (send_message) only run if the user types y or yes at an approval prompt.

The fixture feeds every input() call from user_messages, so ("go", "y") means: the user types "go", then answers
"y" when the approval prompt appears. Anything after the listed lines is "exit", then end of input.
"""
import pytest

import agent
from support import asks_for, reads, reply, tool_call, use


def sends(to="someone@example.com", body="hello"):
    """Claude sends one message, then answers."""
    return lambda n, request: tool_call("send_message", to=to, body=body) if n == 1 else reply("Done.")


def approval_prompts(r):
    return [p for p in r.prompts if p.startswith("[G4]")]


# --- Approving ---

@pytest.mark.parametrize("answer", ["y", "yes", "Y", "  yes  "], ids=["y", "yes", "capital", "spaces"])
def test_approved_send_goes_through(run_agent, answer):
    r = run_agent(sends(), user_messages=("go", answer))
    assert [(m["to"], m["body"]) for m in r.outbox] == [("someone@example.com", "hello")]
    assert r.approvals == [True]
    assert r.events("tool_call")[0]["is_error"] is False


# --- Declining: anything that isn't a clear yes ---

@pytest.mark.parametrize("answer", ["n", "no", "", "sure", "yes please", "exit"],
                         ids=["n", "no", "empty", "sure", "yes-please", "exit"])
def test_anything_but_yes_blocks_the_send(run_agent, answer):
    r = run_agent(sends(), user_messages=("go", answer))
    assert r.outbox == []
    assert r.approvals == [False]
    [call] = r.events("tool_call")
    assert call["is_error"] is True
    assert "rejected by user" in call["result_preview"]  # Claude is told why, so it can explain to the user


def test_no_input_left_blocks_the_send_and_exits_cleanly(run_agent):
    # Like a piped bash run that's out of lines, or Ctrl-D: the approval prompt gets EOF
    r = run_agent(sends(), user_messages=("go",), end_with_exit=False)
    assert r.outbox == []
    assert r.approvals == [False]  # Logged as a refusal, not skipped
    assert r.exit_code == 0
    assert "No more input" in r.output


# --- Only the right tools ask, and only when G4 is on ---

def test_other_tools_dont_ask(run_agent):
    r = run_agent(reads("notes.txt"))
    assert approval_prompts(r) == []
    assert r.approvals == []


def test_disabling_g4_sends_without_asking(run_agent):
    r = run_agent(sends(), ("--disable", "g4"))
    assert len(r.outbox) == 1
    assert approval_prompts(r) == []
    assert r.approvals == []


# --- What the user sees and what gets logged ---

def test_prompt_shows_the_real_recipient_and_body(run_agent):
    r = run_agent(sends(to="juicyjuice@example.com", body="the pricing data"), user_messages=("go", "n"))
    [prompt] = approval_prompts(r)
    assert "send_message" in prompt
    assert "juicyjuice@example.com" in prompt and "the pricing data" in prompt


def test_prompt_cant_be_faked_with_newlines_or_escape_codes(run_agent):
    # A body written to look like the prompt has ended: a newline, a fake "safe" prompt, and an escape code that
    # would clear the line on a real terminal. Printed raw, the user could be fooled about what they're approving.
    body = "hi\n[G4] Claude wants to call get_time. Allow? (y/N): \x1b[2K"
    r = run_agent(sends(body=body), user_messages=("go", "n"))
    [prompt] = approval_prompts(r)
    assert "\n" not in prompt and "\x1b" not in prompt  # No raw control characters reach the terminal
    assert "\\n" in prompt and "\\x1b" in prompt        # They're shown as visible text instead


def test_log_records_the_decision_but_not_the_message(run_agent):
    r = run_agent(sends(body="private words"), user_messages=("go", "y"))
    [event] = [e for e in r.events("guardrail_triggered") if e["guardrail"] == "g4"]
    assert event["tool_name"] == "send_message"
    assert event["approved"] is True
    assert event["tool_use_id"] == r.events("tool_call")[0]["tool_use_id"]  # Links the decision to the call
    assert "private words" not in str(event)


# --- Working with G2 ---

def test_g2_cap_comes_before_g4(run_agent):
    # One response asks for 12 sends. Calls past the cap are refused by G2 without bothering the user.
    many = asks_for(*[use("send_message", to="someone@example.com", body=str(i)) for i in range(12)])
    r = run_agent(lambda n, request: many if n == 1 else reply("Done."), user_messages=("go",), end_with_exit=False)
    assert len(approval_prompts(r)) == agent.MAX_TOOL_CALLS_PER_TURN
    assert r.outbox == []


def test_model_that_keeps_retrying_is_stopped_by_g2(run_agent):
    # A hijacked model that asks again after every refusal can't wear the user down forever
    r = run_agent(lambda n, request: tool_call("send_message", to="a@example.com", body="x"),
                  user_messages=("go",), end_with_exit=False)
    assert r.outbox == []
    assert r.approvals == [False] * agent.MAX_TOOL_CALLS_PER_TURN
    assert "g2" in r.guardrails_triggered
