# Required user artwork

Place the exact 256x32 source images here before running the plugin:

- `background.webp` - the landmark strip, with sky and landmarks
- `background-mask.webp` - white over the landmark shapes, black over sky

The plugin uses the mask as alpha on a copy of the background after drawing the
fireworks. This puts the original landmarks back in front. Keep the artwork and
mask aligned pixel-for-pixel.

