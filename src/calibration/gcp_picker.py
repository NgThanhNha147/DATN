"""Tkinter helper for collecting pixel and measured ground-control points."""

from __future__ import annotations

import argparse
import json
from math import isfinite
from pathlib import Path
from typing import Any, Sequence

from src.core.atomic_io import atomic_write_json


def append_point(
    points: Sequence[dict[str, Any]],
    *,
    pixel: tuple[float, float],
    ground: tuple[float, float],
    role: str,
    point_id: str | None = None,
    measurement_source: str = "",
) -> list[dict[str, Any]]:
    normalized_role = role.strip().lower()
    if normalized_role not in {"fit", "validation"}:
        raise ValueError("role must be fit or validation")
    if len(pixel) != 2 or len(ground) != 2:
        raise ValueError("pixel and ground must each contain two values")
    if not all(isfinite(coordinate) for coordinate in (*pixel, *ground)):
        raise ValueError("pixel and ground coordinates must be finite")
    identifier = point_id or f"gcp_{len(points) + 1:02d}"
    if any(str(item.get("id")) == identifier for item in points):
        raise ValueError(f"duplicate GCP id: {identifier}")
    updated = [dict(item) for item in points]
    updated.append(
        {
            "id": identifier,
            "pixel": [round(float(pixel[0]), 3), round(float(pixel[1]), 3)],
            "ground": [round(float(ground[0]), 6), round(float(ground[1]), 6)],
            "role": normalized_role,
        }
    )
    if measurement_source.strip():
        updated[-1]["measurement_source"] = measurement_source.strip()
    return updated


def save_points(template_path: Path, points: Sequence[dict[str, Any]], *, surveyed: bool = False) -> dict[str, Any]:
    template = json.loads(template_path.read_text(encoding="utf-8"))
    template["ground_control_points"] = [dict(point) for point in points]
    template["surveyed"] = surveyed
    template["status"] = "measurements_reviewed" if surveyed else "pending_measurement_review"
    atomic_write_json(template_path, template, ensure_ascii=False, indent=2)
    return template


def run_picker(template_path: Path, image_path: Path) -> None:
    import tkinter as tk
    from tkinter import messagebox, simpledialog, ttk
    from PIL import Image, ImageTk

    template = json.loads(template_path.read_text(encoding="utf-8"))
    points = list(template.get("ground_control_points") or [])
    image = Image.open(image_path).convert("RGB")
    if template.get("image_size") != {"width": image.width, "height": image.height}:
        raise ValueError(f"Expected image_size {template.get('image_size')}, got {image.width}×{image.height}.")
    root = tk.Tk()
    root.title(f"GCP picker - {template.get('source_id', template_path.stem)}")
    canvas = tk.Canvas(root, width=image.width, height=image.height, background="#202124")
    canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    panel = ttk.Frame(root, padding=8)
    panel.pack(side=tk.RIGHT, fill=tk.Y)
    role_var = tk.StringVar(value="fit")
    ttk.Label(panel, text="Point role").pack(anchor="w")
    ttk.Combobox(panel, textvariable=role_var, values=["fit", "validation"], state="readonly").pack(fill=tk.X)
    source_var = tk.StringVar()
    ttk.Label(panel, text="Nguồn đo / tài liệu tham chiếu").pack(anchor="w", pady=(8, 0))
    ttk.Entry(panel, textvariable=source_var).pack(fill=tk.X)
    surveyed_var = tk.BooleanVar(value=template.get("surveyed") is True)
    ttk.Checkbutton(panel, text="Đã đối chiếu tọa độ và nguồn đo", variable=surveyed_var).pack(anchor="w", pady=(8, 0))
    status = ttk.Label(panel, text="Click a measured road point")
    status.pack(anchor="w", pady=8)
    photo = ImageTk.PhotoImage(image)
    canvas.create_image(0, 0, image=photo, anchor="nw")

    def draw_points() -> None:
        canvas.delete("gcp")
        for index, point in enumerate(points, start=1):
            x, y = point["pixel"]
            canvas.create_oval(x - 5, y - 5, x + 5, y + 5, outline="#00ff88", width=2, tags="gcp")
            canvas.create_text(x + 8, y, text=f"{index}:{point['role']}", fill="#00ff88", anchor="w", tags="gcp")
        status.configure(text=f"{len(points)} points | fit={sum(p['role'] == 'fit' for p in points)} | validation={sum(p['role'] == 'validation' for p in points)}")

    def click(event: Any) -> None:
        ground_text = simpledialog.askstring("Ground coordinate", "Nhập x_m,y_m đã đo trên mặt đường", parent=root)
        if not ground_text:
            return
        try:
            values = [float(value.strip()) for value in ground_text.split(",")]
            if len(values) != 2:
                raise ValueError
            new_points = append_point(
                points, pixel=(event.x, event.y), ground=(values[0], values[1]),
                role=role_var.get(), measurement_source=source_var.get(),
            )
        except ValueError:
            messagebox.showerror("GCP", "Tọa độ phải có dạng x_m,y_m và point ID không trùng.")
            return
        points.clear()
        points.extend(new_points)
        surveyed_var.set(False)
        draw_points()

    def undo() -> None:
        if points:
            points.pop()
            surveyed_var.set(False)
            draw_points()

    def save() -> None:
        if surveyed_var.get() and any(not point.get("measurement_source") for point in points):
            messagebox.showerror("GCP", "Hãy bổ sung nguồn đo cho từng điểm trước khi xác nhận.")
            return
        save_points(template_path, points, surveyed=surveyed_var.get())
        messagebox.showinfo("GCP", f"Đã lưu {len(points)} điểm vào {template_path}")

    canvas.bind("<Button-1>", click)
    ttk.Button(panel, text="Undo", command=undo).pack(fill=tk.X, pady=(8, 0))
    ttk.Button(panel, text="Save template", command=save).pack(fill=tk.X, pady=(8, 0))
    ttk.Button(panel, text="Quit", command=root.destroy).pack(fill=tk.X, pady=(8, 0))
    draw_points()
    root.mainloop()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("template", type=Path)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    run_picker(args.template, args.image)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
