import numpy as np
from PIL import Image

from app.agents.embedding import image_preprocessing as module
from app.agents.embedding.image_preprocessing import cached_cut_out, cut_out, pieces


def studio_shot(boxes, size=(200, 100)) -> Image.Image:
    image = Image.new("RGB", size, (250, 250, 250))
    for box in boxes:
        image.paste((212, 175, 55), box)
    return image


def test_cut_out_crops_and_pads_to_a_white_square():
    cutout = cut_out(studio_shot([(80, 40, 120, 60)]))

    assert cutout.image.width == cutout.image.height
    assert cutout.mask is not None
    assert cutout.mask.shape == (cutout.image.height, cutout.image.width)
    # The piece now fills most of the square's width
    assert cutout.mask.any(axis=0).sum() > 0.6 * cutout.image.width
    assert cutout.image.getpixel((0, 0)) == (255, 255, 255)


def test_cut_out_keeps_the_photo_when_nothing_is_found(monkeypatch):
    monkeypatch.setattr(module, "foreground_mask", lambda image: None)
    cutout = cut_out(Image.new("RGB", (60, 30), (10, 120, 200)))
    assert cutout.mask is None
    assert cutout.image.size == (60, 60)


def test_cut_out_ignores_a_mask_covering_almost_everything(monkeypatch):
    monkeypatch.setattr(module, "foreground_mask", lambda image: np.ones(image.size[::-1], dtype=bool))
    assert cut_out(Image.new("RGB", (50, 50))).mask is None


def test_busy_photo_goes_through_rembg(monkeypatch):
    calls = []

    def fake_remove(image, session, only_mask):
        calls.append(image.size)
        mask = Image.new("L", image.size, 0)
        mask.paste(255, (20, 20, 40, 40))
        return mask

    import rembg

    monkeypatch.setattr(rembg, "remove", fake_remove)
    monkeypatch.setattr(module, "_rembg_session", lambda: None)
    noise = np.random.default_rng(0).integers(0, 255, (64, 64, 3), dtype=np.uint8)

    cutout = cut_out(Image.fromarray(noise))

    assert calls == [(64, 64)]
    assert cutout.mask is not None


def test_pieces_splits_separate_parts_largest_first():
    cutout = cut_out(studio_shot([(10, 10, 90, 90), (150, 40, 170, 60)]))
    found = pieces(cutout)
    assert len(found) == 2
    assert all(piece.width == piece.height for piece in found)


def test_one_part_has_no_pieces():
    assert pieces(cut_out(studio_shot([(80, 40, 120, 60)]))) == []


def test_cached_cut_out_reuses_the_saved_copy(tmp_path):
    source = tmp_path / "images" / "rings" / "ring-1.jpg"
    source.parent.mkdir(parents=True)
    studio_shot([(80, 40, 120, 60)]).save(source)
    cache = tmp_path / "cutouts"

    first = cached_cut_out(source, cache)
    assert (cache / "rings" / "ring-1.png").exists()
    second = cached_cut_out(source, cache)

    assert second.image.size == first.image.size
    assert np.array_equal(second.mask, first.mask)
