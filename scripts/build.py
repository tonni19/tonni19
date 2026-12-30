"""Builds the pictures for the profile README.

    pip install pillow fonttools
    python scripts/build.py              every picture
    python scripts/build.py activity     only the two that follow the contributions

The activity pictures go to live/. An hourly workflow redraws them and publishes
them on the activity branch, which the README links to. The rest go to assets/.

Needs the GitHub CLI (gh), signed in, for the language numbers. Fonts and tool
logos are downloaded once into .cache/. Everything else is drawn here: neon
on black, dithered like an old screen.
"""
import base64
import datetime
import io
import json
import math
import random
import re
import struct
import subprocess
import sys
import urllib.request
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fontTools.misc.transform import Transform
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
CACHE, OUT, LIVE = ROOT / ".cache", ROOT / "assets", ROOT / "live"
USER, NAME = "tonni19", "TONNI"
ABOUT = ["It's a beautiful day to make something strange.", "Art, code, games, research, and everything in between."]
ABOUT_END = "[ The story continues... ]"
SAYS = ["* Despite everything, it's", "still you."]
FONTS = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
FONT_FILES = ["pressstart2p/PressStart2P-Regular.ttf", "vt323/VT323-Regular.ttf", "imfellenglish/IMFeENrm28P.ttf", "imfellenglish/IMFeENit28P.ttf"]
LOGOS = "https://cdn.jsdelivr.net/npm/simple-icons@15/icons/"

# GitHub's own dark background first, so the pictures melt into the page.
GREYS = ["#0d1117", "#272c33", "#565d65", "#98a0a6", "#e6ebec"]
INK, SOFT, DIM, LINE, RED = GREYS[4], GREYS[3], GREYS[2], GREYS[1], "#ff2b3d"
FRINGE = "#46d9ff"

# Tools by row: logo file, name (read out by screen readers), tile colour and logo colour.
TOOLS = [[("figma", "Figma", "#d9583c", "w"), ("aseprite", "Aseprite", "#66708a", "w"), ("krita", "Krita", "#b05aa8", "w"),
          ("blender", "Blender", "#d97b2b", "w"), ("godotengine", "Godot", "#4583b0", "w"), ("unity", "Unity", "#262833", "w"),
          ("unrealengine", "Unreal Engine", "#262833", "w"), ("c", "C", "#5a6fb0", "w"), ("cplusplus", "C++", "#2f6299", "w"),
          ("php", "PHP", "#6c74aa", "w")],
         [("python", "Python", "#3b75a8", "w"), ("pytorch", "PyTorch", "#d9502f", "w"), ("scikitlearn", "scikit-learn", "#262833", "#e8953f"),
          ("numpy", "NumPy", "#262833", "#63aee0"), ("pandas", "pandas", "#4a3a86", "w"), ("jupyter", "Jupyter", "#d9722c", "w"),
          ("googlecolab", "Google Colab", "#262833", "#eda233"), ("kaggle", "Kaggle", "#2f9cc4", "w"), ("latex", "LaTeX", "#1f7d78", "w"),
          ("mysql", "MySQL", "#3f718f", "w"), ("supabase", "Supabase", "#262833", "#4fc58d")],
         [("html5", "HTML", "#cf5232", "w"), ("css", "CSS", "#6b4aa3", "w"), ("javascript", "JavaScript", "#e0ca4c", "k"),
          ("typescript", "TypeScript", "#3a72b8", "w"), ("nextdotjs", "Next.js", "#262833", "w"), ("astro", "Astro", "#262833", "#d98af0"),
          ("tailwindcss", "Tailwind CSS", "#262833", "#46bdd0"), ("capacitor", "Capacitor", "#3f93d6", "w"),
          ("git", "Git", "#d6543a", "w"), ("github", "GitHub", "#262833", "w")]]
FULL = ("javascript", "typescript", "css")  # logos that are already a filled square

CAT_HALF = """
..W.........
..WW........
..WPW.......
..WPPW..WWWW
..WWWWWWWWWW
.WWWWWWWWWWW
.WWWWWWWWWWW
.WWWKKWWWWWW
.WWWKKWWWWWW
.WWWKKWWWWWP
.WWWWWWWKWWK
..WWWWWWWKKW
...WWWWWWWWW
....WWWWWWWW
....WWWWWWWW
...WWWWWWWWW
...WWWWWWWWW
..WWWWWWWKWW
..WWWWWWWKWW
..WWWWWWWKWW
..WWWWWWWKWW
.WWWKWKWWKWK
.WWWWWWWWWWW"""
WALK_TOP = """
..................W..W..
W.................WWWW..
WW...............WWWWWW.
.W...............WWKWWK.
.W...............WWWWWW.
.WW..WWWWWWWWWWWWWWWWW..
..WWWWWWWWWWWWWWWWWWW...
...WWWWWWWWWWWWWWWW.....
...WWWWWWWWWWWWWWW......
...WWWWWWWWWWWWWWW......
...WWW.WW....WW.WWW....."""
LEGS = ["\n..WW...WW....WW...WW....\n..WW....WW..WW....WW....",
        "\n....WWWW......WWWW......\n....WW.WW.....WW.WW....."]
HEART = """
.WW...WW.
WWWW.WWWW
WWWWWWWWW
WWWWWWWWW
.WWWWWWW.
..WWWWW..
...WWW...
....W...."""
LINKS = {"linkedin": """
WWW...........
WWW...........
WWW...........
..............
WWW.WWW.WWWW..
WWW.WWWWWWWWW.
WWW.WWWWWWWWWW
WWW.WWWW..WWWW
WWW.WWW....WWW
WWW.WWW....WWW
WWW.WWW....WWW
WWW.WWW....WWW
WWW.WWW....WWW
WWW.WWW....WWW""", "email": """
.WWWWWWWWWWWWWW.
W.WWWWWWWWWWWW.W
WW.WWWWWWWWWW.WW
WWW.WWWWWWWW.WWW
WWWW.WWWWWW.WWWW
WWWWW.WWWW.WWWWW
WWWW.W.WW.W.WWWW
WWW.WWW..WWW.WWW
WW.WWWWWWWWWW.WW
W.WWWWWWWWWWWW.W
.WWWWWWWWWWWWWW.""", "discord": """
...WWW....WWW...
..WWWWWWWWWWWW..
.WWWWWWWWWWWWWW.
.WWWWWWWWWWWWWW.
.WWWWWWWWWWWWWW.
WWW...WWWW...WWW
WWW...WWWW...WWW
WWW...WWWW...WWW
WWWWWWWWWWWWWWWW
WWWWWWWWWWWWWWWW
WWWW.WWWWWW.WWWW
.WWWW......WWWW.
..WW........WW.."""}
# Left halves of four monster heads; the right half is a mirror image.
HEADS = {"appledhd": ("""
...WW........
...WPW.......
...WPPW..HHHH
...WPPWHHHHHH
...WWHHHHHHHH
...HHHHHHHHHH
..HHHHHHHHHHH
..HHHHHHHHWHH
.WHHHHHWWWWHW
WWHHHWWWWWWWW
WWHHWWWWWWWWW
WWHHWWWKKWWWW
WWHHWWWKKWWWW
WWHHWWWKKWWWN
WWHHWCWWWWWWK
.WHHWWWKWWWWK
..HHWWWWKKKKW
..HHHWWWWWWWW
...HHHWWWWWWW
.....HGGGGGGG
.....SSSSSSSS
....UUUUUUUUU
....SSSSSSSSS""", dict(H="#4b4560", P="#c98aa6", N="#c98aa6", C="#d9a3b8", S="#5c7fb5", U="#c9ad63")),
         "memory": ("""
.........YYYY
.......YYYYYY
..D...YYYYYYY
..DD.YYYYYYYY
...DYYYYYYYYY
....YYYYYYYYY
.DD.YYYYYYYYY
..DDYKKKKKKYY
...YKLLLLLLKK
...YKLLKKLLKY
...YKLLKKLLKY
.DDYKLLLLLLKY
..DYYKKKKKKYY
...YYYYYYYYYY
...YYYYYYYYDY
...YYYYYYYYYY
....YKYYYYYYY
....YYKKKKKKK
.....YYYYYYTT
......DDDDDDD
....WWWWDDDDD
...WWWWWWDDDD
..WWWWWWWWDDD""", dict(Y="#cdb054", D="#9a7c3c", L="#e6ebec", T="#e6ebec")),
         "shetu": ("""
.........RRRR
.......RRRRRR
......RRRRRRR
.....RRRRRRRR
.....RRRRBRRB
F....RRBBBBBB
FF...RBBBBBBB
FFF..BBBBBBBB
FFFF.BKKBBBBB
.FFFFBBBKKBBB
.FFFFBBYYKBBB
..FFFBBYKYBBB
.FFFFBBBBBBBB
FFFF.BBBBBBBB
FFF..BBKKKKKK
FF...BBKTKTKT
.....BBBKKKKK
......BBBBBBB
.......BBBBBB
........DDDDD
.....AAAAAAAA
....AAAAAAAAA
...AAAAAAAAAA""", dict(R="#b8475a", B="#5f93b8", F="#466f94", D="#466f94", Y="#dcc26a", T="#e8dfb0", A="#6d7188")),
         "nestly": ("""
.......HH....
.......HHH...
........HHWWW
......WWWWWWW
.....WWWWWWWW
....WWWWWWWWW
...WWWWWWWWWW
..WWWWWWWWWWW
.WWWGWWWWWWWW
.WWGWWWKKKWWW
WWWGWWWKEEWWW
WWWGWWWKEEWWW
WWWGWWWWWWWWW
WWWGGWWWWWWNN
WWW.GWWWWWWWN
WWW..WWWWWWWK
WWW..WWWWKWWK
.WW...WWWWKKW
.......WWWWWW
........GGGGG
.....PPPPPPPP
....PPPPPPPPP
...PPPPPPPWWP""", dict(H="#c9b98a", E="#a8475a", N="#4b4560", P="#7d5fa8"))}
TITLES = {"work": "Selected work", "tools": "Tools", "activity": "Activity"}

NEON = {"pink": "#a8658c", "cyan": "#6a93ad", "yellow": "#b89a62", "violet": "#7d74ab"}
# Waterfall: the colours of the activity section, from left to right.
WATERFALL = ["#4a6fb8", "#3f93b8", "#45b4b0"]
CAVE = ["#0d1117", "#17142f", "#2c1f56", "#54308a", "#a24bb0"]

# The kid in the header. Left half, mirrored. H hair, S skin, E closed eyes, C blush,
# M mouth, B sweater, P stripes, A Q sleeves, D shorts, O boots.
# The cat after a fall, and the friend who helps it up.
LIE = """
..................W..W..
..................WWWW..
.................WWWWWW.
W................WKKWKK.
WW...WWWWWWWWWW..WWWWWW.
.WWWWWWWWWWWWWWWWWWWWW..
..WWWWWWWWWWWWWWWWWWWW..
WWWW..WWWWWWWWWWW...WWWW"""
MONSTER_KID = """
.....D...D........
.....DD..DDYYY....
..D...DDDYYYYYY...
..DD.DYYYYYYYYYY..
...DDYYYYYYYYYYY..
....YYYYWWYYYWWY..
.DDDYYYYWKYYYWKY..
..DDYYYYWKYYYWKY..
....YYYYYYYYYYYYY.
....YYYKYYYYYYYKY.
.....YYYKWKWKWKY..
......YYYYYYYYY...
.....RRRRRRRRR....
Y....OOOOOOOOOO...
YY...RRRRRRRRRR...
.YYYYOOOOOOOOOO..."""
KID_LEGS = ["\n.....YY....YY.....\n.....YYY...YYY....", "\n.......YYYY.......\n.......YYYYY......"]
KID_INK = dict(Y="#cdb054", D="#96663c", W=INK, K=GREYS[0], R="#8f4a4a", O="#c48d4c")

KID = """
....HHHH
..HHHHHH
.HHHHHHH
.HHHHHHH
HHHHHHHH
HHHHSHHH
HHSSSHSH
HHSSSSSS
HHSEESSS
HHSSSSSS
HHSCSSSM
.HHSSSSS
.H..SSSS
......SS
....BBBB
...ABBBB
...QPPPP
...ABBBB
...QPPPP
...ABBBB
...SBBBB
....DDDD
....DDDD
....DDD.
....SS..
....OO..
...OOO.."""
KID_COLOURS = {"H": "#4a3446", "S": "#d3b487", "E": "#3a2a38", "C": "#c98f78", "M": "#8f5a58",
               "B": "#4c5c94", "P": "#9c5a80", "A": "#3a4775", "Q": "#784463", "D": "#322e4a", "O": "#5f4238"}
# One colour per kind of tool, row by row as in TOOLS.
PAW = """
..WW.WW..
..WW.WW..
WW.....WW
WW.WWW.WW
..WWWWW..
.WWWWWWW.
.WWWWWWW.
..WW.WW.."""
COMMANDS = {"FIGHT": """
.......WW
......WWW
.....WWW.
....WWW..
W..WWW...
WWWWW....
.WWW.....
WW.WW....""", "ACT": PAW, "ITEM": """
...WWW...
..W...W..
WWWWWWWWW
WWWWWWWWW
WWWW.WWWW
WWWWWWWWW
WWWWWWWWW
.WWWWWWW.""", "MERCY": """
WW.....WW
WWW...WWW
.WWW.WWW.
..WWWWW..
...WWW...
..WWWWW..
.WWW.WWW.
WWW...WWW"""}

BONE, SHADE, HAZE = "#d8d2e4", "#8f86a8", "#6f6885"
COAT, COAT_DARK, ROSE, AMBER, RUST = "#4c5c94", "#322e4a", "#9c5a80", "#c4a466", "#a8704e"

BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


# ---- helpers ----------------------------------------------------------------
def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=40) as r:
        return r.read()


def fetch(url):
    CACHE.mkdir(exist_ok=True)
    path = CACHE / url.rsplit("/", 1)[1]
    if not path.exists():
        path.write_bytes(get(url))
    return path


def dither(img, fade=None, ramp=GREYS):
    """Greyscale picture to a few colours, with an ordered pattern between them."""
    w, h = img.size
    src, out = img.load(), Image.new("P", (w, h))
    out.putpalette([int(c[i:i + 2], 16) for c in ramp for i in (1, 3, 5)])
    dst, top = out.load(), len(ramp) - 1
    for y in range(h):
        for x in range(w):
            v = src[x, y] / 255 * (fade(x, y) if fade else 1) * top
            dst[x, y] = min(top, int(v + (BAYER[y % 4][x % 4] + .5) / 16))
    return out


def tag(img, x, y, px, extra=""):
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    uri = base64.b64encode(buf.getvalue()).decode()
    return (f'<image href="data:image/png;base64,{uri}" x="{x}" y="{y}" width="{img.width * px}" '
            f'height="{img.height * px}" style="image-rendering:pixelated" preserveAspectRatio="none"{extra}/>')


class Face:
    def __init__(self, path):
        font = TTFont(path)
        self.glyphs, self.cmap = font.getGlyphSet(), font.getBestCmap()
        self.upm = font["head"].unitsPerEm

    def __call__(self, text, size, x, y, fill=INK, anchor="start"):
        scale = size / self.upm
        chars = [self.glyphs[self.cmap[ord(c)]] for c in text]
        x -= {"start": 0, "middle": .5, "end": 1}[anchor] * sum(g.width for g in chars) * scale
        pen = SVGPathPen(self.glyphs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
        for glyph in chars:
            glyph.draw(TransformPen(pen, Transform(scale, 0, 0, -scale, x, y)))
            x += glyph.width * scale
        return f'<path fill="{fill}" d="{pen.getCommands()}"/>'


def pixels(grid, px, x=0, y=0, **colours):
    paths = {}
    for row, line in enumerate(grid.strip("\n").split("\n")):
        for m in re.finditer(r"([A-Z])\1*", line):
            n = len(m.group())
            paths[m[1]] = paths.get(m[1], "") + f"M{x + m.start() * px} {y + row * px}h{n * px}v{px}h-{n * px}z"
    colours = {"W": INK, **colours}
    return "".join(f'<path fill="{colours[k]}" d="{d}" shape-rendering="crispEdges"/>' for k, d in paths.items() if k in colours)


def shade(colour, w, h):
    """One colour, lit from above: a lighter top and a darker foot, dithered together."""
    base = tuple(bytes.fromhex(colour[1:]))
    tones = [tuple(int(c * .74) for c in base), base, tuple(int(c + (255 - c) * .34) for c in base)]
    img = Image.new("RGB", (w, h))
    for y in range(h):
        for x in range(w):
            v = 2.3 * (1 - y / (h - 1)) - .15
            img.putpixel((x, y), tones[max(0, min(2, int(v + (BAYER[y % 4][x % 4] + .5) / 16)))])
    return img


def mix(a, b, k):
    return "#" + "".join(f"{round(x + (y - x) * k):02x}" for x, y in zip(bytes.fromhex(a[1:]), bytes.fromhex(b[1:])))


def water(at, level=3):
    """Waterfall's colour at a point from 0 to 1, from an empty day (0) to the busiest (4)."""
    i = min(int(at * (len(WATERFALL) - 1)), len(WATERFALL) - 2)
    colour = mix(WATERFALL[i], WATERFALL[i + 1], at * (len(WATERFALL) - 1) - i)
    return mix(colour, INK, .5) if level == 4 else mix(GREYS[0], colour, (.15, .42, .7, 1)[level])


def svg(w, h, label, body, css="", defs="", lines=True, ground=True):
    scan = (f'<pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse"><rect width="4" height="1.5" '
            f'fill="{GREYS[0]}" opacity=".5"/></pattern>') if lines else ""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{label}">
<style>
.beat{{animation:beat 1.6s steps(1) infinite}}
@keyframes beat{{0%,100%{{opacity:1}}50%{{opacity:.6}}}}
@keyframes swap{{0%{{opacity:1}}50%,100%{{opacity:0}}}}
{css}@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style>
<defs>{scan}{defs}</defs>
{f'<rect width="{w}" height="{h}" fill="{GREYS[0]}"/>' if ground else ""}
{body}
{f'<rect width="{w}" height="{h}" fill="url(#scan)"/>' if lines else ""}</svg>'''


# ---- the pictures -----------------------------------------------------------
def save_animation(path, still, frames, timing, scale):
    """Writes an animated PNG, enlarging one changed patch at a time to stay light on memory."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    def pack(img):
        rows, data, step = bytearray(), img.tobytes(), img.width * 4
        for y in range(img.height):
            line = b"".join(data[i:i + 4] * scale for i in range(y * step, (y + 1) * step, 4))
            # Repeated rows are stored as "same as above".
            rows += b"\0" + line + (b"\2" + bytes(len(line))) * (scale - 1)
        return zlib.compress(bytes(rows), 9)

    w, h = still.size
    out = [b"\x89PNG\r\n\x1a\n", chunk(b"IHDR", struct.pack(">IIBBBBB", w * scale, h * scale, 8, 6, 0, 0, 0)),
           chunk(b"acTL", struct.pack(">II", len(frames), 0)), chunk(b"IDAT", pack(still))]
    order, before = 0, None
    for img, ms in zip(frames, timing):
        patch = (0, 0, w, h)
        if before:
            changed = [ImageChops.difference(a, b).getbbox() for a, b in zip(img.split(), before.split())]
            changed = [c for c in changed if c] or [(0, 0, 1, 1)]
            patch = (min(c[0] for c in changed), min(c[1] for c in changed), max(c[2] for c in changed), max(c[3] for c in changed))
        x, y, right, bottom = patch
        out.append(chunk(b"fcTL", struct.pack(">IIIIIHHBB", order, (right - x) * scale, (bottom - y) * scale, x * scale, y * scale, ms, 1000, 0, 0)))
        out.append(chunk(b"fdAT", struct.pack(">I", order + 1) + pack(img.crop(patch))))
        order, before = order + 2, img
    path.write_bytes(b"".join(out) + chunk(b"IEND", b""))


def header():
    """Someone looks in a mirror, and the face looks back. Returns (still, frames, seconds each).

    Drawn on one pixel grid and enlarged at the end. The background is see-through.
    """
    w, h, mid, loop = 240, 152, 120, 18
    # Sizes follow the game: the mirror is 2.7 heads wide, 1.4 high, and ends just below the top of the real head.
    glass, box = (77, 5, 162, 53), (4, 108, 235, 147)
    seen_at, stands_at, waist = 13, 43, 21
    font = ImageFont.truetype(str(fetch(FONTS + FONT_FILES[0])), 8)
    front = [r + r[::-1] for r in KID.strip("\n").split("\n")]
    # From behind: the same shape, with hair where the face was.
    back = [re.sub("[SECM]", "H", r) if i < 12 else r for i, r in enumerate(front)]
    back[11], back[12], back[13] = "H" * 16, "H" * 16, ".HH.HHSSSSHH.HH."

    def figure(rows):
        """Two pixels per cell, with a dark outline so it stands clear of what is behind."""
        img = Image.new("RGBA", (36, 2 * len(rows) + 2))
        for pad, colours in ((1, dict.fromkeys(KID_COLOURS, GREYS[0])), (0, KID_COLOURS)):
            d = ImageDraw.Draw(img)
            for y, row in enumerate(rows):
                for x, c in enumerate(row):
                    if c in colours:
                        d.rectangle((2 + 2 * x - pad, 2 + 2 * y - pad, 3 + 2 * x + pad, 3 + 2 * y), fill=colours[c])
        return img

    face, behind, legs = figure(front), figure(back[:waist]), figure(back[waist:])
    # Away from the middle everything thins out into pixels, feet included.
    veil = Image.new("L", (w, h))
    for y in range(h):
        for x in range(w):
            r = math.hypot((x - mid) / 56, (y - 42) / 74)
            veil.putpixel((x, y), int(255 * max(0, min(1, (1.08 - r) / .42))))
    veil = dither(veil, ramp=["#000000", "#404040", "#808080", "#c0c0c0", "#ffffff"]).convert("L")

    def draw(sunk, seen, typed):
        img = Image.new("RGBA", (w, h))
        d = ImageDraw.Draw(img)
        left, top, right, bottom = glass
        d.rectangle(glass, fill="#211d33", outline="#7d6ba6")
        d.rectangle((left + 3, top + 3, right - 3, bottom - 3), fill="#131a26", outline="#544a78")
        for i, y in enumerate(range(top + 9, bottom - 4, 6)):  # the wooden wall behind you, seen in the glass
            d.line((left + 4, y, right - 4, y), fill="#222d40")
            d.line((left + 14 + i * 29 % 60, y + 1, left + 14 + i * 29 % 60, min(y + 5, bottom - 4)), fill="#222d40")
        mirrored = Image.new("RGBA", (w, h))
        mirrored.paste(face, (mid - 18, seen_at + sunk), face)
        mirrored.putalpha(mirrored.getchannel("A").point(lambda v: int(v * seen)))
        mirrored.paste((0, 0, 0, 0), (0, bottom - 3, w, h))
        img.alpha_composite(mirrored)
        img.alpha_composite(legs, (mid - 18, stands_at + 2 * waist))
        img.alpha_composite(behind, (mid - 18, stands_at + sunk))
        img.putalpha(ImageChops.multiply(img.getchannel("A"), veil))
        d = ImageDraw.Draw(img)
        d.fontmode = "1"
        d.rectangle(box, fill=GREYS[0], outline=HAZE)
        d.text((14, box[1] + 10), SAYS[0][:typed[0]], font=font, fill=BONE)
        d.text((30, box[1] + 24), SAYS[1][:typed[1]], font=font, fill=BONE)
        return img

    def state(t):
        typed = tuple(max(0, min(len(s), int((t - i * 2.34) / .0864))) for i, s in enumerate(SAYS))
        return int(t / 1.125) % 2, round(.55 + .25 * math.cos(math.tau * t / 9), 2), typed

    frames, last = [], None
    for tick in range(int(loop / .09)):  # keep a frame only when something moved
        now = state(tick * .09)
        if last is not None and now[2] == last[2] and now[0] == last[0] and abs(now[1] - last[1]) < .03:
            frames[-1][1] += 90
        else:
            frames.append([now, 90])
            last = now
    done = (0, .8, tuple(map(len, SAYS)))
    return draw(*done), [draw(*s) for s, _ in frames], [ms for _, ms in frames]


class Reel:
    """Collects CSS animations that all share one loop, written in seconds."""

    def __init__(self, length):
        self.length, self.css = length, []

    def add(self, frames, smooth=False):
        name = f"k{len(self.css)}"
        if frames[0][0] > 0:
            frames = [(0, frames[0][1]), *frames]
        steps = "".join(f"{min(100, 100 * t / self.length):.2f}%{{{css}}}" for t, css in frames)
        self.css.append(f".{name}{{animation:{name} {self.length}s {'linear' if smooth else 'steps(1)'} infinite}}\n"
                        f"@keyframes {name}{{{steps}100%{{{frames[-1][1]}}}}}\n")
        return name

    def show(self, *spans):
        frames = [(0, "opacity:0")] if spans[0][0] > 0 else []
        for a, b in spans:
            frames += [(a, "opacity:1"), (b, "opacity:0")]
        return self.add(frames)


def skeleton(arm):
    """The one you fight: small, grinning, hands in the pockets of an open coat."""
    img = Image.new("RGBA", (84, 70))
    d = ImageDraw.Draw(img)

    def sleeve(points, hand=None):
        d.line(points, fill=BONE, width=8, joint="curve")
        for x, y in points[1:]:
            d.ellipse((x - 4, y - 4, x + 3, y + 3), fill=BONE)
        d.line(points, fill=COAT, width=5, joint="curve")
        for x, y in points[1:]:
            d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=COAT)
        if hand:
            d.ellipse((hand[0] - 4, hand[1] - 4, hand[0] + 4, hand[1] + 4), fill=BONE)

    for x in (22, 38):  # legs, then slippers
        d.rectangle((x, 56, x + 3, 64), fill=BONE)
    d.rounded_rectangle((12, 63, 27, 68), 2, fill=ROSE, outline=BONE)
    d.rounded_rectangle((36, 63, 51, 68), 2, fill=ROSE, outline=BONE)
    d.polygon([(18, 50), (46, 50), (48, 60), (34, 60), (32, 55), (30, 60), (16, 60)], fill=COAT_DARK, outline=BONE)
    for x in (19, 44):
        d.line((x, 53, x, 58), fill=BONE)
    sleeve([(18, 38), (11, 46), (19, 51)])
    if arm == "pocket":
        sleeve([(46, 38), (53, 46), (45, 51)])
    d.polygon([(18, 34), (46, 34), (48, 53), (16, 53)], fill=COAT, outline=BONE)
    d.rectangle((28, 35, 36, 52), fill=BONE)
    for y in (41, 46):
        d.line((30, y, 34, y), fill=SHADE)
    d.line((22, 47, 26, 47), fill=BONE)
    d.line((38, 47, 42, 47), fill=BONE)
    if arm == "up":
        sleeve([(46, 38), (54, 38), (56, 25)], (56, 19))
    elif arm == "down":
        sleeve([(46, 38), (53, 44), (56, 53)], (58, 58))
    elif arm == "out":
        sleeve([(46, 38), (58, 37), (68, 37)], (75, 37))
    d.rounded_rectangle((17, 30, 47, 36), 3, fill=SHADE)  # hood
    d.ellipse((15, 0, 49, 27), fill=BONE)
    d.rounded_rectangle((19, 16, 45, 33), 6, fill=BONE)
    d.ellipse((20, 9, 29, 18), fill=GREYS[0])
    d.ellipse((35, 9, 44, 18), fill=GREYS[0])
    d.polygon([(32, 17), (30, 21), (34, 21)], fill=GREYS[0])
    d.arc((18, 10, 46, 27), 20, 160, fill=GREYS[0], width=1)
    d.arc((21, 15, 43, 31), 25, 155, fill=GREYS[0], width=1)
    for x, y in ((24, 25), (28, 27), (32, 27), (36, 27), (40, 25)):
        d.line((x, y - 1, x, y + 2), fill=GREYS[0])
    return img


def blaster(fire):
    """A cat's skull that fires from its mouth. Drawn facing down."""
    img = Image.new("RGBA", (48, 60))
    d = ImageDraw.Draw(img)

    def both(points, fill):
        d.polygon(points, fill=fill)
        d.polygon([(47 - x, y) for x, y in points], fill=fill)

    both([(3, 24), (4, 0), (20, 9)], BONE)
    both([(8, 14), (8, 6), (14, 10)], SHADE)
    d.ellipse((3, 5, 44, 40), fill=BONE)
    both([(3, 24), (0, 34), (7, 33), (6, 41), (14, 38)], BONE)
    gap = 5 if fire else 0
    d.polygon([(12, 32), (35, 32), (32, 48), (15, 48)], fill=BONE)
    both([(9 - gap, 36), (15 - gap, 37), (18 - gap // 2, 56), (13 - gap, 52)], BONE)
    if fire:
        d.polygon([(15, 42), (32, 42), (35, 58), (12, 58)], fill="#cfc6e0")
    else:
        d.polygon([(17, 45), (30, 45), (28, 56), (19, 56)], fill=BONE)
        for x in (19, 22, 25, 28):
            d.line((x, 45, x, 53), fill=GREYS[0])
        d.line((16, 45, 31, 45), fill=GREYS[0])
    both([(8, 22), (15, 17), (21, 25), (18, 32), (10, 30)], GREYS[0])
    both([(13, 23), (16, 23), (16, 27), (13, 27)], ROSE)
    d.line((23, 10, 23, 27), fill=GREYS[0], width=2)
    d.polygon([(21, 34), (26, 34), (24, 38), (23, 38)], fill=GREYS[0])
    return img


def bone(x, top, bottom):
    """A bone standing between two heights."""
    return (f"M{x - 1.5} {top + 3:.0f}h5v{bottom - top - 6:.0f}h-5z"
            f"M{x - 3.5} {top:.0f}h4v4h-4zM{x + 1.5} {top:.0f}h4v4h-4zM{x - 3.5} {bottom - 4:.0f}h4v4h-4zM{x + 1.5} {bottom - 4:.0f}h4v4h-4z")


def battle(title, body):
    """Eight seconds of the skeleton's opening attack, then the page breathes out and it starts again.

    Positions are in the game's own 640 by 480, scaled up and centred.
    """
    w, h, reel = 1280, 720, Reel(9)
    left, top, right, bottom = 240, 225, 405, 390  # the box

    def at(x, y):
        return f"transform:translate({x:.0f}px,{y:.0f}px)"

    # the skeleton
    poses = {"pocket": ((0, .12), (1.42, 1.72), (2.97, 9)), "up": ((.12, .25), (.95, 1.42)), "down": ((.25, .95),), "out": ((1.72, 2.97),)}
    who = "".join(f'<g class="{reel.show(*spans)}"{"" if arm == "pocket" else " opacity=" + chr(34) + "0" + chr(34)}>{tag(skeleton(arm), 256, 74, 2)}</g>'
                  for arm, spans in poses.items())
    blinks = [.16 + i * .1 for i in range(7)]
    for i, colour in enumerate(("#6fc3d4", AMBER)):
        spans = [(a, a + .1) for a in blinks[i::2]]
        who += f'<g class="{reel.show(*spans)}" opacity="0"><rect x="332" y="96" width="8" height="8" fill="{colour}"/><rect x="335" y="99" width="2" height="2" fill="{GREYS[0]}"/></g>'

    # bones: a row from the floor, then a tunnel sweeping right
    warn = f'<rect class="{reel.show((.76, .93))}" opacity="0" x="247" y="330" width="151" height="53" fill="none" stroke="{RED}" stroke-width="1.5"/>'
    row = "".join(bone(248 + i * 11, 331, 394) for i in range(14))
    rise = reel.add([(0, at(0, 70)), (.95, at(0, 70)), (1.04, at(0, 0)), (2.28, at(0, 0)), (2.42, at(0, 70))], smooth=True)
    bones = f'<g class="{reel.show((.95, 2.42))}" opacity="0"><path class="{rise}" d="{row}"/></g>'
    edge = [(1.84, 295), (2.0, 306), (2.13, 326), (2.26, 325), (2.39, 315), (2.52, 283), (2.65, 281), (2.78, 270), (2.91, 270), (3.04, 281), (3.16, 288)]
    tunnel, pace, spacing = "", 375, 24.5
    for i in range(21):
        t = 1.84 + i * spacing / pace
        a, b = next(((p, q) for p, q in zip(edge, edge[1:]) if p[0] <= t <= q[0]), edge[-2:])
        low = a[1] + (b[1] - a[1]) * min(1, (t - a[0]) / (b[0] - a[0]))
        tunnel += bone(-i * spacing, low, 392) + (bone(-i * spacing, 222, low - 43) if low - 43 > 232 else "")
    sweep = reel.add([(0, at(left - 4, 0)), (1.84, at(left - 4, 0)), (3.70, at(left - 4 + pace * 1.86, 0))], smooth=True)
    bones += f'<g class="{reel.show((1.84, 3.7))}" opacity="0"><path class="{sweep}" d="{tunnel}"/></g>'

    # the heart: (time, x, y)
    path = [(0, 322, 306), (.25, 322, 306), (.42, 328, 380), (.57, 340, 357), (.70, 343, 343), (.83, 343, 325), (.96, 343, 315), (1.09, 342, 309),
            (1.35, 342, 313), (1.48, 342, 318), (1.61, 343, 297), (1.74, 343, 279), (1.87, 343, 267), (2.0, 343, 272), (2.13, 343, 293), (2.26, 322, 299),
            (2.39, 302, 290), (2.52, 281, 283), (2.65, 277, 304), (2.78, 297, 292), (2.91, 318, 268), (3.04, 336, 262), (3.17, 336, 258), (3.30, 322, 258),
            (3.43, 315, 267), (3.56, 318, 277), (3.79, 314, 302), (3.93, 317, 305), (4.07, 317, 294), (4.21, 319, 271), (4.35, 318, 251), (4.49, 318, 238),
            (4.77, 317, 237), (4.91, 317, 242), (5.05, 317, 256), (5.19, 317, 276), (5.33, 315, 297), (5.47, 314, 300), (5.61, 317, 297), (5.75, 317, 287),
            (5.89, 317, 266), (6.03, 317, 246), (6.17, 317, 237), (8.9, 317, 237)]
    move = reel.add([(t, at(x - 322, y - 306)) for t, x, y in path], smooth=True)
    soul = (f'<g class="{move}"><g class="{reel.show((0, .25), (1.42, 9))}">{pixels(HEART, 1.8, 314, 299, W=RED)}</g>'
            f'<g class="{reel.show((.25, 1.42))}" opacity="0">{pixels(HEART, 1.8, 314, 299, W="#5f86e8")}</g></g>')

    # the skulls: where each one stops, which way it faces, when it comes, fires and leaves
    shut, wide = (tag(blaster(f), -48, -60, 2) for f in (False, True))
    guns = ""

    def gun(x, y, turn, size, start, enter, settle, fire, full, fade, end):
        nonlocal guns
        a = math.radians(turn)
        dx, dy = (start[0] - x) / size, (start[1] - y) / size
        dx, dy = dx * math.cos(a) + dy * math.sin(a), dy * math.cos(a) - dx * math.sin(a)
        go = reel.add([(0, f"transform:translate({dx:.0f}px,{dy:.0f}px) rotate(-150deg)"), (enter, f"transform:translate({dx:.0f}px,{dy:.0f}px) rotate(-150deg)"),
                       (settle, "transform:none"), (full, "transform:none"), (full + .12, "transform:translate(-26px,0)"), (fade, "transform:translate(-560px,0)")], smooth=True)
        beam = reel.add([(0, "transform:scaleY(0);opacity:0"), (fire - .01, "transform:scaleY(0);opacity:0"), (fire, "transform:scaleY(.12);opacity:1"), (full, "transform:scaleY(.85);opacity:1"),
                         ((full + fade) / 2, "transform:scaleY(1);opacity:1"), (fade, "transform:scaleY(.9);opacity:.9"),
                         (fade + .12, "transform:scaleY(.4);opacity:.45"), (end, "transform:scaleY(.12);opacity:0")], smooth=True)
        guns += (f'<g transform="translate({x} {y}) rotate({turn}) scale({size})"><g class="{reel.show((enter, end))}" opacity="0"><g class="{go}">'
                 f'<g class="{beam}" opacity="0"><rect x="30" y="-37" width="1500" height="74" fill="{ROSE}" opacity=".35"/><rect x="30" y="-29" width="1500" height="58" fill="#cfc6e0"/></g>'
                 f'<g transform="rotate(-90)"><g class="{reel.show((0, fire))}"><use href="#shut"/></g><g class="{reel.show((fire, 9))}" opacity="0"><use href="#wide"/></g></g></g></g></g>')

    def cross(t):
        for x, y, turn, start in ((258, 165, 90, (-60, -60)), (182, 248, 0, (-90, 40)), (374, 446, 270, (700, 540)), (458, 368, 180, (730, 420))):
            gun(x, y, turn, .92, start, t, t + .28, t + .77, t + .9, t + 1.24, t + 1.55)

    cross(2.88)
    for x, y, turn, start in ((189, 171, 45, (20, -80)), (456, 171, 135, (620, -80)), (189, 440, 315, (20, 560)), (456, 440, 225, (620, 560))):
        gun(x, y, turn, .92, start, 3.7, 4.0, 4.47, 4.6, 4.95, 5.27)
    cross(4.54)
    for x, turn, start in ((140, 0, (-120, 200)), (505, 180, (760, 200))):
        gun(x, 302, turn, 1.5, start, 5.25, 5.7, 6.28, 6.42, 6.85, 7.24)

    # health
    lost = [(0, 92, 1), (2.22, 91, .95), (2.39, 90, .85), (2.52, 89, .8), (2.65, 87, .72), (2.78, 83, .58), (2.91, 80, .43), (3.04, 76, .38), (3.12, 73, .35),
            (3.30, 71, .34), (3.43, 69, .33), (3.56, 67, .33), (3.65, 63, .33), (4.07, 60, .33), (4.35, 58, .33), (4.9, 55, .33), (5.19, 54, .33), (5.47, 53, .33),
            (5.75, 52, .33), (5.98, 51, .33), (6.59, 50, .33), (6.95, 49, .33), (7.5, 48, .33)]
    bar = f'<rect x="255" y="401" width="110" height="19" fill="#4b2434"/>'
    for colour, amounts in ((ROSE, [(t, hp / 92) for t, hp, _ in lost]), (AMBER, [(t, y) for t, _, y in lost])):
        grow = reel.add([(t, f"transform:scaleX({v:.3f})") for t, v in amounts])
        bar += f'<rect class="{grow}" style="transform-origin:255px 0" x="255" y="401" width="110" height="19" fill="{colour}"/>'
    hud = title(NAME, 15, 32, 418, BONE) + title("LV 19", 15, 124, 418, BONE) + title("HP", 10, 226, 415, BONE) + title("KR", 10, 374, 415, BONE) + bar
    for i, (t, hp, _) in enumerate(lost):
        span = reel.show((t, lost[i + 1][0] if i + 1 < len(lost) else 9))
        hud += f'<g class="{span}"{" opacity=" + chr(34) + "0" + chr(34) if i else ""}>{title(f"{hp} / 92", 15, 408, 418, "#c07aa2" if i else BONE)}</g>'
    for i, (name, icon) in enumerate(COMMANDS.items()):
        x = 32 + i * 155.5
        inside = 18 + 8 + 14 * len(name)
        start = x + (110 - inside) / 2
        hud += (f'<rect x="{x}" y="433" width="110" height="36" fill="none" stroke="{RUST}" stroke-width="2"/>'
                + pixels(icon, 2, round(start), 443, W=RUST) + title(name, 14, start + 26, 459, RUST))

    # the edges dissolve like the header's
    veil = Image.new("L", (320, 180))
    for y in range(180):
        for x in range(320):
            veil.putpixel((x, y), int(255 * max(0, min(1, x / 46, (319 - x) / 46, (y + 2) / 16))))
    veil = dither(veil, ramp=["#000000", "#404040", "#808080", "#c0c0c0", "#ffffff"])
    jolt = reel.add([(0, at(0, 0)), (.42, at(0, 9)), (.50, at(0, -4)), (.58, at(0, 2)), (.66, at(0, 0)), (3.67, at(2, 2)), (3.75, at(-2, 0)), (3.83, at(0, 0)),
                     (4.5, at(-2, 2)), (4.58, at(2, 0)), (4.66, at(0, 0)), (5.33, at(2, 2)), (5.41, at(-2, 0)), (5.49, at(0, 0)), (6.3, at(0, -5)), (6.4, at(2, 3)), (6.5, at(-2, 0)), (6.6, at(0, 0))])
    loop = reel.add([(0, "opacity:0"), (.12, "opacity:1"), (8.2, "opacity:1"), (8.9, "opacity:0")], smooth=True)
    frame = f'<rect x="{left}" y="{top}" width="{right - left}" height="{bottom - top}" fill="{GREYS[0]}" stroke="{BONE}" stroke-width="3.5"/>'
    out = (f'<g mask="url(#veil)"><g class="{loop}"><g transform="translate(160 0) scale(1.5)"><g class="{jolt}">{hud}<g class="bob">{who}</g>{frame}'
           f'<g clip-path="url(#arena)" fill="{BONE}">{warn}{bones}</g>{guns}{soul}</g></g></g></g>')
    css = "".join(reel.css) + ".bob{animation:bob 1.2s steps(2) infinite}\n@keyframes bob{50%{transform:translateY(2px)}}\n"
    defs = (f'<mask id="veil">{tag(veil, 0, 0, 4)}</mask><g id="shut">{shut}</g><g id="wide">{wide}</g>'
            f'<clipPath id="arena"><rect x="{left + 2}" y="{top + 2}" width="{right - left - 4}" height="{bottom - top - 4}"/></clipPath>')
    return svg(w, h, "A skeleton attacks with bones and skull-shaped blasters while a heart dodges. Fight, act, item, mercy.", out, css, defs, lines=False)


def waves():
    """A strip of slow interference, like the picture between two channels."""
    w, h, px = 320, 16, 4
    img = Image.new("L", (w, h))
    for y in range(h):
        for x in range(w):
            a = math.tau * x / w
            bend = 2.6 * math.sin(3 * a) + 1.7 * math.sin(5 * a + 1) + 1.2 * math.sin(8 * a + y / 6)
            v = .5 + .5 * math.sin(y * .72 + bend)
            img.putpixel((x, y), int(255 * v ** 2.2 * .95 * math.sin(math.pi * (y + .5) / h) ** 1.6))
    strip = dither(img, ramp=[GREYS[0], "#1f1b30", "#443a63", "#7d6ba6", "#b9aecf"])
    defs = (f'<linearGradient id="g"><stop offset="0" stop-color="#000"/><stop offset=".25" stop-color="#fff"/>'
            f'<stop offset=".75" stop-color="#fff"/><stop offset="1" stop-color="#000"/></linearGradient>'
            f'<mask id="ends"><rect width="1280" height="64" fill="url(#g)"/></mask>')
    css = ".drift{animation:drift 60s linear infinite}\n@keyframes drift{to{transform:translateX(-1280px)}}\n"
    body = f'<g mask="url(#ends)"><g class="drift">{tag(strip, 0, 0, px)}{tag(strip, 1280, 0, px)}</g></g>'
    return svg(1280, 64, "", body, css, defs)


def frame(n, edge, fill=None):
    """An empty square tile with notched pixel corners."""
    img = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(img)
    if fill:
        d.rectangle((1, 1, n - 2, n - 2), fill=fill)
    for line in ((2, 0, n - 3, 0), (2, n - 1, n - 3, n - 1), (0, 2, 0, n - 3), (n - 1, 2, n - 1, n - 3)):
        d.line(line, fill=edge)
    d.point([(1, 1), (n - 2, 1), (1, n - 2), (n - 2, n - 2)], fill=edge)
    return img


# Borrowed from the monsters in Selected work: Undyne, Alphys and Toriel.
LINK_COLOURS = {"linkedin": "#5f93b8", "email": "#cdb054", "discord": "#8a6cb8"}


def link(name, turn):
    """One social icon on a small tile. The three light up one after another."""
    rows, n, px = LINKS[name].strip("\n").split("\n"), 28, 3
    w, h = len(rows[0]), len(rows)
    img, light = frame(n, "#443d60", "#15141f"), frame(n, LINK_COLOURS[name])
    lit = mix(LINK_COLOURS[name], BONE, .45)
    tones, x0, y0 = shade(LINK_COLOURS[name], w, h), (n - w) // 2, (n - h) // 2
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c == "W":
                img.putpixel((x + x0, y + y0), (*tones.getpixel((x, y)), 255))
                light.putpixel((x + x0, y + y0), (*bytes.fromhex(lit[1:]), 255))
    css = (f".turn{{opacity:0;animation:turn 9s ease-in-out {turn * 1.2}s infinite}}\n"
           "@keyframes turn{0%,32%,100%{opacity:0}13%,19%{opacity:1}}\n")
    return svg(n * px, n * px, name.title(), tag(img, 0, 0, px) + f'<g class="turn">{tag(light, 0, 0, px)}</g>', css, lines=False, ground=False)


def head(name):
    """A monster's portrait for one project."""
    grid, colours = HEADS[name]
    colours = {"W": BONE, "G": "#a49db8", "K": "#15141f", **colours}
    n, px = 30, 3
    img = frame(n, "#443d60", "#15141f")
    for y, half in enumerate(grid.strip("\n").split("\n")):
        for x, c in enumerate(half + half[::-1]):
            if c != ".":
                img.putpixel((x + 2, y + 6), (*bytes.fromhex(colours[c][1:]), 255))
    if name == "shetu":  # the parts that are not symmetrical: eyepatch, its strap and a ponytail
        d = ImageDraw.Draw(img)
        d.rectangle((17, 14, 21, 17), fill=colours["K"])
        d.point([(16, 13), (15, 12), (14, 11), (22, 13), (22, 12)], fill=colours["K"])
        for box in ((17, 3, 22, 3), (17, 6, 22, 8), (16, 4, 24, 4), (16, 5, 25, 5), (21, 6, 26, 7), (23, 8, 26, 9), (24, 10, 26, 10)):
            d.rectangle(box, fill=colours["R"])
    return svg(n * px, n * px, name, tag(img, 0, 0, px), lines=False, ground=False)


def heading(text, title):
    """A section title. Its violet reads on both of GitHub's themes, so it needs no background."""
    dots = ""
    half = len(text) * 10 + 22
    for side in (-1, 1):
        for i in range(9):
            dots += f'<rect x="{240 + side * (half + i * 12) - 2}" y="18" width="4" height="4" opacity="{.8 * (1 - i / 9):.2f}"/>'
    return svg(480, 40, text, title(text, 20, 240, 30, NEON["violet"], "middle") + f'<g fill="{NEON["violet"]}" shape-rendering="crispEdges">{dots}</g>', lines=False, ground=False)


FLOWEY = """
.
.............YYYYY......YYY
..........YY...YYYYYY.YYYY..YYY
.........YYYYY.............YYYYY
........YYYYY..............YYYYYY
.........YY......WWWWWWW.....YYY
..............WWWWWWWWWWWW
....YYYYY....WWWWWWWWWWWWWWW....YYYYY
...YYYYYY...WWWWWWWWWWWWWWWWW...YYYYYY
..YYYYYYY..WWWWWW..WWW..WWWWWW..YYYYYYY
.YYY.......WWWWWW..WWW..WWWWWWW......YYY
.YYYYYYY...WWWWWW..WWW..WWWWWWW..YYYYYYY
.YYYYYYYY..WWWWWW..WWW..WWWWWWW.YYYYYYYY
...YYYYYY..WWW.WWWWWWWWWWW.WWWW.YYYYYY
....YYYYYY..WWW...........WWWW..YYYYY
.....YYYYY..WWWW.WWWWWWW.WWWWW.YYYYY
.............WWWW.......WWWWW
..........Y...WWWWWWWWWWWWWW
........YYY....WWWWWWWWWWWW....YY
.......YYYY......WWWWWWWW......YYY
......YYYY.YY................YY.YYY
......YYY.YYYYYY..........YYYYYY.YY
......YYY.YYYYYYYYYYY.YYYYYYYYYY.YY
......YYYYYYYYYYYY......YYYYYYYYYYY
........YYYYY...............YYYYY
..................GG
.................GGGG
.................GGGG
................GGGG
................GGG
................GGG
.................GGG
.................GGGG
..................GGGG
..................GGGG
...................GGGG
....................GGG
....................GGGG
...................GGGGG
..............G...GGGGGG...G
..............G..GGGGGGG...G
...............G..GGGGGG..G
................G........G
.................GGGGGGGG"""


def printed(text, file, size, px, x, y, fill):
    """Old book type, set in whole pixels like everything else here, with even gaps between the words."""
    font = ImageFont.truetype(str(fetch(FONTS + file)), size)
    img, at = Image.new("1", (600, size + 10)), 1
    d = ImageDraw.Draw(img)
    d.fontmode = "1"
    for word in text.split(" "):
        d.text((at, 1), word, font=font, fill=1)
        at = d.textbbox((at, 1), word, font=font)[2] + size // 3
    grid = "\n".join("".join("W" if img.getpixel((i, j)) else "." for i in range(at)) for j in range(img.height))
    # Smooth edges keep the strokes even when the picture is scaled.
    return pixels("." + grid[1:], px, x, y, W=fill).replace(' shape-rendering="crispEdges"', "")


def about():
    """Flowey tells the first lines of the story."""
    w, h, left, top = 1461, 200, 168, 26
    roman, italic = FONT_FILES[2:]
    flower = pixels(FLOWEY, 3, 6, top, W=BONE, Y="#cdb054", G="#5a9447")
    shut = "".join(f'<rect x="{5 + x * 3}" y="{top + 26}" width="8" height="14" fill="{BONE}"/><rect x="{6 + x * 3}" y="{top + 33}" width="6" height="3" fill="{GREYS[0]}"/>' for x in (17, 22))
    lines = "".join(printed(line, roman, 18, 3, left, 12 + i * 62, "#cbc1a8") for i, line in enumerate(ABOUT))
    end = printed(ABOUT_END, italic, 16, 3, left, 142, "#9a8450")
    css = (".rest{animation:rest 6s ease-in-out infinite}\n@keyframes rest{0%,100%{opacity:1}50%{opacity:.4}}\n"
           ".shut{opacity:0;animation:shut 5s steps(1) infinite}\n@keyframes shut{0%,100%{opacity:0}94%{opacity:1}97%{opacity:0}}\n")
    return svg(w, h, " ".join([*ABOUT, ABOUT_END]), f'{flower}<g class="shut" shape-rendering="crispEdges">{shut}</g>{lines}<g class="rest">{end}</g>', css, lines=False)


def stack():
    """Every tool as a solid tile in its brand's colour, packed close together."""
    box, gap = 100, 12
    out = ""
    for r, row in enumerate(TOOLS):
        x0 = (1280 - len(row) * (box + gap) + gap) // 2
        for c, (file, name, colour, mark) in enumerate(row):
            x, y = x0 + c * (box + gap), 8 + r * (box + gap)
            d = re.search(r'\bd="([^"]+)"', fetch(f"{LOGOS}{file}.svg").read_text("utf-8"))[1]
            mark = {"w": "#f3f0f8", "k": "#1c1b22"}.get(mark, mark)
            notch = f"M{x + 8} {y}h{box - 16}v4h4v4h4v{box - 16}h-4v4h-4v4h-{box - 16}v-4h-4v-4h-4v-{box - 16}h4v-4h4z"
            if file in FULL:  # the letters are holes in the square, so let the letter colour show through
                out += (f'<clipPath id="{file}"><path d="{notch}"/></clipPath><path fill="{colour}" d="{notch}"/>'
                        f'<rect x="{x + 5}" y="{y + 5}" width="{box - 10}" height="{box - 10}" fill="{mark}"/>'
                        f'<g clip-path="url(#{file})"><path fill="{colour}" transform="translate({x} {y}) scale({box / 24:.4f})" d="{d}"/></g>')
            else:
                size = 76 if file in ("kaggle", "mysql", "php", "scikitlearn") else 64
                edge = (box - size) / 2
                out += (f'<path fill="{colour}" d="{notch}"/><path fill="{mark}" '
                        f'transform="translate({x + edge:g} {y + edge:g}) scale({size / 24:.4f})" d="{d}"/>')
    names = ", ".join(tool[1] for row in TOOLS for tool in row)
    return svg(1280, 4 + len(TOOLS) * (box + gap), f"Tools: {names}", out, lines=False)


def numbers():
    query = f'''{{user(login:"{USER}"){{repositories(privacy:PUBLIC,ownerAffiliations:OWNER,isFork:false,first:100){{
      nodes{{languages(first:30){{edges{{size node{{name}}}}}}}}}}}}}}'''
    with ThreadPoolExecutor(2) as pool:
        page = pool.submit(get, f"https://github.com/users/{USER}/contributions")
        reply = subprocess.run(["gh", "api", "graphql", "-f", f"query={query}"], capture_output=True, check=True, encoding="utf-8").stdout
        page = page.result().decode()
    langs = Counter()
    for repo in json.loads(reply)["data"]["user"]["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            langs[edge["node"]["name"]] += edge["size"]
    cells = {}
    for td in re.findall(r"<td[^>]*data-date[^>]*>", page):
        cells[re.search(r'id="([^"]+)"', td)[1]] = (re.search(r'data-date="([^"]+)"', td)[1], int(re.search(r'data-level="(\d)"', td)[1]))
    days = {}
    for cell, text in re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>([^<]*)', page):
        if cell in cells:
            m = re.match(r"\s*(\d+)", text)
            days[cells[cell][0]] = (int(m[1]) if m else 0, cells[cell][1])
    if not langs or len(days) < 360:   # never replace good pictures with empty ones
        raise SystemExit(f"GitHub's answer looks wrong: {len(langs)} languages, {len(days)} days")
    return langs, dict(sorted(days.items()))


def stats(title, body, langs, days):
    w, h = 1280, 440
    longest = run = 0
    for count, _ in days.values():
        run = run + 1 if count else 0
        longest = max(longest, run)
    trio = [(sum(c for c, _ in days.values()), "contributions"), (sum(c > 0 for c, _ in days.values()), "active days"), (longest, "longest streak")]
    out = ""
    for i, (value, label) in enumerate(trio):
        x = 240 + i * 400
        out += title(str(value), 56, x + 3, 104, INK, "middle") + body(label, 40, x, 156, SOFT, "middle")
        if i:
            out += f'<rect x="{x - 202}" y="48" width="4" height="104" fill="{LINE}"/>'
    total = sum(langs.values())
    top = [(n, 100 * v / total) for n, v in langs.most_common(6)]
    for i, (name, pct) in enumerate(top):
        x, y = 90 + i // 3 * 580, 250 + i % 3 * 72
        out += body(name, 40, x, y) + body(f"{pct:.0f}%", 40, x + 520, y, SOFT, "end")
        out += f'<rect x="{x}" y="{y + 12}" width="520" height="10" fill="{LINE}"/><rect x="{x}" y="{y + 12}" width="{5.2 * pct:.1f}" height="10" fill="{water((0, .25, .5, .75, .88, 1)[i])}"/>'
    label = ", ".join(f"{v} {n}" for v, n in trio) + ". " + ", ".join(f"{n} {p:.0f}%" for n, p in top)
    return svg(w, h, label, out, lines=False)


SPEED, ENTER, LEAVE = 1560 / 36, -680, 800   # the cat's usual pace, and where it comes in and goes out
HOME, RUN = -600, 330                        # where Monster Kid waits, out of sight, and how fast he runs
FALLS = [-330, 60, 450]                      # where it trips; Monster Kid runs in every time


def plan():
    """For each fall: when it happens, when the nudge starts, and when the walk goes on."""
    t, x, out = 0, ENTER, []
    for i, stop in enumerate(FALLS):
        t += (stop - x) / SPEED
        nudge = t + .8 + max(1.9, (stop - HOME) / RUN) + .9   # he notices, runs over and takes a breath
        out.append((stop, t, nudge, nudge + 3.1))
        t, x = nudge + 3.1, stop
    return out, t + .3 + (LEAVE - x) / SPEED


PLAN, LOOP = plan()
START = PLAN[0][1] - 5   # the picture opens five seconds before the first fall


def activity(days):
    """The year's contributions. A cat follows a heart along the top, trips, and Monster Kid helps it up."""
    w, h, pitch, size, top = 1280, 270, 23, 19, 92
    first = datetime.date.fromisoformat(next(iter(days)))
    lead = (first.weekday() + 1) % 7
    weeks = (lead + len(days) + 6) // 7
    left = (w - weeks * pitch) // 2
    paths = {}
    for i, (_, level) in enumerate(days.values()):
        c, r = divmod(i + lead, 7)
        colour = water(c / (weeks - 1), level)
        paths[colour] = paths.get(colour, "") + f"M{left + c * pitch} {top + r * pitch}h{size}v{size}h-{size}z"
    grid = "".join(f'<path fill="{colour}" d="{d}"/>' for colour, d in paths.items())
    defs = ('<linearGradient id="beam"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff"/>'
            '<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient><linearGradient id="g"><stop offset="0" stop-color="#000"/>'
            '<stop offset=".08" stop-color="#fff"/><stop offset=".92" stop-color="#fff"/><stop offset="1" stop-color="#000"/></linearGradient>'
            f'<mask id="ends"><rect width="{w}" height="{h}" fill="url(#g)"/></mask>')
    r, K = Reel(LOOP), GREYS[0]
    move = lambda x, y=0: f"transform:translate({x:g}px,{y}px)"
    pose = lambda art, spans, at="": f'<g class="{r.show(*spans)}" opacity="0"><g transform="{at}">{art}</g></g>'
    falls = lambda a, z: [(f + a, f + z) for _, f, n, go in PLAN]     # seconds after each fall
    nudges = lambda *pairs: [(n + a, n + z) for _, f, n, go in PLAN for a, z in pairs]   # after each nudge begins
    starts, stops = [0] + [go for *_, go in PLAN], [f for _, f, _, _ in PLAN] + [LOOP]

    # the cat
    path, ahead, bounce, dash = [(0, move(ENTER))], [(0, move(0))], [(0, move(0))], [(0, move(0))]
    for x, f, n, go in PLAN:
        path += [(f, move(x)), (go, move(x))]
        ahead += [(f, move(0)), (f + 1.2, move(70)), (n + 1.5, move(70)), (n + 2.7, move(0))]
        bounce += [(f + .5, move(0, -8)), (f + .62, move(0, -3)), (f + .72, move(0))]
    path += [(LOOP, move(FALLS[-1] + (LOOP - PLAN[-1][3]) * SPEED))]
    legs = "".join(f'<g class="leg{i}">{pixels(g, 4, 0, 44)}</g>' for i, g in enumerate(LEGS))
    top = pixels(WALK_TOP, 4, K=K)
    still, trip = (top + pixels(LEGS[i], 4, 0, 44) for i in (0, 1))
    lie = pixels(LIE, 4, 0, 20, K=K)
    flat = sorted([(f + .5, n + .25) for _, f, n, _ in PLAN] + nudges((.65, 1)))
    cat = (f'<g class="{r.show(*zip(starts, stops))}">{top}{legs}</g>'
           + pose(trip, falls(0, .22), "rotate(13 78 52)") + pose(trip, falls(.22, .5), "translate(6 4) rotate(27 78 52)")
           + f'<g class="{r.add(bounce)}">{pose(lie, flat)}</g>'
           + pose(top, nudges((.25, .65), (1, 1.35)), "translate(0 8)") + pose(still, nudges((1.35, 3.1))))
    puff = ""
    for x, y, dx in ((-6, 44, -16), (4, 38, -8), (88, 38, 8), (98, 44, 16)):
        go = r.add([(0, move(0))] + [k for a, z in falls(.5, 1.1) for k in ((a, move(0)), (z, move(dx, -8)), (z + .01, move(0)))], smooth=True)
        puff += f'<rect class="{go}" x="{x}" y="{y}" width="4" height="4" fill="#98a0a6"/>'
    dust = pose(puff, falls(.5, 1.1))
    heart = f'<g class="{r.add(ahead, smooth=True)}"><g class="hop">{pixels(HEART, 3, 160, 14, W=RED)}</g></g>'
    beam = '<rect x="-30" y="58" width="230" height="157" fill="url(#beam)" opacity=".2"/>'

    # Monster Kid
    run, hops, flip, feet_on, waits = [(0, move(HOME))], [(0, move(0))], [(0, "transform:none")], [], nudges((1.45, 3.4))
    for i, (x, f, n, go) in enumerate(PLAN):
        here_at, off = n - .9, go + .3
        run += [(f + .8, move(HOME)), (here_at, move(x)), (off, move(x))]
        waits.append((here_at, n))
        for leap in (here_at + .15, n + 1.7, n + 2.1, n + 2.5):
            hops += [(leap, move(0, -4)), (leap + .1, move(0, -6)), (leap + .2, move(0, -4)), (leap + .3, move(0))]
        if i + 1 < len(PLAN):  # he keeps the cat company for a bit, then turns round and runs home
            turn = off + 2.4
            far = x + (turn - off) * SPEED
            home = turn + (far - HOME) / RUN
            assert home < PLAN[i + 1][1] + .8
            run += [(turn, move(far)), (home, move(HOME))]
            flip += [(turn, "transform:translateX(72px) scaleX(-1)"), (home, "transform:none")]
        else:
            home = LOOP
            run += [(LOOP, move(LEAVE))]
        feet_on += [(f + .8, here_at), (off, home)]
    waits.sort()
    body = pixels(MONSTER_KID, 4, **KID_INK)
    feet = pixels(KID_LEGS[0], 4, 0, 64, **KID_INK)
    steps = "".join(f'<g class="kid{i}">{pixels(g, 4, 0, 64, **KID_INK)}</g>' for i, g in enumerate(KID_LEGS))
    kid = (pose(body + steps, feet_on) + pose(body + feet, waits) + pose(feet, nudges((0, 1.45)))
           + pose(body, nudges((0, .25), (.65, 1)), "rotate(8 48 72)") + pose(body, nudges((.25, .65), (1, 1.45)), "rotate(17 48 72)"))
    art = (f'{grid}<g mask="url(#ends)" class="scene"><g class="{r.add(path, smooth=True)}"><g transform="translate(560 34)">{beam}{cat}{dust}{heart}</g></g>'
           f'<g class="{r.add(run, smooth=True)}"><g transform="translate(494 14)"><g class="{r.add(hops)}"><g class="{r.add(flip)}">{kid}</g></g></g></g></g>')
    css = f'''.leg0{{animation:swap .56s steps(1) infinite}}
.leg1{{opacity:0;animation:swap .56s steps(1) -.28s infinite}}
.kid0{{animation:swap .3s steps(1) infinite}}
.kid1{{opacity:0;animation:swap .3s steps(1) -.15s infinite}}
.hop{{animation:hop 1.12s ease-in-out infinite}}
@keyframes hop{{0%,100%{{transform:none}}50%{{transform:translateY(-10px)}}}}
{"".join(r.css)}.scene [class^="k"]:not([class^="kid"]){{animation-delay:-{START:.2f}s}}
'''
    total = sum(c for c, _ in days.values())
    return svg(w, h, f"{total} contributions in the last year, with a cat that trips as it walks along the graph and Monster Kid helping it up", art, css, defs, lines=False)


def avatar():
    """Profile picture. GitHub crops it to a circle, so everything stays central."""
    n, px = 38, 26
    glow = Image.new("L", (n, n))
    for y in range(n):
        for x in range(n):
            glow.putpixel((x, y), int(255 * max(0, .5 - math.hypot(x - 18.5, y - 18.5) / 42)))
    img = dither(glow, ramp=CAVE).convert("RGB")
    greys = {"W": GREYS[4], "K": GREYS[0], "P": "#ff4f9a"}
    for y, row in enumerate(CAT_HALF.strip("\n").split("\n")):
        for x, c in enumerate(row + row[::-1]):
            if c in greys:
                img.putpixel((x + 7, y + 7), tuple(bytes.fromhex(greys[c][1:])))
    for y, row in enumerate(["WW..WW", "WWWWWW", "WWWWWW", ".WWWW.", "..WW.."]):
        for x, c in enumerate(row):
            if c == "W":
                img.putpixel((x + 16, y + 20), tuple(bytes.fromhex(RED[1:])))
    img = img.resize((n * px, n * px), Image.NEAREST)
    d = ImageDraw.Draw(img, "RGBA")
    for y in range(0, n * px, 13):
        d.rectangle((0, y, n * px, y + 2), fill=(13, 17, 23, 70))
    return img


def live():
    LIVE.mkdir(exist_ok=True)
    title, body = (Face(fetch(FONTS + f)) for f in FONT_FILES[:2])
    langs, days = numbers()
    for name, text in {"stats": stats(title, body, langs, days), "cat-and-kid": activity(days)}.items():
        (LIVE / f"{name}.svg").write_text(text, "utf-8", newline="\n")


def main():
    live()
    if sys.argv[1:] == ["activity"]:
        return
    OUT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fetch, [FONTS + f for f in FONT_FILES] + [f"{LOGOS}{n}.svg" for row in TOOLS for n, *_ in row]))
    title, body = (Face(fetch(FONTS + f)) for f in FONT_FILES[:2])
    pictures = {"flowey-tells": about(), "waves": waves(), "stack": stack(), "battle": battle(title, body), **{f"social-{n}": link(n, i) for i, n in enumerate(LINKS)},
                **{f"work-{n}": head(n) for n in HEADS},
                **{f"title-{n}": heading(text, title) for n, text in TITLES.items()}}
    for name, text in pictures.items():
        (OUT / f"{name}.svg").write_text(text, "utf-8")
    still, frames, timing = header()
    # An animated PNG. Anything that cannot play it shows the finished still instead.
    save_animation(OUT / "mirror.png", still, frames, timing, 4)
    avatar().save(ROOT / "profile-picture.png", optimize=True)
    for f in sorted(OUT.iterdir()):
        print(f"{f.stat().st_size // 1024:>5} KB  {f.name}")


if __name__ == "__main__":
    main()
