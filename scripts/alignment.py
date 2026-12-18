"""Measure a foreground silhouette against the open sky/background of a film plate.

All y coordinates and the side-to-centre drop are fractions of image height.
The model is y = crest + sag * (2*x-1)**2 with x in [0,1]. Measurements are
made on the source, before cropping. This module has no file or model dependencies.
"""

import cv2 as cv
import numpy as np


def _edges(im):
    """Boundary evidence with a preference for a quiet area above the edge."""
    h, w = im.shape[:2]
    blurred = cv.GaussianBlur(im.astype(np.float32), (5, 5), .85)
    step = np.zeros((h, w), np.float32)
    step[1:-1] = np.max(np.abs(blurred[2:] - blurred[:-2]), axis=2)
    noise = np.median(step[h//8:h//4], axis=0)
    above = cv.blur(step, (7, 15), anchor=(3, 14))
    above = np.roll(above, 4, axis=0)
    score = step / (step + 8 + 3 * noise + 4 * above)
    # A second rim inside a bowl, facade or bridge can be brighter than the
    # object's outline. Downweight later encounters with the same object.
    score[:int(h*.28)] = 0
    first = np.maximum.accumulate(score, axis=0)
    score[6:] *= 1 - .92 * first[:-6]
    return score, first


def _arc(score):
    h, w = score.shape
    cols = np.arange(2, w, 5)
    x = 2 * (cols+.5)/w - 1
    sq = x*x
    # Vote on a coarse bank of parabolas, then refine with local edge maxima.
    soft = cv.GaussianBlur(score, (5, 9), 1.35)
    levels = np.arange(round(.32*h), round(.65*h)+1, 2)
    drops = np.arange(0, round(.34*h)+1, 2)
    rows = levels[:, None, None] + np.rint(drops[:, None]*sq).astype(int)
    votes = soft[rows, cols] * (1.35 - .65 * sq)
    support = votes.mean(axis=2)
    bias = 1 - .11*((levels[:, None]/h-.49)/.18)**2 - .05*((drops/h-.11)/.23)**2
    a, b = np.unravel_index(np.argmax(support*bias), support.shape)
    crest, sag = float(levels[a]), float(drops[b])
    design = np.column_stack((np.ones_like(x), sq))
    for radius in (7, 4, 3):
        guess = crest + sag*sq
        offsets = np.arange(-radius, radius+1)[:, None]
        rows = np.clip(np.rint(guess).astype(int)+offsets, 0, h-1)
        weights = score[rows, cols] * np.exp(-.6*(offsets/radius)**2)
        pick = np.argmax(weights, axis=0)
        y = rows[pick, np.arange(len(cols))]
        quality = weights.max(axis=0)
        if np.count_nonzero(quality > .12) < len(cols)*.18:
            break
        fit = np.linalg.lstsq(design*quality[:, None], y*quality, rcond=None)[0]
        crest = np.clip(fit[0], .32*h, .65*h)
        sag = np.clip(fit[1], 0, .34*h)
    # Check support in several independent strips, penalizing the absence of
    # either flank and competing solutions far from this initial crest.
    strips = np.array_split(quality, 5)
    coverage = np.mean([min(1., np.mean(s > .29)/.78) for s in strips])
    rival = support[np.abs(levels-crest) > .047*h].max()
    margin = np.clip((support[a,b]-rival)/max(.001, support[a,b]), 0, 1)
    conf = .48*coverage + .32*np.clip((quality.mean()-.12)/.55, 0, 1) + .2*margin
    return (crest+.5)/h, sag/h, conf


def _skyline(first, crest, sag, conf, rigid):
    """Separate central rooftops can leave the symmetry axis entirely empty."""
    h, w = first.shape
    hit = first > .51
    top = np.where(hit.any(axis=0), hit.argmax(axis=0), h)/h
    top = np.median(top.reshape(-1, 5), axis=1)
    u = np.abs(np.linspace(-1, 1, len(top)))
    centre = top[u < .25]
    # A midpoint sample may hit sky between towers. Keep narrow spires out of
    # the estimate, and allow for the blur footprint at the first crossing.
    high = np.quantile(centre, .09) + 2/h
    if rigid and .32 <= high <= .65 and (conf < .68 or high < crest-.014):
        sides = np.median(top[(u > .7) & (u < .95)])
        crest = high
        if conf < .68:
            sag = np.clip(sides-high, 0, .34)
            conf = min(.66, .25 + .48*np.mean(centre < high+.06))
        else:
            conf = min(conf, .76)
    elif not rigid and .42 < conf < .70 and .012 < crest-high < .038:
        # Soft irregular outlines: preserve the upper envelope of the object.
        crest = .75*high + .25*crest
    return crest, sag, conf


def measure(bgr, rigid=False):
    """Return a JSON-ready reframing suggestion for a uint8 OpenCV BGR image.

    Rigid plates prioritize the central roof line. Their sag is informational,
    and must not be applied as a geometric warp by the renderer. Low confidence
    and poor contrast request human inspection rather than silent acceptance.
    """
    if (not isinstance(bgr, np.ndarray) or bgr.dtype != np.uint8 or
            bgr.ndim != 3 or bgr.shape[2] != 3 or min(bgr.shape[:2]) < 2):
        raise ValueError("measure expects a nonempty H×W×3 uint8 BGR image")
    im = cv.resize(bgr, (640, 360), interpolation=cv.INTER_AREA)
    score, first = _edges(im)
    crest, sag, conf = _arc(score)
    crest, sag, conf = _skyline(first, crest, sag, conf, rigid)
    if conf < .18:
        crest, sag = .485, .102
    crest = float(np.clip(crest, .32, .65))
    sag = float(np.clip(sag, 0, .34))
    # Translate the crop window around the measured apex. Only use the extra
    # curvature zoom on fully supported, unbroken contours.
    edge_zoom = max(.485/crest, .515/(1-crest))
    curvature_zoom = 1 + max(0., sag-.10)*(1.45 if not rigid else 1.8)
    crop = min(1.48, max(1.02, edge_zoom, curvature_zoom if conf > .60 else 1))
    # Sample where the caption will actually fall after reframing.
    y = int((crest - .075/crop)*360)
    dx = round(64/crop)
    patch = im[y-9:y+10, 320-dx:320+dx]
    luma = cv.cvtColor(patch, cv.COLOR_BGR2GRAY)
    low, median, high = np.percentile(luma, [10, 50, 90])
    ink = "墨" if median >= 116 else "白"
    review = (conf < .70 or high-low > 70 or low < 116 < high or abs(median-116) < 12
              or edge_zoom > 1.48 or crest < .33 or crest > .64 or sag > .33)
    return dict(crest=round(crest, 4), sag=round(sag, 4), crop=round(float(crop), 4),
                ink=ink, confidence=round(float(np.clip(conf, 0, 1)), 3),
                review=bool(review))
