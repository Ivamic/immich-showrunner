# SPDX-License-Identifier: AGPL-3.0-or-later
"""Make src/showrunner/slideshow/quality_prompts.json: SigLIP 2 vectors of the words photos are
scored with (a happy moment… against an empty wall, a document…), D-129.

The app has only the image half of SigLIP 2; the text half (1.1 GB) is needed once, here. It runs
in OpenCV 5, the same OpenCV as the app, so no ONNX Runtime is needed. The text model and its
tokenizer come from the same revision as the image model (`showrunner.slideshow.models.SIGLIP2`),
checked by their SHA-256:

    B=https://huggingface.co/onnx-community/siglip2-base-patch16-224-ONNX/resolve/dedd1e35000301332db9d8d769b3c0f9d5af72ad
    curl -L -o models/text_model.onnx $B/onnx/text_model.onnx
    curl -L -o models/tokenizer.json $B/tokenizer.json
    uv run --with tokenizers==0.22.1 python tools/siglip_prompts.py models src

The words were chosen on the answers of one person about photos of a family archive (which of
alike photos is the best, which photos are not worth showing): the words of what a photo shows
told it far better than words of how sharp or bright it is.
"""

from __future__ import annotations

import base64
import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from tokenizers import Tokenizer  # type: ignore[import-not-found]

TEXT_MODEL_SHA256 = "baf12d941beabafafb14f7b4adb38dc15be18681b964a84410ec53d9d65e6293"
TOKENIZER_SHA256 = "cb9140fae3ac5122c972d37adf83e1248471a38147ad76f8215c8872c6fd8322"
IMAGE_MODEL = "siglip2-base@c0573e3f4140"
CONTEXT = 64

PROMPTS: dict[str, list[str]] = {
    # A moment worth keeping.
    "good": [
        "a happy moment",
        "a photo of friends having fun",
        "a holiday photo",
        "a nice photo of a child",
    ],
    # What nobody wants to see again.
    "bad": [
        "a photo of an empty wall",
        "a photo of a ceiling",
        "a photo of the floor",
        "a photo of a document or a screen",
        "a photo through a dirty window",
        "a photo of a receipt",
    ],
}


def main(models: Path, src: Path) -> None:
    text_model = models / "text_model.onnx"
    tokenizer_file = models / "tokenizer.json"
    for path, expected in ((text_model, TEXT_MODEL_SHA256), (tokenizer_file, TOKENIZER_SHA256)):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != expected:
            sys.exit(f"{path} is not the file of the model: sha256 {digest}")
    tokenizer = Tokenizer.from_file(str(tokenizer_file))
    net = cv2.dnn.readNetFromONNX(str(text_model), cv2.dnn.ENGINE_OPENCV)
    entries: list[dict[str, str]] = []
    rows: list[np.ndarray] = []
    for group, texts in PROMPTS.items():
        for text in texts:
            # With the special tokens of the tokenizer; the rest is padding (0) up to 64.
            ids = tokenizer.encode(text).ids[:CONTEXT]
            tokens = np.zeros((1, CONTEXT), np.int64)
            tokens[0, : len(ids)] = ids
            net.setInput(tokens, "input_ids")
            vector = np.asarray(net.forward(["pooler_output"])[0], dtype=np.float32).reshape(-1)
            vector /= np.linalg.norm(vector)
            rows.append(vector)
            entries.append(
                {
                    "group": group,
                    "text": text,
                    "vector": base64.b64encode(vector.astype("<f2").tobytes()).decode(),
                }
            )
    vectors = np.stack(rows)
    alike = vectors @ vectors.T - np.eye(len(rows))
    if float(alike.max()) > 0.98:
        sys.exit(f"two texts got the same vector (similarity {float(alike.max()):.3f})")
    target = src / "showrunner" / "slideshow" / "quality_prompts.json"
    data = {"model": IMAGE_MODEL, "prompts": entries}
    target.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {len(entries)} prompts to {target}; most alike pair {float(alike.max()):.3f}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
