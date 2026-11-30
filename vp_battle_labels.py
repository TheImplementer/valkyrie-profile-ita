"""The battle results labels ("Experience", "Magic Gem", "Total Experience") and the "Purify Completion"
banner before them, redrawn in Italian.

After a won battle the game shows how much experience was gained. The three English labels are
pictures, not text: 4-bit images in the battle program's texture page at VRAM (576, 0), drawn
through the 16-step grey palette at (0, 481). The Japanese line under each one is a separate
picture and is kept.

Where they are on the disc: files 1989, 1990 and 1991 each hold the same 20,396-byte SLZ stream
(part kind 0x100520) with the battle's small pictures: a u32 (3 << 16), three u32 offsets, then
the pixels of each picture back to back, rows of 4-bit pixels with no header (the battle code knows
the sizes). The three labels start at the byte offsets in LABELS; each row is `words` 16-bit words
(4 pixels a word). They were found by tracing the drawing list of the results screen in TinyPSX
(sprites at u 0, v 102; u 116, v 102; u 56, v 118 of that page; the banner is page (512, 0), u 0, v 32,
over its Japanese "浄化完了" at v 0, which is kept) and matching the pixels in VRAM
with the stream.

A translation keeps each picture's size, because the sprite sizes are in the battle code: the text
is drawn in the same serif italic, scaled to the English ink's height and left edge, and squeezed
horizontally when it would be wider than the picture.

The files are packages with a slightly different header from the scenes': u32 count, u32 0, then
(kind, size) per part, then the parts.
"""
import os
import struct
import subprocess

WORDS = (1989, 1990, 1991)
STREAM_KIND = 0x100520
STREAM_LEN = 20396
PALETTE = [0, 8, 16, 24, 41, 57, 74, 82, 99, 115, 132, 173, 222, 239, 247, 255]   # grey of each index
FONT = 'Times New Roman Bold Italic'

# name: (English, byte offset of the first row, words per row, width in pixels, rows, first pixel)
LABELS = {
    'experience': ('Experience', 14620, 20, 80, 16, 0),
    'magic_gem': ('Magic Gem', 15932, 21, 84, 16, 0),
    'total': ('Total Experience', 16996, 35, 140, 19, 0),
    'purify': ('Purify Completion', 8888, 58, 232, 29, 0),
}

HERE = os.path.dirname(os.path.abspath(__file__))
HEADER = '# Valkyrie Profile battle results labels'


def read_edit_file(path):
    """{label name: text} from a battle-results edit file ("name = text" lines)."""
    out = {}
    for line in open(path, encoding='utf-8').read().split('\n'):
        if not line.strip() or line.startswith('#'):
            continue
        name, _, text = line.partition('=')
        name = name.strip()
        if name not in LABELS:
            raise ValueError(f'{path}: unknown label {name!r} (known: {", ".join(LABELS)})')
        out[name] = text.strip()
    return out


def is_edit_file(path):
    with open(path, encoding='utf-8') as f:
        return f.readline().startswith(HEADER)


# ---------------------------------------------------------------- pictures

def picture(data, name):
    """The label's 4-bit pixels, [rows][width], from the stream."""
    _, at, words, width, rows, first = LABELS[name]
    out = []
    for r in range(rows):
        row = []
        for b in data[at + r * words * 2:at + (r + 1) * words * 2]:
            row += [b & 15, b >> 4]
        out.append(row[first:first + width])
    return out


def put_picture(data, name, img):
    _, at, words, width, rows, first = LABELS[name]
    data = bytearray(data)
    for r in range(rows):
        row = [0] * (words * 4)
        row[first:first + width] = img[r]
        data[at + r * words * 2:at + (r + 1) * words * 2] = bytes(row[i] | row[i + 1] << 4 for i in range(0, len(row), 2))
    return bytes(data)


def _ink(img):
    ys = [y for y, r in enumerate(img) if any(r)]
    xs = [x for x in range(len(img[0])) if any(r[x] for r in img)]
    return min(xs), min(ys), max(xs), max(ys)


def _render(text, size=120, font=None):
    src = os.path.join(HERE, 'tools', 'render.swift'); exe = os.path.join(HERE, 'tools', 'render')
    if not os.path.exists(exe) or os.path.getmtime(exe) < os.path.getmtime(src):
        subprocess.run(['swiftc', '-O', src, '-o', exe], check=True)
    out = os.path.join(HERE, 'tools', '_label.pgm')
    subprocess.run([exe, font or FONT, str(size), text, out, '0', '0'], check=True)
    lines = open(out).read().split('\n')
    w, h = map(int, lines[1].split())
    vals = [int(v) for l in lines[4:] for v in l.split()]
    os.remove(out)
    return [vals[y * w:(y + 1) * w] for y in range(h)]


def _nearest(v):
    return min(range(16), key=lambda i: abs(PALETTE[i] - v)) if v >= 6 else 0


def draw(text, english_img):
    """A picture of text the size of english_img, its ink in the same place and height."""
    h = len(english_img); w = len(english_img[0])
    ex0, ey0, ex1, ey1 = _ink(english_img)
    big = _render(text)
    bx0, by0, bx1, by1 = _ink(big)
    ink = [r[bx0:bx1 + 1] for r in big[by0:by1 + 1]]
    ih = len(ink); iw = len(ink[0])
    th = ey1 - ey0 + 1                          # target ink height
    sy = th / ih
    sx = min(sy, (w - ex0 - 1) / iw)            # squeeze to fit the picture
    tw = max(1, round(iw * sx))
    out = [[0] * w for _ in range(h)]
    for y in range(th):
        y0 = y / sy; y1 = (y + 1) / sy
        for x in range(tw):
            x0 = x / sx; x1 = (x + 1) / sx
            tot = 0.0; area = 0.0
            for yy in range(int(y0), min(ih, int(y1) + 1)):
                fy = min(y1, yy + 1) - max(y0, yy)
                if fy <= 0:
                    continue
                row = ink[yy]
                for xx in range(int(x0), min(iw, int(x1) + 1)):
                    fx = min(x1, xx + 1) - max(x0, xx)
                    if fx > 0:
                        tot += row[xx] * fx * fy; area += fx * fy
            out[ey0 + y][ex0 + x] = _nearest(tot / area if area else 0)
    return out, sx / sy


# ---------------------------------------------------------------- the files

def _parts(raw):
    n, zero = struct.unpack_from('<2I', raw, 0)
    if zero != 0 or not 0 < n < 64:
        raise ValueError('not a battle package')
    at = 8 + 8 * n; parts = []
    for i in range(n):
        kind, size = struct.unpack_from('<2I', raw, 8 + 8 * i)
        parts.append([kind, raw[at:at + size]]); at += size
    return parts


def _build(parts):
    out = struct.pack('<2I', len(parts), 0) + b''.join(struct.pack('<2I', k, len(d)) for k, d in parts)
    return out + b''.join(d for _, d in parts)


def build_files(ed, arc, dirw, labels, log=print):
    """[(word, first sector, end sector, packed bytes, room)] for files 1989-1991 with labels
    {name: Italian text} drawn in."""
    out = []; new_stream = None
    for word in WORDS:
        first = ed.vsn.sector(dirw[word]); end = ed.vsn.file_end(dirw, word)
        raw = bytes(arc[first * ed.SECTOR:end * ed.SECTOR])
        parts = _parts(raw); used = len(_build(parts))
        k = next(i for i, (kind, _) in enumerate(parts) if kind == STREAM_KIND)
        ents = [list(e) for e in ed.read_container(parts[k][1])]
        data = ed.unpack(*ents[0])
        if len(data) != STREAM_LEN:
            raise ValueError(f'file {word}: the battle pictures stream is {len(data)} bytes, not {STREAM_LEN}')
        if new_stream is None:
            for name, text in labels.items():
                img, squeeze = draw(text, picture(data, name))
                data = put_picture(data, name, img)
                log(f'  battle results label {LABELS[name][0]!r} -> {text!r}'
                    + (f' (squeezed to {squeeze:.0%} of its width)' if squeeze < 0.995 else ''))
            new_stream = data
        ents[0] = [ents[0][0], ed.vslz.compress(new_stream, ents[0][0]), len(new_stream)]
        parts[k][1] = ed.write_container(ents)
        packed = _build(parts); room = (end - first) * ed.SECTOR
        if len(packed) > room:
            # our compressor packs a little tighter than the game's: recompress the other parts
            for i, (kind, part) in enumerate(parts):
                if i != k and part[:3] == b'SLZ':
                    es = [list(e) for e in ed.read_container(part)]
                    for e in es:
                        e[1] = ed.vslz.compress(ed.unpack(*e), e[0])
                    parts[i][1] = ed.write_container(es)
            packed = _build(parts)
        if len(packed) > room:
            raise ValueError(f'file {word}: needs {len(packed)} bytes, its sectors hold {room}')
        log(f'  battle file {word}: {used} -> {len(packed)} bytes of {room}')
        out.append((word, first, end, packed, room))
    return out
