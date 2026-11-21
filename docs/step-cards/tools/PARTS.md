# Contract for a part drawing

You are making picture-style SVG drawings of electronic and engine parts, in the look of Fritzing "breadboard view" parts: realistic top-down or front-on drawings with flat colours, soft highlights and shading, real proportions and recognisable details. They will be placed on a light workbench background (`#e9e5de`) and joined by coloured wires drawn by a separate script. A beginner must recognise each part at a glance.

## Hard rules

1. Write only the files your task lists, into this folder: `/private/tmp/claude-501/-Users-aozoraterminal--t3-projects-militarydroneadapt/0a0bc8aa-094e-4510-9a4d-df4ad304f5e4/scratchpad/svgparts`. Touch nothing else. No git commands, no commits, no edits to any repository, no other agents, no installs, no network downloads.
2. Each part is two files: `<id>.svg` and `<id>.json`.
3. `<id>.svg` is a standalone SVG: root `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 W H">`, no `width` or `height` attributes, no `<style>` element, no `<script>`, no external references, no `<image>`, no fonts other than `font-family="Helvetica, Arial, sans-serif"` or `font-family="Menlo, Consolas, monospace"`. Use presentation attributes (`fill`, `stroke`, and so on) on the elements.
4. Every `id` inside the file starts with `<id>-` (for example `relay2-grad1`). Use ids only where needed (gradients, clip paths).
5. The drawing must fill its viewBox with at most 4 units of empty margin, and nothing may be clipped.
6. Colours are fixed (do not use `currentColor` or CSS variables). The part must read clearly on the light background `#e9e5de`; give dark parts a slightly lighter edge line so their outline is visible.
7. Text printed on a part (silkscreen, labels) is at least 7 units tall and never overlaps other details. Print only what the task tells you to print.
8. `<id>.json` has this shape, with every pin the task names, and coordinates in the same units as the viewBox:

```json
{
  "id": "relay2",
  "w": 190,
  "h": 150,
  "pins": { "IN1": [112.0, 143.5], "IN2": [124.0, 143.5] },
  "credit": "drawn for this project"
}
```

`w` and `h` equal the viewBox width and height. A pin coordinate is the exact point where a wire should end: the centre of the header pin, screw, pad, lead end or plug hole.

9. Do not guess facts about the real hardware beyond what the task states. Where the task says something is unknown, draw it the way the task says.

## Checking your work

Render each part before you finish. If you have an `html_preview` tool, make a throwaway HTML string that shows the SVG on a `#e9e5de` background at 3 pixels per unit, with a small red dot at every pin coordinate from your JSON, and look at it: the dots must sit exactly on the pins. Fix and repeat until right. Do not leave test files in the folder.

## Final report

Reply with: the files written, the viewBox size of each part, whether you rendered and checked the pin dots, and anything in the task you could not do. Nothing else.
