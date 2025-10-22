from src.Database.database import execute_query, execute_command


def update_npc_attitude(npc_1_id: int, npc_2_id: int, attitude_change: float):
    """
    Updates or inserts the attitude value of an NPC towards another NPC.
    - If a relationship exists and Attitude is NULL, sets it to (attitude_change + 5).
    - If Attitude is not NULL, adjusts it by attitude_change (clipped to [-10, 10]).
    - If no relationship exists, inserts a new one with default Romance = 0 and
      Attitude = (attitude_change + 5) clipped.

    :param npc_1_id: The ID of the first NPC.
    :param npc_2_id: The ID of the second NPC.
    :param attitude_change: The amount to adjust the attitude by.
    :return: Number of affected rows.
    """
    # First try to update
    update_query = """
    UPDATE NPC_to_NPC_Relationship
    SET Attitude_1_to_2 = 
        CASE 
            WHEN Attitude_1_to_2 IS NULL THEN MIN(10, MAX(-10, ? + 5))
            ELSE MIN(10, MAX(-10, Attitude_1_to_2 + ?))
        END
    WHERE NPC_1 = ? AND NPC_2 = ?;
    """
    affected = execute_command(update_query, (attitude_change, attitude_change, npc_1_id, npc_2_id))

    # If no relationship existed, insert a new one
    if affected == 0:
        attitude_value = max(-10, min(10, 5 + attitude_change))
        insert_query = """
        INSERT INTO NPC_to_NPC_Relationship (NPC_1, NPC_2, Attitude_1_to_2, Romance_1_to_2)
        VALUES (?, ?, ?, 0);
        """
        affected = execute_command(insert_query, (npc_1_id, npc_2_id, attitude_value))

    return affected


def update_or_insert_npc_attitude(npc_1_id: int, npc_2_id: int, attitude_change: float):
    """
    Updates or inserts an NPC-to-NPC relationship.
    - If a relationship entry exists, it updates the Attitude_1_to_2 value.
    - If no entry exists, it inserts a new one with Attitude_1_to_2 set to (attitude_change + 5) and Romance_1_to_2 set to 0.

    :param npc_1_id: The ID of the first NPC.
    :param npc_2_id: The ID of the second NPC.
    :param attitude_change: The amount to adjust the attitude by.
    :return: Number of affected rows.
    """

    # Check if an entry already exists
    check_query = """
    SELECT COUNT(*) AS count FROM NPC_to_NPC_Relationship
    WHERE NPC_1 = ? AND NPC_2 = ?;
    """
    result = execute_query(check_query, (npc_1_id, npc_2_id), fetch_one=True)

    if result and result["count"] == 0:
        # No entry exists, insert a new one
        return insert_npc_relationship(npc_1_id, npc_2_id, attitude_change + 5, 0)

    # Entry exists, update it
    return update_npc_attitude(npc_1_id, npc_2_id, attitude_change)


def fetch_npc_attitude(npc_1: int, npc_2: int):
    """
    Fetches the attitude value of NPC_1 towards NPC_2 and its corresponding description
    from the Attitudes table. If Attitude_1_to_2 is NULL, it returns 'Unknown' for the attitude description.

    :param npc_1: The ID of the first NPC.
    :param npc_2: The ID of the second NPC.
    :return: A dictionary containing 'Attitude_1_to_2' value and its associated 'Attitude' description.
    """
    query = """
    SELECT NPC_to_NPC_Relationship.Attitude_1_to_2, Attitudes.Attitude 
    FROM NPC_to_NPC_Relationship
    LEFT JOIN Attitudes ON ROUND(NPC_to_NPC_Relationship.Attitude_1_to_2) = Attitudes.Attitude_ID
    WHERE NPC_to_NPC_Relationship.NPC_1 = ? and NPC_to_NPC_Relationship.NPC_2 = ?;
    """
    result = execute_query(query, (npc_1, npc_2), fetch_one=True)

    # Ensure correct response format
    if not result or result.get("Attitude_1_to_2") is None:
        return {"Attitude_1_to_2": None, "Attitude": "Unknown"}

    return result


def update_npc_romance(npc_1: int, npc_2: int, romance_change: float):
    """
    Updates or inserts the romance value of an NPC towards another NPC.
    - If the current Romance value exists, adds romance_change (clipped to [0, 10]).
    - If no relationship exists, inserts a new one with:
        - Romance_1_to_2 = romance_change (clipped to [0, 10])
        - Attitude_1_to_2 = 5 (default neutral attitude)

    :param npc_1: The ID of the first NPC.
    :param npc_2: The ID of the second NPC.
    :param romance_change: The amount to adjust the romance by.
    :return: Number of affected rows.
    """
    update_query = """
    UPDATE NPC_to_NPC_Relationship
    SET Romance_1_to_2 = MIN(10, MAX(0, Romance_1_to_2 + ?))
    WHERE NPC_1 = ? AND NPC_2 = ?;
    """
    affected = execute_command(update_query, (romance_change, npc_1, npc_2))

    if affected == 0:
        romance_value = max(0, min(10, romance_change))
        insert_query = """
        INSERT INTO NPC_to_NPC_Relationship (NPC_1, NPC_2, Attitude_1_to_2, Romance_1_to_2)
        VALUES (?, ?, 5, ?);
        """
        affected = execute_command(insert_query, (npc_1, npc_2, romance_value))

    return affected


def fetch_npc_romance(npc_1: int, npc_2: int):
    """
    Fetches the romance value of an NPC and its corresponding romantic relationship description
    from the Romance table. If the romance value is NULL, returns 'Unknown' for the relationship description.

    :param npc_1: The ID of the NPC who holds the relationship.
    :param npc_2: The ID of the NPC who the relationship is directed towards.
    :return: A dictionary containing 'Romance' value and 'Romantic_Relationship' description.
    """
    query = """
    SELECT NPC_to_NPC_Relationship.Romance_1_to_2 AS Romance, Romance.Romantic_Relationship 
    FROM NPC_to_NPC_Relationship
    LEFT JOIN Romance ON ROUND(NPC_to_NPC_Relationship.Romance_1_to_2) = Romance.Romance_ID
    WHERE NPC_to_NPC_Relationship.NPC_1 = ? and NPC_to_NPC_Relationship.NPC_2 = ?;
    """
    result = execute_query(query, (npc_1, npc_2), fetch_one=True)

    # Ensure correct response format
    if not result or result.get("Romance") is None:
        return {"Romance": 0, "Romantic_Relationship": "No Romantic Connection"}

    return result


def update_or_insert_npc_romance(npc_1_id: int, npc_2_id: int, romance_change: float):
    """
    Updates or inserts an NPC-to-NPC romance relationship.
    - If a relationship entry exists, it updates the Romance_1_to_2 value.
    - If no entry exists, it inserts a new one with Attitude_1_to_2 set to 5 and Romance_1_to_2 set to the given romance value.

    :param npc_1_id: The ID of the first NPC.
    :param npc_2_id: The ID of the second NPC.
    :param romance_change: The amount to set as the romance value if inserting a new entry.
    :return: Number of affected rows.
    """

    # Check if an entry already exists
    check_query = """
    SELECT COUNT(*) AS count FROM NPC_to_NPC_Relationship
    WHERE NPC_1 = ? AND NPC_2 = ?;
    """
    result = execute_query(check_query, (npc_1_id, npc_2_id), fetch_one=True)

    if result and result["count"] == 0:
        # No entry exists, insert a new one
        return insert_npc_relationship(npc_1_id, npc_2_id, 5, romance_change)

    # Entry exists, update it
    return update_npc_romance(npc_1_id, npc_2_id, romance_change)


def insert_npc_relationship(npc_1_id: int, npc_2_id: int, attitude_1_to_2: float, romance_1_to_2: float):
    """
    Inserts a new relationship entry into the NPC_to_NPC_Relationship table.

    :param npc_1_id: The ID of the first NPC.
    :param npc_2_id: The ID of the second NPC.
    :param attitude_1_to_2: The initial attitude of NPC_1 towards NPC_2.
    :param romance_1_to_2: The initial romance value of NPC_1 towards NPC_2.
    :return: Number of affected rows.
    """
    query = """
    INSERT INTO NPC_to_NPC_Relationship (NPC_1, NPC_2, Attitude_1_to_2, Romance_1_to_2)
    VALUES (?, ?, ?, ?);
    """
    return execute_command(query, (npc_1_id, npc_2_id, attitude_1_to_2, romance_1_to_2))


def fetch_attitude_description(attitude: str):
    """
    Fetches the description of a given Attitude from the Attitudes table.
    If no matching attitude is found, it returns 'Unknown'.

    :param attitude: The name of the attitude.
    :return: A dictionary containing 'Attitude' and 'Description'.
    """
    query = """
        SELECT Attitude, Description 
        FROM Attitudes
        WHERE LOWER(Attitude) = LOWER(?);
        """
    result = execute_query(query, (attitude,), fetch_one=True)

    # Ensure correct response format
    if not result:
        return {"Attitude": attitude, "Description": "Unknown"}

    return result


def fetch_romance_description(romance: str):
    """
    Fetches the description of a given Romance level from the Romance table,
    performing a case-insensitive comparison.
    If no matching romance level is found, it returns 'Unknown'.

    :param romance: The name of the romance level.
    :return: A dictionary containing 'Romance' and 'Description'.
    """
    query = """
    SELECT Romantic_Relationship, Description 
    FROM Romance
    WHERE LOWER(Romantic_Relationship) = LOWER(?);
    """
    result = execute_query(query, (romance,), fetch_one=True)

    # Ensure correct response format
    if not result:
        return {"Romantic_Relationship": romance, "Description": "Unknown"}

    return result


if __name__ == "__main__":
    print(fetch_attitude_description("Active Hostility"))
