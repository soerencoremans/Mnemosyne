import inspect
import json
from src.LLM.LLM_shared import process_tool_call


async def GPT_with_tools(instructions: str, function_strings: str, threadId: str, inputValue: str, functions, client, additional_params, model:str = "gpt-4o-mini"):
    """
    Executes an asynchronous OpenAI Assistant session with tool calling support.
    Handles tool calls, submits their results, and retrieves the final assistant messages.

    Args:
        instructions (str): System-level instructions for the assistant.
        function_strings (str): JSON-serializable tool schema for available functions.
        threadId (str): The thread ID to maintain conversational context.
        inputValue (str): The user's input message.
        functions (dict): Mapping of function names to Python callables for tool execution.
        client: An instance of the OpenAI client with access to the beta assistant API.
        additional_params (dict): Additional arguments to pass into each tool call.
        model (str, optional): Model to use for the assistant. Defaults to "gpt-4o-mini".

    Returns:
        list: A list of assistant messages from the completed thread.

    Raises:
        Exception: If tool result submission fails or if the assistant run encounters an error.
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

    run = client.beta.threads.runs.create_and_poll(
        thread_id=threadId,
        assistant_id=assistant.id,
    )

    num_req = 10

    while run.status != 'completed' and num_req > 0:
        num_req -= 1
        if run.status == 'cancelled' or run.status == 'failed' or run.status == 'expired':
            return f"request: {run.status}"
        elif run.status == 'requires_action':
            # Define the list to store tool outputs
            tool_outputs = []

            # Loop through each tool in the required action section
            for tool in run.required_action.submit_tool_outputs.tool_calls:
                function_name = tool.function.name
                print(f"{function_name} called")
                function_args = json.loads(tool.function.arguments)
                function_result = process_tool_call(function_name=function_name, function_args=function_args,
                                  additional_params=additional_params, function_map=functions)
                try:
                    function_result_str = function_result['message']
                except Exception as e:
                    function_result_str = str(function_result)

                tool_outputs.append({
                    "tool_call_id": tool.id,
                    "output": function_result_str
                })

            # Submit all tool outputs at once after collecting them in a list
            if tool_outputs:
                try:
                    run = client.beta.threads.runs.submit_tool_outputs_and_poll(
                        thread_id=threadId,
                        run_id=run.id,
                        tool_outputs=tool_outputs
                    )
                    print("Tool outputs submitted successfully.")
                except Exception as e:
                    return "Failed to submit tool outputs:" + str(e)

            else:
                print("No tool outputs to submit.")
    messages = client.beta.threads.messages.list(
        thread_id=threadId
    )
    return messages
