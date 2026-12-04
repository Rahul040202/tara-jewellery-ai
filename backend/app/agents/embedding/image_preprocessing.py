"""Isolate the jewellery in a photo: cut it out, crop to it and pad onto a white square.

Studio shots on a plain background are masked by colour; other photos go through rembg.
The same steps run for catalog images and uploads, so backgrounds stop driving similarity.
"""

import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from app.core.config import settings

MAX_SIDE = 768
MIN_COVERAGE, MAX_COVERAGE = 0.003, 0.9
MARGIN = 0.04

_session = None
_session_lock = threading.Lock()


@dataclass
class Cutout:
    image: Image.Image
    # Foreground of `image`; None when nothing could be isolated
    mask: np.ndarray | None


def plain_background_mask(image: Image.Image) -> np.ndarray | None:
    """Foreground mask for a studio shot on a plain background; None for anything else."""
    rgb = np.asarray(image, dtype=np.float32) / 255
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    if border.std(axis=0).mean() >= 0.06:
        return None
    return np.abs(rgb - np.median(border, axis=0)).max(axis=2) > 0.12


def _rembg_session():
    global _session
    with _session_lock:
        if _session is None:
            from rembg import new_session

            _session = new_session(settings.image_cutout_model)
    return _session


def _without_specks(mask: np.ndarray, min_share: float = 0.001) -> np.ndarray:
    labels, count = ndimage.label(mask)
    if count < 2:
        return mask
    sizes = ndimage.sum(mask, labels, range(1, count + 1))
    keep = np.flatnonzero(sizes >= min_share * mask.size) + 1
    return np.isin(labels, keep)


def _without_backdrop(image: Image.Image, mask: np.ndarray) -> np.ndarray:
    """Drop masked pixels that match the backdrop, e.g. cloth showing inside a necklace."""
    if mask.all() or not mask.any():
        return mask
    rgb = np.asarray(image, dtype=np.float32) / 255
    backdrops = [np.median(rgb[~mask], axis=0)]

    # A large flat, pale area inside the mask is backdrop too; gold is too saturated to match
    gray = rgb.mean(axis=2)
    variance = ndimage.uniform_filter((gray - ndimage.uniform_filter(gray, 7)) ** 2, 7)
    flat = mask & (variance < 2e-4)
    if flat.sum() > 0.15 * mask.sum():
        colour = np.median(rgb[flat], axis=0)
        if (colour.max() - colour.min()) / colour.max() < 0.25 and colour.max() > 0.5:
            backdrops.append(colour)

    for backdrop in backdrops:
        mask = mask & (np.abs(rgb - backdrop).max(axis=2) > 0.1)
    return mask


def foreground_mask(image: Image.Image) -> np.ndarray | None:
    mask = plain_background_mask(image)
    if mask is None and settings.image_cutout_model:
        from rembg import remove

        # A hard cut: soft edges leave a ghost of the backdrop
        mask = np.asarray(remove(image, session=_rembg_session(), only_mask=True)) > 127
        mask = _without_backdrop(image, mask)
    return _without_specks(mask) if mask is not None else None


def pad_square(image: Image.Image, mask: np.ndarray | None = None) -> Cutout:
    side = max(image.size)
    offset = ((side - image.width) // 2, (side - image.height) // 2)
    square = Image.new("RGB", (side, side), "white")
    square.paste(image, offset)
    if mask is None:
        return Cutout(square, None)
    square_mask = np.zeros((side, side), dtype=bool)
    square_mask[offset[1] : offset[1] + image.height, offset[0] : offset[0] + image.width] = mask
    return Cutout(square, square_mask)


def cut_out(image: Image.Image) -> Cutout:
    image = image.convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    mask = foreground_mask(image)
    if mask is None or not MIN_COVERAGE <= mask.mean() <= MAX_COVERAGE:
        return pad_square(image)

    on_white = Image.new("RGB", image.size, "white")
    on_white.paste(image, mask=Image.fromarray(mask.astype(np.uint8) * 255))
    rows, cols = np.flatnonzero(mask.any(axis=1)), np.flatnonzero(mask.any(axis=0))
    pad = int(MARGIN * max(image.size))
    top, bottom = max(rows[0] - pad, 0), min(rows[-1] + pad + 1, image.height)
    left, right = max(cols[0] - pad, 0), min(cols[-1] + pad + 1, image.width)
    return pad_square(on_white.crop((left, top, right, bottom)), mask[top:bottom, left:right])


def pieces(cutout: Cutout, min_share: float = 0.05, limit: int = 4) -> list[Image.Image]:
    """Separate parts of the photo, e.g. a necklace and its earrings, largest first."""
    if cutout.mask is None:
        return []
    # Close small gaps so a chain stays in one piece
    joined = ndimage.binary_dilation(cutout.mask, iterations=max(cutout.mask.shape[0] // 50, 1))
    labels, count = ndimage.label(joined)
    if count < 2:
        return []
    sizes = ndimage.sum(cutout.mask, labels, range(1, count + 1))
    keep = [i + 1 for i in np.argsort(-sizes) if sizes[i] >= min_share * cutout.mask.sum()][:limit]
    if len(keep) < 2:
        return []
    found = []
    for label in keep:
        region = labels == label
        rows, cols = np.flatnonzero(region.any(axis=1)), np.flatnonzero(region.any(axis=0))
        # Only this piece, so a necklace crop does not include the earrings inside it
        alone = Image.new("RGB", cutout.image.size, "white")
        alone.paste(cutout.image, mask=Image.fromarray(region.astype(np.uint8) * 255))
        found.append(pad_square(alone.crop((cols[0], rows[0], cols[-1] + 1, rows[-1] + 1))).image)
    return found


def cached_cut_out(path: Path, cache_dir: Path | None) -> Cutout:
    """cut_out for a catalog image, reusing a saved copy while it is newer than the source."""
    from app.agents.embedding.image_embedding_agent import ImageEmbeddingAgent

    cached = cache_dir / path.parent.name / f"{path.stem}.png" if cache_dir else None
    if cached and cached.exists() and cached.stat().st_mtime >= path.stat().st_mtime:
        try:
            stored = Image.open(cached)
            stored.load()
            alpha = np.asarray(stored.getchannel("A")) > 0
            return Cutout(stored.convert("RGB"), alpha if alpha.any() else None)
        except (OSError, SyntaxError):
            cached.unlink(missing_ok=True)

    cutout = cut_out(ImageEmbeddingAgent.load_image(path))
    if cached:
        cached.parent.mkdir(parents=True, exist_ok=True)
        rgba = cutout.image.copy()
        alpha = cutout.mask if cutout.mask is not None else np.zeros(cutout.image.size[::-1], dtype=bool)
        rgba.putalpha(Image.fromarray(alpha.astype(np.uint8) * 255))
        rgba.save(cached)
    return cutout
