import argparse
from pathlib import Path

import uvicorn

from .server import create_app


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m ledgerline.app", description="Ledgerline local app")
    p.add_argument("--vault", default=str(Path.home() / "Ledgerline" / "clients.vault"),
                   help="encrypted client file (created on first run); keep it out of cloud-synced folders")
    p.add_argument("--port", type=int, default=8765)
    args = p.parse_args()
    print(f"Ledgerline is running at http://127.0.0.1:{args.port}  (Ctrl-C to stop)")
    uvicorn.run(create_app(args.vault), host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
