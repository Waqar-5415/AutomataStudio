"""
Start the RE -> NFA -> DFA -> Minimized DFA studio.

    python run.py                 # starts the server and opens your browser
    python run.py --port 9000     # use another port
    python run.py --no-browser    # do not open the browser automatically

Only the Python standard library is needed (Python 3.8 or newer).
"""
import argparse
import sys

if sys.version_info < (3, 8):
    sys.exit("Python 3.8 or newer is required.")

from toalib.server import serve

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8050)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    serve(args.port, not args.no_browser)
