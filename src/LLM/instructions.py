from src.Database import conversation_db, NPC_db, relationship_db


def getInstructions(NPCid: int, thread_id: str):
    """
    Constructs a full instruction string for the LLM, including NPC metadata, mood, relationship status,
    personality traits, and recent conversation context.

    Args:
        NPCid (int): The ID of the NPC generating the instructions.
        thread_id (str): The current conversation thread ID, used to exclude it from recent topics.

    Returns:
        str: A formatted string containing all relevant information about the NPC's role, backstory,
             mood, relationship with the player, and recent conversational history, for use in prompting.
    """
    conversations = conversation_db.fetch_conversation_topics_in_short_term_memory_by_npc(npc_id=NPCid)[-6:]
    conversation_string = ("Your last conversations with the player were about:\n"
                           "Conversation_id: Topic\n")
    for conversation in conversations:
        (conversation_id, topic) = conversation
        if conversation_id == thread_id:
            continue
        conversation_string += f"{conversation_id}: {topic}\n"
    return (
        f"Your Role playing an NPC in a video game called {NPC_db.fetch_npc_name(NPCid)}. The user messages come "
        f"from the player, who are playing as a Detective called Kevin."
        f"If you do not know the Answer to a question the player asks "
        f"look into your backstory, previous conversations and your Opinions."
        f"Your current mood is {NPC_db.fetch_npc_mood(npc_id=NPCid)}"
        f"Your Personality traits are {NPC_db.fetch_personality_traits(npc_id=NPCid)}"
        f"Your Gender is {NPC_db.fetch_gender(npc_id=NPCid)}"
        f"Your Relationship to the player is "
        f"{relationship_db.fetch_npc_attitude(NPCid, 0)['Attitude']}. "
        f"Your Romance with the player is {relationship_db.fetch_npc_romance(NPCid, 0)['Romance']}"
        f"{conversation_string} Your backstory is: {NPC_db.fetch_npc_backstory(NPCid)}")