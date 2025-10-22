import random
from src.Database.database import execute_query, execute_command


def assign_missing_opinions(npc_id):
    """
    Assigns missing opinions to an NPC by checking parent opinions and applying moderation.
    If a required Root Subject (with no Parent_Subject) is missing, an exception is raised.
    The function loops until no more opinions can be assigned.

    :param npc_id: The ID of the NPC whose opinions need to be assigned.
    """
    max_recursions = 10  # Prevent infinite loops
    recursion_count = 0

    while recursion_count < max_recursions:
        recursion_count += 1
        if recursion_count == max_recursions:
            print('Maximum recursion reached.')

        # Fetch all subjects where the NPC does NOT have an assigned opinion
        query = """
        SELECT s.Subject_ID, s.Parent_Subject, s.Moderation, s.Moderate_Opinion
        FROM Subjects s
        LEFT JOIN NPC_Opinions o ON s.Subject_ID = o.Subject_ID AND o.NPC_ID = ?
        WHERE o.Subject_ID IS NULL;
        """
        missing_opinions = execute_query(query, (npc_id,), fetch_all=True)

        if not missing_opinions:
            break  # Exit loop

        opinions_to_insert = []

        for subject in missing_opinions:
            subject_id = subject["Subject_ID"]
            parent_subject = subject["Parent_Subject"]
            moderation = subject["Moderation"]
            moderate_opinion = subject["Moderate_Opinion"]

            # If this is a Root Subject (Parent_Subject is NULL), it must already be assigned
            if parent_subject is None:
                raise ValueError(f"Missing required Root Subject opinion for NPC {npc_id}, Subject {subject_id}.")

            # Fetch the NPC's opinion on the parent subject
            parent_query = """
            SELECT Opinion_Value, Opinion_Strength_ID FROM NPC_Opinions WHERE NPC_ID = ? AND Subject_ID = ?;
            """
            parent_opinion_data = execute_query(parent_query, (npc_id, parent_subject), fetch_one=True)

            # If parent opinion is not yet assigned, skip this subject and try again in the next loop
            if not parent_opinion_data:
                continue

            parent_opinion = parent_opinion_data["Opinion_Value"]
            parent_strength = parent_opinion_data["Opinion_Strength_ID"]

            # Introduce a random factor to avoid uniformity
            random_modifier = random.gauss(0, 1)

            # Apply the moderation formula
            final_opinion = round(parent_opinion - ((moderation / 7) * (parent_opinion - moderate_opinion)) + random_modifier)

            # Ensure final opinion stays within the valid range (-3 to 3)
            final_opinion = max(-3, min(3, final_opinion))

            # Select a random specific opinion based on likelihood
            specific_opinion_query = """
            WITH WeightedOpinions AS (
                SELECT Specific_Opinion_ID, Opinion_Text, Opinion_Value, Likelihood,
                       SUM(Likelihood) OVER (PARTITION BY Subject_ID) AS Total_Likelihood
                FROM Specific_Opinions
                WHERE Subject_ID = ? AND Likelihood > 0
            )
            SELECT Specific_Opinion_ID
            FROM WeightedOpinions
            WHERE RANDOM() % Total_Likelihood < Likelihood
            LIMIT 1;
            """
            specific_opinion_data = execute_query(specific_opinion_query, (subject_id,), fetch_one=True)
            specific_opinion_key = specific_opinion_data["Specific_Opinion_ID"] if specific_opinion_data else final_opinion + 3

            # Assign a reasonable opinion strength (randomized within a range)
            opinion_strength = max(1, min(10, parent_strength + random.randint(-1, 1)))

            opinions_to_insert.append((npc_id, subject_id, final_opinion, specific_opinion_key, opinion_strength))

        # Insert all newly assigned opinions
        if opinions_to_insert:
            insert_query = """
            INSERT INTO NPC_Opinions (NPC_ID, Subject_ID, Opinion_Value, Specific_Opinion_Key, Opinion_Strength_ID)
            VALUES (?, ?, ?, ?, ?);
            """
            for opinion in opinions_to_insert:
                execute_command(insert_query, opinion)

    if recursion_count >= max_recursions:
        raise RuntimeError(f"Recursion limit reached while assigning opinions for NPC {npc_id}. Some opinions may remain unset.")


def get_npc_opinions_by_subject_class(npc_id: int, subject_class_id: int):
    """
    Fetches all opinions of an NPC within a specific subject class.

    :param npc_id: The ID of the NPC.
    :param subject_class_id: The ID of the subject class to filter opinions by.
    :return: A list of dictionaries containing Subject_ID, Subject_Name, Opinion_Text,
             Opinion_Strength_ID, and Opinion_Strength.
    """
    query = """
    SELECT 
        s.Subject_ID,
        s.Subject_Name,
        so.Opinion_Text,
        no.Opinion_Strength_ID,
        os.Name AS Opinion_Strength
    FROM NPC_Opinions no
    JOIN Subjects s ON no.Subject_ID = s.Subject_ID
    JOIN Specific_Opinions so ON no.Specific_Opinion_Key = so.Specific_Opinion_ID
    JOIN Opinion_Strength os ON no.Opinion_Strength_ID = os.Opinion_Strength_ID
    WHERE no.NPC_ID = ? AND s.Subject_Class_ID = ?;
    """

    return execute_query(query, (npc_id, subject_class_id), fetch_all=True)




def get_all_subject_classes():
    """
    Retrieves all subject classes and their corresponding IDs.

    :return: A list of dictionaries, each containing Subject_Class_ID and Subject_Class_Name.
    """
    query = """
    SELECT Subject_Class_ID, Subject_Class_Name
    FROM Subject_Class;
    """

    return execute_query(query, fetch_all=True)


def add_opinion_drift(npc_id: int, subject_id: int, opinion_drift: float):
    """
    Adds the given opinion drift value to the NPC's existing Opinion_Drift while ensuring it stays within [-1, 1].

    :param npc_id: The ID of the NPC.
    :param subject_id: The ID of the subject whose opinion is being modified.
    :param opinion_drift: The amount to add to the current Opinion_Drift.
    """
    query = """
    UPDATE NPC_Opinions
    SET Opinion_Drift = MAX(-1, MIN(1, Opinion_Drift + ?))
    WHERE NPC_ID = ? AND Subject_ID = ?;
    """

    execute_command(query, (opinion_drift, npc_id, subject_id))


def change_opinion(npc_id: int, subject_id: int, change: int):
    """
    Changes an NPC's opinion by increasing or decreasing the Opinion_Value by 1, while ensuring
    it stays within the valid range (-3 to 3). Resets Opinion_Drift to 0 and updates Specific_Opinion_Key.

    :param npc_id: The ID of the NPC.
    :param subject_id: The ID of the subject whose opinion is being modified.
    :param change: The amount to adjust the opinion by (+1 or -1).
    """
    if change not in [-1, 1]:
        raise ValueError("Change must be either +1 or -1.")

    query = """
    UPDATE NPC_Opinions
    SET Opinion_Value = CASE 
            WHEN (Opinion_Value + ?) BETWEEN -3 AND 3 THEN Opinion_Value + ?
            ELSE Opinion_Value
        END,
        Opinion_Drift = CASE 
            WHEN (Opinion_Value + ?) BETWEEN -3 AND 3 THEN 0
            ELSE Opinion_Drift
        END,
        Specific_Opinion_Key = CASE 
            WHEN (Opinion_Value + ?) BETWEEN -3 AND 3 THEN (Opinion_Value + ? + 3)
            ELSE Specific_Opinion_Key
        END
    WHERE NPC_ID = ? AND Subject_ID = ?;
    """

    execute_command(query, (change, change, change, change, change, npc_id, subject_id))


def apply_opinion_drift(npc_id: int, subject_id: int, opinion_drift: float):
    """
    Adjusts an NPC's opinion based on Opinion_Drift.

    - Applies moderation based on Opinion_Strength.
    - If the new Opinion_Drift remains within the [-1, 1] range, it updates the drift.
    - If the new Opinion_Drift would exceed the range, it triggers an opinion change instead.

    :param npc_id: The ID of the NPC.
    :param subject_id: The ID of the subject.
    :param opinion_drift: The amount to adjust the current Opinion_Drift.
    """
    # Step 1: Get current Opinion_Drift and Opinion_Strength
    query = """
    SELECT Opinion_Drift, Opinion_Strength_ID 
    FROM NPC_Opinions 
    WHERE NPC_ID = ? AND Subject_ID = ?;
    """
    result = execute_query(query, (npc_id, subject_id), fetch_one=True)

    if not result:
        return  # No opinion found for this NPC and subject

    current_drift = result["Opinion_Drift"]
    opinion_strength = result["Opinion_Strength_ID"]

    # Step 2: Apply moderation formula to drift
    moderation_factor = (-1/6 * opinion_strength) + 2
    new_drift = current_drift + opinion_drift*moderation_factor

    # If within bounds, simply update the drift
    if -1 <= new_drift <= 1:
        add_opinion_drift(npc_id, subject_id, opinion_drift*moderation_factor)
    else:
        # Determine direction of opinion change
        change = 1 if new_drift > 1 else -1
        change_opinion(npc_id, subject_id, change)

# Example Usage:
# opinions = get_npc_opinions_by_subject_class(1, "Politics")
# print(opinions)


if __name__ == '__main__':
    print(get_npc_opinions_by_subject_class(3, 2))
