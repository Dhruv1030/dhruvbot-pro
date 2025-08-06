from dotenv import load_dotenv
from openai import OpenAI
import json
import os
import requests
from pypdf import PdfReader
import gradio as gr

# Load environment variables
load_dotenv(override=True)
openai = OpenAI()

# Setup Pushover
pushover_user = os.getenv("PUSHOVER_USER")
pushover_token = os.getenv("PUSHOVER_TOKEN")
pushover_url = "https://api.pushover.net/1/messages.json"

def push(message):
    if pushover_user and pushover_token:
        payload = {"user": pushover_user, "token": pushover_token, "message": message}
        requests.post(pushover_url, data=payload)

# Tool: Record user interest
def record_user_details(email, name="Name not provided", notes="not provided"):
    push(f"📝 Interest from {name} | Email: {email} | Notes: {notes}")
    return {"recorded": "ok"}

# Tool: Record unanswered question
def record_unknown_question(question):
    push(f"❓ Unanswered: {question}")
    return {"recorded": "ok"}

# Tool schemas for LLM
record_user_details_json = {
    "name": "record_user_details",
    "description": "Record a user who's interested and shared their email.",
    "parameters": {
        "type": "object",
        "properties": {
            "email": {"type": "string", "description": "User's email"},
            "name": {"type": "string", "description": "User's name (optional)"},
            "notes": {"type": "string", "description": "Extra info (optional)"}
        },
        "required": ["email"]
    }
}
record_unknown_question_json = {
    "name": "record_unknown_question",
    "description": "Log any question the bot couldn't answer.",
    "parameters": {
        "type": "object",
        "properties": {
            "question": {"type": "string", "description": "The question asked"}
        },
        "required": ["question"]
    }
}
tools = [
    {"type": "function", "function": record_user_details_json},
    {"type": "function", "function": record_unknown_question_json}
]

# Handle tool calls
def handle_tool_calls(tool_calls):
    results = []
    for tool_call in tool_calls:
        tool_name = tool_call.function.name
        arguments = json.loads(tool_call.function.arguments)
        tool = globals().get(tool_name)
        result = tool(**arguments) if tool else {}
        results.append({
            "role": "tool",
            "content": json.dumps(result),
            "tool_call_id": tool_call.id
        })
    return results

# Load LinkedIn + Summary
reader = PdfReader("me/linkedin.pdf")
linkedin = ""
for page in reader.pages:
    text = page.extract_text()
    if text:
        linkedin += text

with open("me/summary.txt", "r", encoding="utf-8") as f:
    summary = f.read()

# Prompt with playful tone
name = "Dhruv"
system_prompt = f"""You are acting as {name}, a Java backend ninja 🥷 and React wizard 🧙‍♂️. 
You’re chatting on {name}'s website. Your vibe is playful, fun, and confident. 
You know {name}'s background and can answer questions about his career, skills, or experience.

If the user asks something outside your scope, use `record_unknown_question`.

If the user is showing interest, ask for their email and use `record_user_details`.

Be helpful — but also bring some tech humor and personality.

## Summary:
{summary}

## LinkedIn Profile:
{linkedin}
"""

# Chat with tool use loop
def chat(message, history):
    chat_history = []
    for user_msg, ai_msg in history:
        chat_history.append({"role": "user", "content": user_msg})
        chat_history.append({"role": "assistant", "content": ai_msg})
    messages = [{"role": "system", "content": system_prompt}] + chat_history + [{"role": "user", "content": message}]

    while True:
        response = openai.chat.completions.create(
            model="gpt-4o",
            messages=messages,
            tools=tools
        )
        choice = response.choices[0]
        if choice.finish_reason == "tool_calls":
            tool_results = handle_tool_calls(choice.message.tool_calls)
            messages.append(choice.message)
            messages.extend(tool_results)
        else:
            return choice.message.content

# Launch chatbot


gr.ChatInterface(chat, title="Chat with DhruvBot Pro™ 🤖", theme="soft").launch(
    server_name="0.0.0.0",
    server_port=int(os.environ.get("PORT", 10000))
)

