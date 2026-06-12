from __future__ import annotations

import os

import uvicorn


def main() -> None:
    """Run the ASGI app for local use and Railway/Render style deployments."""
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("armls_mcp.server:app", host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
