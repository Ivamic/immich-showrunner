# SPDX-License-Identifier: AGPL-3.0-or-later
"""Make src/showrunner/slideshow/prompts.json: CLIP embeddings of the words slideshows compare
photos with (a screenshot, a document… against people, a beach…).

The app has only the image half of CLIP; the text half is needed once, here. It runs in OpenCV 5
(OpenCV 4 read the text model but gave the same vector for every text), the same OpenCV as the
app, so no ONNX Runtime and no container are needed. The text model and its tokenizer come from the
same revision as the image model (`showrunner.slideshow.models`), checked by their SHA-256:

    B=https://huggingface.co/immich-app/ViT-B-32__laion2b-s34b-b79k/resolve/19a057a0fb927cf239541300e74237cd56c7ffe2/textual
    curl -L -o models/textual.onnx $B/model.onnx
    curl -L -o models/tokenizer.json $B/tokenizer.json
    uv run --with tokenizers==0.22.1 python tools/clip_prompts.py models src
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

TEXT_MODEL_SHA256 = "48c25be37b352398f2533c9426dab6f9340535e14e46f884cc894236a5060722"
TOKENIZER_SHA256 = "6d9109cc838977f3ca94a379eec36aecc7c807e1785cd729660ca2fc0171fb35"
IMAGE_MODEL = "clip-vit-b-32-laion2b@b9ce24b91a8c"
CONTEXT = 77

PROMPTS: dict[str, list[str]] = {
    # Not for a slideshow.
    "junk": [
        "a screenshot of a phone screen",
        "a screenshot of a computer screen",
        "a photo of a document",
        "a scanned page of text",
        "a photo of a receipt",
        "a photo of a whiteboard with notes",
        "a QR code",
        "a meme with text",
        "a slide of a presentation",
        "a photo of a form or a ticket",
    ],
    # What family photos show.
    "photo": [
        "a photo of people",
        "a family photo",
        "a selfie",
        "a photo of a child",
        "a group photo at a party",
        "a landscape photo",
        "a photo of the sea and a beach",
        "a photo of mountains",
        "a photo of a city street",
        "a photo of a building",
        "a photo of a room",
        "a photo of food on a table",
        "a photo of an animal",
        "a photo of flowers and plants",
        "a photo of snow in winter",
        "a photo taken at night",
        "a tourist posing in front of a landmark",
        "a person standing next to a sign",
        "a photo in a museum",
        "a photo of a person in a shop",
        "a street with shop signs",
        "a photo of ancient ruins",
        "an aerial photo of a landscape from above",
        "a wide view over a valley",
    ],
}


def main(models: Path, src: Path) -> None:
    text_model = models / "textual.onnx"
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
            # The tokenizer adds the start and end tokens; the rest is 0, as in OpenCLIP.
            ids = tokenizer.encode(text).ids[:CONTEXT]
            tokens = np.zeros((1, CONTEXT), np.int32)
            tokens[0, : len(ids)] = ids
            net.setInput(tokens)
            vector = np.asarray(net.forward(), dtype=np.float32).reshape(-1)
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
    target = src / "showrunner" / "slideshow" / "prompts.json"
    data = {"model": IMAGE_MODEL, "prompts": entries}
    target.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {len(entries)} prompts to {target}; most alike pair {float(alike.max()):.3f}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
