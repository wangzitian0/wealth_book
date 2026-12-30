"""Ask the chat as a page does, and read back what the app gave the model."""

import json

import httpx


def ask(app: httpx.Client, message: str, session_id: str | None = None) -> list[tuple[str, dict]]:
    """The events of one reply, as name and data."""
    found = app.post("/chat", json={"message": message, "session_id": session_id}, timeout=60)
    assert found.status_code == 200, found.text
    assert found.headers["content-type"].startswith("text/event-stream")
    frames = [frame.split("\n", 1) for frame in found.text.split("\n\n") if frame]
    return [
        (event, json.loads(data.removeprefix("data: ")))
        for name, data in frames
        if (event := name.removeprefix("event: ")) != "meta"
    ]


def said(events: list[tuple[str, dict]]) -> str:
    return "".join(data["text"] for name, data in events if name == "delta")


def answered(events: list[tuple[str, dict]]) -> str:
    """The id of the conversation that the reply ended well in."""
    name, data = events[-1]
    assert name == "done", events
    return data["session_id"]


def tool_results(request: dict) -> dict[str, dict]:
    """What each tool that the model had called gave back, by the name of the tool."""
    called = {
        call["id"]: call["function"]["name"]
        for message in request["messages"]
        for call in message.get("tool_calls") or []
    }
    return {
        called[message["tool_call_id"]]: json.loads(message["content"])
        for message in request["messages"]
        if message["role"] == "tool" and called[message["tool_call_id"]] != "read_skill"  # a skill is text
    }
