"""AI gateway (Phase 4 step 1, D-09/D-10). No network: Cloudflare is replaced by a mock transport."""

import json

import httpx
import pytest

from c2c_api.ai.gateway import (
    AIDailyLimitReached,
    ClientDataNotAllowed,
    Gateway,
    MemoryUsageCounter,
    build_provider,
)
from c2c_api.ai.providers import (
    SIMULATED_LABEL,
    FakeProvider,
    Message,
    OpenAICompatibleProvider,
    ProviderError,
    ProviderLimitReached,
    ProviderUnavailable,
)
from c2c_api.core.config import Settings

MSGS = [Message("system", "You are a test."), Message("user", "Say hello")]


def cloudflare_like(handler) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        name="cloudflare",
        base_url="https://api.cloudflare.test/ai/v1",
        api_key="test-key",
        allowed_for_client_data=True,
        transport=httpx.MockTransport(handler),
    )


def ok_answer(text: str, neurons: float = 5.0) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "model": "@cf/openai/gpt-oss-20b",
            "choices": [{"message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 3, "neurons": neurons},
        },
    )


def gateway(provider, limit: float = 0) -> Gateway:
    return Gateway(
        provider=provider,
        model_large="big-model",
        model_small="small-model",
        daily_unit_limit=limit,
        counter=MemoryUsageCounter(),
    )


async def test_fake_provider_is_labelled_simulated() -> None:
    result = await gateway(FakeProvider()).complete(MSGS, purpose="test")
    assert result.simulated is True
    assert result.text == SIMULATED_LABEL
    assert result.units == 0


async def test_fake_provider_scripted_json() -> None:
    fake = FakeProvider(responder=lambda msgs, schema: json.dumps({"ok": True}))
    result = await gateway(fake).complete(MSGS, purpose="test", json_schema={"type": "object"})
    assert result.json() == {"ok": True}
    assert fake.calls[0]["json_schema"] == {"type": "object"}


async def test_cloudflare_request_shape_and_usage() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["Authorization"]
        seen["body"] = json.loads(request.content)
        return ok_answer("hello", neurons=7.5)

    gw = gateway(cloudflare_like(handler))
    schema = {"type": "object", "properties": {"a": {"type": "string"}}}
    result = await gw.complete(MSGS, purpose="test", tier="large", max_tokens=50, json_schema=schema)

    assert seen["url"] == "https://api.cloudflare.test/ai/v1/chat/completions"
    assert seen["auth"] == "Bearer test-key"
    assert seen["body"]["model"] == "big-model"
    assert seen["body"]["max_tokens"] == 50
    assert seen["body"]["messages"][1] == {"role": "user", "content": "Say hello"}
    assert seen["body"]["response_format"]["json_schema"]["schema"] == schema
    assert (result.text, result.input_tokens, result.output_tokens, result.units) == ("hello", 12, 3, 7.5)
    assert result.simulated is False
    assert await gw.counter.used_today() == 7.5


async def test_small_tier_is_default() -> None:
    models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        models.append(json.loads(request.content)["model"])
        return ok_answer("x")

    await gateway(cloudflare_like(handler)).complete(MSGS, purpose="test")
    assert models == ["small-model"]


@pytest.mark.parametrize(
    ("status", "error", "retryable"),
    [(429, ProviderLimitReached, True), (503, ProviderUnavailable, True), (400, ProviderError, False)],
)
async def test_http_errors_are_classified_without_echoing_the_body(status, error, retryable) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"errors": [{"message": "SECRET PROMPT TEXT"}]})

    with pytest.raises(error) as caught:
        await gateway(cloudflare_like(handler)).complete(MSGS, purpose="test")
    assert caught.value.retryable is retryable
    assert caught.value.status == status
    assert "SECRET PROMPT TEXT" not in str(caught.value)


async def test_timeout_is_retryable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(ProviderUnavailable):
        await gateway(cloudflare_like(handler)).complete(MSGS, purpose="test")


async def test_unreadable_answer_is_retryable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"unexpected": True})

    with pytest.raises(ProviderUnavailable):
        await gateway(cloudflare_like(handler)).complete(MSGS, purpose="test")


async def test_daily_cap_stops_calls_before_the_provider() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return ok_answer("x", neurons=6)

    gw = gateway(cloudflare_like(handler), limit=10)
    await gw.complete(MSGS, purpose="test")
    await gw.complete(MSGS, purpose="test")  # 6 used < 10: allowed, now 12
    with pytest.raises(AIDailyLimitReached):
        await gw.complete(MSGS, purpose="test")
    assert calls == 2


async def test_client_data_refused_for_provider_not_cleared() -> None:
    trial = FakeProvider(name="trial", allowed_for_client_data=False)
    gw = gateway(trial)
    with pytest.raises(ClientDataNotAllowed):
        await gw.complete(MSGS, purpose="test")  # client_data defaults to True: safe by default
    assert trial.calls == []
    result = await gw.complete(MSGS, purpose="test", client_data=False)
    assert result.simulated


def test_build_provider_from_settings() -> None:
    assert isinstance(build_provider(Settings(ai_provider="fake")), FakeProvider)
    with pytest.raises(RuntimeError, match="CLOUDFLARE_ACCOUNT_ID"):
        build_provider(Settings(ai_provider="cloudflare", cloudflare_account_id=None, cloudflare_ai_token=None))
    provider = build_provider(
        Settings(ai_provider="cloudflare", cloudflare_account_id="abc123", cloudflare_ai_token="t")
    )
    assert isinstance(provider, OpenAICompatibleProvider)
    assert provider.allowed_for_client_data is True
    assert provider._extra_body == {"reasoning_effort": "low"}  # less hidden thinking, fewer neurons
    high = build_provider(
        Settings(
            ai_provider="cloudflare", cloudflare_account_id="abc", cloudflare_ai_token="t", ai_reasoning_effort="high"
        )
    )
    assert isinstance(high, OpenAICompatibleProvider) and high._extra_body == {"reasoning_effort": "high"}


# ---------- free backups for testing (D-09) ----------
def limited(name: str = "cloudflare") -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        name=name,
        base_url="https://api.limited.test/v1",
        api_key="test-key",
        allowed_for_client_data=name == "cloudflare",
        transport=httpx.MockTransport(lambda request: httpx.Response(429)),
    )


def with_backups(primary, *backups, limit: float = 0, used: float = 0) -> Gateway:  # type: ignore[no-untyped-def]
    from c2c_api.ai.gateway import Backup, _today

    counter = MemoryUsageCounter()
    if used:
        counter.totals[_today()] = used
    return Gateway(
        provider=primary,
        model_large="cf-big",
        model_small="cf-small",
        daily_unit_limit=limit,
        counter=counter,
        backups=[Backup(b, f"{b.name}-big", f"{b.name}-small") for b in backups],
    )


def backup(name: str) -> FakeProvider:
    return FakeProvider(name=name, allowed_for_client_data=False, responder=lambda m, s: f"answer from {name}")


async def test_backups_answer_in_order_when_the_allowance_is_used_up() -> None:
    nvidia, groq = backup("nvidia"), backup("groq")
    gw = with_backups(limited(), limited("cerebras"), nvidia, groq)
    result = await gw.complete(MSGS, purpose="test", tier="large", client_data=False)
    assert (result.provider, result.text, result.model) == ("nvidia", "answer from nvidia", "nvidia-big")
    assert groq.calls == []


async def test_backups_never_see_client_data() -> None:
    nvidia = backup("nvidia")
    with pytest.raises(ProviderLimitReached):
        await with_backups(limited(), nvidia).complete(MSGS, purpose="test")  # client_data defaults to True
    with pytest.raises(AIDailyLimitReached):
        await with_backups(FakeProvider(), nvidia, limit=10, used=50).complete(MSGS, purpose="test")
    assert nvidia.calls == []
    with pytest.raises(ClientDataNotAllowed):
        await with_backups(backup("nvidia")).complete(MSGS, purpose="test")


async def test_our_daily_stop_skips_only_the_main_provider() -> None:
    main, nvidia = FakeProvider(), backup("nvidia")
    gw = with_backups(main, nvidia, limit=10, used=50)
    assert (await gw.complete(MSGS, purpose="test", client_data=False)).provider == "nvidia"
    assert main.calls == []
    with pytest.raises(AIDailyLimitReached):
        await with_backups(main, limited("groq"), limit=10, used=50).complete(MSGS, purpose="t", client_data=False)


async def test_a_failure_goes_to_the_backup_but_never_with_client_data() -> None:
    for status in (500, 400):
        nvidia = backup("nvidia")
        gw = with_backups(cloudflare_like(lambda request, s=status: httpx.Response(s)), nvidia)
        assert (await gw.complete(MSGS, purpose="test", client_data=False)).provider == "nvidia"
        nvidia.calls.clear()
        with pytest.raises(ProviderError) as caught:
            await gw.complete(MSGS, purpose="test")
        assert nvidia.calls == [] and caught.value.provider == "cloudflare" and caught.value.model == "cf-small"


async def test_a_failure_is_not_reported_as_a_used_up_allowance() -> None:
    broken = cloudflare_like(lambda request: httpx.Response(500))
    with pytest.raises(ProviderUnavailable):
        await with_backups(broken, limited("nvidia")).complete(MSGS, purpose="test", client_data=False)


async def test_a_provider_with_an_unusable_answer_is_asked_last() -> None:
    main, nvidia = FakeProvider(name="cloudflare"), backup("nvidia")
    gw = with_backups(main, nvidia)
    skip = {"cloudflare"}
    assert (await gw.complete(MSGS, purpose="t", client_data=False, skip=skip)).provider == "nvidia"
    assert main.calls == []
    # A real client has no other provider: the same one is asked again.
    assert (await gw.complete(MSGS, purpose="t", skip=skip)).provider == "cloudflare"
    # The backup cannot answer: the main one gets another try.
    gw = with_backups(main, limited("nvidia"))
    assert (await gw.complete(MSGS, purpose="t", client_data=False, skip=skip)).provider == "cloudflare"


def test_backups_built_only_from_keys_and_never_for_client_data() -> None:
    from c2c_api.ai.gateway import build_backups

    assert build_backups(Settings(nvidia_api_key=None, cerebras_api_key=None, groq_api_key=None)) == []
    built = build_backups(Settings(nvidia_api_key="n", cerebras_api_key=None, groq_api_key="g"))
    assert [(b.provider.name, b.provider.allowed_for_client_data) for b in built] == [
        ("nvidia", False),
        ("groq", False),
    ]
    assert built[0].model_large == "nvidia/nemotron-3.5-super-vl-120b-a12b"
    assert built[1].model_small == "openai/gpt-oss-20b"


async def test_nvidia_backup_asks_for_no_thinking_and_others_send_nothing_extra() -> None:
    """Nemotron's thinking counted against max_tokens and left empty answers (2026-12-22)."""
    from c2c_api.ai.gateway import build_backups

    bodies: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return ok_answer("hi")

    built = build_backups(Settings(nvidia_api_key="n", cerebras_api_key=None, groq_api_key="g"))
    for b in built:
        b.provider._client._transport = httpx.MockTransport(handler)  # type: ignore[attr-defined]
        await b.provider.complete(MSGS, model="m", max_tokens=10)
    assert bodies[0]["chat_template_kwargs"] == {"enable_thinking": False}  # nvidia
    assert "chat_template_kwargs" not in bodies[1]  # groq
