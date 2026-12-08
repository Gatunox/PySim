import os
import ipaddress
import json

from core.Context import Context

if __name__ == "__main__":
    app_context = Context()
    try:
        app_context.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the program. Goodbye!")
    except Exception as e:
        print(f"\nAn unexpected error occurred: {e}")
    finally:
        print("ISO Simulator finished.")