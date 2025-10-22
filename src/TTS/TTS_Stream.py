import asyncio
import inspect
import threading

import websockets
import json
import os
import base64
from openai import OpenAI
from pydub import AudioSegment
import io
from src.LLM.LLM_Implementations import gpt_threads_stream

ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
client = OpenAI(api_key=OPENAI_API_KEY)

OUTPUT_FILE = "output_audio.wav"  # Change to .wav if needed


async def text_to_speech(stream_in, voice_id):
    uri = f"wss://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream-input?model_id=eleven_turbo_v2"

    try:
        async with websockets.connect(uri) as websocket:
            print("Connected!")

            # Send initial payload
            payload = {
                "xi_api_key": ELEVENLABS_API_KEY,
                "text": " ",
                "voice_settings": {"stability": 0.5, "similarity_boost": 0.8},
                "generation_config": {"chunk_length_schedule": [120, 160, 250, 290]}
            }

            await websocket.send(json.dumps(payload))
            if inspect.isasyncgen(stream_in):
                async for text in stream_in:
                    await websocket.send(json.dumps({"text": text}))
            else:
                for text in stream_in:
                    await websocket.send(json.dumps({"text": text}))
            await websocket.send(json.dumps({"text": ""}))  # Send end signal

            print("Text sent! Waiting for response...")

            audio_data = b""  # Store raw audio bytes

            while True:
                response = await websocket.recv()
                response_json = json.loads(response)

                if "audio" in response_json and response_json["audio"]:
                    audio_chunk = base64.b64decode(response_json["audio"])
                    audio_data += audio_chunk  # Append chunk to final audio
                    print("Received audio chunk...")

                elif response_json.get("isFinal"):
                    print("Final response received, saving audio...")
                    break  # Exit the loop once final chunk is received

            # Convert MP3 bytes to WAV format
            audio_stream = io.BytesIO(audio_data)
            audio_segment = AudioSegment.from_mp3(audio_stream)
            audio_segment = audio_segment.set_frame_rate(16000).set_channels(1).set_sample_width(2)

            # Save as WAV
            audio_segment.export(OUTPUT_FILE, format="wav")

            print(f"Audio saved as: {OUTPUT_FILE}")
            return OUTPUT_FILE

    except websockets.exceptions.ConnectionClosed as e:
        print(f"WebSocket Closed: {e.code} - {e.reason}")
    except Exception as e:
        print(f"WebSocket Error: {e}")


def setOutputFile(output_file):
    global OUTPUT_FILE
    OUTPUT_FILE = output_file

async def testTTS_streamed():
    voice_id = "nzeAacJi50IvxcyDnMXa"

    stream_out = gpt_threads_stream.stream_response(threadId=client.beta.threads.create().id,
                                                    NPCid=3, text="Hello Calab",
                                                    api_messages={}, messages_lock=threading.Lock())

    await text_to_speech(stream_out, voice_id)
