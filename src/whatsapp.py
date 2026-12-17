"""Signed WhatsApp Cloud API webhooks. Keep senders and message bodies out of logs."""
import hmac
import json
import logging
import os
from urllib.parse import urlsplit

import requests
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse

from src import media, ops
from src.clean import clean
from src.match import match

router = APIRouter(prefix="/whatsapp")
logger = logging.getLogger(__name__)
PASTE_TEXT = "Please paste the text of the message."


def enabled():
    return all(os.getenv("WHATSAPP_" + name)
               for name in ("TOKEN", "PHONE_NUMBER_ID", "APP_SECRET", "VERIFY_TOKEN"))


if not enabled():
    logger.warning("WhatsApp bot is off")


def digest(data):
    return hmac.new(os.environ["WHATSAPP_APP_SECRET"].encode(), data, "sha256").hexdigest()


@router.get("/webhook")
async def verify(request: Request):
    if not enabled():
        raise HTTPException(404)
    params = request.query_params
    token = params.get("hub.verify_token", "").encode()
    if (params.get("hub.mode") != "subscribe" or "hub.challenge" not in params
            or not hmac.compare_digest(token, os.environ["WHATSAPP_VERIFY_TOKEN"].encode())):
        raise HTTPException(403)
    return PlainTextResponse(params["hub.challenge"])


@router.post("/webhook")
async def webhook(request: Request, tasks: BackgroundTasks):
    if not enabled():
        raise HTTPException(404)
    body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256", "").encode()
    if not hmac.compare_digest(signature, ("sha256=" + digest(body)).encode()):
        raise HTTPException(403)
    tasks.add_task(process, body, request.app.state.get_engine())
    return Response(status_code=200)


def graph(path):
    version = os.getenv("WHATSAPP_GRAPH_VERSION") or "v21.0"
    return f"https://graph.facebook.com/{version}/{path}"


def headers():
    return {"Authorization": "Bearer " + os.environ["WHATSAPP_TOKEN"]}


def download(media_id):
    response = requests.get(graph(media_id), headers=headers(), timeout=10, allow_redirects=False)
    response.raise_for_status()
    info = response.json()
    url = urlsplit(info["url"])
    # Never forward the bearer token to another host or follow a redirect.
    if (url.scheme != "https"
            or not (url.hostname or "").endswith((".fbsbx.com", ".facebook.com", ".fbcdn.net"))
            or int(info.get("file_size", 0)) > media.MAX_BYTES):
        return ""
    with requests.get(info["url"], headers=headers(), timeout=10, stream=True,
                      allow_redirects=False) as stream:
        stream.raise_for_status()
        data = bytearray()
        for chunk in stream.iter_content(64 * 1024):
            if len(data) + len(chunk) > media.MAX_BYTES:
                return ""
            data.extend(chunk)
    return media.extract(bytes(data), info["mime_type"])


def reply(engine, message):
    kind = message["type"]
    if kind == "text":
        query = message["text"]["body"]
    elif kind in ("image", "audio", "video") and media.enabled():
        try:
            query = download(message[kind]["id"])
        except (HTTPException, requests.RequestException, KeyError, ValueError):
            return PASTE_TEXT
    else:
        return PASTE_TEXT
    if len(query) > 4000 or not any(c.isalnum() for c in clean(query)):
        return PASTE_TEXT
    try:
        result = match(engine, query) if engine is not None else None
    except (requests.RequestException, RuntimeError):
        result = None
    if result is None:
        return "Search is unavailable. Please try again later."
    lines = [result["band"]]
    for row in result["results"][:3]:
        lines.append(f"• {row['verdict'] or 'See article'} — {row['title']}\n"
                     f"{row['source']}, {row['date']}\n{row['url']}")
    return "\n".join(lines)


def process(body, engine):
    try:
        messages = [message for entry in json.loads(body).get("entry", [])
                    for change in entry.get("changes", [])
                    for message in change.get("value", {}).get("messages", [])]
    except (ValueError, AttributeError, TypeError):
        return
    for message in messages:
        try:
            key = digest(message["id"].encode())
            if not ops.first_seen("polyfact:wa:" + key, 86400):
                continue
            sender = message["from"]
            if ops.retry_after("wa:" + digest(sender.encode())):
                continue
            payload = {"messaging_product": "whatsapp", "to": sender, "type": "text",
                       "text": {"body": reply(engine, message), "preview_url": False}}
            requests.post(graph(os.environ["WHATSAPP_PHONE_NUMBER_ID"] + "/messages"),
                          headers=headers(), json=payload, timeout=10,
                          allow_redirects=False).raise_for_status()
        except Exception:
            # SDK and HTTP errors can contain the phone number or message.
            logger.warning("Could not process WhatsApp message")
