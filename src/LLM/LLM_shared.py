import asyncio
import inspect
import logging

logger = logging.getLogger("mnemosyne.tools")

def process_tool_call(function_name: str, function_map: dict, function_args: dict, additional_params: dict):
    """
    Looks up and executes a function from the provided function map.

    - Supports both synchronous and asynchronous functions.
    - Injects additional parameters only if the target function accepts them.
    - Returns the function's output on success, or a string beginning with "error: ..." on failure.

    Args:
        function_name (str): Name of the function to call.
        function_map (dict): Dictionary mapping names to callable objects.
        function_args (dict): Arguments to pass to the function.
        additional_params (dict): Optional extra arguments (e.g., npc_id, thread_id) injected if valid.

    Returns:
        Any or str: The function's result, or an error string starting with "error: ..."
    """
    try:
        # Ensure the function exists in the provided map
        if function_name not in function_map:
            error_msg = f"error: Function '{function_name}' not found"
            logger.warning(error_msg)
            return error_msg

        function_to_call = function_map[function_name]
        sig = inspect.signature(function_to_call)

        # Build the actual argument list, merging only accepted additional_params
        valid_args = {**function_args}
        for key, value in additional_params.items():
            if key in sig.parameters:
                valid_args[key] = value

        logger.info("Calling function '%s' with arguments: %s", function_name, valid_args)

        # Execute the function (sync or async depending on the target)
        if inspect.iscoroutinefunction(function_to_call):
            result = asyncio.run(function_to_call(**valid_args))
        else:
            result = function_to_call(**valid_args)

        logger.info("Function '%s' executed successfully.", function_name)
        return result

    except Exception as e:
        # Catch any error during execution and return as string
        error_msg = f"error: {str(e)}"
        logger.exception("Function '%s' execution failed", function_name)
        return error_msg
