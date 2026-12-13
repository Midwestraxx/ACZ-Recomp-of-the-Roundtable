"""Xbox button prompts for AC Zero, from the ModDB addon "Xbox & Switch
Buttons for Ace Combat Zero" (Xbox_Switch_Buttons.7z, by highexplosiveautism:
https://www.moddb.com/games/ace-combat-zero-the-belkan-war/addons/xbox-switch-buttons-for-ace-combat-zero).
Its files are not in this repository; install_packs.py recognises them in the
player's own download by their SHA-256 (their names are shared with other
packs) and installs them as the pack 'xbox-buttons'.

The addon has no picture for the button prompts on the mission-result line.
make_result_strips() draws one from the player's own copy of
PhantomPhanatic's HD version of that line: the PlayStation icons are redrawn
as Xbox ones in the same style.  It needs Pillow and the Windows fonts Segoe UI
Bold and Bahnschrift.
"""
import hashlib
import os
import re

PACK = 'xbox-buttons'
MODERN = 'layout-modern'

# The addon's Xbox pictures, by SHA-256: PCSX2 name (without .png).
ICONS = {
    '1ff86030d1e81c305ce4a083e380f4b553ea57cc0b2a025e2c03a67d7a84fbc4':
        '2c29ec63c3fcf5b-57a5fc19290fbc02-00001554',
    'dd101cbe6460393c3e0607c53d070c458858532f433c1602863f1245dea88765':
        '94a74d6b0b0b0bc0-eb580197ffcfa658-00001554',     # Select prompt: View
    'd6cf43f49ebf9376553e6ee31843268f963bc8127dd2d46d1d4f0edd99892d0c':
        'c6e8f3b3cdf7a2a0-511b0d1f71a70dbc-00001554',     # Square prompt: X
    '80bbd3ab6ed5da997c1e6e70128835a9bed701d6dbb96696e6b06e9c25d43c66':
        'd293e931b88940e8-74ea008730498065-00001554',
    '63fea0d999112117671d5cff56f193e46561bdf003c3278f85c00f559b8bd76f':
        'ffc4e0b76b5c4727-1e3b086c7abe338c-00001554',
}
# The Modern layout swaps Square and Select, so their two prompts trade pictures.
MODERN_SWAP = {
    '94a74d6b0b0b0bc0-eb580197ffcfa658-00001554': 'c6e8f3b3cdf7a2a0-511b0d1f71a70dbc-00001554',
    'c6e8f3b3cdf7a2a0-511b0d1f71a70dbc-00001554': '94a74d6b0b0b0bc0-eb580197ffcfa658-00001554',
}
# Not in the addon as published, but seen next to its pictures in a copy of
# it: the game's own HUD sheet at 1x, unedited.  Installed, it
# would hide the HD version in other packs, so it is left out.
LEFT_OUT = {
    '4958f331448263cdc243e48fe1653ad13c60f2db378955b5429e06a212098ba8':
        'the game\'s HUD sheet at 1x, unedited (it would hide HD versions)',
}
NAMES = set(ICONS.values()) | {'d00645d18395b834-c3c4161ae78bdabb-00002214'}

# The mission-result line in PhantomPhanatic's pack (ACZ-pack), as published.
STRIP = '5ac8e4b1bf38c6c7-8e9e966d0b2ba1a4-00001a53'
STRIP_SHA256 = '6d546ebc230eb1219b72c4de07d3ec9ba712e8c0121f7c6684a049d25f2a4558'
STRIP_SOURCE_PACK = 'ACZ-pack'


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def is_xbox_folder(parts):
    """True when a file sits in a folder named for Xbox pictures (the addon's
    is 'Xbone'), for a version of the addon whose pictures have changed."""
    return any(re.search(r'xbox|xbone|series[ _-]?x', p, re.I) for p in parts[:-1])


def is_candidate(base):
    """True for a file name the addon uses (other packs use them too)."""
    return os.path.splitext(base)[0].lower() in NAMES


# ------------------------------------------------------- the result strip ----

SS = 4                                       # supersampling for smooth edges
FONTS = os.path.join(os.environ.get('SystemRoot') or os.environ.get('windir') or 'C:/Windows',
                     'Fonts')
DISC = (59, 59, 59)                          # the game's disc grey
A_GREEN, X_BLUE, LIGHT = (108, 190, 69), (64, 128, 232), (205, 205, 205)
CROSS_BOX = (100, 104, 158, 164)             # x0, y0, x1, y1 (exclusive)
SQUARE_BOX = (964, 104, 1019, 164)
R1_TEXT = (336, 112, 390, 153)               # area holding the "R1" text
R1_TEXT_COLOUR = (194, 192, 191)


def strip_missing():
    """Why the strips cannot be drawn here, or None."""
    try:
        import PIL  # noqa: F401
    except ImportError:
        return 'Pillow is not installed (python -m pip install pillow)'
    for f in ('segoeuib.ttf', 'bahnschrift.ttf'):
        if not os.path.isfile(os.path.join(FONTS, f)):
            return 'the Windows font %s is missing' % f
    return None


def make_result_strips(src, out_classic, out_modern):
    """Draw the Classic and Modern result lines from ACZ-pack's HD strip
    (2048x256, PS2 alpha 0..128)."""
    from PIL import Image, ImageDraw, ImageFont

    def layer(size):
        return Image.new('RGBA', (size[0] * SS, size[1] * SS), (0, 0, 0, 0))

    def disc_icon(box, draw_symbol):
        w, h = box[2] - box[0], box[3] - box[1]
        im = layer((w, h))
        d = ImageDraw.Draw(im)
        d.ellipse((0, 0, w * SS - 1, h * SS - 1), fill=DISC + (255,))
        draw_symbol(d, w * SS, h * SS)
        return im.resize((w, h), Image.LANCZOS)

    def letter(ch, colour):
        def draw(d, w, h):
            f = ImageFont.truetype(os.path.join(FONTS, 'segoeuib.ttf'), int(h * 0.62))
            l, t, r, b = d.textbbox((0, 0), ch, font=f)
            d.text(((w - (r - l)) / 2 - l, (h - (b - t)) / 2 - t), ch, font=f,
                   fill=colour + (255,))
        return draw

    def view_symbol(d, w, h):
        """Two overlapping rounded rectangles, as on the controller's View button."""
        lw = max(SS, int(w * 0.07))
        rw, rh = w * 0.36, h * 0.28
        rad = rh * 0.22
        x0, y0 = w * 0.22, h * 0.28
        d.rounded_rectangle((x0, y0, x0 + rw, y0 + rh), rad, outline=LIGHT + (255,), width=lw)
        x1, y1 = x0 + w * 0.2, y0 + h * 0.2
        d.rounded_rectangle((x1, y1, x1 + rw, y1 + rh), rad, fill=DISC + (255,),
                            outline=LIGHT + (255,), width=lw)

    def ps2_alpha(im):
        im.putalpha(im.getchannel('A').point(lambda v: (v * 128 + 127) // 255))
        return im

    def paste_ps2(base, icon, box):
        """Clear the box, then place the icon with alpha scaled to 0..128."""
        px = base.load()
        for y in range(box[1], box[3]):
            for x in range(box[0], box[2]):
                px[x, y] = (0, 0, 0, 0)
        base.alpha_composite(ps2_alpha(icon.copy()), (box[0], box[1]))

    def relabel_r1(base):
        px = base.load()
        x0, y0, x1, y1 = R1_TEXT
        for y in range(y0, y1):              # the box behind, row by row
            bg = px[x0 - 3, y]
            for x in range(x0, x1):
                px[x, y] = bg
        w, h = x1 - x0, y1 - y0
        im = layer((w, h))
        d = ImageDraw.Draw(im)
        f = ImageFont.truetype(os.path.join(FONTS, 'bahnschrift.ttf'), int(31 * SS * 1.36))
        l, t, r, b = d.textbbox((0, 0), 'RB', font=f)
        d.text(((w * SS - (r - l)) / 2 - l, (h * SS - (b - t)) / 2 - t), 'RB', font=f,
               fill=R1_TEXT_COLOUR + (255,))
        base.alpha_composite(ps2_alpha(im.resize((w, h), Image.LANCZOS)), (x0, y0))

    base = Image.open(src).convert('RGBA')
    if base.size != (2048, 256):
        raise ValueError('%s is %dx%d, not 2048x256' % ((src,) + base.size))
    paste_ps2(base, disc_icon(CROSS_BOX, letter('A', A_GREEN)), CROSS_BOX)
    relabel_r1(base)
    for out, symbol in ((out_classic, letter('X', X_BLUE)), (out_modern, view_symbol)):
        im = base.copy()
        paste_ps2(im, disc_icon(SQUARE_BOX, symbol), SQUARE_BOX)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        im.save(out + '.part', format='PNG')
        os.replace(out + '.part', out)
