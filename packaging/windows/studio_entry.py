"""Windowed portable entry point; never dispatch arbitrary CLI commands."""
from dbnavi.studio_launcher import main


if __name__ == '__main__':
    raise SystemExit(main())
