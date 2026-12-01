"""Explicit setup: download official YOLO11n weights via Ultralytics."""
from pathlib import Path
import shutil
from ultralytics import YOLO

if __name__=='__main__':
    destination=Path('models/yolo11n.pt');destination.parent.mkdir(exist_ok=True)
    if not destination.exists():
        model=YOLO('yolo11n.pt'); source=Path(model.ckpt_path)
        if not source.is_file():raise RuntimeError('Model download not found')
        shutil.copy2(source,destination)
    print('Ready:', destination)
