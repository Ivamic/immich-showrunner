# SPDX-License-Identifier: AGPL-3.0-or-later
"""Make geocalib_net.onnx: the network of GeoCalib, for levelling the horizon of photos.

GeoCalib (Veicht, Sarlin, Lindenberger, Pollefeys, ECCV 2024; https://github.com/cvg/GeoCalib)
finds how a camera was held from one picture. Its code is Apache-2.0 and its weights CC BY 4.0.
The app runs only its network, exported here to ONNX and read by OpenCV DNN (no torch, no ONNX
Runtime); the optimizer that turns the network's fields into the roll of the camera is written
again in numpy (`showrunner.slideshow.horizon`).

The NMF layer of the network draws random bases on every call, so the original gives slightly
different answers each time (up to about 0.2 degrees). Here the bases are drawn once from a fixed
seed and kept in the file: the export, and the app, give the same answer every time.

    GEOCALIB=git+https://github.com/cvg/GeoCalib@1dedb29f94fc11b896c5f572005978aeebccd67f
    uv run --no-project --python 3.12 --with "geocalib @ $GEOCALIB" \\
        --with torch==2.15.0 --with onnx==1.23.2 python tools/export_geocalib.py models

The weights (geocalib-pinhole.tar of release v1.0) are downloaded by GeoCalib into the cache of
torch and checked here by their SHA-256. The file made then has the size and SHA-256 written in
`showrunner.slideshow.models.GEOCALIB`.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import torch  # type: ignore[import-not-found]
from geocalib import GeoCalib, modules  # type: ignore[import-not-found]

WEIGHTS_SHA256 = "86d6aeacd8bbd974c59ce39f61854e00d36911c732ad89be471476fd708722ac"
SEED = 0


class Network(torch.nn.Module):  # type: ignore[misc]
    """The network of GeoCalib without its optimizer: picture -> up field, its confidence,
    latitude field, its confidence."""

    def __init__(self, model: torch.nn.Module) -> None:
        super().__init__()
        self.model = model

    def forward(self, image: torch.Tensor) -> tuple[torch.Tensor, ...]:
        features = {
            "hl": self.model.backbone({"image": image})["features"],
            "ll": self.model.ll_enc({"image": image})["features"],
        }
        out = self.model.perspective_decoder({"features": features})
        return (
            out["up_field"],
            out["up_confidence"],
            out["latitude_field"],
            out["latitude_confidence"],
        )


def main(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    geocalib = GeoCalib(weights="pinhole")
    weights = Path(torch.hub.get_dir()) / "geocalib" / "pinhole.tar"
    digest = hashlib.sha256(weights.read_bytes()).hexdigest()
    if digest != WEIGHTS_SHA256:
        sys.exit(f"{weights} is not the weights of release v1.0: sha256 {digest}")
    generator = torch.Generator().manual_seed(SEED)
    bases = torch.nn.functional.normalize(torch.rand((1, 512, 64), generator=generator), dim=1)
    modules.NMF2D._build_bases = lambda self, b, s, d, r, device="cpu": bases.expand(
        b * s, d, r
    ).to(device)
    network = Network(geocalib.model).eval()
    out = folder / "geocalib_net.onnx"
    # The size of a picture: 320 on the short side, both sides multiples of 32.
    torch.onnx.export(
        network,
        (torch.zeros(1, 3, 320, 480),),
        str(out),
        opset_version=17,
        dynamo=False,
        input_names=["image"],
        output_names=["up", "upc", "lat", "latc"],
        dynamic_axes={
            "image": {2: "h", 3: "w"},
            "up": {2: "h", 3: "w"},
            "upc": {1: "h", 2: "w"},
            "lat": {2: "h", 3: "w"},
            "latc": {1: "h", 2: "w"},
        },
    )
    data = out.read_bytes()
    print(out, len(data), hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main(Path(sys.argv[1]))
