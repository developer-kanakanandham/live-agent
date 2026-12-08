import asyncio
import json
import logging
import re
import time
from pathlib import Path
from typing import Any

from neonize.client import NewClient
from neonize.events import ConnectedEv, MessageEv
from neonize.utils import log
from neonize.utils.jid import build_jid
from neonize.utils.enum import ChatPresence, ChatPresenceMedia
from rapidfuzz import fuzz

log.setLevel(logging.WARNING)

wa_client = NewClient("my_session.sqlite3")
wa_connected = False

# Stores the most recent message
last_received: dict[str, Any] = {
    "sender": None,
    "text": None,
    "id": None,
    "chat": None,
    "sender_jid": None,
    "event": None
}

last_sent_msg: dict[str, Any] = {
    "id": None,
    "chat": None,
    "recipient": None,
    "text": None
}

unread_messages: list[dict[str, str]] = []

# Bridge between Neonize's thread and FastAPI's async loop
main_loop: asyncio.AbstractEventLoop | None = None

incoming_queue: asyncio.Queue[dict[str, str]] = asyncio.Queue()
SERVER_START_TIME: float = time.time()
is_listening: bool = False
CONTACTS_FILE = Path(__file__).parent / "contacts.json"

@wa_client.event(ConnectedEv)
def on_connected(client: NewClient, event: ConnectedEv):
    global wa_connected, CONTACTS
    wa_connected = True

    time.sleep(3)

    # 2. Fetch contacts once and print debug info
    raw_contacts = client.contact.get_all_contacts()

    contact_list = []
    for contact in raw_contacts:
        info = contact.Info
        raw_name = (
            info.FullName
            or info.FirstName
            or info.PushName
            or info.BusinessName
        )

        if not raw_name:
            continue

        clean_name = re.sub(r"[^\w\s]", "", raw_name).strip()
        jid = contact.JID
        lid_obj = getattr(contact, "LID", None)

        phone = jid.User if jid and jid.Server == "s.whatsapp.net" else ""
        lid = lid_obj.User if lid_obj and lid_obj.User else ""

        if clean_name and (phone or lid):
            contact_list.append(
                {
                    "name": clean_name,
                    "phone": phone,
                    "lid": lid
                }
            )

    with open(CONTACTS_FILE, "w", encoding="utf-8") as f:
        json.dump({"contacts": contact_list}, f, indent=2, ensure_ascii=False)
    CONTACTS = load_contacts()
    print(f"Connected, Synced {len(CONTACTS)} contacts.")





def load_contacts() -> list[dict[str, str]]:
    if not CONTACTS_FILE.exists():
        print("contacts.json not found. Create it from contacts.example.json.")
        return []

    try:
        with open(CONTACTS_FILE, "r", encoding="utf-8") as f:
            content = f.read().strip()
            if not content:
                return []
            return json.loads(content).get("contacts", [])
    except json.JSONDecodeError:
        print("contacts.json was empty or invalid; resetting on connect")
        return []

CONTACTS = load_contacts()



def resolve_contact(spoken_name: str, threshold: int = 80) -> tuple[str | None, str | None]:

    clean_query = re.sub(r"[^a-zA-Z0-9\s]", "", spoken_name).strip().lower()
    if not CONTACTS or not clean_query:
        return None, None

    try:
        for item in CONTACTS:
            if item.get("phone") and clean_query == item["name"].strip().lower():
                return item["name"], item["phone"]

        best_name: str | None = None
        best_phone: str | None = None
        best_score: float = 0
        for item in CONTACTS:
            if not item.get("phone"):
                continue

            score = fuzz.ratio(clean_query, item["name"].strip().lower())
            if score > best_score:
                best_score = score
                best_name = item["name"]
                best_phone = item["phone"]
        if best_score >= threshold:
            return best_name, best_phone
        return None, None
    except Exception as e:
        print("Error in resolve_contact: ", e)
        return None, None





@wa_client.event(MessageEv)
def on_message(client: NewClient, event: MessageEv):

    if event.Info.MessageSource.IsFromMe or event.Info.MessageSource.IsGroup:
        return

    msg = event.Message
    text = msg.conversation or (msg.extendedTextMessage.text if msg.HasField("extendedTextMessage") else "")
    if not text:
        return

    source = event.Info.MessageSource
    sender_id = source.Sender.User
    sender_alt = getattr(source, "SenderAlt", None)
    alt_phone = sender_alt.User if sender_alt and sender_alt.User else ""

    name = re.sub(r"[^\w\s]", "", event.Info.Pushname or "").strip() or alt_phone or sender_id
    for item in CONTACTS:
        if (sender_id and sender_id in (item.get("lid"), item.get("phone"))) or (alt_phone and alt_phone == item.get("phone")):
            name = item["name"]
            if source.Sender.Server == "lid" and not item.get("lid"):
                item["lid"] = sender_id
                with open(CONTACTS_FILE, "w", encoding="utf-8") as f:
                    json.dump({"contacts": CONTACTS}, f, indent=2, ensure_ascii=False)
            break

    msg_data: dict[Any, Any] = {
        "sender": name,
        "text": text,
        "announced": False,
        "event": event
    }


    last_received["sender"] = name
    last_received["text"] = text
    last_received["id"] = event.Info.ID
    last_received["chat"] = event.Info.MessageSource.Chat
    last_received["sender_jid"] = event.Info.MessageSource.Sender
    last_received["event"] = event

    print(f"New WhatsApp Message from {name}: {text}")

    unread_messages.append(msg_data)

    msg_time = event.Info.Timestamp / 1000 if event.Info.Timestamp > 1e11 else event.Info.Timestamp
    if is_listening and msg_time >= SERVER_START_TIME:
        if main_loop and main_loop.is_running():
            main_loop.call_soon_threadsafe(
                incoming_queue.put_nowait, msg_data
            )

    if main_loop and main_loop.is_running():
        main_loop.call_soon_threadsafe(
            incoming_queue.put_nowait, msg_data
        )



def get_unread_messages() -> str:
    unannounced = [m for m in unread_messages if not m["announced"]]

    if not unannounced:
        return "You have no unread WhatsApp messages."

    for m in unannounced:
        m["announced"] = True

    formatted_lines = [f"- {m['sender']}: {m['text']}" for m in unannounced]
    return f"You have {len(unannounced)} unread messages:\n" + "\n".join(formatted_lines)


async def react_to_last_message(emoji: str) -> str:
    if not wa_connected:
        return "WhatsApp is still connecting. Please try again in a few seconds."

    if not last_received.get("id") or not last_received.get("chat") or not last_received.get("sender_jid"):
        return "No recent message found to react to."

    try:
        reaction_msg = wa_client.build_reaction(
            chat=last_received["chat"],
            sender=last_received["sender_jid"],
            message_id=last_received["id"],
            reaction=emoji,
        )
        await asyncio.to_thread(wa_client.send_message, last_received["chat"], reaction_msg)
        return f"Reacted with {emoji}, to {last_received['sender']}'s message"
    except Exception as e:
        print("Error in react_to_last_message:", e)
        return f"Failed to send reaction: {e}"



def get_last_message() -> str:
    if not last_received["text"]:
        return "You have not received any new WhatsApp messages since the server started"
    return f"The last message was from {last_received['sender']}: '{last_received['text']}'"



def get_latest_event_from(sender_name: str) -> Any:

    for msg in reversed(unread_messages):
        if msg.get("sender", "").lower() == sender_name.lower() and msg.get("event") is not None:
            return msg["event"]

    if (last_received.get("sender") or "").lower() == sender_name.lower():
        return last_received.get("event")

    return None



async def send_whatsapp(name:str, phone:str, message: str, quoted_event: Any = None) -> str:
    if not wa_connected:
        return "WhatsApp is still connecting. Please try again in a few seconds."
    print("1. Looking up contact:", name)


    if not phone:
        return f"Contact '{name}' not found."

    try:
        jid = build_jid(phone, "s.whatsapp.net")
        if quoted_event is not None:
            response = await asyncio.to_thread(wa_client.reply_message, message, quoted_event)
            status_text =  f"Quoted reply sent to {name}: '{message}'"
        else:
            response = await asyncio.to_thread(wa_client.send_message, jid, message)
            status_text = f"WhatsApp message sent to {name}: '{message}'"

        last_sent_msg["id"] = response.ID
        last_sent_msg["chat"] = jid
        last_sent_msg["recipient"] = name
        last_sent_msg["text"] = message
        return status_text

    except Exception as e:
        print("ERROR in send_whatsapp:", e)
        return f"Failed to send message: {e}"


async def set_typing_status(phone: str, is_typing: bool) -> None:
    if not wa_connected or not phone:
        return

    try:
        jid = build_jid(phone, "s.whatsapp.net")
        presence = (
            ChatPresence.CHAT_PRESENCE_COMPOSING if is_typing else ChatPresence.CHAT_PRESENCE_PAUSED
        )
        await asyncio.to_thread(wa_client.send_chat_presence, jid, presence, ChatPresenceMedia.CHAT_PRESENCE_MEDIA_TEXT)

    except Exception as e:
        print("ERROR in set_typing_status:", e)

async def delete_last_sent_message() -> str:
    if not wa_connected:
        return "WhatsApp is still connecting. Please try again in a few seconds."

    if not last_sent_msg.get("id") or not last_sent_msg.get("chat"):
        return "No recently sent message found to delete."

    try:
        my_jid = wa_client.get_me().JID
        await asyncio.to_thread(
            wa_client.revoke_message,
            last_sent_msg["chat"],
            my_jid,
            last_sent_msg["id"]
        )
        deleted_recipient = last_sent_msg["recipient"]
        deleted_text = last_sent_msg["text"]

        last_sent_msg["id"] = None
        last_sent_msg["chat"] = None
        last_sent_msg["recipient"] = None
        last_sent_msg["text"] = None

        return f"Deleted the sent message '{deleted_text}' for {deleted_recipient}."

    except Exception as e:
        print("ERROR in delete_last_sent_message:", e)
        return f"Failed to delete message: {e}"