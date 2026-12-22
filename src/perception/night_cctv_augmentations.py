"""Photometric augmentations for night CCTV training."""

from __future__ import annotations

import albumentations as A
import cv2
import numpy as np


class HeadlightBloom(A.ImageOnlyTransform):
    """Spread existing bright pixels into their surroundings."""

    def apply(self, img: np.ndarray, **params) -> np.ndarray:
        pixels = img.astype(np.float32)
        highlights = np.maximum(pixels - 175.0, 0.0)
        sigma = max(1.0, min(img.shape[:2]) * 0.008)
        bloom = cv2.GaussianBlur(highlights, (0, 0), sigmaX=sigma)
        return np.clip(pixels + 0.45 * bloom, 0.0, 255.0).astype(img.dtype)


def night_cctv_transforms() -> list[A.BasicTransform | A.BaseCompose]:
    return [
        A.RandomBrightnessContrast(brightness_limit=(-0.10, 0.08), contrast_limit=(-0.16, 0.10), p=0.35),
        HeadlightBloom(p=0.25),
        A.OneOf(
            [
                A.MotionBlur(blur_limit=(3, 7), allow_shifted=False),
                A.GaussNoise(std_range=(0.012, 0.04), mean_range=(0.0, 0.0)),
                A.ImageCompression(quality_range=(55, 90)),
            ],
            p=0.40,
        ),
        A.OneOf(
            [
                A.RandomRain(drop_length=9, drop_width=1, drop_color=(120, 120, 120), brightness_coefficient=0.94),
                A.RandomFog(fog_coef_range=(0.08, 0.18), alpha_coef=0.06),
            ],
            p=0.08,
        ),
    ]
