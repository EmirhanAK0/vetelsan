import os
import sys
import tempfile
from pathlib import Path

# Testler gerçek veriye dokunmasın: geçici veri klasörü
os.environ['VETELSAN_DATA'] = tempfile.mkdtemp(prefix='vetelsan_test_')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.bootstrap import bootstrap  # noqa: E402

bootstrap()
