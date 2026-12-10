"""Run the supplied U-FusePF passive research pipeline without altering live weights."""
from pathlib import Path
import os
import sys

root = Path(__file__).resolve().parent / 'reference'
os.chdir(root)
sys.path.insert(0, str(root / 'src'))
from uwb_tracking.cli import main

if __name__ == '__main__':
    if len(sys.argv) == 1:
        sys.argv.append('quick-run')
    main()
