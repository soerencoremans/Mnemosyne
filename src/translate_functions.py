import ast
import os
import sys
from src.Database import database, conversation_db, NPC_db, opinion_db, relationship_db
from src.execution_Location import resolve_install_path
import logging

# auto imports
# end auto imports

logger = logging.getLogger("mnemosyne.translate")

PARAMS_IGNORE = ['self', 'npc_id', 'thread_id', 'stage']


def extract_functions_from_file(file_path: str):
    """
    Dynamically imports functions from a Python file using AST + exec.

    Returns:
        dict[str, callable]: Dictionary of function names mapped to function objects.
    """
    functions_dict = {}

    try:
        with open(file_path, "r") as file:
            source_code = file.read()

        tree = ast.parse(source_code)

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                func_name = node.name
                local_env = {}
                exec(compile(ast.Module([node], []), filename="<ast>", mode="exec"), globals(), local_env)
                functions_dict[func_name] = local_env[func_name]

        logger.info("Extracted %d functions from %s", len(functions_dict), file_path)
        return functions_dict

    except Exception as e:
        logger.exception("Failed to extract functions from file: %s", file_path)
        return {}


def map_python_type_to_gpt_type(annotation):
    """
    Maps Python AST types to GPT-compatible types, handling complex types like List and Optional.
    """
    if isinstance(annotation, ast.Name):
        # Handle basic types like int, str, float, bool
        if annotation.id == 'int':
            return "integer"
        elif annotation.id == 'str':
            return "string"
        elif annotation.id == 'float':
            return "number"
        elif annotation.id == 'bool':
            return "boolean"
        elif annotation.id == 'UploadFile' or annotation.id == 'bytes':
            return "bytes"  # Represent bytes as a string
        else:
            return "string"  # Default to string for unknown types

    elif isinstance(annotation, ast.Subscript):
        if isinstance(annotation.value, ast.Name):
            base_type = annotation.value.id

            # Handle Optional type (usually represented as Union in Python AST)
            if base_type == 'Optional':
                inner_type = map_python_type_to_gpt_type(annotation.slice)
                if inner_type == 'bytes':
                    inner_type = "string"
                # Indicate that the type can be null by using an array of types
                return ["null", inner_type] if isinstance(inner_type, str) else inner_type

            # Handle List type
            elif base_type == 'List':
                element_type = map_python_type_to_gpt_type(annotation.slice)
                ret = {
                    "type": "array",
                    "items": {"type": element_type}
                }
                if element_type == 'bytes':
                    ret["items"]["type"] = "string"
                    ret["items"]["format"] = "binary"
                return ret

    return "string"  # Default to string if type is unknown


def extract_function_strings_from_python_file(file_path: str):
    """
    Extracts function definitions from a Python file and converts them into
    OpenAI-compatible tool calling JSON schema (used for function calling in LLMs).

    Args:
        file_path (str): Path to the Python source file.

    Returns:
        list[dict]: List of tool schema definitions compatible with OpenAI's API.
    """
    tools = []

    try:
        # Load the Python file's source code
        with open(file_path, "r") as f:
            file_content = f.read()

        # Parse the file into an Abstract Syntax Tree (AST)
        tree = ast.parse(file_content)

        # Iterate through all top-level definitions in the file
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # Extract basic function metadata
                function_name = node.name
                docstring = ast.get_docstring(node) or "No description available"

                params = {}           # All parameters and their types
                required_params = []  # Parameters without default values

                # Get argument names and determine which have defaults
                arg_names = [arg.arg for arg in node.args.args]
                default_values = [None] * (len(arg_names) - len(node.args.defaults)) + node.args.defaults

                # Process each parameter
                for arg, default in zip(node.args.args, default_values):
                    param_name = arg.arg

                    # Ignore internal/system parameters
                    if param_name in PARAMS_IGNORE:
                        continue

                    # Map type annotation (if present) to OpenAI schema type
                    param_type = map_python_type_to_gpt_type(arg.annotation) if arg.annotation else "string"

                    # Wrap type into a JSON Schema field with description
                    if isinstance(param_type, dict):
                        param_info = {**param_type, "description": f"Parameter {param_name}"}
                    else:
                        param_info = {
                            "type": param_type,
                            "description": f"Parameter {param_name}"
                        }
                        # Special handling for byte inputs (OpenAI wants them as base64 strings)
                        if param_type == "bytes":
                            param_info["format"] = "binary"
                            param_info["type"] = "string"

                    # If the parameter has no default, it's required
                    if default is None:
                        required_params.append(param_name)

                    # Add to the function's parameter list
                    params[param_name] = param_info

                # Construct the final OpenAI-compatible function/tool definition
                function_tool = {
                    "type": "function",
                    "function": {
                        "name": function_name,
                        "description": docstring,
                        "parameters": {
                            "type": "object",
                            "properties": params,
                            "required": required_params,
                            "additionalProperties": False
                        }
                    }
                }

                tools.append(function_tool)

        logger.info("Extracted %d tool definitions from %s", len(tools), file_path)
        return tools

    except Exception as e:
        logger.exception("Failed to extract function tool strings from file: %s", file_path)
        return []


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    test_file = os.path.join(resolve_install_path(), "src/LLM/LLM_Functions/memory_fade_functions.py")
    tools = extract_function_strings_from_python_file(test_file)
    print(tools)
