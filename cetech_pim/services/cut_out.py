# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Finding the product in a photo taken on a plain background, so that the rest can be white (D46).

Worked out on the site from the photo's own colours. Nothing is sent anywhere, and nothing of the
product is drawn or made up: a pixel is either kept as it was photographed or becomes white.

It works where the background is one plain surface, such as a sheet of paper, a wall or a table top.
Light that falls off across it and a soft shadow under the product are allowed for. Where the
background is not plain, or the product is too close to its colour, `find` gives no answer rather
than a poor one. A person still compares every copy with the original before it is used.

numpy comes with Frappe.
"""

WORK = 700  # pixels on the longest side: enough to find the outline
RING = 0.04  # of the shorter side: the edge of the photo, where the background is read
PLAIN = 0.8  # of that edge must be one surface
NOISIEST = 12  # how rough the surface may be, in steps of 0 to 255
DARK = 70  # below this a shadow cannot be told from a dark product
SMALLEST, LARGEST = 0.01, 0.92  # of the photo
UNSURE = 0.2  # of the product
THIN = 0.55  # less than this left after shaving the outline: only an outline was found

NOT_PLAIN = "not plain"
TOO_ALIKE = "too alike"


def find(image):
	"""``(mask, None)`` with white where the product is, or ``(None, reason)``. Takes an RGB image."""
	import numpy as np
	from PIL import Image, ImageFilter

	small = image.copy()
	small.thumbnail((WORK, WORK))
	seen = np.asarray(small.filter(ImageFilter.GaussianBlur(1.2))).astype(float)
	surface, plain, noise, ring = _background(np, seen)
	if plain < PLAIN or noise > NOISIEST:
		return None, NOT_PLAIN
	off = np.abs(seen - surface).max(2)
	shadow = _shadow(np, seen, surface) if surface.mean() > DARK else np.zeros_like(ring)
	near = max(10, 4 * noise + 6)
	product = _product(np, off < near, shadow, ring)
	if not SMALLEST < product.mean() < LARGEST:
		return None, TOO_ALIKE
	# A little stricter or looser should find the same thing; if not, part of the product was guessed.
	again = _product(np, off < near * 1.6, shadow, ring)
	if (product ^ again).sum() > UNSURE * product.sum():
		return None, TOO_ALIKE
	mask = Image.fromarray((product * 255).astype("uint8")).resize(image.size, Image.BICUBIC)
	soft = max(0.8, max(image.size) / WORK * 0.7)
	# The outermost pixels are a mix of product and background, so the edge is drawn just inside.
	mask = mask.filter(ImageFilter.GaussianBlur(soft)).point(
		lambda value: max(0, min(255, int((value - 160) * 255 / 80)))
	)
	return mask, None


def _product(np, same, shadow, ring):
	"""What is not joined to the photo's edge by background, with the shadow left out where it can be."""
	whole = _parts(np, ~_reach(np, ring & same, same))
	if not shadow.any():
		return whole
	without_shadow = _parts(np, ~_reach(np, ring & same, same | shadow))
	return whole if _is_outline(np, without_shadow) and not _is_outline(np, whole) else without_shadow


def _background(np, seen):
	"""The background as a smooth surface laid through the photo's edge, and how well it fits there."""
	height, width, _channels = seen.shape
	y, x = np.mgrid[0:height, 0:width]
	x, y = x / width - 0.5, y / height - 0.5
	band = max(4, int(min(height, width) * RING))
	ring = np.zeros((height, width), bool)
	ring[:band] = ring[-band:] = ring[:, :band] = ring[:, -band:] = True
	terms = np.stack([np.ones_like(x), x, y, x * x, y * y, x * y], -1)
	at, colours = terms[ring], seen[ring]
	fits = np.ones(len(at), bool)
	for _round in range(6):
		# What does not fit, such as a product that reaches the edge, is left out the next time.
		factors = np.linalg.lstsq(at[fits], colours[fits], rcond=None)[0]
		off = np.abs(at @ factors - colours).max(1)
		fits = off < max(8, 2.5 * np.median(off[fits]) + 2)
		if not fits.any():
			return terms @ factors, 0, 255, ring
	return terms @ factors, fits.mean(), float(np.median(off[fits])), ring


def _shadow(np, seen, surface):
	"""Darker than the background, of the same tint, and without an edge."""
	total, plain = seen.sum(2, keepdims=True), surface.sum(2, keepdims=True)
	tint = np.abs(seen / np.maximum(total, 1) - surface / np.maximum(plain, 1)).max(2)
	share = (total / np.maximum(plain, 1))[..., 0]
	down, across = np.gradient(seen.mean(2))
	return (tint < 0.02) & (share > 0.45) & (share < 1.08) & (np.hypot(down, across) < 3.2)


def _reach(np, start, allowed):
	"""Everything in ``allowed`` that is joined to ``start``."""
	now = start & allowed
	while True:
		grown = now
		for turned in (False, True):
			field, may = (grown.T, allowed.T) if turned else (grown, allowed)
			field = field.copy()
			for order in (range(1, len(field)), range(len(field) - 2, -1, -1)):
				step = -order.step
				for row in order:
					field[row] |= field[row + step] & may[row]
			grown = field.T if turned else field
		if (grown == now).all():
			return grown
		now = grown


def _parts(np, found):
	"""Without specks: each part at least a fiftieth of the largest, so a set of items stays whole."""
	from PIL import Image, ImageFilter

	image = Image.fromarray((found * 255).astype("uint8"))
	left = np.asarray(image.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))) > 127
	left = left.copy()
	parts = []
	while left.any() and len(parts) < 60:
		start = np.zeros_like(left)
		start[np.unravel_index(np.argmax(left), left.shape)] = True
		part = _reach(np, start, left)
		parts.append(part)
		left &= ~part
	largest = max((part.sum() for part in parts), default=0)
	kept = np.zeros_like(left)
	for part in parts:
		if part.sum() * 50 >= largest:
			kept |= part
	return kept


def _is_outline(np, found):
	"""True where little is left once the edge is shaved off: the inside was taken for background."""
	from PIL import Image, ImageFilter

	if not found.any():
		return True
	inside = np.asarray(Image.fromarray((found * 255).astype("uint8")).filter(ImageFilter.MinFilter(9))) > 127
	return inside.sum() < THIN * found.sum()
