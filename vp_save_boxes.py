"""The Data (save / load) screen's message boxes and play-time line, fitted to their translated text.

The Data module is part 0 of package 2185, the package that also holds its string table (an SLZ
overlay loaded at 0x80059EE0). Its message boxes ("Save successful. [X] or [O]", "Format it?
Yes / No") are lists of 20-byte layout records, as on the Configure screen (vp_config_hints.py),
each list ending in a record whose first byte is 0xFF:

    +0  type (1 text, 2 small text, 5 button icon, 7 box), then 08 00 00
    +4  u32: the text's message id, or the icon number
    +12 s16 x, s16 y
    +16 u16 width, u16 height (a box)

The button icons and the "or" between them follow the text at fixed places, so a longer
translation runs under them ("Salvataggio riuscito." loses its "to."), and a long line can run out
of its box. `fit` moves the icons and the "or" right, keeping the English gap between them and the
lines they sit beside (those the English fits to the left of the first icon), widens the box by as
much, or by what its widest line needs to keep the English right margin (at most MARGIN), and moves the whole list
left by half that so the box stays centred. The build does this whenever table 2185 changes; a box
whose text is unchanged keeps its English layout.

The play time ("0:10:38", format "%d:%02d:%02d") is drawn at x 200 (the immediate of `li v0, 200`
at TIME_X_AT), its label ("Play Time", message 0x11E) at 88 in the small bold italic font: the
label has 112 pixels, and "Tempo di gioco" or "Tempo giocato" take about 120 on screen. When the
label is translated, the time moves to TIME_X, which leaves room before "Level" at 328 for a time
of 999 hours.

The title screen's Continue list draws the same line with its own copy of that code, in file 1 (the
title program, loaded at 0x8002F824): `li v0, 200` at CONTINUE_TIME_AT. Its label is the same
message 0x11E, so `title_patch` moves that time to TIME_X too. File 1 also holds a copy of the
load side's message boxes ("Load this data?"), with table 2185's strings: `title_patch` fits those
lists as well (only those whose text is one of package 2185's boxes). `patch` returns it, and the
build applies it to file 1.

A glyph is drawn 2 pixels wider than its font width, as on the Configure screen.
"""
import struct

WORD = 2185
PROGRAM_PART = 0
REC = 20
TEXT, SMALL, ICON, BOX = 1, 2, 5, 7
GAP = 2                     # pixels between glyphs
SCREEN = (0, 512)           # the box stays inside this
MARGIN = 24                 # at most this much room after the widest line when a box grows
PLAY_TIME = 0x11E
TIME_X_AT = 0x3224
TIME_LI = 0x24020000        # li $v0, imm
TIME_X = 224
TITLE_BASE = 0x8002F824     # file 1, the title program
CONTINUE_TIME_AT = 0x8004B328


def _lines(table, raw):
    """[drawn width of each line]."""
    widths = table.glyphs()[0]; out = [0]; i = 0
    while i < len(raw):
        b = raw[i]
        if b == 0x81:
            i += 3; continue
        if b == 0x80:
            out.append(0)
        elif 1 <= b <= len(widths):
            out[-1] += widths[b - 1] + GAP
        i += 1
    return out


def lists(prog):
    """[[record offsets]] for each list that ends in a box."""
    out = []
    for off in range(0, len(prog) - 2 * REC, 4):
        if prog[off] != BOX or prog[off + 1:off + 4] != b'\x08\0\0' or prog[off + REC] != 0xFF:
            continue
        start = off
        while start >= REC and prog[start - REC] in (TEXT, SMALL, ICON) and prog[start - REC + 1:start - REC + 4] == b'\x08\0\0':
            start -= REC
        out.append(list(range(start, off + REC, REC)))
    return out


def _set_time_x(prog, off, where):
    """Points the `li v0, x` at prog[off] at TIME_X; returns a note, or None if it already is."""
    w, = struct.unpack_from('<I', prog, off)
    if w & 0xFFFF0000 != TIME_LI:
        raise ValueError(f'{where}: no "li v0, x" at {off:#x} ({w:#010x})')
    if w & 0xFFFF == TIME_X:
        return None
    struct.pack_into('<I', prog, off, TIME_LI | TIME_X)
    return f'play time x {w & 0xFFFF} -> {TIME_X}'


def box_ids(prog):
    """The message ids of the boxes in a Data program."""
    return {struct.unpack_from('<I', prog, recs[0] + 4)[0] for recs in lists(prog) if prog[recs[0]] == TEXT}


def title_patch(code, table, ids):
    """File 1 (the title program) with its copy of the boxes whose text is in ids fitted, and the
    Continue list's play time at TIME_X when the label is translated; (code, [notes])."""
    code, notes = fit(code, table, only=ids, time_at=None)
    notes = [f'title Continue {n}' for n in notes]
    if play_time_translated(table):
        code = bytearray(code)
        note = _set_time_x(code, CONTINUE_TIME_AT - TITLE_BASE, 'title program (file 1)')
        if note:
            notes.append(f'title Continue list {note}')
    return bytes(code), notes


def play_time_translated(table):
    k = table.index(PLAY_TIME)
    return table.orig[k] != table.strings[k]


def _x(prog, r):
    return struct.unpack_from('<h', prog, r + 12)[0]


def fit(prog, table, only=None, time_at=TIME_X_AT):
    """prog with every changed message box fitted; returns (new prog, [notes]). only: fit just the
    lists whose text is one of these message ids; time_at: where the play time's x is (None: nowhere)."""
    prog = bytearray(prog); notes = []
    for recs in lists(prog):
        t = recs[0]
        if prog[t] != TEXT:
            continue
        mid, = struct.unpack_from('<I', prog, t + 4)
        if only is not None and mid not in only:
            continue
        try:
            k = table.index(mid)
        except KeyError:
            continue
        en, it = table.orig[k], table.strings[k]
        if en == it:
            continue
        tx = _x(prog, t)
        l_en, l_it = _lines(table, en), _lines(table, it)
        box = recs[-1]
        bx = _x(prog, box); bw, = struct.unpack_from('<H', prog, box + 16)
        # the icons and small texts right of the text, and the lines they sit beside
        after = [r for r in recs[1:-1] if prog[r] in (SMALL, ICON) and _x(prog, r) > tx + min(x for x in l_en if x)]
        move = 0
        if after:
            first = min(_x(prog, r) for r in after)
            beside = [n for n, w in enumerate(l_en) if w and tx + w <= first]
            if beside:
                gap = first - max(tx + l_en[n] for n in beside)
                move = max(0, max(tx + l_it[n] for n in beside) + gap - first)
        margin = min(MARGIN, bx + bw - max(tx + w for w in l_en))
        grow = max(move, max(tx + w for w in l_it) + margin - (bx + bw), 0)
        if not grow:
            continue
        left = grow // 2
        if bx - left < SCREEN[0] or bx - left + bw + grow > SCREEN[1]:
            raise ValueError(f'Data screen message {mid:#x}: the text needs a box {bw + grow} px wide, '
                             f'more than the screen has')
        for r in after:
            struct.pack_into('<h', prog, r + 12, _x(prog, r) + move)
        struct.pack_into('<H', prog, box + 16, bw + grow)
        for r in recs:
            struct.pack_into('<h', prog, r + 12, _x(prog, r) - left)
        notes.append(f'message {mid:#x}: box {bw} -> {bw + grow} px wide'
                     + (f', buttons {move} px right' if move else ''))
    if time_at is not None and play_time_translated(table):
        note = _set_time_x(prog, time_at, 'Data screen')
        if note:
            notes.append(note)
    return bytes(prog), notes


def patch(ed, table, log=print):
    """Fit the message boxes in table's package (a vp_menu_text.MenuText of package 2185) to its
    strings. Returns code_patch(code) -> (code, [notes]), which does the same in the title program."""
    pkg = table.pkg
    ents = [list(e) for e in ed.read_container(pkg.parts[PROGRAM_PART][1])]
    prog = ed.unpack(*ents[0])
    ids = box_ids(prog)
    new, notes = fit(prog, table)
    for n in notes:
        log(f'  Data screen {n}')
    if new != prog:
        ents[0] = [ents[0][0], ed.vslz.compress(new, ents[0][0]), len(new)]
        pkg.parts[PROGRAM_PART][1] = ed.write_container(ents)
    return lambda code: title_patch(code, table, ids)
