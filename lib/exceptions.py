# file: lib/exceptions.py

from .log import trace_calls

class MessageGenerationError(Exception):
    """Custom exception for ISO message creation errors, with user-friendly formatting."""

    @trace_calls
    def __init__(self, short_message: str, full_detail: str, de_num: int = None, de_name: str = None):
        """
        Initializes the exception with two messages.

        Args:
            short_message (str): A concise message suitable for the UI.
            full_detail (str): The complete, detailed error message for logging.
            de_num (int, optional): The data element number where the error occurred.
            de_name (str, optional): The name of the data element.
        """
        super().__init__(full_detail)
        self.short_message = short_message
        self.full_detail = full_detail
        self.de_num = de_num
        self.de_name = de_name

    @trace_calls
    def __str__(self) -> str:
        """
        Returns the user-friendly message for display on the screen.
        """
        # --- THE FIX: Return only the short message for a more concise error. ---
        return self.short_message