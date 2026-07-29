#!/usr/bin/env python3
"""
ID photo background replacement to white using U2Net ONNX model.

Example:
    python id_photo_white_bg.py ^
      --input input.png ^
      --output output_white.png
"""

from __future__ import annotations

import argparse
import io
import os
import shutil
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Replace ID photo background with white.")
    parser.add_argument("--input", required=True, help="Input image path")
    parser.add_argument("--output", required=True, help="Output image path")
    parser.add_argument(
        "--model-path",
        default="",
        help="Path to model .onnx (default: script_dir/<model-name>.onnx)",
    )
    parser.add_argument(
        "--model-name",
        default="u2net",
        help="rembg model name (e.g. u2net, u2net_human_seg)",
    )
    parser.add_argument(
        "--post-process-mask",
        action="store_true",
        help="Enable mask post-processing for smoother edges",
    )
    parser.add_argument(
        "--alpha-matting",
        action="store_true",
        help="Enable alpha matting for finer hair/edge extraction (slower)",
    )
    parser.add_argument(
        "--alpha-matting-foreground-threshold",
        type=int,
        default=240,
        help="Alpha matting foreground threshold (default: 240)",
    )
    parser.add_argument(
        "--alpha-matting-background-threshold",
        type=int,
        default=10,
        help="Alpha matting background threshold (default: 10)",
    )
    parser.add_argument(
        "--alpha-matting-erode-size",
        type=int,
        default=10,
        help="Alpha matting erode size (default: 10)",
    )
    parser.add_argument(
        "--mask-close",
        type=int,
        default=3,
        help="Foreground mask close kernel size, 0 to disable (default: 3)",
    )
    parser.add_argument(
        "--mask-dilate",
        type=int,
        default=0,
        help="Foreground mask dilation iterations (default: 0)",
    )
    parser.add_argument(
        "--edge-feather",
        type=int,
        default=2,
        help="Edge feather radius in pixels (default: 2)",
    )
    parser.add_argument(
        "--defringe-strength",
        type=float,
        default=0.65,
        help="Defringe strength 0~1 for suppressing black edge dots (default: 0.65)",
    )
    return parser


def validate_paths(input_path: Path, output_path: Path) -> None:
    if not input_path.exists():
        raise FileNotFoundError(f"Input image not found: {input_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)


def run_remove_with_custom_u2net(
    input_bytes: bytes,
    model_path: Path,
    model_name: str,
    post_process_mask: bool,
    alpha_matting: bool,
    alpha_matting_foreground_threshold: int,
    alpha_matting_background_threshold: int,
    alpha_matting_erode_size: int,
) -> bytes:
    try:
        from rembg import new_session, remove
    except ModuleNotFoundError as exc:
        raise ModuleNotFoundError(
            "Missing dependency: rembg. Install with: pip install rembg onnxruntime"
        ) from exc

    # rembg resolves model from U2NET_HOME/<model_name>.onnx.
    # If local file exists, copy it into temp home (no download).
    # If not, rembg downloads it automatically into temp home.
    with tempfile.TemporaryDirectory(prefix="u2net_home_") as temp_home:
        temp_home_path = Path(temp_home)
        temp_model_path = temp_home_path / f"{model_name}.onnx"
        if model_path.exists():
            if not model_path.is_file():
                raise ValueError(f"Model path is not a file: {model_path}")
            shutil.copy2(model_path, temp_model_path)

        old_u2net_home = os.environ.get("U2NET_HOME")
        os.environ["U2NET_HOME"] = str(temp_home_path)
        try:
            session = new_session(model_name=model_name)
            return remove(
                input_bytes,
                session=session,
                post_process_mask=post_process_mask,
                alpha_matting=alpha_matting,
                alpha_matting_foreground_threshold=alpha_matting_foreground_threshold,
                alpha_matting_background_threshold=alpha_matting_background_threshold,
                alpha_matting_erode_structure_size=alpha_matting_erode_size,
            )
        finally:
            if old_u2net_home is None:
                os.environ.pop("U2NET_HOME", None)
            else:
                os.environ["U2NET_HOME"] = old_u2net_home


def refine_foreground_alpha(
    rgba_image: Image.Image,
    close_kernel_size: int,
    dilate_iterations: int,
    edge_feather: int,
    defringe_strength: float,
) -> Image.Image:
    rgba = np.array(rgba_image.convert("RGBA"), dtype=np.uint8)
    alpha = rgba[:, :, 3].astype(np.float32)
    fg = (alpha > 8).astype(np.uint8) * 255

    if close_kernel_size > 0:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (close_kernel_size, close_kernel_size))
        fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, k, iterations=1)

    if dilate_iterations > 0:
        k2 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        fg = cv2.dilate(fg, k2, iterations=dilate_iterations)

    # Keep soft alpha inside the refined foreground region.
    refined_alpha = np.where(fg > 0, alpha, 0.0).astype(np.float32)

    if edge_feather > 0:
        ks = edge_feather * 2 + 1
        refined_alpha = cv2.GaussianBlur(refined_alpha, (ks, ks), 0)

    refined_alpha = np.clip(refined_alpha, 0.0, 255.0)
    rgba[:, :, 3] = refined_alpha.astype(np.uint8)

    # Defringe dark edge color contamination.
    if defringe_strength > 0:
        a = refined_alpha / 255.0
        edge = np.clip(1.0 - a, 0.0, 1.0) * float(defringe_strength)
        edge = edge[:, :, None]
        rgb = rgba[:, :, :3].astype(np.float32)
        white = np.full_like(rgb, 255.0)
        rgb = rgb * (1.0 - edge) + white * edge
        rgba[:, :, :3] = np.clip(rgb, 0.0, 255.0).astype(np.uint8)

    return Image.fromarray(rgba, mode="RGBA")


def composite_to_white(rgba_image: Image.Image) -> Image.Image:
    rgba = rgba_image.convert("RGBA")
    white_bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    white_bg.paste(rgba, mask=rgba.split()[3])
    return white_bg.convert("RGB")


def main() -> None:
    args = build_parser().parse_args()
    input_path = Path(args.input).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve()
    default_model_path = Path(__file__).resolve().parent / Path(args.model_name + ".onnx")
    model_path = Path(args.model_path).expanduser().resolve() if args.model_path else default_model_path

    validate_paths(input_path, output_path)

    input_bytes = input_path.read_bytes()
    result_bytes = run_remove_with_custom_u2net(
        input_bytes=input_bytes,
        model_path=model_path,
        model_name=args.model_name,
        post_process_mask=args.post_process_mask,
        alpha_matting=args.alpha_matting,
        alpha_matting_foreground_threshold=args.alpha_matting_foreground_threshold,
        alpha_matting_background_threshold=args.alpha_matting_background_threshold,
        alpha_matting_erode_size=args.alpha_matting_erode_size,
    )

    rgba = Image.open(io.BytesIO(result_bytes))
    rgba = refine_foreground_alpha(
        rgba_image=rgba,
        close_kernel_size=max(0, args.mask_close),
        dilate_iterations=max(0, args.mask_dilate),
        edge_feather=max(0, args.edge_feather),
        defringe_strength=min(1.0, max(0.0, args.defringe_strength)),
    )
    output_image = composite_to_white(rgba)
    output_image.save(output_path)

    print("Done.")
    print(f"Input : {input_path}")
    print(f"Output: {output_path}")
    if model_path.exists():
        print(f"Model : {model_path} (local)")
    else:
        print(f"Model : {model_path} (not found locally, downloaded by rembg)")
    print(f"Model Name: {args.model_name}")


if __name__ == "__main__":
    main()
