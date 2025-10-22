from src.Database.database import execute_query, execute_command


def fetch_npcs(npc_ids=None, columns=None):
    """
    Fetch NPC data, optionally filtering by NPC_IDs.
    """
    columns_str = ', '.join(columns) if columns else '*'
    query = f"SELECT {columns_str} FROM NPCs"

    if npc_ids:
        placeholders = ','.join('?' for _ in npc_ids)
        query += f" WHERE NPC_ID IN ({placeholders})"
        return execute_query(query, tuple(npc_ids))

    return execute_query(query)


def fetch_npc_backstory(npc_id: int):
    return execute_query("SELECT Backstory FROM NPCs WHERE NPC_ID = ?", (npc_id,), fetch_one=True).get("Backstory")


def fetch_npc_name(npc_id: int):
    return execute_query("SELECT Name FROM NPCs WHERE NPC_ID = ?", (npc_id,), fetch_one=True).get("Name")


def fetch_extensive_npc_backstory(npc_id: int):
    """
    Fetches an NPC's extensive backstory from the Backstory table.
    """
    result = execute_query("SELECT Content FROM Backstory WHERE NPC_ID = ?", (npc_id,), fetch_one=True)
    return result.get("Content") if result else None


def fetch_npc_voice_id(npc_id: int):
    """
    Fetches the voice ID of an NPC.
    """
    result = execute_query("SELECT Voice_ID FROM NPCs WHERE NPC_ID = ?", (npc_id,), fetch_one=True)
    return result.get("Voice_ID") if result else None


def fetch_npc_mood(npc_id: int):
    """
    Calculates the current mood of the character and retrieves the mood name.

    The mood is calculated by summing all Mood_Shift values from the character's short-term memory,
    adding NEUTRAL_MOOD (default emotional baseline), rounding the result, and clipping it between 0 and 10.

    Returns the name of the mood from the Mood table.
    """

    NEUTRAL_MOOD = 5  # Emotional baseline around which shifts are calculated

    # Sum up all Mood_Shift values for this NPC
    query_sum_mood_shift = """
    SELECT SUM(Mood_Shift) as Total_Mood_Shift
    FROM Short_Term_Memory
    WHERE NPC_ID = ?;
    """
    result = execute_query(query_sum_mood_shift, (npc_id,), fetch_one=True)

    total_mood_shift = result["Total_Mood_Shift"] if result and result["Total_Mood_Shift"] is not None else 0

    # Calculate the current mood
    mood_value = round(total_mood_shift + NEUTRAL_MOOD)
    mood_value = max(0, min(10, mood_value))  # Clip between 0 and 10

    # Retrieve the Mood name from the Mood table
    query_mood = """
    SELECT Mood
    FROM Moods
    WHERE Mood_ID = ?;
    """
    mood_result = execute_query(query_mood, (mood_value,), fetch_one=True)

    return mood_result.get("Mood") if mood_result else None


def update_npc_mood_shift(npc_id: int, thread_id: str, mood_shift: float):
    """
    Sets the Mood_Shift value for a specific conversation in the character's short-term memory.

    This overwrites the current Mood_Shift for the given conversation thread.
    It represents how much this particular conversation affects the character's mood.

    :param npc_id: The ID of the character whose mood shift is being updated.
    :param thread_id: The ID of the conversation thread associated with this mood shift.
    :param mood_shift: The new mood shift value to set for the conversation.
    :return: Number of affected rows.
    """

    query_update_shift = """
    UPDATE Short_Term_Memory
    SET Mood_Shift = ?
    WHERE NPC_ID = ? AND Thread_ID = ?;
    """

    return execute_command(query_update_shift, (mood_shift, npc_id, thread_id))


def search_npcs_by_name(npc_id: int, name: str):
    """
    Searches for NPCs whose name contains the given string (case-insensitive) and retrieves
    the relationship details between the parsed npc_id and the found NPCs.

    The relationship information is retrieved from NPC_to_NPC_Relationship and includes:
    - Attitude description (from Attitudes table)
    - Romance description (from Romance table)

    :param npc_id: The ID of the NPC whose relationships should be fetched.
    :param name: The partial or full name to search for.
    :return: A list of dictionaries containing:
        - NPC_ID
        - Name
        - Attitude (description)
        - Romantic_Relationship (description)
    """
    query = """
    SELECT NPCs.NPC_ID, NPCs.Name, NPCs.Profession,
           COALESCE(Attitudes.Attitude, 'Unknown') AS Attitude,
           COALESCE(Romance.Romantic_Relationship, 'Unknown') AS Romantic_Relationship
    FROM NPCs
    INNER JOIN NPC_to_NPC_Relationship 
        ON NPCs.NPC_ID = NPC_to_NPC_Relationship.NPC_2 
        AND NPC_to_NPC_Relationship.NPC_1 = ?
    LEFT JOIN Attitudes 
        ON ROUND(NPC_to_NPC_Relationship.Attitude_1_to_2) = Attitudes.Attitude_ID
    LEFT JOIN Romance 
        ON ROUND(NPC_to_NPC_Relationship.Romance_1_to_2) = Romance.Romance_ID
    WHERE LOWER(NPCs.Name) LIKE LOWER(?);
    """
    results = execute_query(query, (npc_id, f"%{name}%"))

    return results if results else []


def fetch_npc_relationships(npc_id: int):
    """
    Fetches all NPCs that have a relationship with the given npc_id.
    Retrieves the following details:
    - NPC_ID
    - Name
    - Attitude description (from Attitudes table)
    - Romance description (from Romance table)

    :param npc_id: The ID of the NPC whose relationships should be fetched.
    :return: A list of dictionaries containing:
        - NPC_ID
        - Name
        - Attitude (description)
        - Romantic_Relationship (description)
    """
    query = """
    SELECT NPCs.NPC_ID, NPCs.Name, NPCs.Profession,
           COALESCE(Attitudes.Attitude, 'Unknown') AS Attitude,
           COALESCE(Romance.Romantic_Relationship, 'Unknown') AS Romantic_Relationship
    FROM NPCs
    INNER JOIN NPC_to_NPC_Relationship 
        ON NPCs.NPC_ID = NPC_to_NPC_Relationship.NPC_2 
        AND NPC_to_NPC_Relationship.NPC_1 = ?
    LEFT JOIN Attitudes 
        ON ROUND(NPC_to_NPC_Relationship.Attitude_1_to_2) = Attitudes.Attitude_ID
    LEFT JOIN Romance 
        ON ROUND(NPC_to_NPC_Relationship.Romance_1_to_2) = Romance.Romance_ID;
    """
    results = execute_query(query, (npc_id,))

    return results if results else []


def fetch_personality_traits(npc_id):
    """
    Returns a list of trait names associated with the given NPC.

    :param npc_id: The ID of the NPC to retrieve traits for.
    :return: List of trait names.
    """
    query = """
    SELECT Traits.Name
    FROM Personality
    JOIN Traits ON Personality.Trait_ID = Traits.Trait_ID
    WHERE Personality.NPC_ID = ?
    """

    results = execute_query(query, (npc_id,), fetch_all=True, return_tuples=False)

    # Extract the trait names from the result
    trait_names = [row['Name'] for row in results] if results else []

    return trait_names


def fetch_gender(npc_id):
    """
    Returns the gender of the given NPC.

    :param npc_id: The ID of the NPC.
    :return: Gender name as a string, or None if not found.
    """
    query = """
    SELECT Gender.Name
    FROM NPCs
    JOIN Gender ON NPCs.Gender_ID = Gender.Gender_ID
    WHERE NPCs.NPC_ID = ?
    """

    result = execute_query(query, (npc_id,), fetch_one=True, fetch_all=False, return_tuples=False)

    # If result found, return the gender name
    gender_name = result['Name'] if result else None

    return gender_name


if __name__ == "__main__":
    print(fetch_gender(3))
