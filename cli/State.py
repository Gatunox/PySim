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


def draw_screen(context, body, *, title=None, top_right=None, hint=None, message="", commands=(), page_info=""):
    """Draws a whole screen but its prompt, the same on every screen:

    the connection status, the path and a separator; the body (the title, if any, then the lines, with `top_right`
    at the end of the first one), padded or cut to its height; the hint and message lines; a separator and the
    footer (`commands`, with `page_info` on the right). The message is an error, or a notice of something done;
    while there is one, the hint moves up a line. With no message, it shows (once) the context's notice, left by
    the screen that came before. A title may be a list: its first line is the title, the rest
    goes under it.
    """
    from lib.colors import pad, paint_body, paint_connection, paint_footer, paint_message, paint_title
    from .ui import ui
    message = message or getattr(context, "notice", "")
    context.notice = ""
    clear_screen_full()
    print(f"Connection status: {paint_connection(context.get_connection_status())}\n")
    print(context.get_breadcrumbs_menu())
    print("-" * ui.columns)
    lines = []
    if title:
        titles = title if isinstance(title, list) else [title]
        lines.extend([paint_title(titles[0]), *titles[1:], ""])
    if top_right and body:
        lines.append(pad(body[0], ui.columns - len(top_right)) + top_right)
        lines.extend(body[1:])
    else:
        lines.extend(body)
    height = ui.rows - 2
    lines = (lines + [""] * height)[:height]
    lines += [hint or "", paint_message(message, ui.columns)] if message else ["", hint or ""]
    print("\n".join(paint_body(lines)))
    print("-" * ui.columns)
    command_str = " | ".join(filter(None, commands))
    print(paint_footer(command_str.ljust(ui.columns - len(page_info)) + page_info))
