"""Chat web con Chainlit conectado al agente (POST /chat/stream + POST /chat/actions).

Levanta el agente en otra terminal:
    uv run uvicorn agent.infrastructure.bootstrap:create_app --factory --port 8000

Luego este chat:
    uv run chainlit run dev/chat_web.py --port 8080

AGENT_URL cambia la dirección del agente (por defecto http://127.0.0.1:8000).
"""

import json
import os

import chainlit as cl
import httpx

AGENT_URL = os.environ.get("CHAT_WEB_URL", "http://127.0.0.1:8000").rstrip("/")
TIMEOUT = 120.0

TOOL_STATUS_LABEL = {
    "ok": "Resultado",
    "error": "Error",
    "pending_approval": "Pendiente de aprobación",
    "rejected": "Rechazada por el asesor",
}


@cl.on_chat_start
async def on_start():
    cl.user_session.set("session_id", None)


@cl.on_message
async def on_message(message: cl.Message):
    session_id = cl.user_session.get("session_id")
    body = {"message": message.content}
    if session_id:
        body["session_id"] = session_id

    reply_msg = cl.Message(content="")
    await reply_msg.send()

    intent = None
    citations = []
    pending_action = None
    blocked = None

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        async with client.stream("POST", f"{AGENT_URL}/chat/stream", json=body) as response:
            if response.status_code != 200:
                raw = await response.aread()
                reply_msg.content = f"Error {response.status_code}: {raw.decode()}"
                await reply_msg.update()
                return

            event_name = ""
            async for line in response.aiter_lines():
                if line.startswith("event: "):
                    event_name = line.removeprefix("event: ")
                elif line.startswith("data: "):
                    data = json.loads(line.removeprefix("data: "))

                    if event_name == "start":
                        new_sid = data.get("session_id")
                        if new_sid:
                            cl.user_session.set("session_id", new_sid)

                    elif event_name == "tool_call":
                        args = ", ".join(f"{k}={v}" for k, v in data["arguments"].items())
                        step = cl.Step(name=data["name"], type="tool")
                        step.input = f"{data['name']}({args})"
                        await step.send()

                    elif event_name == "tool_result":
                        status_label = TOOL_STATUS_LABEL.get(data["status"], data["status"])
                        step = cl.Step(name=f"{data['name']} → {status_label}", type="tool")
                        step.output = data["content"][:500]
                        await step.send()

                    elif event_name == "intent":
                        intent = data.get("intent")

                    elif event_name == "delta":
                        await reply_msg.stream_token(data["text"])

                    elif event_name == "end":
                        citations = data.get("citations", [])
                        pending_action = data.get("pending_action")
                        blocked = data.get("blocked")
                        new_sid = data.get("session_id")
                        if new_sid:
                            cl.user_session.set("session_id", new_sid)

                    elif event_name == "error":
                        error_detail = data.get("detail", "Error desconocido")
                        reply_msg.content += f"\n\n**Error:** {error_detail}"
                        await reply_msg.update()
                        return

    if blocked:
        reply_msg.content += f"\n\n🛡️ *Bloqueado por guardrail de {blocked}*"

    if citations:
        sources_text = "\n\n---\n**Fuentes:**\n"
        for i, cit in enumerate(citations, 1):
            sources_text += f"- [{i}] {cit['source']} · {cit['section']}\n"
        reply_msg.content += sources_text

    await reply_msg.update()

    if pending_action:
        await handle_approval(pending_action)


async def handle_approval(action: dict):
    args = ", ".join(f"{k}={v}" for k, v in action["arguments"].items())
    session_id = cl.user_session.get("session_id")

    res = await cl.AskActionMessage(
        content=f"**Acción pendiente de aprobación del asesor:**\n\n`{action['name']}({args})`\n\n¿Apruebas esta acción?",
        actions=[
            cl.Action(name="approve", payload={"value": "approve"}, label="Aprobar"),
            cl.Action(name="reject", payload={"value": "reject"}, label="Rechazar"),
        ],
        timeout=300,
    ).send()

    if res is None:
        await cl.Message(content="Tiempo agotado. La acción sigue pendiente.").send()
        return

    decision = res.get("value", "reject")
    body = {
        "session_id": session_id,
        "action_id": action["id"],
        "decision": decision,
    }

    decision_label = "aprobada" if decision == "approve" else "rechazada"
    await cl.Message(content=f"Decisión del asesor: **{decision_label}**. Procesando...").send()

    result_msg = cl.Message(content="")
    await result_msg.send()

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        resp = await client.post(f"{AGENT_URL}/chat/actions", json=body)
        if resp.status_code != 200:
            result_msg.content = f"Error {resp.status_code}: {resp.text}"
            await result_msg.update()
            return

        data = resp.json()

    for tool in data.get("tools", []):
        status_label = TOOL_STATUS_LABEL.get(tool["status"], tool["status"])
        step = cl.Step(name=f"{tool['call']['name']} → {status_label}", type="tool")
        step.output = tool["content"][:500]
        await step.send()

    result_msg.content = data.get("answer", "Sin respuesta del agente.")

    citations = data.get("citations", [])
    if citations:
        sources_text = "\n\n---\n**Fuentes:**\n"
        for i, cit in enumerate(citations, 1):
            sources_text += f"- [{i}] {cit['source']} · {cit['section']}\n"
        result_msg.content += sources_text

    await result_msg.update()
