# New Year's Tracker

A five-block timeline for a 256x32 LEDMatrix display. Each block shows a
landmark over the shared night-sky background and plays its own firework loop.
After the fireworks are composited, the matching mask restores the original
landmark pixels in front of them. A white countdown to 2027-01-01 00:00
Europe/London is drawn over the scene before midnight as a count of complete
24-hour periods (`X DAYS TILL NEW YEAR`) until less than 24 hours remain, then as
`00H:00M:00S TILL NEW YEAR`. At or after midnight it switches to the white
**HAPPY NEW YEAR, 2027** greeting. The countdown reads
the Pi's system clock while each display frame is rendered, so its seconds
stay aligned to the system clock instead of decrementing a stored timer. Keep
network time sync enabled on the Pi.

The countdown and greeting use the display manager's small font, warm-white
text, and a subtle black shadow to match the Christmas Tracker. Text is
horizontally centered at the top with a one-pixel margin.

Block order, left to right:

1. Hawaii / Diamond Head - firework `i1`
2. Statue of Liberty - firework `i2`
3. Big Ben / UK - firework `i3`
4. Taj Mahal / India - firework `i4`
5. Sydney Opera House / Australia - firework `i5`

The display is divided into five blocks with widths of 51, 51, 52, 51 and 51
pixels. Each transparent 50x32 GIF is centered in its block. The five loops
start at staggered phases, and the mask puts landmarks back in front of the
fireworks.

## Firework schedule

Each panel's fireworks stay hidden until midnight on 2027-01-01 in that
landmark's time zone. The schedule uses the requested fixed offsets from GMT:

| Landmark | Offset | Activation time in GMT |
| --- | --- | --- |
| Sydney Opera House | GMT+11 | 2026-12-31 13:00 |
| Taj Mahal | GMT+5:30 | 2026-12-31 18:30 |
| Big Ben | GMT | 2027-01-01 00:00 |
| Statue of Liberty (New York) | GMT-5 | 2027-01-01 05:00 |
| Hawaii / Diamond Head | GMT-10 | 2027-01-01 10:00 |

The plugin checks the Pi's system clock each second. Keep network time sync
enabled for accurate activation. These are the fixed offsets requested for
this event; daylight-saving changes are not applied.

The tracker takes over the display from ten minutes before each activation
until ten minutes after it, then normal plugin rotation resumes. If two
takeover windows ever overlap, the tracker stays on screen until the later
window ends. A restart during a window takes over for the remaining time.

The **Run Firework Test** button in the plugin settings previews one panel at
a time, every three seconds, moving from Sydney on the right to Hawaii on the
left. It uses a monotonic clock and advances on rendered frames, so timing is
independent of the once-per-second countdown refresh. After the 15-second
preview, the real schedule controls which fireworks are visible again.

## Assets

The two supplied 256x32 WebP images are included in `assets/`:

- `assets/background.webp` - the complete landmark strip
- `assets/background-mask.webp` - white over landmarks, black over sky

The five looping firework GIFs are included under `assets/fireworks/`. Their
white matte is cleared at frame edges as each GIF loads, preserving isolated
white spark pixels and making the animations transparent over the background.
The plugin loads all images locally; it does not use a network connection.

## Install

Use the LEDMatrix Plugin Manager's **Install from URL** option with this
repository URL, or copy this directory into `plugin-repos/new-years-tracker/`
and restart LEDMatrix.

Enable **New Year's Tracker** in the plugin configuration. `firework_speed`
accepts values from 0.25x to 2x and defaults to 1x.

`display_duration` controls how long the plugin appears during normal
rotation. It defaults to 15 seconds and accepts values from 1 to 300 seconds.
The scheduled New Year takeover windows are independent of this duration.

## Compatibility

The design canvas is exactly 256x32. On other logical panel sizes, the plugin
uses nearest-neighbor scaling so the pixel art stays crisp.

