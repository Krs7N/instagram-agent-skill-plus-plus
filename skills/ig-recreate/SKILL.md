---
name: ig-recreate
description: >-
  Recreate a reference reel with the user's own clips and photos - same text,
  same pace, same mood - by measuring the original and cutting to its music
  with ffmpeg. Use when the user shares a reel and says "recreate this",
  "make my version", "same style with my footage", "cut my videos to this
  audio", "sync the cuts to the beat", or hands over a folder of clips and
  photos for a montage. For writing a script or a hook, use ig-reel.
---

# ig-recreate

Turns a reference reel and a folder of the user's footage into a finished cut.
The other skills write. This one edits.

One tool lives in this folder and it runs. It needs ffmpeg and numpy:

```bash
python3 reelmap.py map reference.mp4 --grid 0-2.5
python3 reelmap.py check export.mp4 --cuts 16,34,57 --stills 34 --ref reference.mp4
```

`map` prints the reference's cuts, the brightness of every shot and every hit
in the audio with its frame number. `check` holds your export to the same
numbers.

## What stays and what changes

The text, the pace and the look stay exactly as they are in the reference. The
footage changes. Change anything else only when the user names it.

## The loop

**1. Measure the reference.** Run `map`. Then look at frames: the text, its
font, size and position, and whether it cuts or fades. Note how many shots it
has and where it slows down. That is the pace to keep.

**2. Look at all the footage.** Make a timestamped contact sheet of every clip
before choosing anything. Then make a closer sheet, 6 to 10 frames a second,
around each candidate moment. Check every photo at full size for other people
and for phone interface bars.

```bash
# HDR phone clips look grey without the zscale and tonemap part; drop it for normal video
ffmpeg -i clip.mp4 -vf "fps=2,scale=200:-2,zscale=t=linear:npl=100,tonemap=hable,zscale=p=bt709:t=bt709:m=bt709:r=tv,format=yuv420p,tile=10x6" -frames:v 1 sheet.jpg
ffmpeg -i photo.heic -frames:v 1 -update 1 photo.png     # decode HEIC first, with no filters
```

**3. Find the beats.** Cut on hits marked `music`. A hit marked `maybe voice`
can be a syllable, so under speech use the grid frames instead. Fit the grid
on a loud stretch. Where the hits drift more than one frame off it, fit again
from there: edited audio often restarts off the old grid. Round to the nearest
frame, and when in doubt take the earlier one, because a late cut looks late.

The drop is where the music comes back or gets louder and the reference cuts.
It is not always the strongest number. Keep the reference's own cut when no
music hit is within 3 frames of it.

**4. Match the footage to the text.** Write the cut table before rendering:
first frame, shot, and the hit it lands on.

| Slot | Put here |
|---|---|
| Build-up line | calmer, darker, everyday shots; movement away from the camera |
| The frame where the text changes | the strongest shot, facing the camera |
| After the payoff line | the peak second of each clip: the push, the lockout, the spin |
| A quiet stretch or a pause | the longest continuous move |
| A loud finish | one short shot on every strong beat |
| 9 to 14 frame slots | photos |
| 18 frames and longer | moving clips |

If the text never changes, the strongest shot goes on the drop.

A lift can tell the story across the cut: down before the payoff line, up
after it.

**Pace.** Use no more shots than the reference, and slow down where it does,
usually under speech. Every video highlight gets long enough to show one whole
movement, 0.9 to 1.5 seconds. A viewer who only glimpses a move has not seen
it. When a fast move still does not read, play it at about 0.8x with
blended frames. A photo needs at least 9 frames at 30 fps. When two hits are closer than
that, cut on one of them.

Show each highlight once. When one move has to run across a beat, switch to a
closer crop of the same move on that beat.

**Show what makes it impressive.** The number on the plates, the speed, the
crowd. Search the whole clip for the moment it is readable.
Crop out only what distracts. Leave out frames where the user looks weak, such
as lying on the floor after a move.

**5. Render.** One script per version, so an older export can be rebuilt.
- Convert each source to BT.709 with its own transfer curve (PQ, HLG, SDR),
  set exposure per shot in linear light, join, then apply one shared look.
- Photos hold completely still. No slow zoom and no pan.
- Crop so the text sits on something plain, such as a torso, and clear of the
  face.
- Pick the steadiest stretch of a handheld clip, then stabilize it (`vidstab`,
  twice if shake remains) and crop until no border shows on any frame. The
  action must still read: a steady shot of a slow moment is the wrong moment.

**6. Match the mood by number.** Compare brightness per shot with the
reference. Eyes adapt and the first grade usually comes out too bright.
Lower the exposure and the midtones. Leave saturation alone, and give photos
that are already dark almost nothing.

**7. Check.** Run `check` until it says READY. It does not read the audio, so
compare the cut table with the hits yourself. Then look at one frame per shot
and at the last frame. A club strobe shows up under FLASHES: use a calmer stretch of that clip
or hold one frame. Lights that jump between colors turn into fades with
`tmix=frames=7:planes=6,deflicker=size=7:mode=am` on a yuv444p10le picture.

**8. Hand over.** Two files, then the receipt:

```
CUT READY
upload:     next-chapter-v1.mp4, silent
preview:    PREVIEW-next-chapter-v1-DO-NOT-UPLOAD.mp4, with the reference audio
shots:      11 (reference 13), every cut on a music hit or beat
brightness: median shot 32, reference 19
not used:   1 photo, and why
caption:    run /ig-caption next
```

## The audio

Never put the reference audio in the upload file, and never offer it as the
user's "original audio". Instagram can mute it, and the reel loses the link to
the audio page. The user opens the reference reel, taps the audio name, taps
**Use audio** and adds the silent file. If that starts the track at a
different point, move every cut by the same amount.

## Never publish

This skill produces files. The user posts them.
