# Compression experiment: can SLZ be beaten?

An experiment run on 2026-12-01 to 2026-12-03. It was a technical challenge, not part of the translation:
nothing here is used by the Italian patch or its tools. The experiment's own tools aren't in the public
repository, because they work on game data (section 7). The SLZ format itself is described in
`SLZ_COMPRESSION.md`.

## Summary

- **The game's SLZ can't get much smaller in its own format.** An exhaustive encoder gets only about
  1 point below the game's data (56.07% against 57.15% of the original size).
- **Entropy-coded formats are far smaller but too slow for a PS1.** A Huffman LZ with four repeat
  offsets (v3) reaches 45%, but its MIPS decoder needs twice the CPU per byte. Loads only come out
  faster when decoding overlaps with reading the disc.
- **A byte-aligned format like SLZ with a 64 KB window (v7) wins on both counts.** It is 52.25% on the
  whole disc and decodes in fewer instructions per byte than the game's own decoder.
- **v7 runs in the game.** A patched executable adds type 3 to the game's decompression dispatcher. A
  disc copy with 7,819 scene-package streams re-encoded boots and plays the intro exactly like the
  original in TinyPSX.

## 1. How the game uses SLZ

### One dispatcher for every stream

Every SLZ stream is decoded through one function, the dispatcher at `0x800122C0`. It is called from
`0x800105DC` in the main program and from 56 sites in 9 overlays. It checks the "SLZ" magic, walks to
the wanted stream in the container, and branches on the type byte at `0x80012334`:

| Type | Handling |
|---|---|
| 0 | stored: a plain copy |
| 1 | decoder at `0x800123CC` |
| 2 | decoder at `0x80012874` |
| any other | jumps (at `0x80012368`) to the exit at `0x800123AC` with v0 = 2 |

Nothing else calls the two decoders, and no program on the disc carries its own copy of them. So a new
stream type only needs a change in one place.

### How the developers chose type 1 or type 2

Nothing records the rule, but the evidence says the choice was made per stream, by keeping the smaller
encoding. It was not a rule about the kind of data.

- **Files mix both types.** 1,161 of the 2,382 files that hold SLZ data contain both. The same part of
  a scene package is type 2 in 1,306 scenes and type 1 in 402.
- **The type used is almost always the smaller one.** 320 real streams, compressed both ways with our
  encoder:

| Stored as | Streams | Type 1 smaller | Type 2 smaller | Same size |
|---|---|---|---|---|
| Type 2 | 160 | 2 | 155 | 3 |
| Type 1 | 160 | 110 | 47 | 3 |
| Scene text block (type 1) | 60 | 60 | 0 | 0 |
| Scene font (type 2) | 60 | 0 | 60 | 0 |

  Where type 1 was used but type 2 came out smaller, the gap is about 0.2% at most. That is within the
  difference between our encoder and theirs.
- **Why each wins where it does:**
  - **Type 2** has a fill token that writes up to 274 copies of one byte. That suits images and fonts;
    3,658 of the roughly 4,400 streams that start like a TIM image are type 2.
  - **Type 1** allows copies one byte longer (18 instead of 17). That suits code and script data
    (43% of type-1 data is zero bytes, but in short stretches that plain copies handle well).

### Speed of the two types

Type 2 does not decode faster; it is about 9% slower. These figures are instruction counts modelled
from the disassembly, run over the same 320 streams re-encoded both ways:

| Data | Type 1 | Type 2 | Type 2 faster in |
|---|---|---|---|
| Streams stored as type 1 | 6.37 instructions per output byte | 6.95 | 3 of 160 |
| Streams stored as type 2 | 7.58 | 7.95 | 12 of 160 |

Type 2 compares the output position with the target size before every token (it has no end marker), and
every copy takes an extra test for the fill token. The fill itself is faster per byte, but fills are too
rare to make up for it. Reading the disc costs much more than decoding, so the smaller stream is the
better choice anyway.

## 2. The corpus

Every SLZ stream in disc 1's `VALKYRIE.BIN`, found by scanning for the "SLZ" magic and checked by
decoding: **13,645 streams, 551,161,995 bytes decompressed, 7,141 of them unique.** (The survey's
header checks are stricter than the count of 13,772 in `SLZ_COMPRESSION.md`; it skips a few streams.) Every format below
was checked by decoding each stream back to the exact original bytes.

| Reference | Size (% of original) |
|---|---|
| Game SLZ, as on the disc | 57.15% |
| SLZ, our encoder, smaller type per stream | 56.07% |
| deflate, level 9 | 47.75% |
| LZMA, extreme preset, 1 MB dictionary | 42.75% |

## 3. Formats tried

| Format | Idea | Size | Modelled decode cost* |
|---|---|---|---|
| Game SLZ | 4 KB window, copies of 3–18 bytes, flag bit per item | 57.15% | 8.6 |
| v1 | bit-packed LZ, 1 MB window, one repeat offset, Elias gamma codes | 50.19% | 12.0 |
| v2 | LZ with canonical Huffman codes, optimal parse, one repeat offset | 45.68% | 11.4 |
| **v3** | v2 with 4 repeat offsets | **44.98%** | 11.4 (measured: 18.2) |
| v3, 8 literal contexts | literal code chosen by the previous byte's top 3 bits | 44.21% | 16.0 |
| v4 | the v3 parse coded with an LZMA-style range coder | 43.39% | 83 |
| v5 | raw literal runs in their own section, Huffman tokens | 46.60% | (measured: 17.9) |
| v6 | v5 with the run class and the copy in one Huffman symbol | 46.46% | (measured: 16.7) |
| **v7** | byte-aligned like SLZ, 64 KB window, 1-byte repeat copy | **52.25%** | (measured: 7.2) |

\* Instructions per output byte, modelled from how each decoder would be written in MIPS. "Measured"
figures come from real MIPS decoders run in TinyPSX (section 4).

### Format notes

- **v1:** a literal run first (gamma count, raw bytes). After literals, bit 0 means a copy from the
  repeat offset and bit 1 a new offset; after a copy, bit 0 means a literal run. A new offset is the gamma
  of its high part plus 1, then a byte. Lifting SLZ's window and length limits gains 7 points.
- **v2:** deflate-like. Literals and length slots share one Huffman alphabet, offsets have their own;
  slots carry extra bits. Code lengths are sent deflate-style. The parse is optimal, priced from the
  codes over 3 passes. Huffman codes gain 4.5 points over v1.
- **v3:** repeat offsets help because images and tables keep copying from the same distances. Codes are
  capped at 12 bits so a decode table fits in 4,096 entries; the cap costs 0.02 points (45.00%).
- **v3 with literal contexts:** 0.8 points smaller, about 40% more decode work.
- **v4:** a binary adaptive range coder: literals in a bit tree by context, "matched" literals after a
  copy, a 12-state token history. It nearly matches LZMA, but at about 270 KB/s it would decode slower
  than a 2× drive reads.
- **v5:** each token is a Huffman literal-run length, the raw bytes (from a separate section), then a
  Huffman copy symbol (kind: new offset or repeat 1–4, plus length slot). It wasn't faster than v3:
  literal copying became cheap, but each token now needed two Huffman decodes, and most runs are 0–3
  bytes. Raw literals give up about 2 points.
- **v6:** one Huffman symbol per token holds both the run class and the copy (as LZ4 does with its token
  byte). The decode table stores the fields already unpacked. It is the fastest entropy-coded design here.

## 4. Timing on the PS1

### Method

- **A small MIPS I assembler** (`asm.py`): labels, data directives, pseudo-instructions,
  explicit delay slots (`|`), and a load-use hazard check.
- **Hand-written MIPS decoders** for v3, v5, v6 and v7.
- **A test program:** the game's own executable, plus a driver and the new decoder at `0x80030000`,
  side-loaded into TinyPSX with `--exe`. The driver decodes a list of streams with either the game's
  SLZ decoders or the new one, and prints a checksum of each.
- **Three test batches** of random streams as they occur on the disc: 93 streams, 2,960,985 bytes in
  all. Every run printed the expected checksums.
- **Exact counts** come from a CPU trace of every instruction (`--trace-cpu`): instructions, loads,
  stores and simulated instruction-cache misses per decoder.

TinyPSX charges a flat 2 cycles per instruction, so it can't give real timings. The counts were turned
into time with a simple PS1 model:

- 33.8688 MHz, one cycle per instruction;
- 3 to 6 extra cycles per RAM load (the range in the tables below);
- 8 cycles per instruction-cache miss (4 KB direct-mapped, 16-byte lines);
- a 2× CD drive at 307,200 bytes per second.

TinyPSX doesn't model the write buffer, so stores are not charged.

### Results

Same 93 streams (3 MB):

| Format | Size | Instructions per byte | Loads per byte | Read, then decode* | Decode while reading* |
|---|---|---|---|---|---|
| Game SLZ | 58.9% | 9.04 | 1.05 | 2.39–2.49 s per MB | 2.01 s per MB |
| v3: Huffman | 46.8% | 18.18 | 1.69 | −0.4 to −2.9% | −20.5% |
| v5: raw literal runs | 48.8% | 17.92 | 1.69 | +1.8 to −0.5% | −17.3% |
| v6: run and copy in one code | 48.7% | 16.72 | 1.54 | −0.8 to −2.8% | −17.4% |
| **v7: byte-aligned** | **54.6%** | **7.24** | **0.99** | **−8.5 to −8.7%** | **−7.3%** |

\* Time per MB of output for SLZ; the change against SLZ for the others.

- **Decode speed:** about 2.2–2.7 MB/s for the game's SLZ decoders and 1.2–1.4 MB/s for v3.
- **v3's first decoder** ran at 21.6 instructions per byte; my model had predicted 11.4. Two
  optimization passes brought it to 18.2: 16-bit refills, a literal fast path, unrolled short copies.
  Building the tables costs about 1.06 instructions per byte (1.5 for v6 with its 1,608-symbol alphabet).
- **The cost of a Huffman format is per token.** SLZ pays one flag bit and a 2-byte token. A Huffman
  format pays a table lookup, shifts, refills and slot decodes for each token. On a 33 MHz CPU with no
  data cache, that costs as much time as the smaller file saves, unless decoding overlaps reading.

SLZ was a sound design for this machine. To beat it whichever way the game loads, a format has to keep
SLZ's byte-aligned tokens; that is what v7 does.

## 5. The v7 format

Same skeleton as SLZ: a flag byte, read LSB first, one bit per item (1 = a literal byte, copied raw).
For a copy, the first byte picks one of three forms:

| First byte b0 | Form | Length | Offset |
|---|---|---|---|
| `< 0x80` | short, 2 bytes | `(b0 >> 5) + 3` (3–6) | `((b0 & 31) << 8 \| b1) + 1` (1–8,192) |
| `0x80–0xBF` | repeat, 1 byte | `(b0 & 63) + 2` (2–65) | the last offset used |
| `≥ 0xC0` | long, 3 bytes | `(b0 & 63) + 3` (3–65) | `b1 \| b2 << 8` (1–65,535) |

- **Long lengths:** a length field of 63 is extended. The next byte x gives `BASE + x` when x < 255,
  otherwise `BASE + 255 +` a following 16-bit value. BASE is 65 for repeat copies and 66 for long ones.
- **The end:** a long copy with offset 0 ends the stream, as in SLZ type 1. The literal path needs no
  end check.
- **The last offset:** short and long copies set it; it starts at 0.

What each choice is worth, on the whole corpus:

- **The window is most of the gain.** With a 4 KB window the format reaches only 56.8%. A 1 MB window
  would add just 0.18 points, so 64 KB is enough.
- **Fewer length bits in the short form.** SLZ spends 4 bits on length and 12 on offset. Sweeping the
  short form's length bits gave 52.5% at 1, 52.3% at 2, 52.6% at 3.
- **The 1-byte repeat copy** suits images and tables, which reuse one distance over and over.

Why the decoder is fast:

- **A literal costs 10 instructions.** The next byte is loaded in the branch's delay slot, so the
  literal and the copy path both get their first byte for free.
- **Copies move 4 bytes at a time** with `lwl`/`lwr`/`swl`/`swr`; a copy from offset 1 (a run of one
  byte) fills whole words.
- **Fewer tokens:** copies are longer than SLZ's, and repeats cost one byte.

The test-harness decoder (`v7dec.py`) may write up to 3 bytes past the end of a copy and step back, so
it needs 3 bytes of slack after the output. The in-game decoder copies exactly instead (section 6).

## 6. v7 in the game

### The executable patch (`v7game.py`)

- **Room:** the game's type-1 decoder at `0x800123CC` takes 1,192 bytes, mostly unrolled copy code. It
  is replaced by a compact type-1 decoder at the same entry, with the same arguments (a1 = data,
  a2 = destination) and the same result. After it come a stub at `0x80012458` and the v7 decoder at
  `0x8001247c`. The three use 652 of the 1,192 bytes; the rest is zeroed.
- **The dispatcher:** its unknown-type jump at `0x80012368` (`j 0x800123AC`) now goes to the stub. The
  stub calls v7 for type 3 (data at s0 + 16, destination s2) and returns v0 = 1. For any other type it
  returns v0 = 2, as before.
- **Exact copies:** the in-game v7 decoder copies words while 4 or more bytes remain and finishes with
  bytes. It never writes past the end of a copy, so the game's buffers need no slack.
- **The patch checks** that the word at `0x80012368` is the expected jump before changing it.

### The disc builder (`build_v7disc.py`)

- Takes every scene package (files 3610–4727, all 1,118 of them).
- Re-encodes each SLZ container part as v7. A part is touched only if its container rebuilds
  byte-for-byte with `write_container` (all did).
- Replaces a type-1 or type-2 stream with type 3 only when the v7 encoding is smaller.
- Writes the copy with `Disc.write_copy`. Then it patches `SLUS_011.56;1` (found in the ISO root, LBA 24)
  and reseals every changed sector's EDC/ECC.

Result: **7,819 of 9,823 streams became type 3**, and their payloads went from 267,920,921 to
245,360,351 bytes (91.6%). 135,490 sectors were rewritten.

### Checks

- **The patched executable in the test harness:** the compact type-1 decoder and the in-game v7 decoder
  both produced the right checksums on all 93 test streams. Re-run on batch 1 on 2026-12-03 from the new
  folder: game SLZ, harness v7 and in-game v7 all matched.
- **Instructions per byte on batch 1 (985,785 bytes):** game SLZ 8.97; harness v7 7.27; in-game v7
  8.56. Exact copies cost the in-game decoder some speed, but it is still faster than SLZ.
- **The intro in TinyPSX:** the original English disc and the v7 disc, booted with the same input
  replay (`vp_newgame.replay`). Frames at 1,200, 2,400, 3,600, 4,800 and 6,000 are pixel-identical: boot,
  the title screen and the opening scene. At 7,200 and 9,000 the screens match, but petals and the walking
  character are at a slightly different point (4,510 and 28,440 pixels differ). The new decoders take a
  different number of instructions, so the timing drifts; the data is not corrupt. Re-run on 2026-12-03
  with `intro_compare.py`: same result.
- **Decoder use:** a breakpoint on `0x8001247c` was hit 29 times in the first 9,000 frames.
- **Dungeon and camp menu:** after jumping into dungeon scene 0x83 and opening the camp menu, the menu's
  video memory is identical to the original. The dungeon view differs in 42 pixels, which is animation.


### Limits

- **Only scene packages were converted.** Battle files, the world map and program overlays are still
  SLZ. The builder could convert any file that is a package of containers.
- **Type 1 got slower.** Type-1 streams still on the disc decode with the compact routine, which copies
  byte by byte. A real version would keep the original decoder and put v7 elsewhere (for example in
  spare space in the executable or a resident overlay).
- **No load-time gain yet.** Files keep their disc positions and sector counts, so the game reads the
  same sectors as before. Shorter reads would need the file table (`VALKYRIE_BIN_TABLE.md`) rewritten
  with the new sizes, and the files packed closer together.
- **Short testing.** The intro and one dungeon/menu check only; no long play, no battles, no disc 2.
- **Timing figures** are cycle estimates from exact instruction counts, not measurements on hardware.

## 7. Where the files are

The tools are kept with the local working files, in a `compression/` folder next to the translation's
scripts, with a README on how to run each step:

- the lab (Rust, no dependencies) with the encoders and decoders for SLZ and v1–v7;
- the survey scripts that collect the disc's streams and study the game's own choices;
- the MIPS assembler, the hand-written decoders, the test-program builder and the trace analysis;
- the in-game patch (`v7game.py`), the disc builder (`build_v7disc.py`) and the comparison scripts.

They aren't published, and neither are the corpus, the timing batches or the screenshots: those are
game data, and the tools only make sense with them.
