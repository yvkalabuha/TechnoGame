"""`python -m singularity_mcp`: stdio MCP server. stdout is the protocol channel; logs go to stderr."""

import logging
import sys

from singularity_mcp.server import build_server


def main() -> None:
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    build_server().run("stdio")


if __name__ == "__main__":
    main()
