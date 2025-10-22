import asyncio
import os
import threading
import time

from openai import OpenAI, AssistantEventHandler
import inspect
import json

from torch.cuda._sanitizer import EventHandler
from typing_extensions import override

from src.execution_Location import resolve_install_path
from src.translate_functions import extract_functions_from_file, extract_function_strings_from_python_file
from src.Database import NPC_db, conversation_db
from src.LLM.instructions import getInstructions
from src.LLM.LLM_shared import process_tool_call


OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
client = OpenAI(api_key=OPENAI_API_KEY)
tool_stream = []


class EventHandler(AssistantEventHandler):
    """
    Custom event handler for managing assistant events such as function calls and conversation completion.
    """
    def __init__(self, functions, submit_tool_outputs, onEnd, npc_id):
        """
        Initializes the event handler with provided tool functions and callbacks.

        Args:
            functions (dict): Mapping of tool names to callable Python functions.
            submit_tool_outputs (callable): Callback to handle tool result submission.
            onEnd (callable): Callback to invoke when assistant run ends.
            npc_id (int): ID of the NPC associated with the conversation.
        """
        super().__init__()
        self.functions = functions
        self.submit_tool_outputs = submit_tool_outputs
        self.onEnd = onEnd
        self.npc_id = npc_id

    @override
    def on_event(self, event):
        """
        Intercepts and handles assistant events in the stream. Detects function call needs
        or completion status and acts accordingly.

        Args:
            event: Event object from the assistant stream.
        """
        # Retrieve events that are denoted with 'requires_action'
        # since these will have our tool_calls
        if event.event == 'thread.run.requires_action':
            run_id = event.data.id  # Retrieve the run ID from the event data
            self.handle_requires_action(event.data, run_id)
        if event.event == 'thread.run.completed':
            self.onEnd()

    def handle_requires_action(self, data, run_id):
        """
        Processes 'requires_action' events by executing the necessary tools and submitting their results.

        Args:
            data: Event data containing the tool call details.
            run_id (str): Identifier of the assistant run requiring action.
        """
        tool_outputs = []

        for tool in data.required_action.submit_tool_outputs.tool_calls:
            function_name = tool.function.name
            #print(f"{function_name} called")
            function_args = json.loads(tool.function.arguments)
            function_result = process_tool_call(function_name=function_name, function_args=function_args,
                                                additional_params={"npc_id": self.npc_id}, function_map=self.functions)

            try:
                function_result_str = str(function_result['message'])
            except Exception as e:
                function_result_str = str(function_result)

            tool_outputs.append({
                "tool_call_id": tool.id,
                "output": function_result_str
            })

        # Submit all tool_outputs at the same time
        self.submit_tool_outputs(tool_outputs, run_id, self)


def onEnd():
    """
    Signals the end of a tool stream interaction by appending a terminal flag to the tool stream queue.
    """
    tool_stream.append(0)


def submit_tool_outputs(tool_outputs, run_id, event_handler: EventHandler):
    """
    Submits tool outputs back to the assistant using a streaming API and prepares for continued handling of the thread.

    Args:
        tool_outputs (list): List of tool outputs to be submitted.
        run_id (str): The ID of the current assistant run.
        event_handler (EventHandler): The event handler for managing the tool call response stream.
    """
    # Use the submit_tool_outputs_stream helper
    tool_stream.append(client.beta.threads.runs.submit_tool_outputs_stream(
        thread_id=event_handler.current_run.thread_id,
        run_id=run_id,
        tool_outputs=tool_outputs,
        event_handler=EventHandler(event_handler.functions, submit_tool_outputs, onEnd=onEnd,
                                   npc_id=event_handler.npc_id),
    ))


async def GPT_stream_with_tools(instructions: str, function_strings: str, threadId: str, inputValue: str, functions,
                                client, submit_tool_outputs, onEnd, npc_id, model = "gpt-4o-mini"):
    """
    Initializes a GPT assistant instance and streams the conversation using tool-calling support.

    Args:
        instructions (str): Instructions that define the assistant's behavior.
        function_strings (str): JSON-compatible schema of available tool functions.
        threadId (str): Unique identifier for the conversation thread.
        inputValue (str): The user's message.
        functions (dict): Mapping of function names to callables for tool execution.
        client: OpenAI client with beta assistant features.
        submit_tool_outputs (callable): Callback for submitting tool outputs.
        onEnd (callable): Callback triggered when the assistant finishes processing.
        npc_id (int): ID of the NPC speaking.
        model (str, optional): Model identifier to use. Defaults to "gpt-4o-mini".

    Returns:
        stream: A stream of assistant responses as events occur.
    """
    assistant = client.beta.assistants.create(
        instructions=instructions,
        model=model,
        tools=function_strings
    )

    message = client.beta.threads.messages.create(
        thread_id=threadId,
        role="user",
        content=inputValue,
    )

    event_handler = EventHandler(functions=functions, submit_tool_outputs=submit_tool_outputs, onEnd=onEnd, npc_id=npc_id)

    return client.beta.threads.runs.stream(
        thread_id=threadId,
        assistant_id=assistant.id,
        event_handler=event_handler
    )


async def stream_response(threadId, NPCid, text, api_messages, messages_lock, model="gpt-4o-mini"):
    """
    Streams a full response from the assistant, including fallbacks for delayed tool-based outputs.

    Args:
        threadId (str): Thread ID for the conversation.
        NPCid (int): ID of the NPC responding.
        text (str): The user's input text.
        api_messages (dict): Shared state tracking chat history per thread.
        messages_lock (threading.Lock): Lock to safely update shared messages.
        model (str, optional): Assistant model to use. Defaults to "gpt-4o-mini".

    Yields:
        str: Streaming segments of the assistant's response.
    """
    if not model:
        model = "gpt-4o-mini"
    message_received = False

    with messages_lock:
        api_messages.setdefault(threadId, []).append((0, f"{NPC_db.fetch_npc_name(0)}: {text}"))

    message = f"{NPC_db.fetch_npc_name(NPCid)}: "

    try:
        response = await sendText(threadId, NPCid, text, getInstructions(NPCid=NPCid, thread_id=threadId), model)

        with response as stream:
            for delta in stream.text_deltas:
                message_received = True
                message += delta
                yield delta

        if not message_received:
            while True:
                if not tool_stream:
                    await asyncio.sleep(0.1)
                    continue
                tool_stream_inst = tool_stream.pop()
                if tool_stream_inst == 0:
                    break
                async with tool_stream_inst as stream:
                    for delta in stream.text_deltas:
                        message += delta
                        yield delta

        yield "\n"
        with messages_lock:
            api_messages[threadId].append((NPCid, message))

    except Exception as e:
        print(f"GPT Error: {str(e)}")
        yield conversation_db.get_random_fallback_line()


async def sendText(threadId: str, NPCid: int, text: str, instructions, model):
    """
    Prepares and sends a user message to the GPT assistant and initiates a streaming tool-enabled session.

    Args:
        threadId (str): Thread ID for the conversation context.
        NPCid (int): ID of the NPC speaking.
        text (str): User message text.
        instructions (str): System instructions guiding assistant behavior.
        model (str): Model name to use.

    Returns:
        stream: A streaming response object from the assistant.
    """
    return await GPT_stream_with_tools(
        instructions=instructions,
        function_strings=extract_function_strings_from_python_file(os.path.join(resolve_install_path(),"src/LLM/LLM_Functions/conversation_functions.py")),
        threadId=threadId,
        inputValue=text,
        functions=extract_functions_from_file(os.path.join(resolve_install_path(),"src/LLM/LLM_Functions/conversation_functions.py")),
        client=client,
        submit_tool_outputs=submit_tool_outputs,
        onEnd=onEnd,
        npc_id=NPCid,
        model=model
    )


def test():
    stream = stream_response(threadId=client.beta.threads.create().id,
                             text="find the opinion on surveillance using tool calls",
                             NPCid=1, api_messages={}, messages_lock=threading.Lock())

    for text in stream:
        print(text, end="", flush=True)
    print()
