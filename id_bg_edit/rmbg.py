#!/usr/bin/env python3
"""RMBG ONNX background replacement script."""

from __future__ import annotations

import argparse
import time
from pathlib import Path
from typing import Sequence

import cv2
import numpy as np
from PIL import Image


COLOR_PRESETS: dict[str, tuple[int, int, int, int]] = {
    "white": (255, 255, 255, 255),
    "blue": (0, 0, 255, 255),
    "red": (255, 0, 0, 255),
}


def parse_bg_color(raw: str) -> tuple[int, int, int, int]:
    text = raw.strip().lower()
    if text in COLOR_PRESETS:
        return COLOR_PRESETS[text]

    if text.startswith("#") and len(text) == 7:
        r = int(text[1:3], 16)
        g = int(text[3:5], 16)
        b = int(text[5:7], 16)
        return (r, g, b, 255)

    if "," in text:
        parts = [p.strip() for p in text.split(",")]
        if len(parts) == 3:
            r, g, b = map(int, parts)
            if all(0 <= x <= 255 for x in (r, g, b)):
                return (r, g, b, 255)

    raise ValueError('Unsupported --bg value. Use white/blue/red, #RRGGBB, or "R,G,B".')


class RMBG:
    """ONNX wrapper for BRIA RMBG foreground extraction."""

    def __init__(
        self,
        model_path: Path,
        providers: Sequence[str] = ("CPUExecutionProvider",),
        input_shape: tuple[int, int] = (1024, 1024),
    ) -> None:
        try:
            import onnxruntime as ort
        except ModuleNotFoundError as exc:
            raise ModuleNotFoundError(
                "Missing dependency: onnxruntime. Install with: pip install onnxruntime"
            ) from exc

        session_opts = ort.SessionOptions()
        session_opts.log_severity_level = 3
        self.session = ort.InferenceSession(
            str(model_path),
            providers=list(providers),
            sess_options=session_opts,
        )
        self.input_name = self.session.get_inputs()[0].name
        self.input_shape = input_shape

    def preprocess(self, image: np.ndarray) -> np.ndarray:
        if image.ndim < 3:
            image = np.expand_dims(image, axis=2)
        image = cv2.resize(image, self.input_shape, interpolation=cv2.INTER_LINEAR)
        image = image.astype(np.float32) / 255.0
        image = (image - 0.5) / 1.0
        image = np.transpose(image, (2, 0, 1))
        return np.expand_dims(image, axis=0)

    def forward(self, blob: np.ndarray) -> np.ndarray:
        outs = self.session.run(None, {self.input_name: blob})
        return outs[0].squeeze(axis=0)

    def postprocess(self, result: np.ndarray, original_size: tuple[int, int]) -> np.ndarray:
        resized = cv2.resize(
            np.squeeze(result),
            original_size[::-1],
            interpolation=cv2.INTER_LINEAR,
        )
        max_val = float(np.max(resized))
        min_val = float(np.min(resized))
        denom = max(max_val - min_val, 1e-8)
        normalized = (resized - min_val) / denom
        return (normalized * 255).astype(np.uint8)

    def replace_background(
        self,
        image: np.ndarray,
        background_color: tuple[int, int, int, int],
    ) -> Image.Image:
        blob = self.preprocess(image)
        output = self.forward(blob)
        result_mask = self.postprocess(output, image.shape[:2])

        pil_mask = Image.fromarray(result_mask).convert("L")
        rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        pil_image = Image.fromarray(rgb_image).convert("RGBA")

        output_image = Image.new("RGBA", pil_image.size, background_color)
        output_image.paste(pil_image, (0, 0), pil_mask)
        return output_image


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Replace image background using RMBG ONNX.")
    parser.add_argument("--input", required=True, help="Input image path")
    parser.add_argument("--output", required=True, help="Output image path")
    parser.add_argument(
        "--model",
        default="bria-rmbg-1.4.onnx",
        help="Model filename under script directory (default: bria-rmbg-1.4.onnx)",
    )
    parser.add_argument(
        "--bg",
        default="white",
        help='Background color: white/blue/red, #RRGGBB, or "R,G,B"',
    )
    parser.add_argument(
        "--providers",
        default="CPUExecutionProvider",
        help="ONNX Runtime providers, comma-separated",
    )
    return parser


def main() -> None:
    start = time.time()
    args = build_parser().parse_args()
    script_dir = Path(__file__).resolve().parent
    model_path = script_dir / args.model
    input_path = Path(args.input).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve()

    if not model_path.exists() or not model_path.is_file():
        raise FileNotFoundError(f"Model not found under script directory: {model_path}, please to download in \
            https://github.com/CVHub520/X-AnyLabeling/releases/download/v2.4.3/bria-rmbg-1.4.onnx")
    if not input_path.exists():
        raise FileNotFoundError(f"Input image not found: {input_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    bg_color = parse_bg_color(args.bg)
    providers = [p.strip() for p in args.providers.split(",") if p.strip()]

    model = RMBG(model_path=model_path, providers=providers)
    image = cv2.imread(str(input_path), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"Failed to read input image: {input_path}")

    
    output_image = model.replace_background(image=image, background_color=bg_color)
    output_image.save(output_path)
    elapsed = round(time.time() - start, 2)

    print("Done.")
    print(f"Input : {input_path}")
    print(f"Output: {output_path}")
    print(f"Model : {model_path}")
    print(f"Providers: {providers}")
    print(f"Elapsed: {elapsed} s")


if __name__ == "__main__":
    main()
