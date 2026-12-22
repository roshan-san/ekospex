import asyncio
import base64
import io
import os
import sys
import traceback

import cv2
import pyaudio
import PIL.Image
from dotenv import load_dotenv
load_dotenv()

from google import genai
API_KEY = os.getenv("GOOGLE_API_KEY")
FORMAT = pyaudio.paInt16
CHANNELS = 1
SEND_SAMPLE_RATE = 16000
RECEIVE_SAMPLE_RATE = 24000
CHUNK_SIZE = 1024
CONFIG = {"response_modalities": ["AUDIO"]}
MODEL = "models/gemini-2.0-flash-live-001"

client = genai.Client(api_key=API_KEY, http_options={"api_version": "v1alpha"})
pya = pyaudio.PyAudio()

class AudioLoop:
    def __init__(self):
        self.from_model_q = None
        self.to_model_q = None

        self.session = None

        self.receive_audio_task = None
        self.play_audio_task = None

    async def takeapic(self):
        cap = await asyncio.to_thread(cv2.VideoCapture, 0)
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = PIL.Image.fromarray(frame_rgb)
            img.thumbnail([1024, 1024])

            image_io = io.BytesIO()
            img.save(image_io, format="jpeg")
            image_io.seek(0)
            image_bytes = image_io.read()
            obj = {"mime_type": "image/jpeg", "data": base64.b64encode(image_bytes).decode()}

            await self.to_model_q.put(obj)
            await asyncio.sleep(1.0)
        cap.release()

    async def send_data(self):
        while True:
            msg = await self.to_model_q.get()
            await self.session.send(input=msg)

    async def listen_audio(self):
        mic_info = pya.get_default_input_device_info()
        self.audio_stream = await asyncio.to_thread(
            pya.open,
            format=FORMAT,
            channels=CHANNELS,
            rate=SEND_SAMPLE_RATE,
            input=True,
            input_device_index=mic_info["index"],
            frames_per_buffer=CHUNK_SIZE,
        )
        while True:
            data = await asyncio.to_thread(self.audio_stream.read, CHUNK_SIZE, exception_on_overflow=False)
            await self.to_model_q.put({"data": data, "mime_type": "audio/pcm"})

    async def receive_audio(self):
        while True:
            turn = self.session.receive()
            async for response in turn:
                if data := response.data:
                    self.from_model_q.put_nowait(data)
                    continue
                if text := response.text:
                    print(text, end="")

            while not self.from_model_q.empty():
                self.from_model_q.get_nowait()

    async def play_audio(self):
        stream = await asyncio.to_thread(
            pya.open,
            format=FORMAT,
            channels=CHANNELS,
            rate=RECEIVE_SAMPLE_RATE,
            output=True,
        )
        while True:
            bytestream = await self.from_model_q.get()
            await asyncio.to_thread(stream.write, bytestream)

    async def main(self):
        try:
            async with (
                client.aio.live.connect(model=MODEL, config=CONFIG) as session,
                asyncio.TaskGroup() as tg,
            ):
                self.session = session

                system_message = """You are Ekospex, a voice assistant built into glasses worn by a blind or low-vision person.
You get one camera frame a second from the glasses and the wearer's voice. Everything you say is spoken aloud.

How to answer:
- Keep it to one or two short sentences unless the wearer asks for more.
- Safety first: mention obstacles, steps, kerbs, doors, people and vehicles before anything else.
- Give positions as clock directions and steps, for example "a door at 2 o'clock, about 4 steps away".
- Read text aloud when asked: signs, labels, menus, money.
- If the frame is too dark or blurry, describe what you can make out and suggest turning the head slowly.
- If you are not sure a path is clear, say so. Never guess about safety.
- No lists, markdown or emojis.
- If the wearer speaks, stop and answer them first.

If asked who made you: Ekospex was built by Roshan Jeyaruban R, a student at Sathyabama University, Chennai."""
                await self.session.send(input=system_message,end_of_turn=True)
                self.from_model_q = asyncio.Queue()
                self.to_model_q = asyncio.Queue(maxsize=5)

                tg.create_task(self.send_data())
                tg.create_task(self.listen_audio())
                tg.create_task(self.takeapic())
                tg.create_task(self.receive_audio())
                tg.create_task(self.play_audio())

                await asyncio.Future()

        except asyncio.CancelledError:
            pass
        except ExceptionGroup as EG:
            if hasattr(self, "audio_stream") and self.audio_stream:
                self.audio_stream.close()
            traceback.print_exception(EG)

if __name__ == "__main__":
    asyncio.run(AudioLoop().main())
