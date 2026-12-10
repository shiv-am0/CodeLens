"""Synchronous streaming adapters. Closing the iterator releases its HTTP connection."""

import json
import os
import time
from collections.abc import Generator, Iterator
from dataclasses import dataclass
from http.client import HTTPException
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import BaseHandler, HTTPRedirectHandler, ProxyHandler, Request, build_opener

from .domain import GenerationError, Message, PolicyError
from .settings import Settings


@dataclass
class Event:
    text: str = ""
    usage: dict[str, Any] | None = None
    done: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.text, str) or (self.usage is not None and not isinstance(self.usage, dict)):
            raise GenerationError("Malformed provider text or usage event.")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any) -> None:
        return None


def frames(url: str, body: dict[str, Any], headers: dict[str, str], local: bool) -> Iterator[str]:
    """POST `body` as JSON and yield the response's stripped text lines.

    Redirects are refused. `local` bypasses any configured proxy so loopback
    traffic stays on the machine. Each line, the total size and the total
    duration are bounded.
    """
    request = Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
    handlers: list[BaseHandler] = [NoRedirect()]
    if local:
        handlers.append(ProxyHandler({}))
    try:
        with build_opener(*handlers).open(request, timeout=60) as response:
            deadline = time.monotonic() + 600
            total = 0
            while line := response.readline(1024 * 1024 + 1):
                total += len(line)
                if len(line) > 1024 * 1024 or total > 16 * 1024 * 1024 or time.monotonic() > deadline:
                    raise GenerationError("Provider stream exceeded its time or byte budget.")
                yield line.decode("utf-8").strip()
    except HTTPError as exc:
        advice = {
            401: "Check your API credential.",
            403: "Check model access.",
            404: "Check the configured model and endpoint.",
            429: "Retry after the provider rate limit.",
        }
        message = f"Provider HTTP {exc.code}. " + advice.get(
            exc.code, "Check model options or provider status."
        )
        # A rejected credential, model or endpoint fails every request the same way, so it is a
        # policy error: `analyze --all` stops at once instead of repeating it for each section.
        # Rate limits and server errors may pass, so they stay per-section failures.
        if exc.code in {401, 403, 404}:
            raise PolicyError(message) from None
        raise GenerationError(message) from None
    except (URLError, OSError, UnicodeError, HTTPException) as exc:
        raise GenerationError("Provider connection failed or the stream was interrupted.") from exc


def ended_early(provider: str, reason: object, limit: int) -> GenerationError:
    """Explain a finish reason other than "stop". The reason is provider data, so it is never echoed."""
    if reason == "length":
        return GenerationError(
            f"{provider} reached the output limit of {limit} tokens before finishing. "
            "Rerun codelens setup with a higher --output-tokens; reasoning models spend part of it thinking."
        )
    if reason == "content_filter":
        return GenerationError(f"{provider}'s content filter stopped the response.")
    return GenerationError(f"{provider} stopped before completing the response.")


def openai(settings: Settings, messages: list[Message]) -> Iterator[Event]:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise PolicyError("OpenAI generation requires OPENAI_API_KEY in the environment.")
    body = dict(
        model=settings.model,
        messages=messages,
        stream=True,
        max_completion_tokens=settings.output_tokens,
        stream_options={"include_usage": True},
    )
    stopped = finished = False
    # A finish_reason other than "stop" fails the attempt, but only after the stream ends:
    # OpenAI sends the usage chunk last, and a cut-off attempt is still billed.
    early: object = None
    for line in frames(
        settings.endpoint + "/v1/chat/completions", body, {"Authorization": "Bearer " + key}, False
    ):
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            finished = True
            break
        packet = json.loads(data)
        if "error" in packet:
            raise GenerationError("OpenAI reported a streaming error.")
        for choice in packet["choices"]:
            reason = choice.get("finish_reason")
            if reason and reason != "stop":
                early = reason
            stopped |= reason == "stop"
            if text := choice["delta"].get("content"):
                yield Event(text=text)
        if packet.get("usage"):
            yield Event(usage=packet["usage"])
    if early:
        raise ended_early("OpenAI", early, settings.output_tokens)
    if not (finished and stopped):
        raise GenerationError("Incomplete OpenAI stream.")
    yield Event(done=True)


def ollama(settings: Settings, messages: list[Message]) -> Iterator[Event]:
    body = dict(
        model=settings.model, messages=messages, stream=True, options={"num_predict": settings.output_tokens}
    )
    for line in frames(settings.endpoint + "/api/chat", body, {}, True):
        if not line:
            continue
        packet = json.loads(line)
        if "error" in packet:
            raise GenerationError("Ollama reported an error. Check the runtime and installed model.")
        if text := packet.get("message", {}).get("content"):
            yield Event(text=text)
        if packet.get("done"):
            usage = {k: packet[k] for k in ("prompt_eval_count", "eval_count") if k in packet} or None
            reason = packet.get("done_reason")
            if reason not in (None, "stop"):
                yield Event(usage=usage)  # Record what the cut-off attempt used before failing.
                raise ended_early("Ollama", reason, settings.output_tokens)
            yield Event(usage=usage, done=True)
            return
    raise GenerationError("Incomplete Ollama stream.")


def stream(settings: Settings, messages: list[Message]) -> Generator[Event]:
    """Yield normalized events. Malformed provider data becomes GenerationError."""
    adapter = {"openai": openai, "ollama": ollama}[settings.provider]
    try:
        yield from adapter(settings, messages)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise GenerationError("Malformed provider stream.") from exc
