import time

from src.Database import NPC_db, conversation_db, opinion_db, global_stats_db


def get_extensive_character_backstory(npc_id: int):
    """
    Retrieves a detailed and extensive backstory of the character.

    Use this to better understand the character’s history, motivations, and past events
    that shaped their personality and worldview.

    The backstory can help in tailoring dialogue, behaviors, and responses consistent with their past.
    """
    try:
        return {'message': str(NPC_db.fetch_extensive_npc_backstory(npc_id))}
    except Exception as e:
        return {'message': str(e)}


def get_conversation_contents(npc_id: int, conversation_id: str):
    """
    Retrieves everything the character can currently remember about a past conversation.

    This includes all remembered dialogue exchanges from the conversation,
    including who spoke and what was said—according to the character's memory.
    Details may be incomplete or biased, depending on how well the conversation was remembered.

    Use this to ensure consistency when the character references past conversations,
    memories, or decisions based on their recollection.

    Provide the unique conversation ID to retrieve the corresponding conversation thread.
    """
    try:
        conversation_db.update_last_remembered(last_remembered=int(global_stats_db.get_game_time()), npc_id=npc_id,
                                               thread_id=conversation_id)
        return {'message': str(conversation_db.fetch_conversation_content(npc_id, conversation_id))}
    except Exception as e:
        return {'message': str(e)}


def search_known_individuals(npc_id: int):
    """
    Retrieves a list of individuals the character knows or has established relationships with.

    This can include friends, enemies, acquaintances, or important figures from the character's past.
    Use this when the character is recalling people they know or when referencing relationships in conversation.
    """
    try:
        return {'message': str(NPC_db.fetch_npc_relationships(npc_id))}
    except Exception as e:
        return {'message': str(e)}


def search_individual_by_name(npc_id: int, name: str):
    """
    Searches for individuals whose names match or partially match the provided name.

    Use this to locate people the character may know or has heard about, based on name similarity.
    Returns a list of matching individuals, including relevant relationship context.

    Provide a name (even partial) to search for.
    """
    try:
        return {'message': str(NPC_db.search_npcs_by_name(npc_id, name))}
    except Exception as e:
        return {'message': str(e)}


def get_all_subject_classes():
    """
    Retrieves all available subject classes that categorize different types of opinions.

    Use this to explore topics the character holds opinions about, such as Politics, Economy & Wealth,
    Social Issues, Technology & Science, and Art & Culture.

    Returns a list of subject class names along with their unique IDs for further filtering.
    """
    try:
        return {'message': opinion_db.get_all_subject_classes()}
    except Exception as e:
        return {'message': str(e)}


def get_Opinions_by_Subject_Class(npc_id: int, subject_class_id: int):
    """
    Retrieves all the character's opinions within a specific subject class.

    Use this to understand their views on topics within the chosen category (e.g., Politics, Technology & Science).
    The response includes each subject, the character’s specific opinion, and the importance they place on it.

    Provide the subject class ID to specify the category of interest.
    """
    try:
        opinions = opinion_db.get_npc_opinions_by_subject_class(npc_id=npc_id, subject_class_id=subject_class_id)

        # Filter out the Opinion_Strength_ID for cleaner LLM communication
        filtered_opinions = []
        for opinion in opinions:
            # Create a copy excluding the Opinion_Strength_ID
            filtered_opinion = {key: value for key, value in opinion.items() if key != 'Opinion_Strength_ID'}
            filtered_opinions.append(filtered_opinion)

        return {'message': str(filtered_opinions)}

    except Exception as e:
        return {'message': str(e)}

