# Ekospex

AI glasses for blind users. A Raspberry Pi Zero 2W on the frame streams the camera and microphone to the Gemini Live API and plays the spoken answer back. The wearer asks "what's in front of me?" and hears the answer.

**[Demo video](https://drive.google.com/file/d/1hjyLmLQ7yWKSJCTje1vCIpeBn7QkAOvE/view)**

## How it works

`eko.py` runs five asyncio tasks over one Gemini Live session (WebSocket, `google-genai`):

- **Camera:** one JPEG frame a second (OpenCV, at most 1024 px)
- **Microphone:** 16 kHz PCM audio (PyAudio)
- **Send:** a small queue that forwards frames and audio to the session
- **Receive:** audio replies from the model
- **Play:** 24 kHz audio to the speaker

It runs as a systemd service that starts on boot and restarts 10 seconds after a crash, so the glasses work without a screen or keyboard.

## Hardware

- Raspberry Pi Zero 2W
- Camera module, microphone, speaker
- 3D-printed frame, 18650 battery pack
- An internet connection

## Run it

```bash
git clone https://github.com/roshan-san/ekospex.git
cd ekospex
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
echo "GOOGLE_API_KEY=your-key" > .env
python eko.py
```

To start it on boot (the service file expects the repo at `/home/admin/ekospex`):

```bash
sudo cp ekospex.service /etc/systemd/system/
sudo systemctl enable --now ekospex.service
journalctl -u ekospex.service -f   # logs
```

## Versions

- **main (v1, 2025):** `gemini-2.0-flash-live-001`
- **v2 branch (in progress):** moves to `gemini-3.1-flash-live-preview`, with interruptible playback and scene descriptions. Next: measured latency (end of question → first audio) and cost per hour.
