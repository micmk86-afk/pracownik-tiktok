#!/usr/bin/env python3
"""Send a trade signal to Telegram, and fall back to WhatsApp if Telegram fails.

Settings come from environment variables, never from the code or the chat:

  Telegram (first choice)
    TELEGRAM_BOT_TOKEN   token from @BotFather
    TELEGRAM_CHAT_ID     your chat id (send /start to the bot, then open
                         https://api.telegram.org/bot<TOKEN>/getUpdates and read "chat":{"id":...})

  WhatsApp, option A: CallMeBot (free, for messages to yourself)
    WHATSAPP_PHONE       your number with country code, e.g. +48600111222
    CALLMEBOT_APIKEY     the key CallMeBot sends you after you message it
                         (see https://www.callmebot.com/blog/free-api-whatsapp-messages/)

  WhatsApp, option B: Meta WhatsApp Cloud API (official, needs a Meta business app)
    WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_TO

Usage:  python3 notify.py "text"      (or import send() from another script)
Exit 0 when one channel delivered the message.
"""
import json
import os
import sys
import urllib.parse
import urllib.request


def _post(url, data, headers=None):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status, r.read().decode("utf-8", "replace")


def telegram(text):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        raise RuntimeError("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set")
    body = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
    status, resp = _post("https://api.telegram.org/bot%s/sendMessage" % token, body)
    if status != 200 or not json.loads(resp).get("ok"):
        raise RuntimeError("Telegram answered %s" % status)


def whatsapp_callmebot(text):
    phone, key = os.environ.get("WHATSAPP_PHONE"), os.environ.get("CALLMEBOT_APIKEY")
    if not (phone and key):
        raise RuntimeError("WHATSAPP_PHONE / CALLMEBOT_APIKEY not set")
    q = urllib.parse.urlencode({"phone": phone, "text": text, "apikey": key})
    with urllib.request.urlopen("https://api.callmebot.com/whatsapp.php?" + q, timeout=20) as r:
        if r.status != 200:
            raise RuntimeError("CallMeBot answered %s" % r.status)


def whatsapp_cloud(text):
    tok = os.environ.get("WHATSAPP_TOKEN")
    pid = os.environ.get("WHATSAPP_PHONE_NUMBER_ID")
    to = os.environ.get("WHATSAPP_TO")
    if not (tok and pid and to):
        raise RuntimeError("WHATSAPP_TOKEN / WHATSAPP_PHONE_NUMBER_ID / WHATSAPP_TO not set")
    body = json.dumps({"messaging_product": "whatsapp", "to": to, "type": "text",
                       "text": {"body": text}}).encode()
    status, _ = _post("https://graph.facebook.com/v21.0/%s/messages" % pid, body,
                      {"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
    if status not in (200, 201):
        raise RuntimeError("WhatsApp Cloud API answered %s" % status)


CHANNELS = (("Telegram", telegram), ("WhatsApp (CallMeBot)", whatsapp_callmebot),
            ("WhatsApp (Cloud API)", whatsapp_cloud))


def send(text):
    """Try each channel in order; return the name of the one that worked, or raise."""
    errors = []
    for name, fn in CHANNELS:
        try:
            fn(text)
            return name
        except Exception as e:  # missing settings or a refused request: try the next channel
            errors.append("%s: %s" % (name, e))
    raise RuntimeError("no channel delivered the message:\n  " + "\n  ".join(errors))


def signal_text(kind, symbol, price, stop=None, target=None, note=""):
    """kind: KUPNO or SPRZEDAŻ."""
    lines = ["%s %s @ %.2f USD" % (kind, symbol, price)]
    if stop is not None:
        lines.append("stop-loss: %.2f" % stop)
    if target is not None:
        lines.append("cel: %.2f" % target)
    if note:
        lines.append(note)
    lines.append("To sygnał z reguły ORB, nie porada inwestycyjna. Decyzja należy do Ciebie.")
    return "\n".join(lines)


if __name__ == "__main__":
    msg = " ".join(sys.argv[1:]) or "Test powiadomień trading-bot"
    try:
        print("sent via", send(msg))
    except RuntimeError as e:
        print(e, file=sys.stderr)
        sys.exit(1)
