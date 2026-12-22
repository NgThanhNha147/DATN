"""Train YOLO11n/s only after the manual-label gate is complete."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.evaluate_night_cctv_detection import inspect_dataset, verify_loaded_split


DATASET_ROOT = PROJECT_ROOT / "data" / "labels" / "night_cctv_v1"
WEIGHTS_ROOT = PROJECT_ROOT / "data" / "weights"


def verify_annotations(dataset_root: Path) -> dict:
    manifest_path = dataset_root / "manifest.json"
    if not manifest_path.is_file():
        raise RuntimeError("Dataset manifest missing; run prepare_night_cctv_dataset.py first.")
    inspection = inspect_dataset(dataset_root, splits=("train", "val"))
    if inspection["cross_split_sources"]:
        raise RuntimeError("Dataset sources and annotation files must be disjoint across splits.")
    if inspection["missing_splits"]:
        raise RuntimeError(f"Required dataset splits are missing: {', '.join(inspection['missing_splits'])}.")
    if inspection["missing_labels"]:
        raise RuntimeError(f"Manual annotation incomplete: {len(inspection['missing_labels'])} label files are missing.")
    if inspection["invalid_labels"]:
        raise RuntimeError(f"Invalid YOLO labels: {len(inspection['invalid_labels'])} files need correction.")
    if inspection["missing_images"]:
        raise RuntimeError(f"Dataset incomplete: {len(inspection['missing_images'])} images are missing.")
    if inspection["unreviewed_labels"]:
        raise RuntimeError(f"Manual annotation incomplete: {len(inspection['unreviewed_labels'])} labels need review.")
    if inspection["status"] != "ready":
        raise RuntimeError(f"Dataset is not ready for training: {inspection['status']}.")
    return {
        "images": inspection["total_images"],
        "negative_frames": inspection["empty_negative_labels"],
        "missing": 0,
        "invalid": 0,
        "splits": inspection["split_counts"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=DATASET_ROOT)
    parser.add_argument("--project", type=Path, default=PROJECT_ROOT / "data" / "runs" / "night_cctv_training")
    parser.add_argument("--model", choices=("yolo11n.pt", "yolo11s.pt"), default="yolo11n.pt")
    parser.add_argument("--weights", type=Path, help="local checkpoint, defaults to data/weights/<model>")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--device", default="0")
    parser.add_argument("--imgsz", type=int, default=960)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--augmentation", choices=("baseline", "night"), default="baseline")
    args = parser.parse_args()
    verification = verify_annotations(args.dataset)
    weights = args.weights or (WEIGHTS_ROOT / args.model)
    if not weights.is_file():
        raise RuntimeError(f"Local weights missing: {weights}. Add the checkpoint before training.")
    from ultralytics import YOLO
    from ultralytics.data.augment import Albumentations

    augmentations = None
    if args.augmentation == "night":
        try:
            from src.perception.night_cctv_augmentations import night_cctv_transforms
        except ModuleNotFoundError as exc:
            if exc.name != "albumentations":
                raise
            raise RuntimeError("Night augmentation requires albumentations==2.0.8 in the training environment.") from exc
        augmentations = night_cctv_transforms()

    def verify_training_inputs(trainer) -> None:
        for split, loader in (("train", trainer.train_loader), ("val", trainer.test_loader)):
            verify_loaded_split(args.dataset, split, loader.dataset.im_files, trainer.data["names"])
        if augmentations is not None:
            train_transforms = trainer.train_loader.dataset.transforms.transforms
            if not any(isinstance(transform, Albumentations) and transform.transform is not None for transform in train_transforms):
                raise RuntimeError("Ultralytics did not initialize the requested night augmentations.")

    model = YOLO(str(weights))
    model.add_callback("on_pretrain_routine_end", verify_training_inputs)
    model.train(
        data=str((args.dataset / "data.yaml").resolve()),
        imgsz=args.imgsz,
        epochs=args.epochs,
        batch=args.batch,
        device=args.device,
        project=str(args.project.resolve()),
        workers=args.workers,
        name=f"{Path(args.model).stem}-night" if augmentations is not None else Path(args.model).stem,
        augmentations=augmentations,
        hsv_v=0.20 if augmentations is not None else 0.5,
        degrees=2.0,
        translate=0.08,
        scale=0.35,
        fliplr=0.5,
        mosaic=0.5,
        close_mosaic=10,
    )
    print(json.dumps({
        "verification": verification,
        "augmentation": args.augmentation,
        "weights": str(weights),
        "save_dir": str(model.trainer.save_dir),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
