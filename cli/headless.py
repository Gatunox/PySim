"""`pysim.py run`: runs sequences without screens, for scripts and CI, and prints one line per sequence.

Exit code: 0 when every sequence passed (a Warning passes), 1 when one failed or was not run,
2 when the arguments are wrong, nothing matches or the connection could not be made.
"""
import argparse
import sys
import time

from lib.colors import paint_status
from lib.sequence_runner import sequence_result
from lib.tags import parse_tags, sequences_with_tags

PASSED = ("Pass", "Warning")


def select_sequences(sequences, test_messages, name=None, tags=None) -> list:
    """The sequence called `name`, or every sequence of the group or group.subgroup `name`, or those with all `tags`."""
    if tags:
        return sequences_with_tags(sequences, test_messages, tags)
    exact = [s for s in sequences if s.name == name]
    return exact or sorted((s for s in sequences if s.name.startswith(name + ".")), key=lambda s: s.name)


def exit_code(results: list[str]) -> int:
    return 0 if all(r in PASSED for r in results) else 1


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="pysim.py run", description="Runs sequences without screens.",
                                     epilog="Exit code: 0 all passed (warnings too), 1 a sequence failed or was not run, "
                                            "2 wrong arguments or no connection.")
    parser.add_argument("name", nargs="?", help="a sequence, a group, or a group.subgroup")
    parser.add_argument("--tags", help="comma-separated tags: every sequence that has them all")
    parser.add_argument("--connection", required=True, help="the name of a configured connection")
    parser.add_argument("--timeout", type=int, help="seconds to wait for each message (default: the one in Settings)")
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2  # --help, or an argument error argparse already printed
    if bool(args.name) == bool(args.tags):
        print("pysim.py run: give a sequence name or --tags, not both.", file=sys.stderr); return 2
    if args.timeout is not None and args.timeout < 1:
        print("pysim.py run: --timeout must be 1 or more.", file=sys.stderr); return 2

    from core.Context import Context
    from cli.execute_menu_state import ExecuteMenuState
    from cli.ui import ui
    context = Context()
    tags = parse_tags(args.tags) if args.tags else None
    sequences = select_sequences(context.test_sequence_manager.data, context.test_message_manager.data, args.name, tags)
    if not sequences:
        print(f"pysim.py run: no sequence matches {args.name or 'tags ' + ', '.join(tags)}.", file=sys.stderr); return 2
    connection = next((c for c in context.connection_manager.data if c.name == args.connection), None)
    if connection is None:
        print(f"pysim.py run: no connection named '{args.connection}'.", file=sys.stderr); return 2

    wait = args.timeout or ui.default_timeout
    context.connect(connection)
    try:
        start = time.time()
        while not context.is_connected() and not context.error_message and time.time() - start < wait:
            time.sleep(0.1); context.process_network_events()  # a server waits here for its client
        if not context.is_connected():
            print(f"pysim.py run: could not connect with '{connection.name}': {context.error_message or 'timed out'}.", file=sys.stderr)
            return 2
        print(context.get_connection_status())

        state = ExecuteMenuState(); state.headless = True
        state.timeout_option, state.custom_timeout = ('custom', args.timeout) if args.timeout else ('default', ui.default_timeout)
        results = []
        for sequence in sequences:
            if not context.is_connected():
                results.append("Not run"); print(f"{paint_status('Not run')}  {sequence.name}"); continue
            state.active_sequence = sequence; state.execution_role = sequence.role; state.repetitions = 1; state.error = ""
            state._run_repetitions(context)
            result = sequence_result(list(state.step_statuses.values())); results.append(result)
            print(f"{paint_status(result)}  {sequence.name}")
            if result not in PASSED:
                for i, status in state.step_statuses.items():
                    if status.startswith(("Failed", "Cancelled", "Received - Fail")):
                        print(f"    #{i + 1} {sequence.steps[i]}: {paint_status(status)}")
                if state.error: print(f"    {state.error}")
        passed = sum(r in PASSED for r in results); not_run = results.count("Not run")
        print(f"{passed} passed, {len(results) - passed - not_run} failed, {not_run} not run")
        return exit_code(results)
    finally:
        context.disconnect()
