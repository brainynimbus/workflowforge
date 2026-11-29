# WorkflowForge brand assets

The flat anvil and four-node branching graph form the WorkflowForge logo.

| Variant | Palette              | Usage                                  |
| ------- | -------------------- | -------------------------------------- |
| Color   | `#FFB547`, `#121B2A` | General logo with a transparent canvas |
| Navy    | `#121B2A`            | Single-color logo on light backgrounds |
| White   | `#FFFFFF`            | Single-color logo on dark backgrounds  |
| App     | `#FFB547`, `#121B2A` | App icon with a rounded navy tile      |

Each variant is supplied as an SVG and as transparent RGBA PNG files at
256 and 512 pixels. The navy and white SVGs use a mask to cut the branch
graph out of the anvil, preserving the background through the cutout.

The favicon is available as an SVG, PNG files at 16, 32, 48, 64, and 128
pixels, and a multi-resolution ICO containing those sizes plus 256 pixels.

PNG files are rendered from the matching SVG with librsvg, for example:

```bash
rsvg-convert -w 256 -h 256 -o workflowforge-color-256.png workflowforge-color.svg
```
