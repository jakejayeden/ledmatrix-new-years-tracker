# New Year's Tracker

A five-block timeline for a 256x32 LEDMatrix display. Each block shows a
landmark over the shared night-sky background and plays its own firework loop.
After the fireworks are composited, the matching mask restores the original
landmark pixels in front of them. A white countdown to 2027-01-01 00:00
Europe/London is drawn over the scene before midnight; it uses
`days:hours:minutes:seconds`. At or after midnight it switches to the white
**HAPPY NEW YEAR, 2027** greeting. The countdown reads the Pi's system clock
every second, so keep network time sync enabled on the Pi.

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

## Compatibility

The design canvas is exactly 256x32. On other logical panel sizes, the plugin
uses nearest-neighbor scaling so the pixel art stays crisp.

