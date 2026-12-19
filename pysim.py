import sys

from core.Context import Context

if __name__ == "__main__":
    if sys.argv[1:2] == ["run"]:  # pysim.py run ...: sequences without screens, for scripts and CI
        from cli.headless import main
        sys.exit(main(sys.argv[2:]))
    app_context = Context()
    exit_code = 0
    try:
        app_context.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the program. Goodbye!")
    except Exception as e:
        print(f"\nAn unexpected error occurred: {type(e).__name__}: {e} (the details are in pysim.log)")
        exit_code = 1
    finally:
        print("ISO Simulator finished.")
    sys.exit(exit_code)