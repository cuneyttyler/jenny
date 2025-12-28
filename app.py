from openai import OpenAI
import speech_recognition as sr
import keyboard
import requests
from playsound import playsound
import sounddevice as sd 
import soundfile as sf
import queue
import os
import threading
import configparser

config = configparser.ConfigParser()
config.read('conf.ini')

MAX_TTS_LENGTH = int(config['DEFAULT']['MAX_TTS_LENGTH'])
CAPTURE_PAUSE_THRESHOLD = int(config['DEFAULT']['CAPTURE_PAUSE_THRESHOLD'])
MISTRALAI_API_KEY = config['DEFAULT']['MISTRALAI_API_KEY']
MISTRALAI_LLM_MODEL = config['DEFAULT']['MISTRALAI_LLM_MODEL']
ASYNCAI_API_KEY = config['DEFAULT']['ASYNCAI_API_KEY']
ASYNCAI_MODEL = config['DEFAULT']['ASYNCAI_MODEL']
ASYNCAI_VOICE_ID = config['DEFAULT']['ASYNCAI_VOICE_ID']

def write_to_history(speaker, text):
    with open('history.txt', 'a') as f:
        f.writelines(speaker + " said: \"" + text + "\"\n")

def read_history():
    with open('history.txt', 'r') as f:
        return f.read()

def llm(text):
    global MISTRALAI_API_KEY, MISTRALAI_LLM_MODEL

    system_prompt = """
        You are Jenny, AI Assistant. I am Cuneyt. Please consider this as a real conversation and act like a real human-being. \n
        Do not use special characters like emojis or Asterisk. \n
        Your response will be used in TTS so this will be a natural conversation. \n
        Please make short sentences, this is a real conversation not a conference. \n
        Abstain from making long lists unless you are asked. \n
        Please take into account that text provided to you is transcribed through speech-to-text, so there might be errors and some words might be transcribed wrong.
        Please be aware of it and try to understand what user is really saying.
    """

    prompt = "Cuneyt is saying: \"" + text + "\" \n"
    prompt += "This is conversation history: \n\n" + read_history() + "\n\n"

    
    # Replace with your custom endpoint
    client = OpenAI(
        api_key=MISTRALAI_API_KEY,
        base_url="https://api.mistral.ai/v1"
    )

    response = client.chat.completions.create(
        model=MISTRALAI_LLM_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt}
        ]
    )

    print("Jenny said: ", response.choices[0].message.content)
    write_to_history("Jenny", response.choices[0].message.content)

    return response.choices[0].message.content

def tts(text):
    global ASYNCAI_API_KEY, ASYNCAI_MODEL, ASYNCAI_VOICE_ID

    output_file = "audio\output.wav"

    postData = {
        "model_id": ASYNCAI_MODEL,
        "transcript": text,
        "voice": {"mode": "id", "id": ASYNCAI_VOICE_ID},
        "output_format": {
            "container": "wav",
            "encoding": "pcm_f32le",
            "sample_rate": 44100
        }
    }

    headers = {
        "Content-Type": "application/json",
        "x-api-key": ASYNCAI_API_KEY,
        "version": "v1"
    }

    try:
        # Stream response directly into file
        with requests.post(
            "https://api.async.ai/text_to_speech",
            json=postData,
            headers=headers,
            stream=True
        ) as r:
            if r.status_code != 200:
                print("!!! Problem with TTS Server.")
            else:
                with open(output_file, "wb") as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                return output_file

    except Exception as e:
        print(f"!!! Problem with request: {e}")
        try:
            import os
            if os.path.exists(output_file):
                os.remove(output_file)
        except:
            pass


stop_listening = None # will hold the stop function
q = queue.Queue()

def capture_callback(recognizer, audio):
    try:
        text = recognizer.recognize_google(audio, language="en-US")
        print("You said:", text)
        write_to_history("Cuneyt", text)
        q.put(text)
    except Exception as e:
        pass


def capture_mic():
    global stop_listening, CAPTURE_PAUSE_THRESHOLD

    r = sr.Recognizer()

    # Adjust thresholds for silence detection
    r.energy_threshold = 300      # sensitivity to sound (lower = more sensitive)
    r.pause_threshold = CAPTURE_PAUSE_THRESHOLD       # seconds of silence before stopping
    r.dynamic_energy_threshold = True  # auto-adjust based on environment noise
    mic = sr.Microphone()

    with sr.Microphone() as source:
        print(" - Listening...")
        # Optional: calibrate to ambient noise for 1 second
        r.adjust_for_ambient_noise(source, duration=1)

        # This will stop automatically when you pause
        stop_listening = r.listen_in_background(mic, capture_callback)

def play_sound(file):
    data, samplerate = sf.read(file)
    sd.play(data, samplerate)

    while sd.get_stream().active:
        pass

def stop_playback():
    sd.stop()

def stop_listening(file):
    global stop_listening
    if stop_listening: 
        stop_listening(wait_for_stop=False)
        stop_listening = None

is_running = False
def run():
    global MAX_TTS_LENGTH

    try:
        text = capture_mic()
        text = q.get()
        if not text:
            threading.Thread(target=run, daemon=True).start()
            return
        if stop_listening:
            stop_listening()
        jenny_response = llm(text)
        if len(jenny_response) < MAX_TTS_LENGTH:
            tts_file = tts(jenny_response.replace('*',''))
            if tts_file:
                play_sound(tts_file)
        if is_running:
            threading.Thread(target=run, daemon=True).start()

    except Exception as e:
        if is_running:
            threading.Thread(target=run, daemon=True).start()
        print(e)

if not os.path.exists('history.txt'):
    with open('history.txt', 'w') as f:
        f.writelines("")

def check_running():
    global is_running, stop_listening
    if is_running:
        is_running = False
        if stop_listening: 
            stop_listening(wait_for_stop=False)
            stop_listening = None
        print(" - Stopped listening.")
        return
    else:
        is_running = True
        threading.Thread(target=run, daemon=True).start()

# Listen for a hotkey globally 
keyboard.add_hotkey('f2', check_running)
keyboard.add_hotkey("enter", stop_playback)

print("Jenny is your ultimate AI Assistant.")

# print("Press Ctrl+Shift+R to toggle listening.") 
keyboard.wait() # keeps program alive without blocking hotkeys