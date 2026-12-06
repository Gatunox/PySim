import os
import platform

from abc import ABC, abstractmethod

class State(ABC):

    def get_menu_header(self ):
        menu = []
        menu.append(" ")
        menu.append(" ")
        menu.append("Menu:")
        menu.append(" ")
        return menu

    def get_menu_trailer(self ):
        menu = []
        menu.append(" ")
        return menu

    def get_back(self, context ):
        context.back_to_previous_state()  

    @abstractmethod
    def handle_input( self, context ):
        pass


def clear_screen():
    # Clear the console
    os.system("cls" if os.name == "nt" else "clear")

def clear_screen_standard():
    """Performs a standard 'clear', moving text off-screen."""
    if platform.system() == "Windows":
        os.system('cls')
    else:
        os.system('clear')

def clear_screen_full():
    """
    Performs a full clear of the screen AND the scrollback buffer
    using ANSI escape codes. Works in most modern terminals like VS Code's.
    """
    # \033[H:  Move cursor to top-left corner
    # \033[2J: Erase the entire screen
    # \033[3J: Erase the scrollback buffer (the "J" is for Erase in Display)
    print("\033[H\033[2J\033[3J", end="")
