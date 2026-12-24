"""Generate offline administrative map previews from the pinned HDX ADM1 layer."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
LAYER_HASH = "56e7449b8d2e21824c03e2f5a06fc202514b35d632fd8b8193c6269e40371284"
SOURCE = "https://data.humdata.org/dataset/cod-ab-ukr"
LICENSE = "https://creativecommons.org/licenses/by/3.0/igo/"
SIZES = {"fullscreen": (858, 488), "dashboard": (476, 271)}
CITIES = {"UA80", "UA85"}


def read_features(layer: Path) -> list[dict]:
    """Require the exact reviewed revision and a unique P-code for each area."""
    raw = layer.read_bytes()
    if sha256(raw).hexdigest() != LAYER_HASH:
        raise ValueError("ADM1 layer hash mismatch")
    features = json.loads(raw)["features"]
    codes = {row["properties"]["adm1_pcode"] for row in features}
    if len(features) != 27 or len(codes) != 27 or not CITIES <= codes:
        raise ValueError("Unexpected ADM1 identities")
    return sorted(features, key=lambda row: row["properties"]["adm1_pcode"])


def crosswalk(features: list[dict]) -> list[dict]:
    """Match reviewed Ukrainian names to the legacy shapes and check both views."""
    old = ROOT / "assets/alert-map-0.115.0/Ukraine.geojson"
    geometry = ROOT / "assets/dashboard-map-0.115.44/geometry.json"
    legacy = {}
    for feature in json.loads(old.read_bytes())["features"]:
        props = feature["properties"]
        legacy[props["name:uk"].removesuffix(" область")] = props["iso3166-2"]
    rows = []
    for index, feature in enumerate(features, start=1):
        props = feature["properties"]
        code = props["adm1_pcode"]
        name = props["adm1_name1"]
        rows.append(dict(index=index, pcode=code, uk=name, en=props["adm1_name"],
                         legacy=None if code in CITIES else legacy[name]))
    matched = {row["legacy"] for row in rows if row["legacy"]}
    for view in json.loads(geometry.read_bytes())["views"].values():
        if len(matched) != 25 or matched != set(view["regions"]):
            raise ValueError("Legacy region map mismatch")
    return rows


def polygons(feature: dict) -> list:
    """Return polygons with the first ring as exterior and the rest as holes."""
    geometry = feature["geometry"]
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiPolygon":
        return geometry["coordinates"]
    raise ValueError("Unsupported ADM1 geometry")


def bounds(features: list[dict]) -> tuple[float, float, float, float]:
    """Measure one geographic extent shared by both display sizes."""
    west, south, east, north = 180., 90., -180., -90.
    for feature in features:
        for polygon in polygons(feature):
            for lon, lat, *_ in polygon[0]:
                west, east = min(west, lon), max(east, lon)
                south, north = min(south, lat), max(north, lat)
    return west, south, east, north


def owners(features: list[dict], size: tuple, extent: tuple) -> Image.Image:
    """Rasterize each territory on one grid. Holes leave earlier owners intact."""
    width, height = size
    west, south, east, north = extent
    factor = math.cos(math.radians((north + south) / 2))
    scale = min((width - 8) / ((east - west) * factor),
                (height - 8) / (north - south))
    dx = (width - (east - west) * factor * scale) / 2
    dy = (height - (north - south) * scale) / 2
    result = Image.new("L", size)
    for index, feature in enumerate(features, start=1):
        for polygon in polygons(feature):
            mask = Image.new("1", size)
            draw = ImageDraw.Draw(mask)
            for number, ring in enumerate(polygon):
                pts = [(round(dx + (x - west) * factor * scale),
                        round(dy + (north - y) * scale)) for x, y, *_ in ring]
                draw.polygon(pts, fill=int(number == 0))
            result.paste(index, mask=mask)
    return result


def outlines(owner: Image.Image) -> Image.Image:
    """Mark shared boundaries once and distinguish them from the coastline."""
    land = owner.point(lambda value: 255 if value else 0)
    internal = Image.new("L", owner.size)
    for dx, dy in [(1, 0), (0, 1)]:
        neighbor = ImageChops.offset(owner, dx, dy)
        diff = ImageChops.difference(owner, neighbor).point(bool_table())
        both = ImageChops.darker(land, ImageChops.offset(land, dx, dy))
        internal = ImageChops.lighter(internal, ImageChops.darker(diff, both))
    outer = ImageChops.subtract(land.filter(ImageFilter.MaxFilter(3)), land)
    return ImageChops.lighter(internal.point(lambda p: 128 if p else 0), outer)


def bool_table() -> list[int]:
    """Convert any nonzero pixel difference to a selected mask pixel."""
    return [0] + [255] * 255


def write_view(out: Path, name: str, features: list, extent: tuple) -> dict:
    """Save owner, outline and neutral preview images and verify visible areas."""
    owner = owners(features, SIZES[name], extent)
    outline = outlines(owner)
    base = Image.new("RGB", owner.size, "#0d1721")
    base.paste("#25404d", mask=owner.point(bool_table()))
    base.paste("#809aa6", mask=outline.point(lambda p: 255 if p == 128 else 0))
    base.paste("#cbdde2", mask=outline.point(lambda p: 255 if p == 255 else 0))
    counts = owner.histogram(mask=outline.point(lambda p: 255 if p == 0 else 0))
    if min(counts[1:28]) == 0:
        raise ValueError("A territory disappeared behind its outline")
    files = {}
    for suffix, img in [("owners", owner), ("outline", outline), ("preview", base)]:
        path = out / f"{name}-{suffix}.png"
        img.save(path)
        files[path.name] = sha256(path.read_bytes()).hexdigest()
    return dict(size=owner.size, visible_pixels=counts[1:28], sha256=files)


def main() -> None:
    """Generate an immutable preview directory, publishing after both views pass."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layer", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="New directory")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output directory already exists")
    features = read_features(args.layer)
    rows, extent = crosswalk(features), bounds(features)
    with TemporaryDirectory(dir=args.output.parent) as tmp:
        stage = Path(tmp) / "result"
        stage.mkdir()
        views = {key: write_view(stage, key, features, extent) for key in SIZES}
        manifest = dict(version="v05", layer_sha256=LAYER_HASH, source=SOURCE,
                        credit="SSPE Kartographia / OCHA Ukraine, HDX",
                        license=LICENSE, changes="Projected and rasterized ADM1",
                        regions=rows, views=views)
        (stage / "manifest.json").write_text(json.dumps(
            manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
        stage.rename(args.output)
    logger.info("Generated two administrative map previews with 27 territories")


if __name__ == "__main__":
    main()
