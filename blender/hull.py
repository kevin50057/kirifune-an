"""Cross sections of the moored boat, in metres in boat-local space."""
LENGTH = 6.6

def section(t):
    fb = 1 - max(0.0, (-0.3 - t) / 0.7) ** 1.7
    fs = 1 - 0.28 * max(0.0, (t - 0.45) / 0.55) ** 2
    bot = 0.37 * fb * fs
    wid = 0.03 + 0.60 * (1 - max(0.0, (-0.25 - t) / 0.75) ** 2.2) * (1 - 0.2 * max(0.0, (t - 0.45) / 0.55) ** 2)
    k = -0.10 + 0.55 * max(0.0, (-0.35 - t) / 0.65) ** 2.0 + 0.14 * max(0.0, (t - 0.35) / 0.65) ** 2
    h = 0.38 + 0.50 * max(0.0, (-0.2 - t) / 0.8) ** 2.2 + 0.16 * max(0.0, (t - 0.3) / 0.7) ** 2
    return bot, wid, k, h

def waterline():
    """Intersect the lowest hull planks with the surface at y=0."""
    samples = []
    for i in range(35):
        t = 2 * i / 34 - 1
        bottom, beam, chine_y, sheer_y = section(t)
        keel_y = chine_y - 0.015
        if keel_y >= 0:
            width = 0.0
        elif chine_y > 0:
            width = bottom * -keel_y / 0.015
        else:
            mid_y = (chine_y + sheer_y) / 2
            width = bottom + (beam - bottom) * 0.55 * -chine_y / (mid_y - chine_y)
        samples.append((t * LENGTH / 2, width, keel_y))
    outline = []
    for i, (z, radius, keel) in enumerate(samples):
        if i:
            prev_z, _, prev_keel = samples[i - 1]
            if (keel < 0) != (prev_keel < 0):
                tip_z = prev_z + (z - prev_z) * prev_keel / (prev_keel - keel)
                outline.append([round(tip_z, 4), 0.0])
        if radius:
            outline.append([round(z, 4), round(radius, 4)])
    return outline
