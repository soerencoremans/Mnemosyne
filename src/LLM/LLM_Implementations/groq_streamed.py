import os
import json
import threading
import requests
import src.translate_functions as translate_functions
import re
from src.Database import NPC_db, conversation_db
from src.LLM.LLM_shared import process_tool_call
from src.execution_Location import resolve_install_path
import logging

logger = logging.getLogger("mnemosyne.groq")

# --- Load API Key ---
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# --- Groq API setup ---
BASE_URL = "https://api.groq.com/openai/v1/chat/completions"

HEADERS = {
    "Authorization": f"Bearer {GROQ_API_KEY}",
    "Content-Type": "application/json"
}

messages = []
thread_id = ""
current_token_count = 0
MAX_TOKENS = 4096  # Llama 70B practical limit


# --- Build system instructions ---
def get_instructions(npc_id: int, function_strings:str):
    """
    Constructs the system-level instruction string for the LLM, including function calling rules,
    available functions, and behavior expectations for the NPC.

    Args:
        npc_id (int): The unique identifier of the NPC.
        function_strings (str): A string representation of all available functions.

    Returns:
        str: A full system instruction string tailored to the LLM.
    """
    npc_name = NPC_db.fetch_npc_name(npc_id)

    return (
        f"--- FUNCTION CALLING PROTOCOL ---\n\n"
        f"1. If you're missing key info or unsure, you MUST call functions before answering. NEVER invent details.\n\n"
        f"2. ONLY if all knowledge and functions are exhausted may you infer—but stay true to your backstory, personality, mood, and relationship with the player.\n\n"
        f"3. Once you have everything, give a single, final, in-character reply. This is what the player will see.\n\n"
        f"4. NEVER mention or reference function calls in your reply.\n"

        
        f"--- AVAILABLE FUNCTIONS ---\n\n"
        f"{function_strings}\n"
        
        f"--- FUNCTION CALL FORMAT ---\n\n"
        f"When you call a function, respond in this EXACT format and nothing else:\n\n"
        f"{{\n"
        f"  \"action\": \"<function_name>\",\n"
        f"  \"parameters\": {{\n"
        f"    \"param1\": \"value1\",\n"
        f"    \"param2\": \"value2\"\n"
        f"  }}\n"
        f"}}\n\n"
        
        f"IMPORTANT:\n"
        f"- Respond in plain JSON ONLY when calling a function.\n"
        f"- DO NOT escape characters (such as underscores _).\n"
        f"- DO NOT use Markdown formatting.\n"
        f"- DO NOT add extra explanations, apologies, or out-of-character text.\n"
        f"- Your FINAL answer (after gathering all needed information) should be a fully roleplayed response from {npc_name}, in natural language, directed at Detective Kevin.\n"
        f"- Do NOT add actions performed by the NPC to the final response. The final response must be entirely spoken text\n"
        f"- Keep your responses concise and to the point, unless the player's question explicitly calls for a detailed or extended reply. Aim for one paragraph when appropriate.\n"
    )


# --- Build messages for the Groq API ---
def build_messages(messages, npc_id, instructions, function_strings):
    return [
        {"role": "system", "content": instructions+get_instructions(npc_id, function_strings)},
    ] + messages


# --- Extract JSON function call ---
def extract_json_from_response(response_text):
    """
    Attempts to parse a JSON function call object from a raw string response.

    Args:
        response_text (str): The raw response from the LLM.

    Returns:
        dict | None: Parsed JSON object if successful, otherwise None.
    """
    try:
        sanitized_response = response_text.replace('\\_', '_').strip()
        pattern = r'\{(?:[^{}]|(?:\{[^{}]*\}))*\}'
        matches = re.findall(pattern, sanitized_response)

        if matches:
            json_str = matches[0]
            logger.info(f"Extracted JSON string: {json_str}")
            return json.loads(json_str)

        return None

    except json.JSONDecodeError as e:
        logger.error(f"JSON decode error: {e}")
        return None


# --- Streaming chat completions from Groq ---
def stream_chat_with_groq(messages):
    """
    Streams token-by-token responses from the Groq API using chat completion.

    Args:
        messages (list): List of messages to send as context.

    Yields:
        str: The next content token from the LLM's output stream.
    """
    payload = {
        "model": "llama-3.3-70b-versatile",
        "messages": messages,
        "stream": True,
        "temperature": 0.2
    }

    with requests.post(BASE_URL, headers=HEADERS, json=payload, stream=True) as response:
        for line in response.iter_lines():
            if line:
                decoded_line = line.decode('utf-8').strip()
                if decoded_line.startswith("data: "):
                    data_str = decoded_line[len("data: "):]

                    if data_str.strip() == "[DONE]":
                        logger.info("Received [DONE] signal. Ending stream.")
                        break

                    try:
                        data = json.loads(data_str)

                        if (
                                "choices" in data and
                                data["choices"][0]["delta"].get("content")
                        ):
                            yield data["choices"][0]["delta"]["content"]

                    except json.JSONDecodeError as e:
                        logger.warning(f"\nJSON decode error: {e}")
                        logger.info(f"Raw line: {data_str}")
                        continue


def run_query(npc_id, function_map, api_messages, messages_lock):
    """
    Runs a full LLM interaction session, handling streaming, function calls, and
    recursive tool insertion.

    Args:
        npc_id (int): ID of the current NPC.
        function_map (dict): Mapping of tool names to callable Python functions.
        api_messages (dict): Thread-safe message log to be updated.
        messages_lock (threading.Lock): Lock to guard shared message state.

    Yields:
        str: Segments of the assistant's final response.
    """
    global messages
    logger.info("Starting run_query for NPC %s. Current messages: %s", npc_id, messages)

    try:
        while True:
            full_response = ""
            logger.info("Initiating Groq streaming response...")

            token_generator = stream_chat_with_groq(messages)
            first_token = next(token_generator, None)

            if first_token is None:
                logger.warning("[run_query] No response received from Groq.")
                break

            # Handle function calls
            if first_token.strip().startswith("{"):
                full_response += first_token
                for token in token_generator:
                    full_response += token

                logger.debug("Received function call:\n%s", full_response)
                function_call = extract_json_from_response(full_response)

                if function_call and function_call.get("action") in function_map:
                    tool_name = function_call["action"]
                    params = function_call.get("parameters", {})

                    logger.info("Executing tool: %s with params: %s", tool_name, params)

                    result = process_tool_call(function_name=tool_name, function_args=params,
                                               additional_params={"npc_id": npc_id}, function_map=function_map)

                    if isinstance(result, str) and result.startswith("error:"):
                        logger.error("[FUNCTION EXECUTION ERROR] %s", result)
                        raise Exception(result)

                    logger.info("Tool execution successful. Result: %s", result)

                    add_message("assistant", full_response)
                    add_message("user", f"The function returned: {result}")

                else:
                    logger.error("Invalid or missing function call:\n%s", full_response)
                    raise Exception(f"[ERROR] Invalid or missing function call: {full_response}")

            else:
                # Handle regular streaming response with ( ) filtering
                discarding = False
                token = first_token

                if "(" in token:
                    discarding = True
                    pre, _, _ = token.partition("(")
                    if pre:
                        full_response += pre
                        yield pre
                else:
                    full_response += token
                    yield token

                for token in token_generator:
                    if discarding:
                        if ")" in token:
                            discarding = False
                            _, _, post = token.partition(")")
                            if post:
                                full_response += post
                                yield post
                        continue
                    else:
                        if "(" in token:
                            discarding = True
                            pre, _, _ = token.partition("(")
                            if pre:
                                full_response += pre
                                yield pre
                        else:
                            full_response += token
                            yield token

                logger.info("Completed response: %s", full_response)

                add_message("assistant", full_response)
                with messages_lock:
                    api_messages[thread_id].append((npc_id, f"{NPC_db.fetch_npc_name(npc_id)}: " + full_response))
                # Done
                break
    except Exception as e:
        logger.exception(f"Groq Exception: {e}")
        yield conversation_db.get_random_fallback_line()



def estimate_tokens(text):
    """
    Estimates the number of tokens in a given string using a rough heuristic.

    Args:
        text (str): Input text.

    Returns:
        int: Estimated token count.
    """
    # Rough heuristic: 1 token ~= 4 characters in English
    return max(1, len(text) // 4)


def add_message(role, content):
    global current_token_count
    token_estimate = estimate_tokens(content)
    current_token_count += token_estimate
    messages.append({"role": role, "content": content})
    check_max_context()


def remove_message(index=0):
    """
    Removes a message from the message history by index and adjusts the token count.

    Args:
        index (int): Index of the message to remove. Defaults to 0.
    """
    global current_token_count
    message = messages.pop(index)
    token_estimate = estimate_tokens(message['content'])
    current_token_count -= token_estimate


def check_max_context():
    """
    Ensures the total token count stays below the model limit by pruning old messages.
    """
    global current_token_count
    while current_token_count > MAX_TOKENS:
        logger.info("[CONTEXT MANAGEMENT] Pruning oldest message to stay within token limit (%d tokens)", current_token_count)
        remove_message(index=1)

def extract_function_signatures(function_strings):
    """
    Parses a simplified list of function names and parameters from raw function json strings.

    Args:
        function_strings (list): A list of function metadata dictionaries.

    Returns:
        list: Simplified function signature data.
    """
    simplified = []
    for item in function_strings:
        func = item.get("function", {})
        name = func.get("name", "")
        params = func.get("parameters", {}).get("properties", {})
        param_types = {param_name: param_info.get("type", "unknown") for param_name, param_info in params.items()}
        simplified.append({"name": name, "parameters": param_types})
    return simplified

def Groq_stream_with_tools(instructions: str, function_strings, threadId: str, inputValue: str, functions, npc_id,
                           api_messages, messages_lock):
    """
    Main orchestrator for LLM tool interaction. Initializes message state,
    injects system instructions, and begins the tool-assisted query loop.

    Args:
        instructions (str): NPC specific instructions.
        function_strings (list): Raw list of function json strings.
        threadId (str): Thread identifier for conversation context.
        inputValue (str): The user's input message.
        functions (dict): Mapping of available tool functions.
        npc_id (int): ID of the NPC processing the input.
        api_messages (dict): Message log.
        messages_lock (threading.Lock): Thread lock for shared message data.

    Returns:
        generator: Yields LLM response chunks.
    """
    global thread_id
    global messages
    global current_token_count
    function_signatures = extract_function_signatures(function_strings)
    if thread_id != threadId:
        thread_id = threadId
        current_token_count = 0
        messages = []
        add_message("system", instructions + get_instructions(npc_id, str(function_signatures)))
    add_message("user", inputValue)
    with messages_lock:
        api_messages.setdefault(threadId, []).append((0, f"{NPC_db.fetch_npc_name(0)}: {inputValue}"))
    return run_query(npc_id=npc_id
                     , function_map=functions, api_messages=api_messages, messages_lock=messages_lock)




# --- Run queries ---
def test():
    for txt in Groq_stream_with_tools("",
                           translate_functions.extract_function_strings_from_python_file(
                               os.path.join(resolve_install_path(),"src/LLM/LLM_Functions/conversation_functions.py")),
                           "test_thread",
                           "Hi Friedrich, search your known individuals and tell me about them",
                           translate_functions.extract_functions_from_file(
                               os.path.join(resolve_install_path(),"src/LLM/LLM_Functions/conversation_functions.py")),
                           1, {}, threading.Lock()):
        print(txt)
