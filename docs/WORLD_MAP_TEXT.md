# World map text

The world map has its own text: Freya's first lessons in the sky, the description of each town and
dungeon, and messages such as "Press START button to begin spiritual concentration." None of it is
in the scenes or the 13 menu tables. This document explains where it is and how it's stored.

Everything below was checked on both discs: the world-map file is the same on each.

## How it was found

* **Not a scene:** while Freya's lesson plays, the game never runs the routine that shows scene text.
  The world map draws its boxes itself.
* **A memory dump:** a dump of the console's RAM, taken during the lesson, was searched for the
  lines' *pattern*: bytes that are equal exactly where the letters are equal, whatever the encoding.
  That found "spiritual concentration" at `0x8009DB54`.
* **The disc:** every SLZ stream on the disc was decompressed and searched for the same bytes. One
  matched: file **4797**, at byte 248,520.

## File 4797: a bundle of streams

File 4797 isn't a package like a scene's. It's a list of 67 SLZ streams with a small table in front:

```
u32 n                 67
n × u32               for each stream: its byte offset in the file (bits 0-23)
                      and a group number (bits 24-31)
the streams           each one "SLZ" + type, sizes, then its data, starting on a multiple of 4
```

| streams | group | what |
|---|---:|---|
| 0-37 | 0 | pictures (TIM images): the map's graphics |
| **38** | 1 | **the font**, 76 glyphs |
| **39** | 2 | **the strings**, 136 of them |
| 40-46 | 3-6 | not identified yet |
| 47-66 | 10 | not identified yet; 20 streams of the same kind |

The file has 189 sectors, and the streams end at byte 386,557 of 387,072. The streams are
compressed with SLZ (`docs/SLZ_COMPRESSION.md`), and each is a single stream, not a chain.

## The font (stream 38)

The font has the same layout as a scene font (`docs/FONTS_AND_GLYPHS.md`): a count, the widths and
the 12-row bitmaps. Its 76 glyphs are numbered in the order the strings first use them, and the last
one is a blank glyph that only makes the count even.

## The strings (stream 39)

The strings use the menu tables' layout (`docs/MENU_AND_BATTLE_TEXT.md`):

```
u32 text_offset            = 4 + 8 × 136
136 × (u32 id, u32 offset)
strings                    each ending with a 0 byte
```

But the text inside is encoded like a scene record (`docs/SCENE_TEXT_FORMAT.md`): one byte per glyph of
stream 38, and two-byte commands such as `80 80` for a line break, `81 80` for a new page, and
`<3:..>` for the typing speed.

The ids fall into four groups:

| ids | strings | what |
|---|---:|---|
| `0x01`-`0x0B` | 11 | messages: "Press START button to begin spiritual concentration.", "This Chapter is concluded.", the "2 Periods or more are necessary" warnings, and a few debug labels ("Start Flag", "Delete flag") |
| `0x64`-`0x89` | 35 | a description of each town and dungeon ("A merchant town in the Gerabellum region…") |
| `0xC8`-`0x10A` | 67 | a list of characters with their home towns ("Arngrim (Artolia)") and of places |
| `0x12C`-`0x16A` | 23 | Freya's lessons on the first visit (the sky, the first soul, the undead) and her warning |

The first entry of the place descriptions and of the name list is "Nashi", Japanese for "none".

**Command 2.** The lessons use command 2, `<2>`, 36 times, at the end of spoken lines and before page
breaks. No scene uses it. It looks like a wait for a button, but the world map's own text code, which
reads it, hasn't been traced.

## How the game loads it

In the memory dump, the font is at `0x8009CEE4` and the strings at `0x8009D668`. Each sits in a heap
block of its unpacked size, so a longer table or font just gets a bigger block. What limits the text
is the file's 189 sectors on the disc.

## Editing it

```bash
python3 vp_text_editor.py export DISC.cue --worldmap -o worldmap.txt
```

The edit file starts with `# Valkyrie Profile world map text` and lists messages by hex id, with
the text written as in a scene edit file. From `edits_it/worldmap.txt`:

```
@@ 0x012c
Freya
「Senti qualcosa?<2>
```

`build`, `vp_release.py` and the GUI all pick this file up. `vp_worldmap_text.py` does the work:

* **Encoding:** it encodes with the scene editor's encoder. A character the font lacks, such as `è`,
  is added as a new glyph, and the count is kept even.
* **Rebuilding:** it rewrites streams 38 and 39 in their own SLZ types and rebuilds the offset table,
  keeping the group numbers. With no edits, the file rebuilds byte for byte.

The Italian translation covers all 136 messages:

* **Translated:** the four player messages (the START prompt, the end of a Chapter, the "2 Periods"
  warnings, the final battle), the 34 place descriptions, and all of Freya's lessons and her warning.
  The two centred messages are centred with spaces again, worked out in pixels (a space is 4).
* **Kept in English, listed unchanged:** the six debug labels (Start Flag, OFF, Next event…), the
  "Nashi" placeholders and the whole name list `0xC8`-`0x10A`, which reads like a development event
  list ("Lucian tricked (Valhalla)", "Name undetermined (Puzzle)").

The lessons up to `0x149` were checked in the emulator: the boxes size themselves to the text, and no
line wraps. The rest was checked by reading the built disc back and by measuring: no description line
is wider than the widest English one (293 pixels), and each keeps its number of lines. The file grew
from 386,557 to 386,229 bytes of its 387,072 (the font from 76 to 86 glyphs).

## The HUD pictures (stream 0)

Stream 0 is a 256 x 256 4-bit TIM with 16 palettes: the digits and words of the chapter and period
counters, the START, OPEN and ReTry buttons, crystals, and a tiny ASCII font. Its English words
("Chapter", "Period", "Periods remaining until End of World") are pictures, so `vp_worldmap_hud.py`
redraws them from `worldmap_hud.txt`, each inside its English ink box, and `build` writes the
stream back with the text. Palette 3 is a grey ramp, so for the plain words the index is the ink
coverage (1-15); the italic "Chapter Period" is index 1 inside a ring of 13.

**Seen in TinyPSX:** the chapter card that opens the world map shows the large "Chapter", the
serif "Period" and the bottom line ("Capitolo - 0", "Periodo 0 / 30", "222 Periodi alla fine del
mondo"), in the English places. The italic "Chapter" and "Period" are the small counter at the
bottom left during free flight, from chapter 1 on ("Capitolo 1", "Periodo 3 / 24"; chapter 0 shows
no counter). They are drawn in Verdana Bold Italic at one size for both words. To get there
headless, use the scene-jump recipe with story state D0 = 0, D1 = 0xFF (`set mem 0x801e5ca8 = 0xff00 w`)
and jump to scene 0x800, the engine's world map, as a storyline's END step does: the card is up
about 450 frames later; CROSS dismisses it for the free flight with its minimap. For the italic
counter, also set the chapter and period first (`set mem 0x801e5c40 = 0x0301 h`: G0x68 = 1, G0x69 = 3). (A new game played with CROSS every
90 frames, walking LEFT on Valhalla's balcony around frame 15,000 and pressing START at 34,600,
reaches the sky lesson and the parchment map, but stalls in Arngrim's forest fight at frame 42,000.)

## Not known yet

* **Streams 40-66:** what groups 3 to 10 hold.
* **The name list:** where the game shows the list of characters and places (`0xC8`-`0x10A`).
* **The place descriptions on screen:** they show on the world map, which a test can't reach from a
  script yet. The script library's `func_00AF` only asks "Exit to World Map?"; its caller does the exit.
* **Command 2:** what the world map's text code does with it, exactly.
