"""Pictures PhantomPhanatic's pack (ACZ-pack) is missing, drawn from that
pack's own pictures on the player's machine.  Nothing here is artwork: each
entry names a source picture (checked by its SHA-256, so only the published
pack is used) and the steps that turn it into the missing one.

install_packs.py draws them into the pack folder 'ACZ-pack-extras' when the
source is installed.  Needs Pillow.
"""
import os

PACK = 'ACZ-pack-extras'

# name to write: (source name, source SHA-256, steps, what it is)
EXTRAS = {
    'b2987a9d949e807c-bfc52c0e5ec9179c-00001554': (
        '43b11d35638cfebf-bfc52c0e5ec9179c-00001554',
        'c10b2db6139fb73b7bd929aa9f727ad38e75e1e1992020468d0d5c5d54a7b0f1',
        # crop to the letter, resize it to the game's smaller T, place it there
        {'canvas': (128, 128), 'size': (38, 58), 'at': (0, 20)},
        'the subtitle letter T, from the pack\'s larger T'),
}


def draw(src, out, steps):
    from PIL import Image
    im = Image.open(src).convert('RGBA')
    glyph = im.crop(im.getchannel('A').getbbox())
    canvas = Image.new('RGBA', steps['canvas'], (0, 0, 0, 0))
    canvas.paste(glyph.resize(steps['size'], Image.LANCZOS), steps['at'])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    canvas.save(out + '.part', format='PNG')
    os.replace(out + '.part', out)
