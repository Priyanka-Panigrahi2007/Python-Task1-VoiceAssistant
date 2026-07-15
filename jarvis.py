import datetime
import importlib.util
import json
import os
import shutil
import smtplib
import subprocess
import sys
import webbrowser
from urllib.parse import quote


def ensure_correct_python():
    if sys.version_info[:2] == (3, 13):
        return

    py313 = os.path.expanduser(r"C:\Users\nisha\AppData\Local\Python\pythoncore-3.13-64\python.exe")
    if os.path.exists(py313):
        print("Switching to Python 3.13 for voice support...")
        subprocess.Popen([py313, os.path.abspath(__file__), *sys.argv[1:]], creationflags=subprocess.CREATE_NEW_CONSOLE)
        sys.exit(0)


ensure_correct_python()

try:
    import pyttsx3
except ImportError:
    pyttsx3 = None

try:
    import speech_recognition as sr
except ImportError:
    sr = None

pyaudio = importlib.util.find_spec("pyaudio") is not None

try:
    import wikipedia
except ImportError:
    wikipedia = None

try:
    import pywhatkit
except ImportError:
    pywhatkit = None

try:
    from groq import Groq
except ImportError:
    Groq = None

engine = None

# ---------------------------------------------------------------------------
# Groq setup
# ---------------------------------------------------------------------------
# Set your key as an environment variable instead of hardcoding it.
#   Windows (PowerShell):  setx GROQ_API_KEY "your-key-here"
#   Then restart VS Code / terminal so it picks up the new variable.
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_MODEL = "llama-3.3-70b-versatile"

groq_client = None
if Groq is not None and GROQ_API_KEY:
    try:
        groq_client = Groq(api_key=GROQ_API_KEY)
    except Exception as e:
        print(f"Groq client init failed: {e}")
else:
    if Groq is None:
        print("groq package not installed. Run: pip install groq")
    elif not GROQ_API_KEY:
        print("GROQ_API_KEY not set. Set it as an environment variable to enable AI responses.")

conversation_history = []
MAX_HISTORY_TURNS = 6

SYSTEM_PROMPT = {
    "role": "system",
    "content": (
        "You are Jarvis, a voice assistant. The user speaks in Hindi, English, or "
        "Hinglish and may phrase things in many different ways - understand their "
        "intent regardless of exact wording. "
        "If the user wants you to perform an action (open an app/website, search "
        "the web, look something up on Wikipedia, tell the time/date/day, play "
        "a specific song on YouTube, play a local music file, send an email, or "
        "exit/close the assistant), call the matching function. "
        "If the user's command has more than one part (e.g. 'open notepad and "
        "tell me the time'), call ALL the matching functions in the same turn - "
        "one function call per action - instead of only doing the first part. "
        "IMPORTANT: if the user says something like 'open youtube and play "
        "<song>' or 'youtube pe <song> chalao', that means ONE action, not two "
        "- call ONLY play_youtube_song with that song name. Do NOT also call "
        "open_application for youtube in that case, since play_youtube_song "
        "already opens YouTube and plays the song directly. "
        "If they are just chatting, asking a general question, or asking for "
        "information you already know, just answer directly in 1-3 short "
        "sentences suitable to be spoken aloud - no markdown, no lists."
    ),
}

# ---------------------------------------------------------------------------
# Tool (function) definitions given to Groq. Groq decides which one to call
# based on what the user actually means, instead of relying on hardcoded
# string matching like "open " or "time" in query.
# ---------------------------------------------------------------------------
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "open_application",
            "description": "Open an application, program, or website (e.g. youtube, google, notepad, calculator, vs code, chrome).",
            "parameters": {
                "type": "object",
                "properties": {
                    "app_name": {"type": "string", "description": "Name of the app or website to open"}
                },
                "required": ["app_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web (Google) for a given term.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "What to search for"}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "wikipedia_lookup",
            "description": "Get a short Wikipedia summary about a topic or person.",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {"type": "string", "description": "Topic to look up on Wikipedia"}
                },
                "required": ["topic"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_time",
            "description": "Get the current time.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_date",
            "description": "Get today's date.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_day",
            "description": "Get what day of the week it is today.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "play_youtube_song",
            "description": "Play a specific song, music, or video on YouTube by searching for it and starting playback directly. Use this whenever the user names a song/artist/video to play, even if they also mention opening YouTube in the same sentence.",
            "parameters": {
                "type": "object",
                "properties": {
                    "song_name": {"type": "string", "description": "Name of the song, artist, or video to play"}
                },
                "required": ["song_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "play_music",
            "description": "Play a random/local song from the user's local Music folder (only when no specific song name is given).",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "send_email",
            "description": "Send an email with the given message content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "content": {"type": "string", "description": "The message body to send"}
                },
                "required": ["content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "exit_assistant",
            "description": "Stop/close/exit the assistant. Only call this if the user clearly wants to end the session.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


def initialize_engine():
    global engine
    if pyttsx3 is None:
        return None

    try:
        engine = pyttsx3.init("sapi5")
    except Exception:
        try:
            engine = pyttsx3.init()
        except Exception as e:
            print(f"Speech engine initialization failed: {e}")
            return None

    try:
        voices = engine.getProperty("voices")
        if voices:
            engine.setProperty("voice", voices[0].id)
        engine.setProperty("rate", 170)
    except Exception as e:
        print(f"Voice settings error: {e}")

    return engine


engine = initialize_engine()


def speak(audio):
    global engine

    if not audio:
        return

    if engine is not None:
        try:
            engine.say(audio)
            engine.runAndWait()
        except Exception as e:
            print(f"Speech error: {e}")
            try:
                engine = initialize_engine()
                if engine is not None:
                    engine.say(audio)
                    engine.runAndWait()
                else:
                    print(f"Jarvis: {audio}")
            except Exception as retry_error:
                print(f"Speech retry failed: {retry_error}")
                print(f"Jarvis: {audio}")
    else:
        print(f"Jarvis: {audio}")


def wishMe():
    hour = datetime.datetime.now().hour
    if 0 <= hour < 12:
        speak("Good Morning!")
    elif 12 <= hour < 18:
        speak("Good Afternoon!")
    else:
        speak("Good Evening!")

    speak("I am Jarvis Sir. Please tell me how may I help you")


def get_text_command(prompt="Type your command: "):
    try:
        print("Voice input is not available in this environment. Please type your command.")
        return input(prompt).strip().lower()
    except EOFError:
        return ""


def is_voice_available():
    if sr is None:
        return False
    if not pyaudio:
        return False
    try:
        with sr.Microphone() as source:
            return True
    except Exception:
        return False


def takeCommand():
    """Capture microphone input and return a lowercase string."""
    if not is_voice_available():
        return get_text_command("Type your command: ")

    try:
        r = sr.Recognizer()
        r.dynamic_energy_threshold = True
        r.pause_threshold = 0.8

        with sr.Microphone() as source:
            print("Calibrating for background noise...")
            r.adjust_for_ambient_noise(source, duration=1)
            # Require the sound to be clearly above ambient noise so
            # mumbling/background chatter isn't treated as a command.
            r.energy_threshold = max(r.energy_threshold, 350)

            print("Listening... Speak now")
            try:
                audio = r.listen(source, timeout=8, phrase_time_limit=6)
            except Exception:
                print("Voice capture failed. Please type your command.")
                return get_text_command("Type your command: ")
    except Exception:
        print("Voice input is unavailable. Please type your command.")
        return get_text_command("Type your command: ")

    try:
        print("Recognizing...")
        query = r.recognize_google(audio, language="en-in")
        query = query.strip().lower()

        # Ignore results that are too short/garbled to be a real command -
        # these are usually picked-up noise or a stray sound, not speech.
        if len(query) < 3 or len(query.split()) < 1:
            print("That didn't sound like a clear command, please try again.")
            return get_text_command("Type your command: ")

        print(f"User said: {query}\n")
        return query
    except sr.UnknownValueError:
        print("Didn't catch that clearly, please say it again or type it.")
        return get_text_command("Type your command: ")
    except sr.RequestError as e:
        print(f"Speech recognition service error: {e}")
        return get_text_command("Type your command: ")
    except Exception as e:
        print(f"Recognition error: {e}")
        return get_text_command("Type your command: ")


def wait_for_wake_word():
    if not is_voice_available():
        return get_text_command("Type your command: ")

    speak("Listening for wake word")
    while True:
        query = takeCommand()
        if not query:
            continue

        if "exit" in query or "stop" in query:
            return query

        if "jarvis" in query:
            speak("Yes Sir")
            return query.replace("jarvis", "", 1).strip()

        if len(query.split()) >= 2:
            return query

        return query


def sendEmail(to, content):
    server = smtplib.SMTP("smtp.gmail.com", 587)
    try:
        server.ehlo()
        server.starttls()
        server.login("youremail@gmail.com", "your-app-password")
        server.sendmail("youremail@gmail.com", to, content)
    finally:
        server.close()


def open_application(app_name):
    app_name = app_name.strip().lower()
    if not app_name:
        return False

    known_apps = {
        "youtube": "https://www.youtube.com",
        "google": "https://www.google.com",
        "stack overflow": "https://stackoverflow.com",
        "stackoverflow": "https://stackoverflow.com",
        "wikipedia": "https://en.wikipedia.org/wiki/Main_Page",
        "vs code": "C:\\Program Files\\Microsoft VS Code\\Code.exe",
        "visual studio code": "C:\\Program Files\\Microsoft VS Code\\Code.exe",
        "code": "C:\\Program Files\\Microsoft VS Code\\Code.exe",
        "notepad": "notepad.exe",
        "calculator": "calc.exe",
        "paint": "mspaint.exe",
        "command prompt": "cmd.exe",
        "cmd": "cmd.exe",
        "task manager": "taskmgr.exe",
        "file explorer": "explorer.exe",
        "explorer": "explorer.exe",
        "settings": "ms-settings:",
    }

    if app_name in known_apps:
        target = known_apps[app_name]
        if target.startswith("http"):
            webbrowser.open(target)
        elif target.startswith("ms-"):
            os.startfile(target)
        else:
            if os.path.exists(target):
                os.startfile(target)
            else:
                try:
                    subprocess.Popen(target)
                except Exception:
                    return False
        return True

    for candidate in [app_name, f"{app_name}.exe", f"{app_name}.lnk"]:
        resolved = shutil.which(candidate)
        if resolved:
            subprocess.Popen([resolved])
            return True

    common_paths = [
        f"C:\\Program Files\\{app_name}\\{app_name}.exe",
        f"C:\\Program Files (x86)\\{app_name}\\{app_name}.exe",
    ]
    for path in common_paths:
        if os.path.exists(path):
            os.startfile(path)
            return True

    return False


# ---------------------------------------------------------------------------
# Tool implementations - each returns a short text result that gets fed back
# to Groq so it can phrase a natural spoken confirmation.
# ---------------------------------------------------------------------------
def tool_open_application(args):
    app_name = args.get("app_name", "").strip()
    if not app_name:
        return "No app name was provided."
    if open_application(app_name):
        return f"Successfully opened {app_name}."
    return f"Could not find or open {app_name}."


def tool_web_search(args):
    query = args.get("query", "").strip()
    if not query:
        return "No search query was provided."
    webbrowser.open(f"https://www.google.com/search?q={quote(query)}")
    return f"Opened a Google search for '{query}'."


def tool_wikipedia_lookup(args):
    topic = args.get("topic", "").strip()
    if not topic:
        return "No topic was provided."
    if wikipedia is None:
        return "The wikipedia library is not installed."
    try:
        summary = wikipedia.summary(topic, sentences=2)
        return summary
    except Exception as e:
        return f"Could not find a Wikipedia result for '{topic}' ({e})."


def tool_get_time(args):
    return f"The current time is {datetime.datetime.now().strftime('%H:%M:%S')}."


def tool_get_date(args):
    return f"Today's date is {datetime.datetime.now().strftime('%d %B %Y')}."


def tool_get_day(args):
    return f"Today is {datetime.datetime.now().strftime('%A')}."


def tool_play_youtube_song(args):
    song = args.get("song_name", "").strip()
    if not song:
        return "No song name was provided."
    try:
        if pywhatkit is not None:
            pywhatkit.playonyt(song)
            return f"Now playing {song} on YouTube."
        webbrowser.open(f"https://www.youtube.com/results?search_query={quote(song)}")
        return f"Opened YouTube search results for {song}. Install pywhatkit for direct autoplay."
    except Exception as e:
        return f"Could not play {song} on YouTube: {e}"


def tool_play_music(args):
    try:
        music_dir = os.path.expanduser("~\\Music")
        if not os.path.exists(music_dir):
            return "Music folder was not found."
        songs = os.listdir(music_dir)
        if not songs:
            return "No songs were found in the Music folder."
        if hasattr(os, "startfile"):
            os.startfile(os.path.join(music_dir, songs[0]))
            return f"Playing {songs[0]}."
        return "Music playback is not supported on this platform."
    except Exception as e:
        return f"Error playing music: {e}"


def tool_send_email(args):
    content = args.get("content", "").strip()
    if not content:
        return "No email content was provided."
    to = "ommyourEmail@gmail.com"
    try:
        sendEmail(to, content)
        return "The email has been sent."
    except Exception as e:
        return f"Failed to send the email: {e}"


def tool_exit_assistant(args):
    return "__EXIT__"


TOOL_DISPATCH = {
    "open_application": tool_open_application,
    "web_search": tool_web_search,
    "wikipedia_lookup": tool_wikipedia_lookup,
    "get_time": tool_get_time,
    "get_date": tool_get_date,
    "get_day": tool_get_day,
    "play_youtube_song": tool_play_youtube_song,
    "play_music": tool_play_music,
    "send_email": tool_send_email,
    "exit_assistant": tool_exit_assistant,
}


def handle_command(query):
    """Send the user's command to Groq. Groq decides - purely from intent,
    not fixed keywords - whether to call a tool (open app, search, time,
    etc.) or just reply directly."""
    q = query.strip()
    if not q:
        return False

    if groq_client is None:
        speak("Groq is not set up right now. Please check your API key.")
        return True

    conversation_history.append({"role": "user", "content": q})
    trimmed = conversation_history[-(MAX_HISTORY_TURNS * 2):]
    messages = [SYSTEM_PROMPT, *trimmed]

    try:
        response = groq_client.chat.completions.create(
            model=GROQ_MODEL,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            temperature=0.4,
            max_tokens=300,
        )
    except Exception as e:
        print(f"Groq API error: {e}")
        speak("Sorry, I ran into an error talking to the AI service.")
        return True

    msg = response.choices[0].message

    if not msg.tool_calls:
        reply = (msg.content or "").strip() or "Sorry, I didn't get that."
        conversation_history.append({"role": "assistant", "content": reply})
        print(f"Jarvis (AI): {reply}")
        speak(reply)
        return True

    # Groq wants to call one or more tools.
    assistant_tool_calls = []
    tool_result_messages = []
    exit_requested = False

    tool_names_requested = {tc.function.name for tc in msg.tool_calls}
    playing_youtube_song = "play_youtube_song" in tool_names_requested

    for tc in msg.tool_calls:
        name = tc.function.name
        try:
            args = json.loads(tc.function.arguments or "{}")
        except Exception:
            args = {}

        # Skip a redundant "open youtube" call if we're already about to
        # play a specific song there - avoids opening two tabs/windows.
        if (
            playing_youtube_song
            and name == "open_application"
            and "youtube" in args.get("app_name", "").lower()
        ):
            print(f"[tool call] {name}({args}) -> skipped (redundant, play_youtube_song will open it)")
            continue

        assistant_tool_calls.append(tc)

        func = TOOL_DISPATCH.get(name)
        if func is None:
            result = f"Unknown tool '{name}' requested."
        else:
            try:
                result = func(args)
            except Exception as e:
                result = f"Error running {name}: {e}"

        print(f"[tool call] {name}({args}) -> {result}")

        if result == "__EXIT__":
            exit_requested = True
            result = "Exiting the assistant now."

        tool_result_messages.append(
            {
                "role": "tool",
                "tool_call_id": tc.id,
                "name": name,
                "content": result,
            }
        )

    if not assistant_tool_calls:
        # Everything was skipped as redundant; nothing left to report.
        return True

    # Record the assistant's tool-call turn, then the tool results, in the
    # conversation history so the model has full context next turn.
    assistant_msg = {
        "role": "assistant",
        "content": msg.content or "",
        "tool_calls": [
            {
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.function.name,
                    "arguments": tc.function.arguments,
                },
            }
            for tc in assistant_tool_calls
        ],
    }
    conversation_history.append(assistant_msg)
    conversation_history.extend(tool_result_messages)

    # Ask Groq to turn the tool result(s) into a short natural spoken reply.
    follow_up_messages = [SYSTEM_PROMPT, *conversation_history[-(MAX_HISTORY_TURNS * 2 + 2):]]
    try:
        follow_up = groq_client.chat.completions.create(
            model=GROQ_MODEL,
            messages=follow_up_messages,
            temperature=0.4,
            max_tokens=200,
        )
        final_reply = (follow_up.choices[0].message.content or "").strip()
    except Exception as e:
        print(f"Groq follow-up error: {e}")
        final_reply = " ".join(m["content"] for m in tool_result_messages)

    if not final_reply:
        final_reply = " ".join(m["content"] for m in tool_result_messages)

    conversation_history.append({"role": "assistant", "content": final_reply})
    print(f"Jarvis (AI): {final_reply}")
    speak(final_reply)

    if exit_requested:
        speak("Goodbye Sir")
        return False

    return True


def main():
    wishMe()
    running = True
    while running:
        query = wait_for_wake_word()
        if not query:
            continue
        try:
            running = handle_command(query)
        except KeyboardInterrupt:
            speak("Goodbye Sir")
            break
        except Exception as e:
            print(f"Unexpected error: {e}")
            speak("Sorry, something went wrong. Let's try again.")


if __name__ == "__main__":
    main()
