#!/usr/bin/env python3
"""BiRefNet-based ID photo white background replacement."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

import cv2
import numpy as np


class BiRefNet:
    """Simple ONNX wrapper for BiRefNet segmentation."""

    def __init__(
        self,
        model_path: Path,
        providers: Sequence[str] = ("CUDAExecutionProvider", "CPUExecutionProvider"),
        input_size: int = 1024,
    ) -> None:
        try:
            import onnxruntime as ort
        except ModuleNotFoundError as exc:
            raise ModuleNotFoundError(
                "Missing dependency: onnxruntime. Install with: pip install onnxruntime"
            ) from exc

        self.session = ort.InferenceSession(str(model_path), providers=list(providers))
        self.input_name = self.session.get_inputs()[0].name
        self.output_name = self.session.get_outputs()[0].name
        self.input_size = input_size
        self.mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        self.std = np.array([0.229, 0.224, 0.225], dtype=np.float32)

    def preprocess(self, image: np.ndarray) -> tuple[np.ndarray, tuple[int, int]]:
        h, w = image.shape[:2]
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        rgb = cv2.resize(rgb, (self.input_size, self.input_size), interpolation=cv2.INTER_LINEAR)
        rgb = rgb.astype(np.float32) / 255.0
        rgb = (rgb - self.mean) / self.std
        rgb = np.expand_dims(rgb.transpose(2, 0, 1), axis=0)
        return rgb.astype(np.float32), (h, w)

    def predict(self, image: np.ndarray) -> np.ndarray:
        input_tensor, (h, w) = self.preprocess(image)
        pred = self.session.run([self.output_name], {self.input_name: input_tensor})[0]
        mask = pred[0, 0]
        mask = 1.0 / (1.0 + np.exp(-mask))  # sigmoid
        mask = cv2.resize(mask, (w, h), interpolation=cv2.INTER_LINEAR)
        return np.clip(mask, 0.0, 1.0)

    def replace_background(self, image: np.ndarray, color: tuple[int, int, int]) -> np.ndarray:
        mask = self.predict(image)
        alpha = mask[:, :, None]
        bg = np.zeros_like(image, dtype=np.float32)
        bg[:] = color
        result = image.astype(np.float32) * alpha + bg * (1.0 - alpha)
        return result.astype(np.uint8)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Replace ID photo background with BiRefNet.")
    parser.add_argument("--input", required=True, help="Input image path")
    parser.add_argument("--output", required=True, help="Output image path")
    parser.add_argument(
        "--model",
        default="model_fp16.onnx",
        help="Model filename under script directory (default: model_fp16.onnx)",
    )
    parser.add_argument(
        "--providers",
        default="CUDAExecutionProvider,CPUExecutionProvider",
        help="ONNX Runtime providers, comma-separated",
    )
    return parser


def main() -> None:
    import time
    start_time = time.time()


    args = build_parser().parse_args()
    script_dir = Path(__file__).resolve().parent
    model_path = script_dir / args.model
    input_path = Path(args.input).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve()

    if not model_path.exists() or not model_path.is_file():
        raise FileNotFoundError(f"Model not found under script directory: {model_path}\
            please download in https://huggingface.co/onnx-community/BiRefNet-portrait-ONNX/resolve/main/onnx/model_fp16.onnx")
    if not input_path.exists():
        raise FileNotFoundError(f"Input image not found: {input_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    providers = [p.strip() for p in args.providers.split(",") if p.strip()]
    model = BiRefNet(model_path=model_path, providers=providers)

    image = cv2.imread(str(input_path), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"Failed to read input image: {input_path}")

    white = model.replace_background(image=image, color=(255, 255, 255))
    ok = cv2.imwrite(str(output_path), white)
    if not ok:
        raise RuntimeError(f"Failed to write output image: {output_path}")

    print("Done.")
    print(f"Input : {input_path}")
    print(f"Output: {output_path}")
    print(f"Model : {model_path}")
    print(f"Providers: {providers}")

    end_time = time.time()
    print(f"Time taken: {end_time - start_time} seconds")


if __name__ == "__main__":
    main()
