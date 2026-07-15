# Jarvis Voice Assistant

## Setup

1. Install Python 3.13 (recommended, for best voice library support).

2. Install dependencies:
   ```
   pip install -r requirements.txt
   ```

   Note (Windows): if `PyAudio` fails to install via pip, download the matching
   prebuilt wheel from https://www.lfd.uci.edu/~gohlke/pythonlibs/#pyaudio
   and install it with `pip install <wheel_file>.whl`, or use:
   ```
   pip install pipwin
   pipwin install pyaudio
   ```

3. Set your Groq API key as an environment variable (Windows PowerShell):
   ```
   setx GROQ_API_KEY "your-key-here"
   ```
   Restart your terminal/VS Code afterward so it picks up the new variable.

4. If you want email sending to work, update `sendEmail()` in `jarvis.py` with
   your own Gmail address and an App Password (not your regular password) —
   do not hardcode real credentials in shared code.

## Run

```
python jarvis.py
```

If no microphone/voice libraries are available, it will fall back to typed
text commands automatically.

## Notes

- `ensure_correct_python()` expects Python 3.13 at a specific path
  (`C:\Users\nisha\AppData\Local\Python\pythoncore-3.13-64\python.exe`).
  Edit that path in `jarvis.py` if your Python 3.13 install lives elsewhere,
  or delete the check entirely if you don't need the auto-relaunch behavior.
- The original snippet you sent cut off mid-function (inside the tool-call
  loop, with no `main()`). I completed the tool-call handling and added a
  `main()` entry point so the script runs end-to-end.
