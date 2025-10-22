from src.Database import relationship_db, opinion_db, NPC_db


def change_relationship_to_player(npc_id: int, value: float):
    """
    Improves or worsens the relationship between the character and the player.

    Use this when the conversation or interaction has affected how the character feels about the player overall.

    A positive value improves the relationship, while a negative value worsens it.
    - Values around ±1 represent a noticeable shift.
    - Values near ±2 represent an extreme change in attitude.

    Example: A respectful debate may improve the relationship by 0.5, while a betrayal may worsen it by -2.
    """
    try:
        relationship_db.update_npc_attitude(npc_id, 0, -value)
        return {'message': 'relationship changed to successfully'}
    except Exception as e:
        return {'message': str(e)}


def change_romance_with_the_player(npc_id: int, value: float):
    """
    Improves or worsens the romantic feelings between the character and the player.

    Use this when the interaction has influenced romantic interest or affection.

    A positive value increases romantic attraction, while a negative value decreases it.
    - Values around ±1 indicate a significant shift in romance.
    - Values near ±2 reflect a major increase or decrease in romantic feelings.

    Example: A heartfelt moment might increase romance by 1.2, while rejection could decrease it by -2.
    """
    try:
        relationship_db.update_npc_romance(npc_id, 0, value)
        return {'message': 'romance changed to successfully'}
    except Exception as e:
        return {'message': str(e)}


def get_Opinions_by_Subject_Class(npc_id: int, subject_class_id: int):
    """
    Retrieves all of the character's opinions within a specific subject class.

    Use this to understand the character’s stance on topics within a chosen category, such as:
    - Politics
    - Economy & Wealth
    - Social Issues
    - Technology & Science
    - Art & Culture

    Returns a list of opinions, each including:
    - The subject name.
    - The specific opinion text.
    - How strongly the character feels about the topic.

    To find available subject classes and their IDs, use the 'get_all_subject_classes' function first.
    Then, pass the relevant subject_class_id to this function to retrieve opinions in that category.
    """
    try:
        opinions = opinion_db.get_npc_opinions_by_subject_class(npc_id=npc_id, subject_class_id=subject_class_id)
        return {'message': str(opinions)}
    except Exception as e:
        return {'message': str(e)}


def get_all_subject_classes():
    """
    Retrieves all available subject classes that categorize different types of opinions.

    Use this to explore the areas the character has opinions about, such as:
    - Politics
    - Economy & Wealth
    - Social Issues
    - Technology & Science
    - Art & Culture

    Returns a list of subject class names with their corresponding IDs.
    These IDs can be used to filter or retrieve specific opinions from a category.
    """
    try:
        return {'message': opinion_db.get_all_subject_classes()}
    except Exception as e:
        return {'message': str(e)}


def apply_opinion_drift(npc_id: int, subject_id: int, opinion_drift: float):
    """
    Applies a drift to the character’s opinion on a specific subject.

    Opinion drift represents how much a conversation or event influences the character's stance.
    - A positive value (up to +1) shifts the opinion towards agreement.
    - A negative value (down to -1) shifts it towards disagreement.
    - A normal drift is around ±0.3.
    - Extreme shifts close to ±1 reflect strong persuasion or impactful events.

    Use this after a conversation impacts the character's views on a topic.
    """
    try:
        opinion_db.apply_opinion_drift(npc_id, subject_id, opinion_drift)
        return {'message': 'opinion drift applied'}
    except Exception as e:
        return {'message': str(e)}


def apply_mood_shift(npc_id: int, thread_id: str, mood_shift: float):
    """
    Sets the mood shift for the character as a result of the conversation.

    Mood shift reflects how emotionally affected the character is by the interaction.
    - Positive values (up to +4) indicate an extreme uplift in mood (happiness, excitement).
    - Negative values (down to -4) indicate an extreme worsening mood (anger, sadness).
    - Normal shifts range between ±1 and ±1.5.

    Use this after a conversation that had an emotional impact, whether positive or negative.
    """
    try:
        NPC_db.update_npc_mood_shift(npc_id=npc_id, thread_id=thread_id, mood_shift=mood_shift)
        return {'message': 'mood shift applied'}
    except Exception as e:
        return {'message': str(e)}
