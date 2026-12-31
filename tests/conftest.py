import sys
from pathlib import Path

# чтобы тесты видели пакет watcher без установки
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
