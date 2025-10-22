import threading
import time
import random
import asyncio
import os
import logging
from openai import OpenAI
from src.Database import conversation_db, NPC_db, relationship_db, global_stats_db
from src.LLM.LLM_Implementations.gpt_threads import GPT_with_tools
import src.translate_functions as translate_functions
from src.execution_Location import resolve_install_path

logger = logging.getLogger("mnemosyne.memory")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
client = OpenAI(api_key=OPENAI_API_KEY)

FORGET_PROBABILITY = 0.2
FORGOTTEN_TEXT = "Reply forgotten."
is_sleeping = False
stop_event = threading.Event()


def fade_memory(npc_id: int, thread_id: str, stage: int):
    """
    Applies memory fading logic based on the current stage.

    - Stage 5: Conversation moves from short-term to long-term; full replies are summarized by an LLM.
    - Stage 4: Memory becomes self-serving; LLM alters conversation to be more flattering to the NPC.
    - Stage 3: Some replies are forgotten randomly (but replaced with a "Reply forgotten." placeholder).
    - Stage 2: Conversation is reduced to topic & stances; LLM condenses it further.
    - Stage 1: Memory is erased entirely from Long-Term Memory & Conversations.

    :param npc_id: The ID of the NPC.
    :param thread_id: The current conversation thread.
    :param stage: The current fading stage.
    """
    try:
        conversation_content = conversation_db.fetch_conversation_content(npc_id, thread_id)
        if not conversation_content:
            logger.debug("No content found for NPC %s in thread %s. Skipping fade.", npc_id, thread_id)
            return

        conversation_members = conversation_db.fetch_conversation_members(npc_id=npc_id, thread_id=thread_id)
        conversation_db.delete_conversation_memory(thread_id=thread_id, npc_id=npc_id)

        instructions = ""

        if stage == 5:
            logger.info("Fading stage 5: summarizing replies for NPC %s, thread %s", npc_id, thread_id)
            instructions = (
                "Individually summarize each reply in the conversation..."
            )

        elif stage == 4:
            logger.info("Fading stage 4: rewriting conversation with self-serving bias for NPC %s", npc_id)
            conversation_members.remove(npc_id)
            attitude_summary = ""

            for member_id in conversation_members:
                member_name = NPC_db.fetch_npc_name(member_id)
                attitude_data = relationship_db.fetch_npc_attitude(npc_id, member_id)
                attitude_description = attitude_data.get("Attitude", "Unknown")
                attitude_summary += f"{member_name}: {attitude_description}\n"

            npc_name = NPC_db.fetch_npc_name(npc_id)

            instructions = (
                f"Modify the conversation to present {npc_name} in a slightly more flattering light..."
                f"Here are {npc_name}'s attitudes towards the other participants:\n{attitude_summary}\n\n"
            )

        elif stage == 3:
            logger.info("Fading stage 3: probabilistic forgetting for NPC %s", npc_id)
            filtered_content = []
            for i, reply in enumerate(conversation_content):
                if random.random() > FORGET_PROBABILITY:
                    filtered_content.append((i, reply["Content"], reply["Speaker_ID"]))
                else:
                    filtered_content.append((i, FORGOTTEN_TEXT, reply["Speaker_ID"]))

            for i, (order, content, speaker_id) in enumerate(filtered_content):
                conversation_db.insert_conversation_memory(npc_id, thread_id, i, content, speaker_id)
            return  # No LLM call required

        elif stage == 2:
            logger.info("Fading stage 2: summarizing to topic + stances for NPC %s", npc_id)
            instructions = (
                "Condense the conversation into a short summary..."
            )

        elif stage == 1:
            logger.info("Fading stage 1: deleting all memory for NPC %s", npc_id)
            conversation_db.delete_conversation(thread_id)
            conversation_db.delete_long_term_memory(npc_id=npc_id, thread_id=thread_id)
            return

        if instructions:
            logger.debug("Sending fading instructions to LLM for NPC %s", npc_id)
            reply = asyncio.run(GPT_with_tools(
                instructions,
                translate_functions.extract_function_strings_from_python_file(
                    os.path.join(resolve_install_path(), "src/LLM/LLM_Functions/memory_fade_functions.py")),
                client.beta.threads.create().id,
                str(conversation_content),
                translate_functions.extract_functions_from_file(
                    os.path.join(resolve_install_path(), "src/LLM/LLM_Functions/memory_fade_functions.py")),
                client,
                {'npc_id': npc_id, 'thread_id': thread_id, 'stage': stage}
            ))
            logger.info("Fade result for NPC %s, thread %s: %s", npc_id, thread_id, reply.data[0].content[0].text.value)

    except Exception as e:
        logger.exception("Error fading memory for NPC %s in thread %s", npc_id, thread_id)


def process_memory_fade():
    """
    Runs in a background thread. Periodically checks for short/long-term memory
    and applies fading logic in stages (5 → 1).
    """
    global is_sleeping
    while not stop_event.is_set():
        try:
            is_sleeping = False
            logger.info("Memory fade cycle started.")

            # Step 1: Move from short-term to long-term (fade = 5)
            for memory in conversation_db.fetch_all_short_term_memories():
                npc_id = memory["NPC_ID"]
                thread_id = memory["Thread_ID"]
                try:
                    if conversation_db.check_last_remembered_short_term(npc_id, thread_id):
                        conversation_db.move_memory_to_long_term(npc_id, thread_id)
                        fade_memory(npc_id, thread_id, stage=5)
                except Exception as e:
                    logger.exception("Error processing short-term memory for NPC %s, thread %s", npc_id, thread_id)

            # Step 2: Apply fading for long-term memories
            for memory in conversation_db.fetch_all_long_term_memories():
                npc_id = memory["NPC_ID"]
                thread_id = memory["Thread_ID"]
                fade_stage = memory["Fade"]
                try:
                    if conversation_db.check_last_remembered_long_term(npc_id, thread_id):
                        fade_memory(npc_id, thread_id, stage=fade_stage)
                        conversation_db.update_last_remembered(npc_id, thread_id, int(global_stats_db.get_game_time()))
                        conversation_db.decrement_fade(npc_id=npc_id, thread_id=thread_id)
                except Exception as e:
                    logger.exception("Error processing long-term memory for NPC %s, thread %s", npc_id, thread_id)

        except Exception as e:
            logger.exception("Fatal error in memory fading loop")

        is_sleeping = True
        logger.info("Memory fade thread sleeping for 15 minutes...")
        time.sleep(900)  # Sleep 15 minutes


def start_memory_fade_thread():
    """
    Starts the background memory fading thread.
    """
    logger.info("Starting memory fade background thread...")
    memory_fade_thread = threading.Thread(target=process_memory_fade, daemon=True)
    memory_fade_thread.start()
    return memory_fade_thread


# For testing/debug
if __name__ == '__main__':
    logging.basicConfig(level=logging.DEBUG)
    memory_fade_thread = start_memory_fade_thread()
    time.sleep(30)
    stop_event.set()
    memory_fade_thread.join()
