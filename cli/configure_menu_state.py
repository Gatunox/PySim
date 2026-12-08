# file: cli/configure_menu_state.py
from .State import State, clear_screen_full as clear_screen
from .ui import ui
from lib.colors import paint_connection, paint_footer, paint_body, paint_title, paint_message
from lib.log import get_logger, trace_calls

logger = get_logger(__name__)


class ConfigureMenuState(State):
    @trace_calls
    def __init__(self):
        self.error = ""

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, ConfigureMenuState)

    @trace_calls
    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None):
        """Renders the entire UI screen based on the Golden Rule specification."""
        clear_screen()
        print(f"Connection status: {paint_connection(context.get_connection_status())}\n")
        print(context.get_breadcrumbs_menu()); print("-" * ui.columns)
        hint_line_content = f"{action_hint}" if action_hint else ""
        if self.error:
            second_to_last_line = hint_line_content
            last_line = paint_message(self.error, ui.columns)
        else:
            second_to_last_line = ""
            last_line = hint_line_content
        main_content_height = ui.rows - 2
        main_content = []
        if title: main_content.extend([paint_title(title), ""])
        if body_top_right_text and body_content:
            first_line = body_content[0] if body_content else ""
            padded_first_line = first_line.ljust(ui.columns - len(body_top_right_text)) + body_top_right_text
            main_content.append(padded_first_line)
            main_content.extend(body_content[1:])
        else:
            main_content.extend(body_content)
        padding = main_content_height - len(main_content)
        if padding > 0: main_content.extend([""] * padding)
        full_body = main_content[:main_content_height]
        full_body.append(second_to_last_line)
        full_body.append(last_line)
        print("\n".join(paint_body(full_body)))
        print("-" * ui.columns)
        command_str = " | ".join(filter(None, commands))
        footer_line = command_str.ljust(ui.columns - len(page_info)) + page_info
        print(paint_footer(footer_line))
        return input(f"{prompt}").strip().lower()

    @trace_calls
    def handle_input(self, context):
        context.add_breadcrumbs_menu("Configure")
        context.add_previous_state(self)
        title = "Configuration Menu"
        body_content = [
            "  1. Banks",
            "  2. Prefixes (BINs)",
            "  3. Keys (ZPKs)",
            "  4. Cards",
            "  5. Message Templates",
            "  6. Test Messages",
            "  7. Test Sequences"
        ]
        commands = ["[B]ack"]
        page_info = "Menu"
        prompt = "Enter your choice: "
        while True:
            choice = self._render_screen(context, title, body_content, commands, page_info, prompt)
            self.error = ""
            if choice == "1":
                return context.get_state('BankSettingsMenuState')
            elif choice == "2":
                return context.get_state('BINSettingsMenuState')
            elif choice == "3":
                return context.get_state('KeySettingsMenuState')
            elif choice == "4":
                return context.get_state('CardSettingsMenuState')
            elif choice == "5":
                return context.get_state('ConfigureTemplateMessageMenuState')
            elif choice == "6":
                return context.get_state('ConfigureTestMessageMenuState')
            elif choice == "7":
                return context.get_state('ConfigureSequenceMenuState')
            elif choice == "b":
                return context.back_to_previous_state()
            else:
                self.error = "Invalid choice. Please try again."