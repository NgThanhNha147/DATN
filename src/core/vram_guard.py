"""
Quản trị bộ nhớ GPU khi CUDA có sẵn. Ngưỡng dưới đây là mục tiêu cho card 4 GB, chưa phải số đã đo trên GTX 1650.
và Bộ Vẽ Chữ Tiếng Việt Unicode Sắc Nét trên Khung hình Video (Pillow TrueType).
"""

from __future__ import annotations

from contextlib import contextmanager
import gc
from pathlib import Path
from typing import Generator, Optional, Tuple
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import torch


class VRAMGuard:
    """Giải phóng cache CUDA khi có GPU. Không ghi nhận đã đo VRAM trên GTX 1650."""

    @staticmethod
    def get_device(prefer_cuda: bool = True) -> torch.device:
        if prefer_cuda and torch.cuda.is_available():
            return torch.device("cuda:0")
        return torch.device("cpu")

    @staticmethod
    def free_vram() -> None:
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.synchronize()
            torch.cuda.empty_cache()

    @staticmethod
    def vram_status_mb() -> Tuple[float, float]:
        if not torch.cuda.is_available():
            return (0.0, 0.0)
        alloc = torch.cuda.memory_allocated(0) / (1024 * 1024)
        total = torch.cuda.get_device_properties(0).total_memory / (1024 * 1024)
        return (round(alloc, 1), round(total, 1))

    @classmethod
    @contextmanager
    def managed_stage(cls, stage_name: str) -> Generator[torch.device, None, None]:
        cls.free_vram()
        dev = cls.get_device()
        try:
            yield dev
        finally:
            cls.free_vram()


_FONT_CACHE: dict[Tuple[int, bool], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def get_vietnamese_font(size: int = 15, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Nạp font hệ thống Windows hỗ trợ đầy đủ 100% dấu tiếng Việt UTF-8."""
    key = (size, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]

    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for fp in candidates:
        if Path(fp).exists():
            font = ImageFont.truetype(fp, size=size)
            _FONT_CACHE[key] = font
            return font

    fallback = ImageFont.load_default()
    _FONT_CACHE[key] = fallback
    return fallback


def render_unicode_overlays_bgr(
    frame_bgr: np.ndarray,
    header_left: str,
    header_right: Optional[str],
    badges: list[Tuple[int, int, str, Tuple[int, int, int]]],
) -> np.ndarray:
    """
    Vẽ thanh thông tin giám sát & nhãn phương tiện tiếng Việt có dấu sắc nét lên ảnh BGR.
    badges: danh sách (x_px, y_px, text_utf8, rgb_color).
    """
    h, w = frame_bgr.shape[:2]
    # Tạo thanh nền bán trong suốt phía trên
    overlay = frame_bgr.copy()
    cv2.rectangle(overlay, (0, 0), (w, 36), (14, 19, 30), -1)
    cv2.addWeighted(overlay, 0.82, frame_bgr, 0.18, 0, frame_bgr)

    pil_img = Image.fromarray(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(pil_img, "RGBA")

    font_hdr = get_vietnamese_font(14, bold=True)
    font_tag = get_vietnamese_font(12, bold=True)

    draw.text((14, 8), header_left, font=font_hdr, fill=(226, 232, 240, 255))
    if header_right:
        bbox = draw.textbbox((0, 0), header_right, font=font_hdr)
        tw = bbox[2] - bbox[0]
        draw.rounded_rectangle(
            [w - tw - 26, 5, w - 10, 31],
            radius=5,
            fill=(220, 38, 38, 225),
        )
        draw.text((w - tw - 18, 8), header_right, font=font_hdr, fill=(255, 255, 255, 255))

    for bx, by, txt, rgb in badges:
        tb = draw.textbbox((0, 0), txt, font=font_tag)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        x0 = int(np.clip(bx - tw // 2, 4, max(4, w - tw - 12)))
        y0 = int(np.clip(by - th - 8, 40, max(40, h - th - 10)))
        draw.rounded_rectangle(
            [x0 - 5, y0 - 2, x0 + tw + 5, y0 + th + 4],
            radius=4,
            fill=(15, 23, 42, 210),
            outline=(rgb[0], rgb[1], rgb[2], 235),
            width=1,
        )
        draw.text((x0, y0), txt, font=font_tag, fill=(248, 250, 252, 255))

    return cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
