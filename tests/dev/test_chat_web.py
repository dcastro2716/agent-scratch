"""El chat debe enviar la decisión elegida y controlar una caída del agente, sin llamar a Azure."""

import asyncio
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest


@pytest.fixture
def web(monkeypatch):
    messages = []
    response = {"payload": {"value": "approve"}}
    session = {"session_id": "00000000-0000-0000-0000-000000000001"}

    class Message:
        def __init__(self, content=""):
            self.content = content

        async def send(self):
            messages.append(self)
            return self

        async def update(self):
            pass

    class AskActionMessage:
        def __init__(self, **kwargs):
            pass

        async def send(self):
            return response

    fake = SimpleNamespace(
        on_chat_start=lambda fn: fn,
        on_message=lambda fn: fn,
        user_session=SimpleNamespace(get=session.get, set=session.__setitem__),
        Message=Message,
        AskActionMessage=AskActionMessage,
        Action=lambda **kwargs: kwargs,
    )
    monkeypatch.setitem(sys.modules, "chainlit", fake)
    path = Path(__file__).resolve().parents[2] / "dev" / "chat_web.py"
    spec = importlib.util.spec_from_file_location("chat_web_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, response, messages


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_the_clicked_decision_is_sent_to_the_agent(web, monkeypatch, decision):
    module, choice, messages = web
    choice["payload"]["value"] = decision
    sent = []

    def handler(request):
        sent.append((request.url.path, json.loads(request.content)))
        return httpx.Response(200, json={"answer": "Solicitud registrada", "tools": [], "citations": []})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(module.httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(handler)))
    asyncio.run(module.handle_approval({"id": "call-1", "name": "request_fee_refund", "arguments": {"fee_id": "FEE-4002"}}))

    assert sent == [("/chat/actions", {
        "session_id": "00000000-0000-0000-0000-000000000001", "action_id": "call-1", "decision": decision,
    })]
    assert messages[-1].content == "Solicitud registrada"


def test_an_invalid_action_does_not_silently_reject(web, monkeypatch):
    module, choice, messages = web
    choice.clear()
    choice["payload"] = {"value": "unexpected"}

    def forbidden(**kwargs):
        raise AssertionError("Una decisión inválida no debe llamar al agente")

    monkeypatch.setattr(module.httpx, "AsyncClient", forbidden)
    asyncio.run(module.handle_approval({"id": "call-1", "name": "request_fee_refund", "arguments": {}}))
    assert "sigue pendiente" in messages[-1].content


def test_connection_failure_is_explained_to_the_user(web, monkeypatch):
    module, _, messages = web

    def unavailable(request):
        raise httpx.ConnectError("not listening", request=request)

    real_client = httpx.AsyncClient
    monkeypatch.setattr(module.httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(unavailable)))
    asyncio.run(module.on_message(SimpleNamespace(content="Hola")))
    assert "No se pudo conectar" in messages[-1].content


@pytest.mark.parametrize("status,error", [(429, "rate_limit"), (502, "upstream")])
def test_guardrail_rate_limit_shows_a_clear_message(web, monkeypatch, status, error):
    module, _, messages = web
    real_client = httpx.AsyncClient
    transport = httpx.MockTransport(lambda request: httpx.Response(
        status, json={"error": error, "detail": "decision-1 respondió 429"},
    ))
    monkeypatch.setattr(module.httpx, "AsyncClient", lambda **kwargs: real_client(transport=transport))
    asyncio.run(module.on_message(SimpleNamespace(content="¿Cuándo se devuelve una comisión?")))
    assert "temporalmente ocupado" in messages[-1].content
    assert "revisa su estado" in messages[-1].content
    assert "Error 502" not in messages[-1].content
