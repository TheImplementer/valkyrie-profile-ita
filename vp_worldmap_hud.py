"""The world map's HUD pictures ("Chapter", "Period", "Periods remaining until End of World"), redrawn.

The world map draws its chapter and period counters from one 4-bit picture, stream 0 of file 4797
(a 256 x 256 TIM with 16 palettes; `docs/WORLD_MAP_TEXT.md` has the file's layout). Next to digits,
button pictures and crystals it holds five English words, each in its own style:

    the large "Chapter" after the digits         thin sans, palette ramp (indices 1-15 = ink)
    "Period" after "0123456789/"                 serif, palette ramp
    the italic "Chapter" and "Period"            heavy italic: body index 1, outline 13
    "Periods remaining until End of World"       serif, palette ramp

The Japanese row ("... 残り Period 経過 消費") belongs to the Japanese release and is kept, as are
START, OPEN and ReTry (button names). Each word is redrawn inside its English ink box (WORDS), so
whatever rectangle the game samples around it still holds the whole word: the text is scaled to the
box's height and squeezed when it is wider. Seen in TinyPSX: the chapter card that opens the world
map uses the large "Chapter", the serif "Period" and the bottom line; free flight, from chapter 1 on,
shows the italic "Chapter" and "Period" with italic digits at the bottom left. The italic words are
drawn in Verdana Bold Italic, the closest in weight to the original's heavy pixel italic.
"""
import os
import struct

STREAM = 0
RAMP, ITALIC = 'ramp', 'italic'
# name: (English, x0, y0, x1, y1 inclusive ink box, font, style, align)
WORDS = {
    'chapter': ('Chapter', 162, 17, 237, 36, 'HelveticaNeue-Light', RAMP, 'left'),
    'period': ('Period', 134, 40, 182, 54, 'HiraMinProN-W3', RAMP, 'left'),
    'italic_chapter': ('Chapter', 144, 108, 196, 117, 'Verdana Bold Italic', ITALIC, 'left'),
    'italic_period': ('Period', 200, 108, 245, 117, 'Verdana Bold Italic', ITALIC, 'left'),
    'end_of_world': ('Periods remaining until End of World', 2, 194, 250, 207, 'HiraMinProN-W3', RAMP, 'left'),
}
HEADER = '# Valkyrie Profile world map HUD'


def is_edit_file(path):
    with open(path, encoding='utf-8') as f:
        return f.readline().startswith(HEADER)


def read_edit_file(path):
    out = {}
    for line in open(path, encoding='utf-8').read().split('\n'):
        if not line.strip() or line.startswith('#'):
            continue
        name, _, text = line.partition('=')
        name = name.strip()
        if name not in WORDS:
            raise ValueError(f'{path}: unknown HUD word {name!r} (known: {", ".join(WORDS)})')
        out[name] = text.strip()
    return out


def _coverage(text, english, font, w, h):
    """Ink coverage 0..1, [h][w'] with w' <= w. The English word's ink fills the h rows; the text
    is drawn at the same size on the same baseline (so a word with no descender isn't stretched),
    from its own left edge, and squeezed to at most w columns."""
    import vp_battle_labels as bl
    ref = bl._render(english, 160, font); big = bl._render(text, 160, font)
    _, ry0, _, ry1 = bl._ink(ref)
    x0, _, x1, _ = bl._ink(big)
    dy = (len(ref) - len(big))          # canvases share the baseline at the bottom
    ih = ry1 - ry0 + 1; iw = x1 - x0 + 1
    def at(yy, xx):
        yy = yy + ry0 - dy
        return big[yy][x0 + xx] if 0 <= yy < len(big) else 0
    sy = h / ih; sx = min(sy, w / iw)
    tw = max(1, round(iw * sx))
    out = []
    for y in range(h):
        a0 = y / sy; a1 = (y + 1) / sy; row = []
        for x in range(tw):
            b0 = x / sx; b1 = (x + 1) / sx; tot = area = 0.0
            for yy in range(int(a0), min(ih, int(a1) + 1)):
                fy = min(a1, yy + 1) - max(a0, yy)
                if fy <= 0:
                    continue
                for xx in range(int(b0), min(iw, int(b1) + 1)):
                    fx = min(b1, xx + 1) - max(b0, xx)
                    if fx > 0:
                        tot += at(yy, xx) * fx * fy; area += fx * fy
            row.append(tot / area / 255 if area else 0)
        out.append(row)
    return out, sx / sy


def draw(name, text):
    """{(x, y): index} for every pixel of the word's box, and the squeeze."""
    english, x0, y0, x1, y1, font, style, align = WORDS[name]
    if style == ITALIC:
        english = 'Chapter Period'      # one size for both italic words, as in the English
    w = x1 - x0 + 1; h = y1 - y0 + 1
    if style == ITALIC:
        cov, sq = _coverage(text, english, font, w - 2, h - 2)      # room for the outline
        body = [[c >= 0.45 for c in r] for r in cov]
        hh = len(body); ww = len(body[0])
        out = {(x, y): 0 for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)}
        for y in range(hh):
            for x in range(ww):
                if body[y][x]:
                    out[(x0 + 1 + x, y0 + 1 + y)] = 1
        for y in range(hh):
            for x in range(ww):
                if body[y][x]:
                    continue
                near = any(0 <= y + dy < hh and 0 <= x + dx < ww and body[y + dy][x + dx]
                           for dy in (-1, 0, 1) for dx in (-1, 0, 1))
                if near:
                    out[(x0 + 1 + x, y0 + 1 + y)] = 13
        # the outline also closes the box's edge rows and columns next to the body
        for y in range(-1, hh + 1):
            for x in range(-1, ww + 1):
                if (0 <= y < hh and 0 <= x < ww):
                    continue
                near = any(0 <= y + dy < hh and 0 <= x + dx < ww and body[y + dy][x + dx]
                           for dy in (-1, 0, 1) for dx in (-1, 0, 1))
                if near and (x0 + 1 + x, y0 + 1 + y) in out:
                    out[(x0 + 1 + x, y0 + 1 + y)] = 13
        return out, sq
    cov, sq = _coverage(text, english, font, w, h)
    out = {(x, y): 0 for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)}
    for y, r in enumerate(cov):
        for x, c in enumerate(r):
            out[(x0 + x, y0 + y)] = min(15, round(c * 15)) if c > 0.04 else 0
    return out, sq


def patch_tim(data, words, log=print):
    """The stream-0 TIM with the given {name: text} drawn in."""
    data = bytearray(data)
    flags = struct.unpack_from('<I', data, 4)[0]
    p = 8 + (struct.unpack_from('<I', data, 8)[0] if flags & 8 else 0)
    pix = p + 12; stride = struct.unpack_from('<H', data, p + 8)[0] * 2
    for name, text in words.items():
        px, sq = draw(name, text)
        for (x, y), v in px.items():
            a = pix + y * stride + x // 2
            data[a] = (data[a] & 0x0F) | (v << 4) if x & 1 else (data[a] & 0xF0) | v
        log(f'  world map HUD {WORDS[name][0]!r} ({name}) -> {text!r}'
            + (f' (squeezed to {sq:.0%})' if sq < 0.995 else ''))
    return bytes(data)
