# Apartment studio: instructions for Claude Code

This repository turns an architect's drawing of an apartment into a small website: a plan page, a walk-through 3D
model at true size, and the sun over the site. Everything is built from one file, `apartment.json`. The owner is
usually not a programmer: do the work yourself, explain in plain words, and show them what you built.

## "Build my apartment"

When the owner asks for this (or anything like it), go through these steps in order.

1. **Find the drawing.** Look in `drawings/` for a `.dwg`, `.dxf` or `.pdf`. If there is none, ask the owner to add the
   floor plan their architect gave them (DWG, DXF, or a PDF exported from CAD; a scan or photo will not work).
   - DWG needs LibreDWG once: `bash tools/install_libredwg.sh` (it builds `dwg2dxf` into `~/.local/libredwg`).
   - Python packages: `python3 -m pip install -r requirements.txt`.
2. **Ask about the site.** The importer cannot read these from a drawing:
   - the address or the latitude and longitude (look the coordinates up from the address if you can);
   - which compass bearing the top edge of the plan faces (`facing`). Help the owner find it from a map: the top of
     the drawing usually shows one façade; which way does that façade look?
   - the UTC offset in winter and in summer (`tz`, `tz_summer`).
3. **Import.**
   - DWG or DXF: `python3 tools/dxf_import.py drawings/PLAN.dwg drawings/import --lat .. --lon .. --facing ..`
     Walls may be hatched, outlined or drawn as two parallel lines; layer names from bound references (`XREF$0$A-WALL`)
     are read by their own name. A sheet with several plans (ground floor, first floor, roof) reads the one with room
     names, else the ground floor; `--plan "First floor"` (its title, or its number) reads another.
   - PDF: `python3 tools/pdf_import.py drawings/PLAN.pdf drawings/import --lat .. --lon .. --facing ..`
     Walls may be filled solid or drawn as outlines hatched with thin slanted lines (ANSI31). A sheet printed to fit
     the paper (no usual scale, e.g. 1:52.4) takes its scale from its dimensions when they agree with each other;
     numbers turned across their lines, lines broken for the number and arrowheads are read too.
   It writes `drawings/import/apartment.json` (a draft) and `drawings/import/check.html`.
4. **Check it with the owner.** Open `check.html` (take a screenshot with Playwright if you cannot show the file) and
   go through it with them:
   - the red dashed outlines are the drawing's own walls: they must sit on the black;
   - every door, window and room name; read out the "Assumed" and "Could not be read" lists;
   - door swings, window sills and heights, the ceiling and door-head heights are assumed: ask for the real ones. The
     owner can correct them on `check.html` itself (click a door to turn it or move its hinge; type sills and heights)
     and save the corrected `apartment.json`: put it in place of `drawings/import/apartment.json`. Anything else they
     say, fix by editing `drawings/import/apartment.json`.
   Never round or "tidy" a coordinate: keep the drawing's values exactly.
5. **Make it the apartment.** When the owner says it is right, copy the draft to `apartment.json` at the top of the
   repository, set `name`, put `tz` and `tz_summer` in `site`, remove the `import` block, and lock it:
   `python3 tools/plan_lock.py --accept "first lock: checked with the owner against <drawing>"`.
   Remove the sample's `furnish.json` (or empty it to `{}`) and the sample drawing `drawings/sample-apartment.dxf`.
6. **Privacy.** Ask which words must never appear on the public site (family names, a flat number, a phone number).
   Put them, one per line, in `.private-words` (git ignores it), and ask the owner to add the same words,
   comma-separated, as a repository secret named `PRIVATE_WORDS` (Settings → Secrets and variables → Actions). Keep
   them out of `apartment.json` too: a room called "Sarah's room" becomes "Bedroom 2".
7. **Build and show.** `python3 tools/build_all.py`, then serve it (`python3 -m http.server -d site 8000`) and show the
   owner the home page, the plan and the 3D (screenshots, desktop and phone width).
8. **Publish.** Commit and push to `main`. The workflow `.github/workflows/pages.yml` builds the site and publishes it
   on GitHub Pages. The first time, Pages must be switched on: try
   `gh api -X POST repos/OWNER/REPO/pages -f build_type=workflow`; if that is not possible, ask the owner to open
   Settings → Pages and set Source to "GitHub Actions". Then give them the address
   (`https://OWNER.github.io/REPO/`).

## Rules

- **The plan lock.** `tools/plan_lock.py` fingerprints the plan's measurements; every build checks it first and stops
  if anything moved. Change walls, doors, windows, columns, rooms, heights or the site only when the owner asks for that
  change, then record it with their words: `python3 tools/plan_lock.py --accept "what changed, who asked"`.
- **Furniture** is outside the lock. The 3D's Furnish tab places real-size pieces; its "Copy list" ends with a line
  "For furnish.json: {...}". When the owner pastes it, save that JSON as `furnish.json` and rebuild: the plan draws it
  and the 3D opens with it.
- **Coordinates** are centimetres, x to the right of the sheet, y down the sheet; the plan's top edge faces
  `site.facing`. Exterior openings carry their sill, height and outward normal in `openings`.
- **Test the importers** after changing them: `python3 tools/make_sample.py`, import the sample, then
  `python3 tools/test_dxf_import.py drawings/import/apartment.json` should show walls about 100 % and every door,
  window and column exact.
- **Keep the 3D fast** when changing `tools/viewer.html`.
  - **Glass.** Any transmissive glass in view makes three.js draw the whole scene again behind it, on every scene render, so keep glass out of passes that only want depth (`withoutGlass`).
  - **Lights.** Lights shine on every pixel, so hide a light at zero rather than leaving it in.
  - **Window lights and lamps** are fixed pools, so the number of lights never changes and the shaders are never rebuilt.
  - **Extra quality.** New slow effects go behind a switch in More > Extra quality (`HQ`), off by default.
  - **Overlays** read sizes from `LAY`, never from the page, inside the frame loop.
  - **Timing.** Time changes with `?bench=1&q=fixed` (`APT3D.stats.last` then includes the graphics card's work).
  - **Opening and moving fast** (1 Jan 2027, after "very very very slow"):
    - `shReady` compiles for the composer's own target (`composer.renderTarget1`). Compiled for the page, every shader was made a second time in the first frame.
    - Opening on a true picture shows the picture at once and draws no model. `realWarm` then makes the model ready in small steps (`REAL.cold` 2, steps in `REAL.wq`) while nobody
      looks round; `REAL.cold` is 0 when it is done or when the model was needed first. `realBase` must run before the opening `goto`, which skips `resolveView` for such views.
    - `pvMake` (bounced light) waits while a true picture covers the model. Phones move at pixel ratio 1 (`DPR_MOVE`) and stand still at full sharpness.
    - Time it with a cold page on a phone-sized screen: first picture, longest freeze on leaving it, milliseconds a frame while moving.

- **Light and dressing in the 3D.**
  - **`SLAB`** is true when no floors above are modelled (every studio home). The slab over the rooms then casts its own
    shade and the fill light is stronger. With floors above (AZAD), the ceilings carry a little light of their own by day.
  - **`DRESS`** (studio homes only) hangs curtains and pictures (`dressWindows`); **Styling** shows the props in the
    `props` group of each piece. It is on by default for homes furnished with placed pieces, and always for photographs.
  - **Pieces** are built in `fBuild` and merged to one mesh per material (`fMerge`). Keep that: it is what pays for the detail.
  - **Sky.** `paintSky` repaints one canvas; dispose the texture each time or three.js keeps the first picture.
  - **Where a view stands** comes from `composeRoom`: furniture, depth and windows score, a cupboard or window filling
    the frame loses, and it never leaves its room.
- **Photographs** (`phShoot`, 24 Dec 2026). A room's photograph is the average of many drawings, each lit by the sun, a
  patch of sky or bright ground through the windows, and three bounce lights (`phSpots`); then the soft light is evened out
  along surfaces (`phFil`), exposed and white-balanced (`phDev`). It runs only while photographs are taken (`PH`), so the
  walk stays as fast. `studioRenders` times the computer first (24 to 320 drawings, about 6 s a photo) and takes the plain
  picture where that would be too slow, on phones (`LOWEND`) or with `?photo=0`. `phSpotFor` finds where to stand;
  its `want` names the pieces a picture is about.
- **An answer changes the home on screen.** The studio sends `{studio:'answer', plan, only, see, want}`: the rooms in
  `only` are furnished again and the camera goes to `see`; the 3D replies `answered` with the pieces. `brief.truly`
  corrects each room's sentence to what was really placed, and `brief.because` pairs what the owner said with what was
  done; the done card, the reveal and the home page all use them. Never state a piece that is not in the list.
- **Talk between the studio and the 3D while a question is open.** `{studio:'quiet', on}` hides the 3D's tools so the picture is alone
  (`.quiet` in `viewer.html`: add any new overlay there). `{studio:'snap'}` answers `snapped` with the picture on screen; the
  studio keeps it behind the building steps and the first photographs (`lastLook`, `lived`), so the home never disappears.
  On phones `cardInView` puts each question's heading just under the picture.
- **Photographs, the details.** Indoors the view outside is held back (`PH.hold`, `PHOUT`) so the garden keeps its greens. The bounce lights are softened in `T.ShaderChunk.lights_pars_begin` (a console warning says so if three.js changes that line). By day the lamps are lit but add no light (they cast no shade and would glow through a table). Mirrors take the room's exposure (`mirrored`), very bright things lose their colour in
  `phDev`, and halls are not photographed. `3d.html` is a full document with a viewport line; without it phones lay it out 980 px wide.
- **Traced photographs** (24 Dec 2026). `phTrace` sends the room's triangles (`ptGeo`) to workers (`ptWorker`, processor only) that follow
  real light: metals and mirrors reflect the room, greens are greyed so the lawn doesn't tint a ceiling. `phLay` lays that light over the
  drawings. About 9 s a photo; `?trace=0` turns it off. Everything a photograph changes is put back in `end()`: keep it so.
  - **Little time.** Against the clock (every visitor's photographs) a ray goes out for every fourth pixel, always through the
    middle of one of the picture's own pixels, and `phFil` mode 5 gives each pixel the light of its own surface. Clean on an ordinary
    laptop; a ray for every pixel in the same time looked brushed. `spp` with `half: false` (tests) traces every pixel.
  - **Outside** is softly out of focus and held back (mode 4, `gone`): past the home's edge or past a window of the room.
  - **Cloth.** `texLinen` (half a metre of uneven yarns) is on every upholstery, bed and curtain; `texRug` is rows of loops.
  - **Framing** (`phSpotFor`): a tall cupboard filling the frame loses, each wanted kind of piece in view gains. Every photograph says
    `look: {out, wall, hero}`; the studio's reveal opens on the best of them, whole, never cropped to a strip on a phone.
  - **Greenery.** `LEAFY`, `leafyBall`, `leafyBox` are leaf cards over a dark core; `groveMake` plants the garden's edges and `lawnMake`
    grows grass, for photographs only. Both stay out of the traced geometry (far too many triangles).
  - **Arches** in the 3D are one smooth shape (`archRuns` joins the slices `build_3d.py` writes).
  - **The whole home** (`phModel`): photographed from 54 degrees up as an architect's model: solid walls cut at 1.25 m with a dark top
    (`wallBoxes`), wall-hung things and hoods left out, home and garden fitted whole. `clipShadows` keeps the part cut away from casting shade.
  - **Wet rooms and kitchens**: glazed tiles to 212 cm only where a real wall stands (`wallAt`), dark shadow gaps between units (`fM('gap')`).
  - **Gardens**: only what is over 8.5 m away goes soft (`PH.hold(k, far)`).
  - **A comment inside a joined line** must be `/* */`: a `//` once hid the rest of a line and the page would not start.
  - **Photograph this** (`photoHere`, the camera button and the C key): the view on screen as a photograph, developing over it. The first one times
    the device; a drag, a step, another control or Escape puts it away (`photoAway`, which also ends the rays: `PTSTOP`). Under 8 rays a
    pixel the rays are left out and the drawn light is used. Clear glass sits out of every photograph (`PH.pane`).
- **From above** a studio home is a solid model cut at 1.25 m (`state.cut` starts as `cut` when `SLAB`); AZAD keeps its glass walls. `phModel` runs in
  `applyState`. `homeBox()` is the home's outline where a scene has no `bounds` (AZAD).
- **Phones held upright**: `upright` turns a room's view to where the most furniture stands and looks a little down.
- **Where the 3D opens:** `opens` in the scene (a view's name), else the main door; studio homes open from above.
- **The example home** (`tools/example/`): after changing how pieces look or are placed, furnish it again and retake its
  photographs, or the front page shows an older design than the studio makes. Then `python3 tools/example/make_hero.py` redraws the
  front page's picture (the living room as a drawing that turns into its photograph, and the plan it came from).

- **What a home gets** (24 Dec 2026): a living room has one thing to look at (`focal`: a TV unit opposite the sofa, else at the nearer end); a
  kitchen of 12 m² or more gets a breakfast table (`pfBreakfast`); garden sets stand on paving (`terr`, which keeps its own `w`, `d`, lies under
  everything in the plan and grows no grass). Two children under 6 never get a bunk: two beds, or a bed with a pull-out bed (`bedT`, set `trundle`)
  when the room is under 12.5 m². Eight prints (`fArt`) take turns; televisions show a landscape (`fHills`).
- **The questions' camera**: `seeOf` names the room an answer or a question is about, `WANT` the pieces, `lookNext` moves on to the open question's
  room once the answer has been seen. Between rooms it is a soft cut, doors shut. `qTotal` counts the two questions about children from the start, so the
  end never moves away. The style cards are photographs of the example's living room (`tools/studio/styles/<id>.jpg`): retake them if a style changes.
- **The living room's dining table** has a photograph of its own (`room0t`: view `room0`, `want` the table).
- **Doorways, halls and the front door** (24 Dec 2026): the floor runs on through a doorway (`door_floor` in `build_3d.py`, `doorFloor` in
  `pe3dScene`; keep the two alike). The front-door view looks at the doorway to the biggest room (`doorway_ahead`). A hall gets a pair of prints on its longest
  clear wall (`hang` in `dressWindows`). `phSpotFor` never stands with a door handle in the foreground and treats an open door as a cupboard.
- **Outside the windows** (25 Dec 2026): where no neighbours are modelled, the far trees are a strip rendered once in Blender from real leaves
  (`tools/horizon.webp`, 21 degrees up to 3 below, sent in the scene as `horizon`; made by AZAD's `04-3d/tools/make_horizon.py`). `skyLayers` draws it, and
  the drawn trees stand in until it loads. Grass, paving and leaves carry a tint so full sun does not bleach them; outdoors `OUTK` closes the eye further.
- **More of what a home gets** (25 Dec 2026): `pfFloat` stands the sofa with its back to the dining table, facing a TV wall, an armchair at each end (the usual set
  of a long living room; `pfSeating` tries it first). Bedrooms fall back to an 80 cm wardrobe (`ward80`), halls with storage as a priority get a coat cupboard
  (set `cupb`). A child's bed, by `kidsRoom`, wears a coloured cover and a bear, with a print and `bunting` over it, blocks on the toy storage and a round play
  mat (`playmat`, `playmatS`) where the floor is clear. `woodTex` is the oak: grain made pixel by pixel, no drawn lines.
- **The front page**: a three-step strip, the example's photographs (the living room is the picture at the top, so the showcase opens on the whole home), and
  `looks`: the same room in the six styles, from the style cards' pictures (`tools/studio/styles`, 1200 x 800).
- **Links and lists**: a link to a view another layout hasn't got goes to the same room (`viewHere`). Outside Claude, "Send to Claude" reads "List my changes"
  (`sendWords`). `.plans[data-wide]` lets a project give its layout buttons two columns.
- **Open spaces and scale in the importers** (25 Dec 2026): names that share one open space each get their own part of it
  (`share_open_spaces` in `dxf_import.py`: straight cuts where the space is narrowest); a corridor named inside an open room is the way through it,
  Revit's "Redundant Room" is dropped, and a kitchen's part over 28 m² gives the rest a room of its own (`kitchen_rest`, usually the living room).
  In a PDF, five or more dimensions that agree with each other beat the title block's scale. Private real drawings make the best tests: never commit them here.
- **What a style changes** (25 Dec 2026): besides its surfaces, `acc` in `styles.json` gives cushions, throw, rug, prints, the lamps' metal and their shape
  (`globe`, `drum`, `dome`, `basket`; none is the plain cone). `accOn` swaps them live, `fShades` draws the shades. After changing a style, retake its card
  in `tools/studio/styles` and, for the example's own style, the example's photographs.
- **Sun in a photograph**: indoors, direct sun is softened to near the room's own brightness (`PH.sunk`, `sk` in `phFil`), as a sheer curtain does, so a
  sunlit floor keeps its rug. What shiny things mirror (`gl`) and the garden are left alone.
- **Names on the plan** move to the clearest spot in their room (`clear_labels` in `build_plans.py`); the measuring lines start off, the room's size is under its name.
- **High windows**: small outside openings from bathrooms and service rooms are read as windows, sill 140, 90 high (`HIGH_WINDOW` in `dxf_import.py`).
- **From above on a phone** the view fits the garden too (`fitAbove`), and "Start at the front door" stands below the model.
- **A visitor's home is "Your apartment"** until they rename it (the pencil, `renameHome`); never name it after the file.
- **Photographs use the whole canvas**: `SHOOTING` makes `resize` ignore the studio's floating card, else rooms are framed off-centre.
- **When the work starts**, every section of the front page but `#work` is hidden (a new section needs nothing more).
- **The seventh review's lessons** (25 Dec 2026): the walls of an importer's plan are drawn as one length (`wallRun` in `viewer.html`, called on
  the `geo=null` line of `itemShape`; ends finish inside crossing walls). The example's photographs are taken with `msaa=0`: the test browser's software
  smoothing leaks lines through walls. A placed piece may wear another material (`p.mat`), a drawn piece may be replaced (`gone`), and `refurn` in the scene
  gives older copies their furniture once. On the plan page a design's edit bar stands under the drawing, a copy's over it.
- **The eighth review's lessons** (25 Dec 2026):
  - **Not-a-number pixels.** Sheen fabric seen edge-on gave a broken surface direction, and the bloom spread that one pixel into white haze or a black
    room. The guard is in `T.ShaderChunk.bumpmap_pars_fragment` and `opaque_fragment` in `viewer.html`: keep it when three.js is updated.
  - **Phones take real photographs** (`up1` in `studioRenders`): one upright 1080 x 1440 a room, the wide one cut from it; the timing test still falls back to plain.
  - **A bed that rolls out** (`bedOut`): `phSpotFor` scores how much of it shows (`outSeen`), holds the camera at 152 and looks 14 degrees down (`eye`, `lo` on the spot).
  - **The dining wall**: a table 150 long or more gets a pair of prints on the wall beside it and a single one round the corner. Only pieces in the same room block a print.
  - **A style has its own pieces**: `acc.table` (`coffeeTable`) and `acc.seat` (the sofa branches of `fBuild`) in `styles.json`; Japandi has the plain ones. They keep the
    catalogue's footprint, so nothing on the plan moves.
  - `rdim` texts on a plan carry `data-b`, the room's own box, so a page can move its name.
- **The ninth review's lessons** (25 Dec 2026):
  - **Furniture an architect would sign.** `pfCorner` and `pfFaces`: seating faces the screen, and a corner sofa comes in both hands (`mir` in the catalogue). `pfElle`: hob on one wall with
    worktop both sides, sink under the window on the other, the fridge closing the run. Tall pieces never stand across a window. Two garden sets that touch share one paving. After any
    change to placement run `python3 tools/test_homes.py` (8 homes, 5 households, about 3 minutes; look at its sheets, not only its words).
  - **An untouched design raises no warnings.** An L-shaped piece is two boxes (`fParts`), and a pair of pieces is reported once.
  - **Layout cards** draw the plan (`optPic`), with the wall that comes out in red, and every option that removes a wall says a structural engineer has to confirm it.
  - **Framing.** `phGardenSpot` places the garden's camera (sets whole, a glazed door in view, no long blank wall). `phSpotFor` loses points for a shut door in the picture; a kitchen must show its hob.
  - **A photograph that fails falls back to the plain picture**, and so do all after it. The console says `photograph: ...`: look for it after any change to `studioRenders` or `phShoot`
    (a garden that looked washed out was exactly this).
  - **The sofa leads** a living room's picture: whole, across its width, and larger than any armchair (which is built as a small `sofa`: kind `arm` in `phSpotFor`). Upright pictures needed this most.
  - **The question camera** stands a hair off the grid and off square (`answer` in `viewer.html`): exactly on it, some phones lost the floor.
  - **The front page's picture** is three layers in one frame: the plan (`hero-plan.jpg`), the room as a drawing, its photograph. `EYE` in `make_hero.py` is where the photograph was taken from.
- **The tenth review's lessons** (25 Dec 2026):
  - **Six styles that differ at a glance.** `acc` in `styles.json` also names the dining chair (`chair`: wish, medal, spindle, ladder, sling; `dining` in `fBuild`, inside the
    catalogue's footprint), the set of prints (`prints`: ink, classic, leaf, sol, block; `PRINTS`), what frames them (`frame`), the curtains (`drape`) and the vases (`clay`).
    `fPrint` puts a square drawing in any frame without stretching it.
    `bent` makes a bent rail: rounded ends, grain along it at true size, and it returns its curve so a post can end on it.
  - **Bathrooms** are photographed towards the window with the basin in view (`want.test('bath')` in `phSpotFor`: a finer grid, daylight counts, a window cut by the edge does not).
  - **The front door** walks on into the living room (`walkIn`); any touch, key or view stops it.
  - **The layout question** looks close at the rooms that change (`box` of each option, `goto('part')`, `fitAbove(pos,look,part)`), without room names (`LAYQ`), with Before and After.
    Going on always sends the chosen layout to the 3D again.
  - **A skipped question** moves the camera on too. A family without a number of children is taken as two, and the studio says so.
  - **Names in the 2D editor** stand off the furniture (`peNameAt`) and hold still while something is dragged.
- **The twelfth review's lessons** (25 Dec 2026):
  - **Guests who stay** always get a place to sleep: a room of their own, else the living room's sofa becomes a `sofabed` (`pfSleep`, from `brief.plan()['sleep']`), and the brief says which.
  - **Taking a wall out** raises two warnings in the 2D editor: `eng` (a structural engineer has to confirm it) and `hung` (pieces whose wall is gone, with "Fit the kitchen again" as a
    fix). `eng` stays out of the studio's own layout options, which say it on their cards.
  - **The change list** (`peText`) names only what changed against the plan the copy came from (`pePack` gives furniture its `changes`).
  - **Evening in the walk**: `pieceLamps` puts a hidden light at every lamp piece, rebuilt only when furniture changes (`PLDIRTY`); the fixed pool lends its lights to the nearest. `EVE` is the warm fill.
  - **Shared links and saved designs** take quick plain pictures when they open (`sharedPics`), so their home page has every room; `?picwait=` lengthens the wait in tests.
  - **Calmer 3D**: the sun's path shows only with the Light tools open, or when the studio asks (`SPASK`); the Furnish tab opens with two buttons and the rest come with "Change the furniture" (`.fon`).
  - **The 2D editor on a phone**: undo and redo stay at the top right, the tools fade where there are more, and the overall width stands outside the garden.
  - **Plain pictures** tilt by the spot's own `lo`, as photographs do. Bathrooms and kitchens may use a wider lens (80 to 90 degrees).
- **The thirteenth review's lessons** (25 Dec 2026):
  - **Green floors.** The ground plane (`land`) lies 20 cm under the floor when standing: at 2 cm, some phones drew it through the paving.
  - **From above**, tall joinery is cut at 1.25 m like the walls (`phModel`, keys in `tl`) with a wood-coloured top (`MODEL.wood`). The north arrow shows only from above.
  - **`WAYIN`** paves the way to the front door of homes with an open site. Narrow rooms are seen along their length (`slim` in `composeRoom`).
  - **Evening.** `GOLD` warms the last hours of sun, `EVE` the lamps' own light; the exposure meter (`aeLook`) also works at night.
  - **Homes with floors above** (AZAD): `ceilingGlow` works out once how much daylight reaches each part of the ceiling (a 20 cm grid, walls block it) and keeps it as the ceiling's
    emissive picture, so it costs nothing while walking. Photographs switch it off through `emissiveIntensity`.
  - **Contact shadows** (`blobGeo`) are soft rings: round under round pieces, lighter under tables and chairs. Pass the piece's name.
  - **The reveal** on wide screens keeps its words in a band under the picture (`--band`); the picture of the whole home is shown whole.
- **The fourteenth review's lessons** (25 Dec 2026): after dark the garden's greens go quiet (in `setSun`) so the rooms are the bright thing; the 2D editor shortens a name that would
  cross a wall and leaves sizes to the zoom on phones (`short` in the room loop); a view's button stays lit until its flight has really ended (`anim`); `AZAD3D.glass(shut)` draws or parks a kitchen's sliding panels.
- **Bounced light in the walk** (29 Dec 2026): `pvMake` sends rays from a grid of points 33 cm apart in every room (the photographs' workers, `points` in `ptWorker`), four rounds, each a
  bounce more, and keeps the result as one small 3D texture that every standard material reads in place of the flat fill light (`PVU`, in `MeshStandardMaterial.prototype.onBeforeCompile`).
  - It costs no frame time; the rays take 3 to 20 s out of sight, then the picture eases in (`pvTick`). It is worked out again when the hour, furniture or layout settles (`BL.key`; six are kept).
  - Walls don't leak: a surface reads a step into its own room, points inside walls take their neighbours' light, and evening out (`pvEven`) stays within a room.
  - By day only (it fades with `DAY`), off from above and in photographs. `PVK` is its brightness, `PVG` how much of the difference between rooms is kept. `?bounce=0` without it.
  - A material with its own `onBeforeCompile` must call the prototype's first (as `poche` does), or it keeps the flat light and looks grey beside the rest.
- **The fifteenth review's lessons** (29 Dec 2026):
  - **The bounced light must not dull a room.** `pvKeep` sets each spot against its own room's middle (`ad`, blurred over a metre so open rooms have no step), keeps little of the
    difference between rooms, and `LV` follows the hour: a morning is cooler (`EARLY`), a low sun dimmer and amber (`WARM`). Check a room before and after the light eases in: it must get better, not greyer.
  - **Light along the wall tops**: the ceiling's shade is also cast from 25 cm higher (`SHADOW_ONLY` child of each ceiling), because the underside is too close to the wall for the shadow map.
  - **Lamps of a switched-off variant** stay hidden: `setLights` reads `grpOn` of the lamp's group. Coves are nearly off by day.
  - **Furnishing is by daylight** (`FHOUR`): the hour comes back with Done. `aeMeter` holds rooms lower by lamplight.
  - **Views**: `at: {layout: {pos, look}}` gives a view another spot in one layout; phones held upright look down in every room; a corridor is seen from its middle line.
  - `AZAD3D.stand({pos, look, lens, shift})` flies to where a picture was taken from, framed in the part of the screen the panel leaves free.
- **The sixteenth review's lessons** (29 Dec 2026):
  - **Long thin strips** (skirting) are drawn in lengths of 1.5 m (`strip` in `itemShape`): as one sliver many metres long, the test browser's depth went wrong and it showed through a table.
  - **Plaster is calm** (`texPlaster`): its clouds must never read as stains. Only `texLime` shows brushwork. Travertine (`texTrav`) is soft wandering bands, or it reads as timber.
  - **`MMREV`** goes up when the furniture changes, and the small plan draws every placed piece again.
  - **A view with `pane: 1`** draws an unnumbered sliding glass door (`d-closed`, door number `pane`) across while you stand there, and gives it back when you leave.
  - **`whole`** in the studio's `answer` message looks over a room from standing height, floor and rug included (the style question).
- **True renders in the walk** (`REAL`, 29 Dec 2026): a project may bring pictures all the way round, path-traced from exactly where a view stands
  (`real/<layout>-<view>.jpg`, equirectangular, the middle looking along plan +x; listed in the scene as `real: {layout: {view: {pos, look, z}}}`). Standing at that view with
  nothing changed (`realSig`: hour, doors, finishes, switches), the picture takes the drawing's place inside `draw()`, so looking round, zoom, labels and Save as a picture all work.
  Any step or change brings the live model back at once; "Real light" turns it off. Studio homes have none and nothing runs. A new switch that changes what a room looks like belongs in `realSig`.
- **A room made real** (30 Dec 2026): `roundShoot` photographs a spot six ways (each side 104 degrees, all exposed and white-balanced alike from a first look with rays) and lays the
  six into one round picture (2 : 1). In studio homes the sun button reads "Make this room real" (`roundHere`): about a minute on an ordinary laptop, then you look round in it; a step or a
  change brings the live model back, and going back to the spot brings the picture back (`REAL.mine`, the last four). Escape or Stop ends it; stray clicks and keys don't. Too slow a device is told so.
  - **The example home** ships with its rooms done: `tools/example/make_rounds.js <built site>` writes `tools/example/real/` (20 minutes a room without a graphics card). Take them again
    after changing how pieces look or where they stand, as with its photographs.
  - **Moved furniture** (`realFurn`) puts any true picture away: it shows the home as it was when taken. `realLay` finds the same spot's picture in another layout.
  - **The camera button** keeps the true picture on screen when one is up (`photoOrSave`).
- **The eighteenth review's lessons** (30 Dec 2026):
  - **A project's look reaches the live model**: `look` on a layout (`accSet` in `viewer.html`) gives its cushions, dishes, woods and rug, as `acc` in `styles.json` does for the studio's styles.
  - **True pictures are graded on screen, not in the file**: `g` beside a picture's spot ([lift, red, blue], from the project's build) evens brightness and white between rooms (`REAL.g`).
  - **A small sun** in the Go list (`tr`, set by `viewLabels`) marks the views with a true picture. With another hour or an open door the button reads "See the real picture" (`realAway`, `realBack`).
  - **The exposure meter** (`aeMeter`) also closes down for a floor burnt out to white, and looks again a metre on and once the bounced light is in.
  - **The household question** looks over the whole living room (`wide` in the studio's `answer` message), not close at the sofa's back.
- **Evenings made real** (30 Dec 2026): a spot may bring a second picture, `real/<layout>-<view>-eve.jpg`, lit by every lamp under a blue-hour sky (`eve: 1` and its grade `ge` in the
  scene). `realNow()` says which picture fits what is on screen: `d` (as built, by day), `e` (after dark, the evening scene, nothing else changed) or neither. Choosing Night while standing swaps them.
- **The nineteenth review's lessons** (30 Dec 2026):
  - **One set of things.** Where a home has true pictures (`ALL.real`), the live model wears the same plant (bird of paradise), vases, sun bed and white balance (`wn` in `pvMake`'s light), so the
    picture arriving reads as light, not as a swap. A piece changed in the renders is changed here too.
  - **Change notes** (`.chg`) show from above only. The paving of an open site is a metre round the home and garden (`st`). `dissolve` goes through a plain tone: two rooms are never over each other.
  - **Bathrooms on an upright phone** open on the basin and its mirror (`upright`, and `realGo` for a true picture).
  - **The reveal** has a slim band and the finished card opens on the photographs, with "Walk through it" first. Indoor photographs are exposed a little lower, so pale floors keep their boards.
- **Walking on a phone** (31 Dec 2026, asked for "like Street View"): `SV` in `viewer.html`. Standing on a touch screen, white arrows lie on the floor (`svDraw`, an SVG over the canvas, round one point low on the
  screen) and lead to the next standing views; a tap walks there (`svWalk`, an `anim` with a `path`).
  - The ways come from a 30 cm grid (`svPlan`): each step is tested against the home cut flat at 40 and 115 cm (`svCut`, once per layout; shut doors let you through), a few ms in all. Never test
    it with rays through the model: that stalled phones for seconds. It is worked out ahead while the home is seen from above. `svArrows` keeps only the next spots. After changing it, check from every spot that all the others can still be reached.
  - `sv` on `<html>` is the phone's walking screen: back (from above), full screen, and the three dots, which bring every other tool; the sheet shows the room's name until it is pulled up. Hide any new overlay there.
  - **Full screen** is `svFull` (Shift F). The browser's own where there is one; an iPhone's Safari has none for pages, so the tour fills the page, and in the studio the page around it (`studioFull`). The house icon shows the whole home; the expand arrows mean full screen only.
  - **From picture to picture** (`HOP`, `hopStep`, 31 Dec 2026): where both ends of an arrow have a true picture, you turn to the way you tapped, move forward inside the picture while the next one comes up over it
    (`realDraw(1)`, `realDraw(2)`; `o` in the shader is the step inside the picture), then turn to the room. Round a corner or through a door (`cut`) the next one comes up already facing its room. Pictures one tap
    away are fetched ahead (`svNext`); one that hasn't come within 4 s, or is missing, gives the walk through the model. Sitting on a sofa, `svPlan` first gets you up to clear floor.
  - **After the twentieth review** (31 Dec 2026): on touch screens the zoom is kept as a multiple when the shape changes (`LENS` in `resize`), so 0.5x stays 0.5x sideways. Every arrow is named and the sheet's title
    follows the same rule (`svLabel`, `svHere`). Choosing a room closes the sheet; its tools have a Done button (`#svdone`). Sideways the sheet hides itself (`svSide`).
  - **Homes with true pictures** (`ALL.real`) wear the renders' bedsides, upholstered bed bases and plain blankets in the live model too. Change them in both places.
- **A television** hangs over every TV unit of a studio home with a clear wall behind it, else stands on it (`dressWindows`); in photographs its screen is dimmed, as the exposure is far longer.
- **The editable plan** (the 3D page's 2D button) works from `plan2d`, which `build_3d.py` writes for each layout,
  and from the `s` (source plan record) and `sk` (skirting) tags on the 3D items. If you change how walls, openings or
  doors are built in Python, change `pe3dScene` in `viewer.html` to match. Trials stay in the visitor's browser; the
  plan lock is untouched until the owner sends a trial and approves it.
  - **Warnings and their fixes.** `peWarnings` gives each problem a kind `k` (room, pocket, swing, thru, walk, over,
    win, front, noway, wet) and what it concerns. `peFixes` builds the card's solutions, each tried on a copy first.
    A new kind of warning needs a line in `PE_WHY` and its fixes in `peFixes`. A spot for a piece comes from
    `pfRelocate`, which takes only spots that add no warning (`pfAddsNone`).
  - **Sets per room.** `PF_STY` lists each room type's sets, the usual one first. A set function reads `X.st`. It
    sets `X.miss` to a plain reason when an asked-for set does not fit; the usual set (`X.def`) never sets one. The
    garden is the walk's room `'g'`, the largest rectangle in its outline (`pfGardenRect`). `pfGroup` places a set of
    pieces anywhere in a room.
  - **The plans are locked; changes go into copies.** A layout id `copy-<plan>-<n>` is a copy, listed in
    `<prefix>-copies` in the browser (`cpReg` builds it from its plan, with `copyOf`). `peOpen` and `setFurnish` on a plan
    start a new copy (`cpNew`); `cpDrop` deletes one, `cpBar` is its Rename · Delete bar in the panel. The plan page's part is in `plan_trial.js` (tabs, Edit, Rename, New copy, Delete). Never
    let an edit reach a plan itself.
  - **Walls at an angle.** A plan record `{'k': 'wall', 'poly', 'line', 't', 'openings'}` is a slanted wall: the
    plan draws it with `slant_wall`, the 3D with `slant3d` (prisms), `plan2d` lists it under `sl`, and the editor keeps
    it in the trial's `sl` (`peSl`): picked whole, taken out (`gone`), or given a window (`slAddWin`, `slWinEdit`). Its
    openings run along the centre line from its start. `optPlan` writes it back as the same record.
  - **Doors and windows.** A door's `kind` is empty (hinged), `slide` (pocket), `slide2` (two parting leaves), `wall`
    (on the face), `screen` (oak slats on the face) or `open`. `peSlides`, `peNoSwing` and `peDoorOk` say how one behaves;
    `peBuildPocket` builds the wall a pocket needs. A window is an opening `[a0,a1,'win',src,{s,h}]` in its wall:
    `peWinEdit`, `peAddWin` and `peDelWin` change it, and `pe3dScene` builds it once it carries `{s,h}`. A warning the
    owner keeps goes into the trial's `keep` list (`peKeepKey`).
  - **Saving.** Every saved item (copies list, trials of copies, furniture, the trial index, the bin) is mirrored into
    the artifact's store as `saves/<key>` (`lsmPush`) and restored on opening when the browser lacks it (`lsmPull`,
    `cpRehydrate`, `cpFromFurnish`); `plan_trial.js` does the same for the plan page. Without a store nothing changes.
  - **Test handle.** `APT_PLAN.ev(src)` evaluates inside the page, so tests can reach these functions.
- **A trial sent to you** ("Send to Claude" in the 2D plan) arrives three ways:
  - in the 3D artifact's store, under the `trials` collection with the plan as the document (read it with the artifact data tool: `get`, collection `trials`, document `c`);
  - as text pasted in the chat, with a JSON block;
  - as a saved `.json` file.

  `python3 tools/trial_report.py trial.json --page site/3d.html` turns it into the report and checks it was made on
  the plan as it is now.
- **Making a sent trial official.** Walls and doors change only in the plan source, after the owner approves, then
  `tools/plan_lock.py --accept "why"`. Furniture goes into `furnish.json` with `--furnish --write`, also only once
  approved.

- **Fonts.** Plus Jakarta Sans for text, Sora for numbers (through the digits-only "Num" face at the top of each page's
  style). No monospace or serif faces.

## Where things are

| Path | What |
|---|---|
| `apartment.json` | the apartment: site, heights, garden, openings, plan |
| `furnish.json` | furniture placed in the 3D (optional) |
| `drawings/` | the architect's drawings; `drawings/import/` is the importer's draft (not committed) |
| `tools/dxf_import.py`, `tools/pdf_import.py` | drawing → draft `apartment.json` + `check.html` |
| `tools/build_all.py` | lock check, plan page, 3D, home page, private-word check → `site/` |
| `tools/build_plans.py`, `tools/plan_template.html` | the plan page |
| `tools/trial_report.py` | a trial sent from the 2D plan as an architect's report; puts its furniture in `furnish.json` with `--furnish --write` |
| `tools/plan_trial.js` | the plan page's part of the trial: Design or Your trial, Edit in 2D (`build_plans.trial_script`, which copies in the viewer's `fSym`) |
| `tools/build_3d.py`, `tools/viewer.html` | the 3D (three.js, served from `tools/vendor`); places a project words or sets up differently are marked `<@name>default</@name>` in the viewer, and a project can give its own text for them (`build_3d.viewer_html(overrides)`) |
| `tools/build_site.py`, `tools/index_template.html` | the home page |
| `tools/plan_lock.py`, `plan-lock.json`, `plan-lock-log.md` | the plan lock and its history |
| `tools/build_studio.py`, `tools/studio_template.html`, `tools/studio_driver.py`, `tools/studio/` | the studio page (`site/studio.html`): the importers and the builders run in the visitor's browser through Pyodide 0.29.5 (PyMuPDF is one of its packages, loaded only for a PDF); a DWG is turned into DXF first by LibreDWG compiled to WebAssembly (`tools/studio/libredwg/`, GPL-3, rebuilt only by `tools/studio/build_dwg2dxf.sh`; never edit those two files by hand). Built only for the sample (or with `APT_STUDIO=1`), so an apartment's own site leaves it out |
