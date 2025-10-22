from src.Database import conversation_db


def insert_summary(npc_id: int, thread_id: str, stage: int, order: int, summary: str, speaker_id: int):
    """
    Inserts a summarized version of a conversation reply into an NPC’s memory.

    - This function is specifically for inserting **summarized** replies into the NPC's memory.
    - The provided **summary must replace the original content**, ensuring that only the condensed version is stored.
    - The NPC will remember both the summarized reply and who originally spoke it.

    Parameters:
    - order (int): The sequence number of the message in the conversation.
    - summary (str): The summarized version of the original reply (not the original text).
    - speaker_id (int): The NPC ID of the original speaker of the message.

    Notes:
    - **Do not store the original content**—only the summarized version is to be stored.
    - This function ensures that conversation flow remains intact by maintaining the correct order.
    """
    try:
        if(stage != 5):
            raise Exception("This Function is only available for stage 5")
        conversation_db.insert_conversation_memory(npc_id=npc_id, thread_id=thread_id,
                                                   order=order, content=summary, speaker_id=speaker_id)
        return {'message': f'reply successfully inserted. Order: {order}. Summary: {summary}. Speaker: {speaker_id}'}
    except Exception as e:
        return {'message': f'Exception occurred while inserting conversation memory. {e}'}


def insert_biased_content(npc_id: int, thread_id: str, stage: int, order: int, biased_content: str, speaker_id: int):
    """
    Inserts a modified version of a conversation reply into an NPC’s memory, reflecting their personal bias.

    This stores a biased version of the conversation that favors the NPC's perspective:
    - The NPC is portrayed in a more flattering light.
    - Participants they like are shown as more competent or agreeable.
    - Participants they dislike are shown as less competent or disagreeable.

    Parameters:
    - order (int): The sequence number of the message in the conversation.
    - biased_content (str): The revised message, biased to reflect the NPC’s view.
    - speaker_id (int): The NPC ID of the original speaker.

    Notes:
    - The revision should reflect the NPC’s subjective recall without changing the original intent.
    """
    try:
        if (stage != 4):
            raise Exception("This Function is only available for stage 4")
        conversation_db.insert_conversation_memory(npc_id=npc_id, thread_id=thread_id,
                                                   order=order, content=biased_content, speaker_id=speaker_id)
        return {'message': f'Reply successfully inserted. Order: {order}. Flattered Content: {biased_content}. Speaker: {speaker_id}'}
    except Exception as e:
        return {'message': f'Exception occurred while inserting conversation memory. {e}'}



def insert_full_summary(npc_id: int, thread_id: str, stage: int, order: int, summary: str):
    """
        Inserts a summary of the conversation into the NPC's memory.

        Parameters:
        - `order`: The sequence number of the reply in the conversation, starting from 1 for the first message.
        - `summary`: A brief description or the actual content of what was said in the conversation.
        """
    try:
        if (stage != 2):
            raise Exception("This Function is only available for stage 2")
        conversation_db.insert_conversation_memory(npc_id=npc_id, thread_id=thread_id,
                                                   order=order, content=summary, speaker_id=npc_id)
        return {'message': f'reply successfully inserted. Order: {order}. Summary: {summary}.'}
    except Exception as e:
        return {'message': f'Exception occurred while inserting conversation memory. {e}'}
