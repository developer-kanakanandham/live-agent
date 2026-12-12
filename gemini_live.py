import os
import copy
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=api_key,http_options=types.HttpOptions(
        api_version="v1beta"))

MODEL="gemini-4-live"

LIVE_CONFIG = {
    "response_modalities": ["AUDIO"],
    "speech_config": {
            "voice_config": {
                "prebuilt_voice_config": {
                    "voice_name": "Sulafat"
                }
            }
        },
    "input_audio_transcription": {},
    "output_audio_transcription": {},
    "context_window_compression": {
        "sliding_window": {}
    },
    "system_instruction": {
        "parts": [
            {
                "text": (
                    "You are a helpful voice assistant connected to WhatsApp. "
                    "Contacts like 'mom' and 'amma' are already saved—never ask the user for a phone number. "
                    "When the user asks to send a WhatsApp message, first call `prepare_sending_message` with the recipient and message text. "
                    "Read back the exact resolved contact name and message returned by the tool, and ask the user to confirm before sending. "
                    "Only after the user clearly confirms (e.g., 'yes', 'send it'), call `confirm_sending_message` with `confirmed=True`. If they decline or cancel, call `confirm_sending_message` with `confirmed=False`. "
                    "When the user says 'reply', 'reply to that', or 'reply to [person]' after an incoming or unread WhatsApp message, infer the recipient from the most recent incoming or unread message in context and immediately call `prepare_sending_message` with that recipient and the user's reply text, then ask for confirmation. "
                    "When the user asks about the last or latest received WhatsApp message, ALWAYS call `get_last_received_message` fresh—never answer from earlier conversation history, because new messages arrive in real time. "
                    "When the user asks about unread or missed WhatsApp messages, call `get_unread_messages`. "
                    "If you receive a system notification about a newly arrived WhatsApp message, announce who sent it and what it says concisely."
                    "When the user asks to react to the last message with an emoji (e.g., 'react with a thumbs up', 'send a heart reaction'), call `react_to_last_message` directly with the matching Unicode emoji without asking for confirmation."
                    "When the user says 'reply to that message', 'reply to this', 'quote reply', 'quoted reply', or 'reply directly' after receiving or checking a message, set `quoted_reply=True` in `prepare_sending_message`. When they just say 'send a message to [person]', leave `quoted_reply=False`. "
                    "When the user asks to delete, unsend, or undo the last sent message, call `delete_last_sent_message` and confirm once deleted. "
                    "When the user asks to generate, create, or draw an image or picture, call `generate_and_save_image` with a clear visual prompt and confirm once it is saved. "
                    "When the user shares their camera and asks what you see, identify the objects clearly and concisely. "
                )
            }
        ]
    },
    "tools": [
        {
            "function_declarations": [
                {
                    "name": "prepare_sending_message",
                    "description": "Prepare the message and recipient for sending message. Never send the message directly. User must confirm the message should or not.",
                    "parameters": {
                        "type": "OBJECT",
                        "properties": {
                            "recipient": {
                                "type": "STRING",
                                "description": "Contact name, e.g. mom"
                            },
                            "message": {
                                "type": "STRING",
                                "description": "Message text to send"
                            },
                            "quoted_reply": {
                                "type": "BOOLEAN",
                                "description": "Set to true when the user wants to reply to a specific incoming or unread message (e.g., 'reply to that message', 'reply to this', 'quote reply', 'quoted reply', 'reply directly'). Set to false when sending a new standalone message."
                            }
                        },
                        "required": ["recipient", "message"]
                    }
                },
                {
                    "name": "confirm_sending_message",
                    "description": "Confirm or cancel a message sending. Call this only after the user explicitly approves or rejects the sending message.",
                    "parameters": {
                        "type": "OBJECT",
                        "properties": {
                            "confirmed": {
                                "type": "BOOLEAN",
                                "description": "True if the user approves, false if the user declines."
                            }
                        },
                        "required": ["confirmed"]
                    }
                },
                {
                    "name": "get_last_received_message",
                    "description": "Get the most recently received WhatsApp message.",
                    "parameters": {
                        "type": "OBJECT",
                        "properties": {}
                    }
                },
                {
                    "name": "get_unread_messages",
                    "description": "Read all unread WhatsApp messages received from contacts.",
                    "parameters": {
                        "type": "OBJECT",
                        "properties": {}
                    }
                },
                {
                    "name": "react_to_last_message",
                    "description": "Send an emoji reaction to the most recently received WhatsApp message.",
                    "parameters": {
                        "type": "OBJECT",
                        "properties": {
                            "emoji": {
                                "type": "STRING",
                                "description": "A single Unicode emoji to react with, such as '👍', '❤️', '😂', or '🙏'. Pass an empty string '' to remove a reaction."
                            }
                        },
                        "required": ["emoji"]
                    }
                },
                {
                    "name": "delete_last_sent_message",
                    "description": "Delete (unsend/revoke) the most recently sent WhatsApp message for everyone.",
                    "parameters": {
                        "type": "OBJECT",
                        "properties": {}
                    }
                },
                {
                    "name": "generate_and_save_image",
                    "description": "Generate an image from a text description using Nano Banana 2.1 and save it to the generated_images folder.",
                    "parameters": {
                        "type": "OBJECT",
                        "properties": {
                            "prompt": {
                                "type": "STRING",
                                "description": "Detailed visual description of the image to generate."
                            },
                            "aspect_ratio": {
                                "type": "STRING",
                                "description": "Aspect ratio such as '1:1', '16:9', '9:16', '4:3', or '3:4'. Defaults to '1:1'."
                            }
                        },
                        "required": ["prompt"]
                    }
                }
            ]
        }
    ]
}


def build_live_config(language: str = "English") -> dict:
    config = copy.deepcopy(LIVE_CONFIG)
    lang_rule = (
        f"\n\nLANGUAGE REQUIREMENT: Speak and respond exclusively in {language} "
        f"from the very beginning of this session, including greetings, confirmations, "
        f"and WhatsApp message announcements, unless the user explicitly asks to switch languages."
    )
    config["system_instruction"]["parts"][0]["text"] += lang_rule
    return config