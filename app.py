import asyncio
import base64
import json
import os
import threading
from contextlib import asynccontextmanager
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from google.genai import types
from websockets.exceptions import ConnectionClosed

import whatsapp_tool
from gemini_live import MODEL, client, build_live_config
from image_tool import generate_and_save_image
from whatsapp_tool import wa_client, send_whatsapp, get_last_received_message, incoming_queue, get_unread_messages, \
    resolve_contact, react_to_last_message, get_latest_event_from, set_typing_status, delete_last_sent_message

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")



@asynccontextmanager
async def lifespan(app: FastAPI):
    whatsapp_tool.main_loop = asyncio.get_running_loop()
    thread = threading.Thread(target=wa_client.connect, daemon=True)
    thread.start()
    yield
    try:
        await asyncio.wait_for(asyncio.to_thread(wa_client.disconnect), timeout=0.5)
    except Exception as e:
        print("Error disconnecting WhatsApp client:", e)
    os._exit(0)

app = FastAPI(lifespan=lifespan)

app.mount("/frontend", StaticFiles(directory="frontend", html=True), name="frontend")

@app.get("/")
def home():
    return RedirectResponse(url="/frontend/")



@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, lang:str = "English"):
    await websocket.accept()
    gemini_idle = asyncio.Event()
    gemini_idle.set()
    session_send_lock = asyncio.Lock()
    pending_msg: dict[str, Any] | None = None

    # Clear any old messages that arrived before you clicked Start
    while not incoming_queue.empty():
        incoming_queue.get_nowait()

    whatsapp_tool.is_listening = True

    try:
        session_config = build_live_config(lang)
        async with client.aio.live.connect(
                model=MODEL,
                config=session_config
        ) as session:
            print(f"Gemini Live session started in {lang}.")
            gemini_idle.clear()
            async with session_send_lock:
                await session.send_client_content(
                    turns=types.Content(
                        role="user",
                        parts=[types.Part(text=f"Greet the user briefly in {lang} and ask how can you help.")]
                    ),
                    turn_complete=True
                )

            # fc ids stores here for checking. If the function returned the same fc id twice, then the function_call will not run.
            processed_call_ids = set()
            last_sent: dict[str, Any] = {"key": None, "time": 0.0}
            last_card: dict[str, Any] = {"key": None, "time": 0.0}

            async def receive_gemini_audio():
                print("Gemini audio receiver started!")
                nonlocal pending_msg
                try:
                    while True:
                        async for response in session.receive():
                            content = response.server_content
                            if content is not None:
                                if content.input_transcription and content.input_transcription.text:
                                        await websocket.send_json({
                                            "type": "transcript",
                                            "sender": "User",
                                            "text": content.input_transcription.text
                                        })
                                if content.output_transcription and content.output_transcription.text:
                                        await websocket.send_json({
                                            "type": "transcript",
                                            "sender": "AI",
                                            "text": content.output_transcription.text
                                        })
                                if content.turn_complete:
                                    gemini_idle.set()
                                    await websocket.send_json({"type": "turn_complete"})

                            if content and content.interrupted:
                                await websocket.send_text("INTERRUPTED")
                            if content and content.model_turn:
                                for part in content.model_turn.parts:
                                    if part.inline_data:
                                        audio_data = part.inline_data.data
                                        await websocket.send_bytes(audio_data)
                            if content and content.model_turn:
                                gemini_idle.clear()
                            if content and (content.turn_complete or content.interrupted):
                                gemini_idle.set()

                            if response.tool_call:
                                gemini_idle.clear()
                                print("TOOL CALL RECEIVED:", response.tool_call)
                                function_responses = []
                                for fc in response.tool_call.function_calls:
                                    print("Function calling is happened")

                                    # Layer 1 for handling repeated function calls
                                    if fc.id in processed_call_ids:
                                        continue
                                    processed_call_ids.add(fc.id)

                                    result = ""

                                    if fc.name == "prepare_sending_message":
                                        recipient = fc.args.get("recipient", "")
                                        message = fc.args.get("message", "").strip()
                                        if message:
                                            message = message[0].upper() + message[1:]
                                        quoted_reply = bool(fc.args.get("quoted_reply", False))

                                        sender_name, sender_phone = resolve_contact(recipient)

                                        if not sender_name or not sender_phone:
                                            pending_msg = None
                                            result = f"Contact '{recipient}' was not found in contacts. Ask the user to clarify the recipient name."

                                        else:
                                            target_event = get_latest_event_from(sender_name) if quoted_reply else None
                                            pending_msg = {
                                                "name": sender_name,
                                                "phone": sender_phone,
                                                "message": message,
                                                "quoted_event": target_event
                                            }
                                            await set_typing_status(sender_phone, is_typing=True)
                                            reply_type = "quoted_reply" if target_event is not None else "message"
                                            print(f"Prepared {reply_type} to {sender_name}, Message: {message}")
                                            await websocket.send_json({
                                                "type": "whatsapp_event",
                                                "action": "prepared",
                                                "recipient": sender_name,
                                                "text": message,
                                                "quoted": target_event is not None
                                            })
                                            result = {
                                                "status": "awaiting_confirmation",
                                                "recipient": sender_name,
                                                "message": message,
                                                "type": reply_type,
                                                "instruction": (
                                                    f"IMPORTANT: Do NOT say '{recipient}'. You MUST state the exact resolved contact name "
                                                    f"'{sender_name}' and the message '{message}', and ask the user to confirm before sending."
                                                )
                                            }

                                    elif fc.name == "confirm_sending_message":

                                        print("DEBUG confirm_sending_message args:", fc.args)
                                        raw_confirm = fc.args.get("confirmed", False)
                                        is_confirmed = raw_confirm is True or str(raw_confirm).lower() in ("true", "yes", "1", "approve")

                                        if not is_confirmed:
                                            if pending_msg and pending_msg.get("name"):
                                                await set_typing_status(str(pending_msg.get("phone")), is_typing=False)
                                            pending_msg = None
                                            result = "Message sending cancelled by the user."

                                        elif not pending_msg:
                                            result = "No pending message found. Ask the user who they want to message and what to say."

                                        else:

                                            msg_recipient = str(pending_msg["name"])
                                            msg_phone = str(pending_msg["phone"])
                                            msg_content = str(pending_msg["message"])
                                            quoted_event = pending_msg.get("quoted_event")

                                            call_key = (msg_phone, msg_content.strip())
                                            now = asyncio.get_running_loop().time()

                                            # Layer 2 for handling repeated function calls
                                            if call_key == last_sent["key"] and (now - last_sent["time"]) < 5.0:
                                                print("Duplicate tool call suppressed:", call_key)
                                                result  = "Message was already sent. Confirm to the user once."
                                            else:
                                                last_sent["key"] = call_key
                                                last_sent["time"] = now
                                                try:
                                                    pending_msg = None
                                                    result = await asyncio.wait_for(
                                                        send_whatsapp(
                                                            name=msg_recipient,
                                                            phone=msg_phone,
                                                            message=msg_content,
                                                            quoted_event=quoted_event
                                                        ),
                                                        timeout=10.0
                                                    )
                                                    if result.startswith(("WhatsApp message sent to", "Quoted reply sent to")):
                                                        await websocket.send_json({
                                                            "type": "whatsapp_event",
                                                            "action": "sent",
                                                            "recipient": msg_recipient,
                                                            "text": msg_content,
                                                            "quoted": quoted_event is not None
                                                        })
                                                    else:
                                                        await websocket.send_json({
                                                            "type": "whatsapp_event",
                                                            "action": "error",
                                                            "text": result
                                                        })
                                                except asyncio.TimeoutError:
                                                    result = "WhatsApp timed out while sending the message."
                                                finally:
                                                    await set_typing_status(phone=msg_phone, is_typing=False)

                                    elif fc.name == "get_last_received_message":
                                        result = get_last_received_message()
                                        msg_sender = whatsapp_tool.last_received.get("sender")
                                        msg_text = whatsapp_tool.last_received.get("text")
                                        if msg_text:
                                            now = asyncio.get_running_loop().time()
                                            card_key = ("last_received", msg_sender, msg_text)
                                            if card_key != last_card["key"] or (now - last_card["time"]) >= 3.0:
                                                last_card["key"] = card_key
                                                last_card["time"] = now
                                                await websocket.send_json({
                                                    "type": "whatsapp_event",
                                                    "action": "last_received",
                                                    "sender": msg_sender,
                                                    "text": msg_text
                                                })


                                    elif fc.name == "get_unread_messages":
                                        result = get_unread_messages()

                                    elif fc.name == "react_to_last_message":
                                        emoji = fc.args.get("emoji", "👍")
                                        target_sender = whatsapp_tool.last_received.get("sender")
                                        target_text = whatsapp_tool.last_received.get("text")
                                        result = await react_to_last_message(emoji=emoji)
                                        if result.startswith("Reacted with"):
                                            await websocket.send_json({
                                                "type": "whatsapp_event",
                                                "action": "reacted",
                                                "emoji": emoji,
                                                "sender": target_sender,
                                                "text": target_text
                                            })
                                        else:
                                            await websocket.send_json({
                                                "type": "whatsapp_event",
                                                "action": "error",
                                                "text": result
                                            })

                                    elif fc.name == "delete_last_sent_message":
                                        deleted_recipient = whatsapp_tool.last_sent_msg.get("recipient")
                                        deleted_text = whatsapp_tool.last_sent_msg.get("text")
                                        result = await delete_last_sent_message()
                                        if result.startswith("Deleted the sent message"):
                                            await websocket.send_json({
                                                "type": "whatsapp_event",
                                                "action": "deleted",
                                                "recipient": deleted_recipient,
                                                "text": deleted_text
                                            })
                                        else:
                                            await websocket.send_json({
                                                "type": "whatsapp_event",
                                                "action": "error",
                                                "text": result
                                            })

                                    elif fc.name == "generate_and_save_image":
                                        prompt = fc.args.get("prompt", "")
                                        aspect_ratio = fc.args.get("aspect_ratio", "1:1")
                                        result = await generate_and_save_image(prompt, aspect_ratio)

                                    if result:
                                        function_responses.append(
                                            types.FunctionResponse(
                                                id=fc.id,
                                                name=fc.name,
                                                response={"result": result}
                                            )
                                        )
                                if function_responses:
                                    async with session_send_lock:
                                        await session.send_tool_response(
                                            function_responses=function_responses
                                        )
                                        print("Tool response sent back to Gemini!")

                except asyncio.CancelledError:
                    pass
                except Exception as e:
                    print("ERROR in receive_gemini_audio: ", e)
                    try:
                        await websocket.send_text(f"ERROR:{e}")
                        await websocket.close(code=1011)
                    except Exception:
                        pass


            async def listening_incoming_whatsapp():
                try:
                    while True:
                        msg = await incoming_queue.get()
                        await websocket.send_json({
                            "type": "whatsapp_event",
                            "action": "incoming",
                            "sender": msg["sender"],
                            "text": msg["text"]
                        })
                        await gemini_idle.wait()
                        msg["announced"] = True
                        gemini_idle.clear()
                        prompt = (
                            f"[Incoming WhatsApp message from {msg['sender']}]:"
                            f"{msg['text']}. Announce this briefly to the user"
                        )
                        # Even though you didn't speak into the microphone, this injects a text message directly into your active Gemini Live conversation.
                        # Setting turn_complete=True tells Gemini: "The input is finished—respond out loud right now!"
                        async with session_send_lock:
                            await session.send_client_content(
                                turns=types.Content(
                                    role="user",
                                    parts=[types.Part(text=prompt)]
                                ),
                                turn_complete=True
                            )
                        print(f"Message received from {msg['sender']}: {msg['text']}")
                except asyncio.CancelledError:
                    pass
                except Exception as e:
                    print("Error in listening_incoming_whatsapp: ", e)


            receiver_task = asyncio.create_task(receive_gemini_audio())
            wa_listen_task = asyncio.create_task(listening_incoming_whatsapp())

            try:
                while True:
                    message = await websocket.receive()

                    if message.get("type") == "websocket.disconnect":
                        print("Audio/Video stream closed")
                        break

                    if "bytes" in message and message["bytes"] is not None:
                        async with session_send_lock:
                            await session.send_realtime_input(
                                audio=types.Blob(
                                    data=message["bytes"],
                                    mime_type="audio/pcm;rate=16000"
                                )
                            )
                    elif "text" in message and message["text"] is not None:
                        payload =json.loads(message["text"])
                        if payload.get("type") == "video" and payload.get("data"):
                            jpeg_bytes = base64.b64decode(payload["data"])
                            async with session_send_lock:
                                await session.send_realtime_input(
                                    video=types.Blob(
                                        data=jpeg_bytes,
                                        mime_type="image/jpeg"
                                    )
                                )
                        elif payload.get("type") == "text" and payload.get("text"):
                            user_text = payload["text"].strip()
                            if user_text:
                                gemini_idle.clear()
                                async with session_send_lock:
                                    await session.send_realtime_input(text=user_text)
            except (WebSocketDisconnect, ConnectionClosed):
                print("Audio stream closed.")
            # It executes when the exception raises.
            # Finally block usually executes when the try block and except block fully ran or exited
            finally:
                whatsapp_tool.is_listening = False
                receiver_task.cancel()
                wa_listen_task.cancel()

    except WebSocketDisconnect:
        print("Client disconnected.")
    except Exception as e:
        print("Gemini live session error: ", e)
        try:
            await websocket.send_text(f"ERROR: {e}")
            await websocket.close(code=1011)
        except Exception:
            pass


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app:app",
        host="127.0.0.1",
        port=8000,
        reload=False,
        reload_includes=["*.py", "*.html", "*.js", "*.css"],
        reload_excludes=["*.sqlite3*", "*.json", ".venv/*"],
        timeout_graceful_shutdown=1,
    )
