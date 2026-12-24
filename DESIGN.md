# Design System: Ride

The site is a ride along six coloured lines. A track floats across the page, and its stops are courses (homepage) or the items of the open tab (course pages). Shared files, all in the root folder:

| File | What it does |
|---|---|
| `ride.js` | The lines (`LINES`), the track, course-page behaviour and the logo |
| `ride.css` | The look of every page. It loads after a page's own `<style>` and overrides it |
| `logo.svg`, `logo-dark.svg`, `logo-mark.svg` | Logo for light backgrounds, for dark ones, and the symbol alone |

Pages keep their own markup and older styles underneath. Change the look in `ride.css`, not page by page.

## Lines

| No. | Line | Colour | Light sky | Dark sky |
|---|---|---|---|---|
| 0 | Build with LLMs | `#e8401f` | `#ffc3b3` | `#3a1812` |
| 1 | AI agents | `#7a44e6` | `#d3c5ff` | `#251a45` |
| 2 | Data pipelines | `#0f6fe0` | `#b4dcff` | `#0e2747` |
| 3 | Data quality and reporting | `#008f5d` | `#a9ebcb` | `#0b2e23` |
| 4 | Machine learning operations | `#d98200` | `#ffdf8a` | `#372608` |
| 5 | Ship and deliver | `#d92f86` | `#ffc4df` | `#3b1428` |

Every course belongs to one line and uses its colour. A page gets it from `data-line` on `<html>`. Line colours are for the track, progress fills, line dots and the logo. Do not put text on them.

## Colour

| Token | Light | Dark | Use |
|---|---|---|---|
| `--ink` | `#17130f` | `#fbf4e6` | Text and borders |
| `--paper` | `#ffffff` | `#1b181c` | Boxes and bars |
| `--tint` | `#f1ede6` | `#2b272d` | Quiet fills and hover |
| `--soft` | `#574f46` | `#c9c0b2` | Secondary text |
| `--btn` / `--btn-fg` | ink / white | cream / ink | Main buttons, chosen tab |
| `--line`, `--sky` | per line | per line | Set by the page and the track |

Dark mode follows the system unless the visitor picks a theme (`data-theme`, saved as `cj-theme`). A new colour needs both values.

## Type

| Role | Font |
|---|---|
| Headings, labels, buttons, numbers | Anybody, weight 650 to 850; large headings at 118% width |
| Running text | DM Sans, 16px or larger on the page |
| Prompts and code | DM Mono |

## Shape and layout

- Square corners and 3px ink borders. Circles are only for stops, day numbers and dots. No shadows.
- From 1100px wide, content is on the left and the track on the right. Below that, the track sits on top.
- The bottom bar moves between stops. Course tabs stay in view and wrap to two rows on phones.
- The homepage opens on the ride. The table is optional (`Table view`, or `index.html#table`), and the choice is saved as `cj-view`.
- The logo goes in the page footer. The homepage ride has no footer, so its symbol is in the bottom bar.

## Accessibility

- Text contrast at least 4.5:1. Touch targets at least 44px.
- Everything works from the keyboard, with a visible focus ring that no fixed bar covers.
- The track is decoration for screen readers: every stop is also a button or link.
- With reduced motion, the track is a still picture. Otherwise drawing stops a few seconds after the last movement.

## Saved progress

Progress is stored by day and task position. Restyling must never remove, insert or reorder days or tasks, or change `COURSE_ID` or `STORAGE_KEY`.

## Adding a course

1. Create `courses/<id>/index.html` from `_prompts/new-course.md`.
2. Add the course to `COURSES` and `NEXT_JOURNEY` in `index.html`. The older `icon`, `color` and `colorDim` fields are no longer shown.
3. Add its id, without `-certified`, to one of the `LINES` in `ride.js`. Its position there is its place on the ride.
4. Run `python3 _scripts/add_ride.py <id>`.
5. Run `python3 -m unittest discover -s _scripts/tests`, then open the course and check each tab on a phone-sized and a wide window.
