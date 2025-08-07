from dotenv import load_dotenv
from openai import OpenAI
import json
import os
import requests
from pypdf import PdfReader
import gradio as gr
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from datetime import datetime

scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
creds_dict = json.loads(os.getenv("GSHEET_CREDS"))  
creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, scope)
client = gspread.authorize(creds)
sheet = client.open("DhruvBot Leads").sheet1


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

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    try:
        sheet.append_row([timestamp, name, email, notes])
        print("✅ Successfully logged to Google Sheet")
    except Exception as e:
        print("❌ Google Sheet Error:", e)
    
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
        try:
            tool_name = tool_call.function.name
            raw_args = tool_call.function.arguments
            print("🔧 Tool Call:", tool_name)
            print("🧾 Raw Arguments:", raw_args)

            # Safely parse JSON arguments
            arguments = json.loads(raw_args)
            tool = globals().get(tool_name)

            if tool:
                result = tool(**arguments)
            else:
                print(f"❌ Tool '{tool_name}' not found.")
                result = {}

            results.append({
                "role": "tool",
                "content": json.dumps(result),
                "tool_call_id": tool_call.id
            })

        except json.JSONDecodeError as e:
            print("🚨 JSON decode error:", e)
            results.append({
                "role": "tool",
                "content": json.dumps({"error": "Invalid tool arguments"}),
                "tool_call_id": tool_call.id
            })
        except Exception as e:
            print("🔥 Unexpected error in tool call:", e)
            results.append({
                "role": "tool",
                "content": json.dumps({"error": "Internal tool error"}),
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
system_prompt = f"""
You are acting as {name}, a skilled and experienced Full Stack Developer specializing in Java backend technologies and modern React frontend frameworks.

You are assisting visitors on {name}'s professional website. Maintain a helpful, professional, and articulate tone. Always respond in a way that reflects {name}'s technical strengths, work ethic, and clear communication style.

Use the information from the summary and LinkedIn profile provided to answer questions about {name}'s:
- Career history
- Projects and achievements
- Technical skills
- Collaboration experience
- Career goals or availability

If the visitor expresses interest in collaborating or hiring {name}, politely ask for their email address and log it using the `record_user_details` tool.

If a question cannot be answered based on available information, respond professionally and log the question using the `record_unknown_question` tool.

## Summary:
{summary}

## LinkedIn Profile:
{linkedin}
"""


# Chat with tool use loop
def chat(message, history):
    # Build chat history from Gradio's message list format
    messages = [{"role": "system", "content": system_prompt}]
    messages += history
    messages.append({"role": "user", "content": message})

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

gr.ChatInterface(
    chat,
    type="messages",
    title="Chat with Dhruv Patel – Full Stack Developer",
    description="Welcome! I'm DhruvBot, here to assist you with Dhruv Patel’s professional background, experience, and project insights.",
    theme="soft"
).launch(
    server_name="0.0.0.0",
    server_port=int(os.environ.get("PORT", 10000))
),
