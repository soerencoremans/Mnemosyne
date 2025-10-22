from openai import OpenAI

def GPT_non_thread(instructions: str, messages: list[dict[str,str]], client: OpenAI, model:str = "gpt-4o-mini"):
    """
    Sends a non-streaming chat completion request to the OpenAI API using the specified model.

    Args:
        instructions (str): System-level instructions for the assistant's behavior.
        messages (list[dict[str, str]]): A list of previous conversation messages, each as a dict with 'role' and 'content'.
        client (OpenAI): An instance of the OpenAI client.
        model (str, optional): The model to use for generation. Defaults to "gpt-4o-mini".

    Returns:
        str: The assistant's response content as a string.
    """
    concat_messages = [{"role": "system", "content": instructions}] + messages
    response = client.chat.completions.create(
        messages=concat_messages,
        model=model,
    )
    return response.choices[0].message.content