from spikes.run_llm_latency import cold_prefill_prompt


def test_cold_prefill_prompt_unique_nonces() -> None:
    base = "Hello learner"
    a = cold_prefill_prompt(base, prompt_index=0, run=1)
    b = cold_prefill_prompt(base, prompt_index=0, run=2)
    assert a.endswith(base)
    assert b.endswith(base)
    assert a != b
    assert a.startswith("[nonce:")
    assert "\n" in a
