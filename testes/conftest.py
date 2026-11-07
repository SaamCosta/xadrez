import sys
from pathlib import Path

# Permite "import app..." nos testes
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
