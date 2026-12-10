# CPU-only: record the pinned Kaggle bench image's Python packages (2026-10-11), so the Colab bench can match the
# versions that never froze vLLM. No GPU, no model, no tasks.
import subprocess
import sys

freeze = subprocess.run([sys.executable, '-m', 'pip', 'freeze'], capture_output=True, text=True).stdout
open('/kaggle/working/pip_freeze_kaggle_image.txt', 'w').write(freeze)
print(sys.version)
print(len(freeze.splitlines()), 'packages')
