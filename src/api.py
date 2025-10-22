import os
import time
import threading
import asyncio
from threading import Thread

from flask import Flask, Response, request, jsonify
from openai import OpenAI

from src.LLM.LLM_Implementations import (
    gpt_non_beta,
    groq_streamed,
    gpt_threads,
    gpt_threads_stream,
)
from src.LLM.instructions import getInstructions
from src.execution_Location import resolve_install_path
from src.translate_functions import (
    extract_function_strings_from_python_file,
    extract_functions_from_file,
)
from src.Database import NPC_db, conversation_db, global_stats_db
from src.Whisper.local import transcribe_audio
from src.TTS.TTS_Stream import text_to_speech, setOutputFile
import src.memory_fade as memory_fade

import logging

# ─── Setup ───────────────────────────────────────────────────────────

app = Flask(__name__)
logger = logging.getLogger("mnemosyne.api")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
client = OpenAI(api_key=OPENAI_API_KEY)

# Thread-safe data containers
messages: dict[str, list[tuple[int, str]]] = {}
messages_lock = threading.RLock()

processes: list[Thread] = []
processes_lock = threading.Lock()

memory_fade_thread: Thread
shutdown_event = threading.Event()

# ─── Core Logic ───────────────────────────────────────────────────────


def conversation_post_processing(npc_id: int, threadId: str, conversation: str):
    """
    Performs NPC state updates after a conversation.

    Calls an LLM with instructions to adjust relationship values,
    romantic interest, mood, and opinion drift based on the
    provided conversation.

    Args:
        npc_id (int): ID of the NPC involved.
        threadId (str): The thread ID for tracking.
        conversation (str): The full conversation text.
    """
    npc_name = NPC_db.fetch_npc_name(npc_id)
    player_name = NPC_db.fetch_npc_name(0)

    instructions = f"""
    You are roleplaying as {npc_name}, a character with unique opinions, emotions, and relationships.

    Your task is to analyze the recently completed conversation thread and update {npc_name}'s internal state based on what transpired.

    You must:
    1. Update {npc_name}'s relationship toward the player. Consider whether the interaction made them like or dislike the player more.
    2. Update {npc_name}'s romantic feelings toward the player, if relevant. Decide if romantic interest has increased or decreased.
    3. Reflect on whether {npc_name}'s opinions on any subjects have shifted. Apply opinion drifts where appropriate.
    4. Update {npc_name}'s mood based on the emotional impact of the conversation.

    Be consistent with {npc_name}'s personality, backstory, and relationships. Subtle changes are common; strong changes should only occur after highly impactful conversations.
    The player's name is {player_name}.
    """

    try:
        logger.info("Post-processing conversation for NPC %s in thread %s", npc_name, threadId)
        output = asyncio.run(
            gpt_threads.GPT_with_tools(
                instructions=instructions,
                function_strings=extract_function_strings_from_python_file(
                    os.path.join(resolve_install_path(), "src/LLM/LLM_Functions/PostConversationLLMFunctions.py")
                ),
                threadId=client.beta.threads.create().id,
                inputValue=conversation,
                functions=extract_functions_from_file(
                    os.path.join(resolve_install_path(), "src/LLM/LLM_Functions/PostConversationLLMFunctions.py")
                ),
                client=client,
                additional_params={'npc_id': npc_id, 'thread_id': threadId},
            )
        )
        logger.info("Post-processing result: %s", output.data[0].content[0].text.value)
    except Exception as e:
        logger.exception("Error during conversation post-processing: %s", str(e))


@app.route('/sendText', methods=['POST'])
def send_text_api():
    """
    Debug-only API endpoint to stream a response from the selected LLM.

    Required POST JSON:
        - threadId: unique conversation thread ID
        - NPCid: target NPC
        - text: input text from the user
        - LLM: integer selector (0 = GPT, 1 = Groq)

    Returns:
        Flask Response streaming text/plain chunks from the LLM.
    """
    try:
        data = request.json
        threadId = data.get("threadId")
        NPCid = data.get("NPCid")
        text = data.get("text")
        LLM = data.get("LLM")

        if not threadId or not NPCid or not text or not LLM:
            return jsonify({"error": "Missing required parameters"}), 400

        logger.info("Received /sendText request: threadId=%s, NPCid=%s, LLM=%s", threadId, NPCid, LLM)

        if LLM == 0:
            logger.debug("Dispatching to gpt_threads_stream")
            return Response(
                gpt_threads_stream.stream_response(threadId, NPCid, text, messages, messages_lock),
                mimetype="text/plain"
            )
        elif LLM == 1:
            logger.debug("Dispatching to groq_streamed")
            return Response(
                groq_streamed.Groq_stream_with_tools(
                    instructions=getInstructions(NPCid, thread_id=threadId),
                    function_strings=extract_function_strings_from_python_file(
                        os.path.join(resolve_install_path(), "src/LLM/LLM_Functions/conversation_functions.py")
                    ),
                    threadId=threadId,
                    inputValue=text,
                    functions=extract_functions_from_file(
                        os.path.join(resolve_install_path(), "src/LLM/LLM_Functions/conversation_functions.py")
                    ),
                    npc_id=NPCid,
                    api_messages=messages,
                    messages_lock=messages_lock,
                ),
                mimetype="text/plain"
            )
        else:
            logger.warning("Invalid LLM selector received: %s", LLM)
            return jsonify({"error": "Invalid LLM input"}), 400

    except Exception as e:
        logger.exception("Error while handling /sendText request")
        return jsonify({"error": "Internal server error"}), 500


def has_outstanding_requests():
    """
    Checks if any background thread (e.g., async processing, audio tasks) is still running.

    Returns:
        bool: True if any thread in `processes` is alive.
    """
    with processes_lock:
        # Clean out any dead threads first
        processes[:] = [t for t in processes if t.is_alive()]
        if processes:
            for thread in processes:
                logger.info("[SHUTDOWN CHECK] Thread '%s' is still running.", thread.name)
            return True

    logger.info("[SHUTDOWN CHECK] No active threads remaining.")
    return False


def shutdown():
    """
    Coordinates a graceful shutdown of the Mnemosyne system.

    Steps:
        1. Signals all components (memory fade, etc.) to shut down.
        2. Waits for background threads to complete.
        3. Joins on the memory fade thread if necessary.
        4. Force-exits if shutdown times out.
    """
    try:
        logger.info("[SHUTDOWN] Shutdown process initiated...")

        # Signal all running components to stop
        shutdown_event.set()
        memory_fade.stop_event.set()
        logger.info("[SHUTDOWN] Shutdown event set. Memory fade thread notified.")

        # Allow threads to clean up
        timeout = 30  # seconds
        start_time = time.time()

        while has_outstanding_requests():
            if time.time() - start_time > timeout:
                logger.warning("[SHUTDOWN] Timeout reached while waiting for threads. Forcing shutdown...")
                exit_system()
            logger.info("[SHUTDOWN] Waiting for outstanding requests to finish...")
            time.sleep(1)

        # Wait for memory fade thread if it's still active
        if memory_fade.is_sleeping:
            logger.info("[SHUTDOWN] Memory fade thread is idle. Proceeding with shutdown.")
        else:
            remaining_time = max(0.0, timeout - (time.time() - start_time))
            logger.info("[SHUTDOWN] Waiting for memory fade thread to terminate (%.1f sec)...", remaining_time)
            memory_fade_thread.join(timeout=remaining_time)

        logger.info("[SHUTDOWN] Shutdown complete. Exiting gracefully.")
        exit_system()

    except Exception as e:
        logger.exception("[SHUTDOWN] Unexpected error during shutdown: %s", str(e))
        exit_system()


def exit_system():
    """
    Forcefully terminates the Python interpreter. Bypasses cleanup.
    Use only when all cleanup is already handled or failed.
    """
    logger.info("[EXIT SYSTEM] Terminating process.")
    os._exit(0)


def generate_text_sound(choice: int):
    """
    Handles a full voice-to-voice LLM interaction pipeline:
    1. Transcribes an audio file into text
    2. Feeds the text to the selected LLM
    3. Streams the LLM output to text-to-speech
    4. Returns the generated audio file path in JSON

    Args:
        choice (int): LLM backend selector (0 = GPT, 1 = Groq)

    Returns:
        Flask JSON response containing path to generated audio
    """
    try:
        if shutdown_initiated():
            logger.warning("Request blocked: shutdown is in progress.")
            return jsonify({"error": "Shutdown initiated"}), 500

        data = request.json
        threadId = data.get("threadId")
        NPCid = data.get("NPCid")
        GPT_model = data.get("GPT_model")
        file_location = data.get("file_location")

        # Basic validation
        if not threadId or not NPCid or not file_location:
            logger.warning("Missing required parameters in /generate_text_sound request: %s", data)
            return jsonify({"error": "Missing required parameters"}), 400

        logger.info("Starting transcription for file: %s", file_location)
        text = transcribe_audio(file_location)
        logger.info("Transcription complete. Result: \"%s\"", text)

        # Select LLM streaming source
        if choice == 0:
            logger.info("Using GPT-based response stream")
            stream = gpt_threads_stream.stream_response(
                threadId, NPCid, text, messages, messages_lock, model=GPT_model
            )
        elif choice == 1:
            logger.info("Using Groq-based response stream")
            stream = groq_streamed.Groq_stream_with_tools(
                instructions=getInstructions(NPCid, thread_id=threadId),
                function_strings=extract_function_strings_from_python_file(
                    os.path.join(resolve_install_path(), "src/LLM/LLM_Functions/conversation_functions.py")
                ),
                threadId=threadId,
                inputValue=text,
                functions=extract_functions_from_file(
                    os.path.join(resolve_install_path(), "src/LLM/LLM_Functions/conversation_functions.py")
                ),
                npc_id=NPCid,
                api_messages=messages,
                messages_lock=messages_lock,
            )
        else:
            logger.warning("Invalid LLM choice: %s", choice)
            return jsonify({"error": "Invalid LLM choice"}), 400

        logger.info("Streaming response to text-to-speech system...")
        voice_id = NPC_db.fetch_npc_voice_id(npc_id=NPCid)
        audio_file = asyncio.run(text_to_speech(stream_in=stream, voice_id=voice_id))
        logger.info("Audio generation complete: %s", audio_file)

        return jsonify({"audio_file": audio_file})

    except Exception as e:
        logger.exception("Error generating text-to-speech response")
        return jsonify({"error": "An unexpected error occurred while generating sound."}), 500

def submit_conversations():
    """
    Handles the finalization of all active conversations:
    - Summarizes each thread
    - Stores memory in the conversation DB
    - Triggers NPC post-processing
    - Cleans up its thread from the `processes` list
    """
    try:
        with messages_lock:
            local_messages = dict(messages)

        for thread_id, message_list in local_messages.items():
            logger.info("Finalizing conversation thread: %s", thread_id)

            gpt_messages = []
            conversation = []

            for npc_id, content in message_list:
                gpt_messages.append({"role": "user", "content": content})
                conversation.append(content)

            # Step 1: Summarize conversation topic
            try:
                topic = gpt_non_beta.GPT_non_thread(
                    instructions="summarize the topic of the conversation, in one sentence",
                    messages=gpt_messages,
                    client=client
                )
                logger.info("Conversation topic for thread %s: %s", thread_id, topic)
                conversation_db.update_conversation_topic(thread_id=thread_id, new_topic=topic)
            except Exception as e:
                logger.exception("Failed to summarize conversation for thread %s: %s", thread_id, str(e))
                continue  # Skip the rest of this thread to avoid broken memory inserts

            # Step 2: Determine unique NPCs involved
            npc_ids = list({npc_id for npc_id, _ in message_list if npc_id != 0})

            for npc_id in npc_ids:
                logger.info("Processing memory and post-processing for NPC ID %s in thread %s", npc_id, thread_id)

                try:
                    for i, (speaker_id, content) in enumerate(message_list):
                        conversation_db.insert_conversation_memory(
                            npc_id=npc_id,
                            thread_id=thread_id,
                            order=i,
                            content=content,
                            speaker_id=speaker_id
                        )
                    conversation_post_processing(
                        npc_id=npc_id,
                        threadId=thread_id,
                        conversation=str(conversation)
                    )
                except Exception as e:
                    logger.exception(
                        "Error during DB insert or post-processing for NPC %s in thread %s: %s",
                        npc_id, thread_id, str(e)
                    )
                    continue

    finally:
        current_thread = threading.current_thread()
        with processes_lock:
            if current_thread in processes:
                processes.remove(current_thread)
                logger.info("[THREAD CLEANUP] Removed thread '%s' from processes.", current_thread.name)


def shutdown_initiated():
    return shutdown_event.is_set()

@app.route('/generate', methods=['POST'])
def generate():
    """
    Initializes a new conversation thread and registers participating NPCs.

    Example expected POST JSON:
        {
            "NPCids": [1, 2, 3]  # List of NPC IDs (integers). Do not include 0 (player).
        }

    Returns:
        JSON with generated thread ID or error message.
    """
    try:
        thread_id = client.beta.threads.create().id
        data = request.json

        if "NPCids" not in data:
            logger.warning("Missing 'NPCids' field in /generate request")
            return jsonify({"error": "Missing required field: 'NPCids'"}), 400

        npc_ids = data["NPCids"]

        if not isinstance(npc_ids, list) or not all(isinstance(i, int) for i in npc_ids):
            logger.warning("Invalid format for 'NPCids': %s", npc_ids)
            return jsonify({"error": "'NPCids' must be a list of integers"}), 400

        logger.info("Creating new conversation thread: %s", thread_id)

        # Insert base conversation record
        conversation_db.insert_conversation(
            thread_id=thread_id,
            next_order=0,
            topic="",
            timestamp=global_stats_db.get_game_time()
        )

        # Register participating NPCs (excluding player ID 0)
        for npc_id in npc_ids:
            if npc_id == 0:
                continue
            conversation_db.insert_NPC_to_Con(thread_id=thread_id, npc_id=npc_id)
            logger.debug("Linked NPC %s to conversation thread %s", npc_id, thread_id)

        return jsonify({"message": "generation successful", "threadId": thread_id})

    except Exception as e:
        logger.exception("Error generating new conversation thread")
        return jsonify({"error": "Failed to generate conversation"}), 500


@app.route('/end_Conversation', methods=['POST'])
def end_conversation():
    """
    Triggers background processing of the current conversation.

    Starts a thread that handles:
        - Summarizing the conversation
        - Storing memory entries
        - Running NPC post-processing

    Returns:
        JSON confirmation if the thread was successfully started,
        or an error message.
    """
    if shutdown_initiated():
        logger.warning("Conversation submission blocked: shutdown in progress.")
        return jsonify({"error": "Shutdown initiated"}), 500

    try:
        submit_thread = threading.Thread(
            target=submit_conversations,
            name="SubmitConversationsThread"
        )
        submit_thread.start()

        with processes_lock:
            processes.append(submit_thread)

        logger.info("SubmitConversationsThread started and added to processes.")
        return jsonify({"message": "Conversation submission started."})

    except Exception as e:
        logger.exception("Failed to start SubmitConversationsThread")
        return jsonify({"error": "Failed to initiate conversation submission"}), 500



@app.route('/generate_response_GPT', methods=['POST'])
def generate_response_GPT():
    """
    Entry point for generating an LLM response using GPT (e.g., OpenAI).

    Expects POST JSON:
        {
            "threadId": str,          # Required
            "NPCid": int,             # Required
            "file_location": str,     # Required
            "GPT_model": str          # Optional (defaults to "gpt-4o-mini")
        }

    Returns:
        JSON with audio file path or error message.
    """
    logger.info("Received request: /generate_response_GPT")
    return generate_text_sound(0)


@app.route('/generate_response_Groq', methods=['POST'])
def generate_response_Groq():
    """
    Entry point for generating an LLM response using Groq.

    Expects POST JSON:
        {
            "threadId": str,         # Required
            "NPCid": int,            # Required
            "file_location": str     # Required
        }

    Returns:
        JSON with audio file path or error message.
    """
    logger.info("Received request: /generate_response_Groq")
    return generate_text_sound(1)


@app.route('/start_game', methods=['POST'])
def start_game():
    """
    Initializes a new game session.

    Expected POST JSON:
        {
            "current_game_time": int,
            "output_file": str
        }

    This:
    - Records the in-game start time
    - Sets up the TTS output file
    - Starts the memory fading background thread

    Returns:
        JSON message confirming game startup
    """
    global memory_fade_thread
    try:
        if shutdown_initiated():
            logger.warning("Start game blocked: shutdown in progress.")
            return jsonify({"error": "Shutdown initiated"}), 500

        data = request.json
        in_game_time = data.get("current_game_time")
        output_file = data.get("output_file")

        if not in_game_time or not output_file:
            logger.warning("Missing required fields in /start_game: %s", data)
            return jsonify({"error": "Missing required fields: 'current_game_time' and/or 'output_file'"}), 400

        logger.info("Starting game with time: %s, output file: %s", in_game_time, output_file)

        setOutputFile(output_file)
        global_stats_db.start_game(in_game_time)

        memory_fade_thread = memory_fade.start_memory_fade_thread()
        logger.info("Memory fade thread started successfully.")

        return jsonify({"message": "Game started."}), 200

    except Exception as e:
        logger.exception("Error while starting game")
        return jsonify({"error": "Failed to start game"}), 500


@app.route('/end_game', methods=['POST'])
def end_game():
    """
    Initiates the shutdown sequence for the Mnemosyne system.

    Returns:
        JSON confirmation if shutdown was successfully triggered.
    """
    try:
        if shutdown_initiated():
            logger.warning("Shutdown already initiated. Ignoring duplicate /end_game call.")
            return jsonify({"error": "Shutdown already initiated"}), 500

        shutdown_event.set()
        logger.info("Shutdown event flag set.")

        shutdown_thread = threading.Thread(target=shutdown, name="ShutdownThread")
        shutdown_thread.start()

        logger.info("[END_GAME] Shutdown thread started. Notifying engine.")
        return jsonify({"message": "Shutdown initiated"}), 200

    except Exception as e:
        logger.exception("Error while initiating shutdown")
        return jsonify({"error": "Failed to initiate shutdown"}), 500


@app.route('/ping', methods=['GET'])
def ping():
    """
    Simple health check endpoint to verify the server is up.
    """
    return jsonify({"status": "ready"}), 200


def launch():
    """
    Launches the Flask server in threaded mode (intended for production).
    """
    logger.info("Launching Mnemosyne API server.")
    app.run(threaded=True)

if __name__ == '__main__':
    logger.info("Running Mnemosyne in debugging mode.")
    app.run(debug=True, threaded=True)
