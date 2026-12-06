import sys
import os

# Fixing a Deeper Environment Issue
# If running python your_main_script.py in an activated terminal failed, we need to investigate what's going on.
# 
# Run this diagnostic script called check_env.py with this code:
# In your activated (venv) terminal, run this script: python check_env.py
# Analyze the output:
# Correct Output: The Python Executable path MUST point inside your venv folder (e.g., /path/to/your/iso_simulator/venv/bin/python). The sys.path list should also contain a path to .../venv/lib/pythonX.X/site-packages.
# Incorrect Output: If the executable path points to a global location like /usr/bin/python3 or C:\Python39\python.exe, then your terminal is not truly using the virtual environment, even though it might say (venv).

print("--- Python Executable ---")
print(sys.executable)
print("\n--- sys.path ---")
for path in sys.path:
    print(path)