"""
Wrapper to run mcp-db-navigator with FastMCP compatibility.
mcp_db uses FastMCP from mcp.server.fastmcp (MCP SDK), not the fastmcp package.
Patches it to ignore description/version kwargs.
"""
import os
import sys
import logging

# MCP stdio: Cursor expects ONLY JSON-RPC on stdout. Send all logs to stderr.
logging.basicConfig(stream=sys.stderr, level=logging.WARNING, format="%(message)s")
for _name in ("mcp_db", "mysql.connector", "mysql"):
    logging.getLogger(_name).setLevel(logging.WARNING)

# If --config is not in argv, add path to .env.mcp-db next to project root (parent of .cursor)
if "--config" not in sys.argv:
    _script_dir = os.path.dirname(os.path.abspath(__file__))
    _project_root = os.path.dirname(_script_dir)
    _default_config = os.path.join(_project_root, ".env.mcp-db")
    sys.argv[1:1] = ["--config", _default_config]

# Patch FastMCP from MCP SDK *before* any import of mcp_db
import mcp.server.fastmcp.server as _mcp_fastmcp
_orig_init = _mcp_fastmcp.FastMCP.__init__


def _patched_init(self, name, description=None, version=None, **kwargs):
    _orig_init(self, name)


_mcp_fastmcp.FastMCP.__init__ = _patched_init

# Relax host validation: mcp_db rejects hostnames like "mysql-8.4" (Docker/service names)
import mcp_db.security as _sec
_orig_sanitize = _sec.SecurityManager.sanitize_connection_params


def _patched_sanitize(self, params):
    try:
        return _orig_sanitize(self, params)
    except ValueError as e:
        if "Invalid host format" in str(e):
            return  # allow hostnames (e.g. mysql-8.4)
        raise


_sec.SecurityManager.sanitize_connection_params = _patched_sanitize

# Now run the real MCP server (pass through argv: --config etc.)
from mcp_db.server import main_cli


def _redirect_loggers_to_stderr():
    """Ensure no logger writes to stdout — Cursor expects only JSON on stdout."""
    for _log in [logging.getLogger(n) for n in ("", "mcp_db", "mcp_db.server", "mcp_db.security", "mcp_db.connection_pool", "mysql", "mysql.connector")]:
        for _h in list(_log.handlers):
            if getattr(_h, "stream", None) is sys.stdout:
                _log.removeHandler(_h)
                _new = logging.StreamHandler(sys.stderr)
                if _h.formatter:
                    _new.setFormatter(_h.formatter)
                _log.addHandler(_new)


if __name__ == "__main__":
    _redirect_loggers_to_stderr()
    main_cli()
