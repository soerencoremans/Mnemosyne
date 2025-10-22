from src.Database import global_stats_db
from src.Database.database import execute_query, execute_command
import time
import random


def insert_conversation_memory(npc_id: int, thread_id: str, order: int, content: str, speaker_id: int):
    """
    Inserts a new conversation memory entry for a specific NPC.

    - NPC_ID: The NPC who is remembering the conversation.
    - Thread_ID: The conversation the memory belongs to.
    - Order: The sequence of the reply within the conversation.
    - Content: The actual text of the conversation.
    - Speaker_ID: The NPC who originally said the reply.

    :param npc_id: The ID of the NPC recalling the memory.
    :param thread_id: The conversation thread identifier.
    :param order: The order of the message in the conversation.
    :param content: The content of the reply.
    :param speaker_id: The NPC who originally said the message.
    """
    query = """
    INSERT INTO Conversation_Memories (NPC_ID, Thread_ID, "Order", Content, Speaker_ID)
    VALUES (?, ?, ?, ?, ?);
    """
    return execute_command(query, (npc_id, thread_id, order, content, speaker_id))


def insert_conversation(thread_id: str, next_order: int, topic: str, timestamp: float):
    """
    Inserts a new conversation record.
    """
    query = """
    INSERT INTO Conversations (Thread_ID, Next_Order, Topic, Timestamp)
    VALUES (?, ?, ?, ?);
    """
    return execute_command(query, (thread_id, next_order, topic, timestamp))


def update_conversation_topic(thread_id: str, new_topic: str):
    """
    Updates the topic of an existing conversation.
    """
    query = """
    UPDATE Conversations
    SET Topic = ?
    WHERE Thread_ID = ?;
    """
    return execute_command(query, (new_topic, thread_id))


def insert_NPC_to_Con(thread_id: str, npc_id: int):
    """
    Inserts an NPC into a conversation in Short-Term Memory.

    - Adds a new entry with the current timestamp for Last_Remembered.
    - Ensures that all required fields are set correctly.

    :param thread_id: The conversation thread identifier.
    :param npc_id: The ID of the NPC.
    """
    query = """
    INSERT INTO Short_Term_Memory (NPC_ID, Thread_ID, Last_Remembered)
    VALUES (?, ?, ?);
    """

    current_timestamp = int(global_stats_db.get_game_time())  # Get the current time in UNIX timestamp format
    return execute_command(query, (npc_id, thread_id, current_timestamp))


def fetch_conversation_topics_in_short_term_memory_by_npc(npc_id: int):
    """
    Fetches all conversation topics an NPC was involved in.
    """
    query = """
    SELECT Short_Term_Memory.Thread_ID, Conversations.Topic 
    FROM Conversations
    JOIN Short_Term_Memory ON Conversations.Thread_ID = Short_Term_Memory.Thread_ID
    WHERE NPC_ID = ? 
    ORDER BY Timestamp;
    """
    return execute_query(query, (npc_id,))


def fetch_conversation_topics_in_long_term_memory_by_npc(npc_id: int):
    """
    Fetches all conversation topics an NPC was involved in, along with the confidence level
    of their memory recall.

    - The confidence level is based on how well the NPC remembers the conversation.
    - Higher confidence means the memory is more vivid.
    - Lower confidence means the memory is fading.

    :param npc_id: The ID of the NPC.
    :return: A list of dictionaries containing Thread_ID, Topic, and Confidence.
    """
    query = """
    SELECT Long_Term_Memory.Thread_ID, Conversations.Topic, Fade.Description AS Confidence
    FROM Conversations
    JOIN Long_Term_Memory ON Conversations.Thread_ID = Long_Term_Memory.Thread_ID
    JOIN Fade ON Long_Term_Memory.Fade = Fade.Fade_Key
    WHERE Long_Term_Memory.NPC_ID = ? 
    ORDER BY Conversations.Timestamp;
    """
    return execute_query(query, (npc_id,))


def fetch_conversation_content(npc_id: int, thread_id: str):
    """
    Fetches all conversation content for a given NPC in a thread.

    - Ensures conversations are retrieved in the correct order.
    - Returns only the NPC’s personal memory of the conversation.
    - Includes both the message content and the Speaker ID.

    :param npc_id: The ID of the NPC retrieving the conversation.
    :param thread_id: The conversation thread identifier.
    :return: A list of dictionaries, each containing "Content" and "Speaker_ID".
    """
    query = """
    SELECT Content, Speaker_ID
    FROM Conversation_Memories
    WHERE NPC_ID = ? AND Thread_ID = ?
    ORDER BY "Order";
    """

    return [{"Content": row["Content"], "Speaker_ID": row["Speaker_ID"]}
            for row in execute_query(query, (npc_id, thread_id))]


def update_last_remembered(npc_id: int, thread_id: str, last_remembered: int):
    """
    Updates the Last_Remembered value for a specific conversation memory.

    This function should be called whenever a character recalls a conversation thread.
    It updates how recently the character remembered the conversation,
    whether it is stored in short-term or long-term memory.

    The Last_Remembered value helps determine how well a character retains a memory over time.
    """
    # First, check if the memory exists in Short_Term_Memory
    query_check_short_term = """
    SELECT 1 FROM Short_Term_Memory
    WHERE NPC_ID = ? AND Thread_ID = ?;
    """

    result = execute_query(query_check_short_term, (npc_id, thread_id), fetch_one=True)

    if result:
        # Update Short_Term_Memory
        query_update_short = """
        UPDATE Short_Term_Memory
        SET Last_Remembered = ?
        WHERE NPC_ID = ? AND Thread_ID = ?;
        """
        execute_command(query_update_short, (last_remembered, npc_id, thread_id))
    else:
        # Update Long_Term_Memory
        query_update_long = """
        UPDATE Long_Term_Memory
        SET Last_Remembered = ?
        WHERE NPC_ID = ? AND Thread_ID = ?;
        """
        execute_command(query_update_long, (last_remembered, npc_id, thread_id))


def move_memory_to_long_term(npc_id: int, thread_id: str):
    """
    Moves a memory from Short-Term Memory to Long-Term Memory for an NPC.

    - Retains the NPC_ID and Thread_ID.
    - Sets Last_Remembered to the current timestamp.
    - Sets Fade to the default starting value (4).
    - Removes the entry from Short-Term Memory.

    :param npc_id: The ID of the NPC.
    :param thread_id: The ID of the conversation thread.
    """
    current_timestamp = int(global_stats_db.get_game_time())  # Get the current time in UNIX timestamp format

    # Insert memory into Long-Term Memory
    insert_query = """
    INSERT INTO Long_Term_Memory (NPC_ID, Thread_ID, Fade, Last_Remembered)
    VALUES (?, ?, ?, ?);
    """
    execute_command(insert_query, (npc_id, thread_id, 4, current_timestamp))

    # Remove memory from Short-Term Memory
    delete_query = """
    DELETE FROM Short_Term_Memory 
    WHERE NPC_ID = ? AND Thread_ID = ?;
    """
    execute_command(delete_query, (npc_id, thread_id))


def update_mood_shift(npc_id: int, thread_id: str, mood_shift: float):
    """
    Updates the Mood_Shift value for an NPC's short-term memory entry in a given conversation thread.

    - If an entry exists for the NPC and Thread_ID, the Mood_Shift is updated.
    - If no entry exists, no changes are made.

    :param npc_id: The ID of the NPC.
    :param thread_id: The conversation or event identifier.
    :param mood_shift: The new Mood_Shift value to be assigned.
    """
    query = """
    UPDATE Short_Term_Memory
    SET Mood_Shift = ?
    WHERE NPC_ID = ? AND Thread_ID = ?;
    """

    execute_command(query, (mood_shift, npc_id, thread_id))


def check_last_remembered_long_term(npc_id: int, thread_id: str) -> bool:
    """
    Checks if the Last_Remembered value for a long-term memory is more than 2 hours old.

    :param npc_id: The ID of the NPC.
    :param thread_id: The ID of the conversation thread.
    :return: True if the memory is older than 2 hours, otherwise False.
    """
    query = """
    SELECT Last_Remembered FROM Long_Term_Memory 
    WHERE NPC_ID = ? AND Thread_ID = ?;
    """
    result = execute_query(query, (npc_id, thread_id), fetch_one=True)

    if result:
        last_remembered = result["Last_Remembered"]
        return (global_stats_db.get_game_time() - last_remembered) > 7200  # 2 hours in seconds

    return False  # Memory not found


def check_last_remembered_short_term(npc_id: int, thread_id: str) -> bool:
    """
    Checks if the Last_Remembered value for a short-term memory is more than 1 hour old.

    :param npc_id: The ID of the NPC.
    :param thread_id: The ID of the conversation thread.
    :return: True if the memory is older than 1 hour, otherwise False.
    """
    query = """
    SELECT Last_Remembered FROM Short_Term_Memory 
    WHERE NPC_ID = ? AND Thread_ID = ?;
    """
    result = execute_query(query, (npc_id, thread_id), fetch_one=True)

    if result:
        last_remembered = result["Last_Remembered"]
        return (global_stats_db.get_game_time()- last_remembered) > 3600  # 1 hour in seconds

    return False  # Memory not found


def fetch_all_short_term_memories():
    """
    Fetches all short-term memories stored in the database.

    :return: A list of dictionaries containing NPC_ID and Thread_ID.
    """
    query = "SELECT NPC_ID, Thread_ID FROM Short_Term_Memory;"
    return execute_query(query, fetch_all=True)


def fetch_all_long_term_memories():
    """
    Fetches all long-term memories stored in the database.

    :return: A list of dictionaries containing NPC_ID, Thread_ID, and Fade.
    """
    query = "SELECT NPC_ID, Thread_ID, Fade FROM Long_Term_Memory;"
    return execute_query(query, fetch_all=True)


def decrement_fade(npc_id: int, thread_id: str):
    """
    Decreases the Fade value of a memory by 1, ensuring it doesn't go below 1.

    - This function helps regulate how quickly a memory weakens over time.
    - If the Fade is already at 1, it stays at 1 (prevents negative values).

    :param npc_id: The ID of the NPC.
    :param thread_id: The ID of the conversation thread.
    """
    query = """
    UPDATE Long_Term_Memory
    SET Fade = MAX(1, Fade - 1)
    WHERE NPC_ID = ? AND Thread_ID = ?;
    """

    execute_command(query, (npc_id, thread_id))


def delete_conversation(thread_id: str):
    """
    Deletes a conversation and all related memory references.

    - This removes the conversation from the Conversations table.
    - It also removes associated entries from Long-Term and Short-Term Memory.

    :param thread_id: The ID of the conversation thread to be deleted.
    """
    queries = [
        "DELETE FROM Conversations WHERE Thread_ID = ?;",
        "DELETE FROM Long_Term_Memory WHERE Thread_ID = ?;",
        "DELETE FROM Short_Term_Memory WHERE Thread_ID = ?;",
        "DELETE FROM Conversation_Memories WHERE Thread_ID = ?;"
    ]

    for query in queries:
        execute_command(query, (thread_id,))


def delete_long_term_memory(npc_id: int, thread_id: str = None):
    """
    Deletes an NPC's long-term memory of a specific conversation or all conversations.

    - If `thread_id` is provided, only that memory is deleted.
    - If `thread_id` is None, all long-term memories of the NPC are deleted.

    :param npc_id: The ID of the NPC.
    :param thread_id: (Optional) The conversation thread to delete from long-term memory.
    """
    query = "DELETE FROM Long_Term_Memory WHERE NPC_ID = ?"
    params = [npc_id]

    if thread_id:
        query += " AND Thread_ID = ?"
        params.append(thread_id)

    execute_command(query, tuple(params))


def delete_short_term_memory(npc_id: int, thread_id: str = None):
    """
    Deletes an NPC's short-term memory of a specific conversation or all conversations.

    - If `thread_id` is provided, only that memory is deleted.
    - If `thread_id` is None, all short-term memories of the NPC are deleted.

    :param npc_id: The ID of the NPC.
    :param thread_id: (Optional) The conversation thread to delete from short-term memory.
    """
    query = "DELETE FROM Short_Term_Memory WHERE NPC_ID = ?"
    params = [npc_id]

    if thread_id:
        query += " AND Thread_ID = ?"
        params.append(thread_id)

    execute_command(query, tuple(params))


def delete_conversation_memory(npc_id: int, thread_id: str, order: int = None):
    """
    Deletes specific conversation replies or the entire conversation memory for an NPC.

    - If `order` is provided, only that specific reply is deleted for the NPC.
    - If `order` is None, all conversation memories for the NPC in the thread are deleted.

    :param npc_id: The ID of the NPC whose memory should be deleted.
    :param thread_id: The ID of the conversation thread.
    :param order: (Optional) The specific reply order to delete.
    """
    query = "DELETE FROM Conversation_Memories WHERE NPC_ID = ? AND Thread_ID = ?"
    params = [npc_id, thread_id]

    if order is not None:
        query += " AND \"Order\" = ?"
        params.append(order)

    execute_command(query, tuple(params))


def fetch_conversation_members(npc_id: int, thread_id: str):
    """
    Returns a list of all unique participants (speaker IDs) involved in a specific conversation
    from the perspective of the specified NPC.

    This method looks at all entries in the NPC's memory of a given conversation and extracts the unique
    speaker IDs that took part in it.

    Parameters:
    - thread_id: The identifier for the conversation thread.

    Returns:
    A list of unique speaker IDs (e.g., [1, 2, 3]) who participated in the conversation.
    """
    query = """
    SELECT DISTINCT Speaker_ID
    FROM Conversation_Memories
    WHERE NPC_ID = ? AND Thread_ID = ?;
    """

    results = execute_query(query, (npc_id, thread_id))

    # Extract speaker IDs from query results
    return [row['Speaker_ID'] for row in results] if results else []


if __name__ == "__main__":
    print(fetch_conversation_content(1, "thread_005"))


def get_random_fallback_line():
    """
    Retrieves a random fallback line from the fallback_lines table.

    :return: A single fallback line as a string.
    """
    query = "SELECT line FROM fallback_lines ORDER BY RANDOM() LIMIT 1"
    result = execute_query(query, fetch_one=True)
    return result['line'] if result else "Sorry, could you repeat that?"
