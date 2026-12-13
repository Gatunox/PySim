# file: cli/__init__.py

import os
import importlib
import inspect
from .State import State # Import the base State class

# A dictionary to hold all discovered state classes, mapping their names to the class object
# e.g., {'MainMenuState': <class 'cli.main_menu_state.MainMenuState'>}
ALL_STATES = {}

def _discover_states():
    """
    Dynamically finds and imports all State subclasses in this directory.
    """
    # Get the directory where this __init__.py file is located
    package_dir = os.path.dirname(__file__)
    
    # Loop through all the .py files in the directory
    for filename in os.listdir(package_dir):
        if filename.endswith(".py") and not filename.startswith("__"):
            # Create the module name (e.g., 'cli.main_menu_state')
            module_name = f"cli.{filename[:-3]}"
            
            try:
                # Dynamically import the module
                module = importlib.import_module(module_name)
                
                # Look inside the imported module for classes that are subclasses of State
                for name, obj in inspect.getmembers(module, inspect.isclass):
                    # Make sure it's a subclass of State and not State itself
                    if issubclass(obj, State) and obj is not State and obj.__module__ == module_name:  # not one it imports
                        # Add the class to our dictionary
                        if name in ALL_STATES:
                            # This can help catch accidental duplicate class names
                            print(f"Warning: Duplicate state name '{name}' found. Overwriting.")
                        ALL_STATES[name] = obj
            except ImportError as e:
                print(f"Could not import {module_name}: {e}")

# --- Run the discovery process once when the package is first imported ---
_discover_states()