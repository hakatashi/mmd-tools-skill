# Materials, lighting and rendering

## Pick a look first

`mmd.setup_look(root, look, framing="full|bust|face")` sets camera, light, world, materials and engine. `mmd_render.py --look <look>` does the same from the command line. All four were checked on a 46-material character with a baked dance.

| Look | `look=` | What it does | Time for the first / next frame |
|---|---|---|---|
| Faithful MMD | `"mmd"` | `set_mmd_shading()` and outlines, EEVEE, Standard | 30 s / 2 s |
| Flat preview | `"flat"` | Workbench with textures | 8 s / 1-5 s |
| Modern toon | `"toon"` | `apply_toon()`, light-driven ramp, almost no ambient, EEVEE | 60-120 s / 1 s |
| Semi-realistic | `"realistic"` | `convert_to_principled()`, soft key and rim light, Cycles, Standard | 14 s / 10 s |

Times are for 1080x1620 on an RTX 5070. `"flat"` and `"toon"` need Append. `"realistic"` removes the MMD shader, so save first. `setup_look` applies materials every time: call it once, then `frame_camera(root)` on each new frame of a moving character.

`mmd.setup_preview(root)` alone gives the neutral stage (85 mm camera, low front sun, Standard) and leaves materials as imported.

## The imported material

Each material has a `mmd_shader` group fed by `mmd_base_tex`, `mmd_toon_tex` and `mmd_sphere_tex`. Edit `mat.mmd_material`, not the group inputs, so export stays in step. Toon and sphere maps can be switched per model with `root.mmd_root.use_toon_texture` and `use_sphere_texture`, or faded with `mesh.mmd_tools_append_global_toon_sphere.toon_fac` and `.sphere_fac`.

**It does not shade like MMD as imported.** Two differences are easy to mistake for model faults:

- The toon ramp follows the *camera*: it is looked up by how far the normal points up in the view. Surfaces that face slightly down, such as calves and forearms, take the shade colour however the light is placed. On skin with a pink ramp the leg turns pink below the knee with a visible border.
- A diffuse shader adds Blender's own shading and cast shadows, which make the face grey.

`mmd.set_mmd_shading(light=None, unlit=True)` fixes both by editing the two node groups that all MMD materials share. The ramp follows the light (MMD's default direction, or a sun you pass), and `unlit=True` shows the resulting colour directly, as MMD does without self-shadow. `unlit=False` keeps Blender's lights and shadows. `reset_mmd_shading()` restores the original. Export is unaffected. With `unlit=True` lamps change nothing, so use `unlit=False` in a lit stage.

Mix with Blender shading without losing MMD features by plugging the group's **Color** output into your own shader, instead of converting. Morphs and export keep working.

## Colour

MMD textures are painted for plain sRGB. Set `scene.view_settings.view_transform = "Standard"`. AgX and Filmic make skin grey and hair dull, on Principled materials too. Append's `setup_render_engine_for_eevee` selects AgX High Contrast; `setup_render_engine_for_toon_eevee` selects Standard.

## Lighting faces

MMD hair casts hard shadows and the face geometry is not made for them. In tests, a sun 45 degrees up left the whole face dark, and this was the largest single quality difference. In order of preference:

1. Lower the key light to 10-25 degrees above eye level, 10-30 degrees to the side.
2. Raise the world strength to 0.3-0.5 with a near-white colour.
3. Turn shadows off for the key light (`light.use_shadow = False`) and accept a flatter image.
4. Keep hair shadows off the face only: separate the hair into its own object on a copy, then use light linking's blocker collection, or `hair.visible_shadow = False`.

Add a rim light behind the model for separation. It suits hair and does not touch the face.

Append rigs: `tune_lighting(lighting=...)` adds lights to the active collection, replacing its previous rig. IDs: `LIGHTING_LEFT_ACCENT`, `LIGHTING_DOUBLE_SIDE_ACCENT`, `LIGHTING_GOD_RAY`, `LIGHTING_BACKLIGHT`, `LIGHTING_SHADOWLESS`, `LIGHTING_LIGHT_PROBE_GRID`, `LIGHTING_RESET`. They are tuned for AgX. With Standard, `LIGHTING_SHADOWLESS` clipped skin to white in tests, so scale the light energy down. `freeze_lighting` detaches a rig so that the next preset does not delete it.

## Outlines

`edge_preview_setup(action="CREATE")` builds inverted-hull outlines from each material's edge settings, with a Solidify modifier and `mmd_edge.*` materials. It renders in EEVEE and Cycles. Remove it with `action="CLEAN"` before exporting, separating or converting materials. For thickness, change `mmd_material.edge_weight` and rebuild, or the modifier's `thickness`.

## Append materials

```python
mmd.select(mesh); mesh.active_material_index = i
mesh.active_material.mmd_tools_append_material.thumbnails = "MATERIAL_TOON_SHADER"   # applies the preset
bpy.ops.mmd_tools_append.copy_tune_material_settings(to_active=True)                  # copy it to every slot
```

`mmd.apply_preset(material, "MATERIAL_...", Strength=0.1)` does this for one material and sets inputs of the preset's node group.

Set the property, as the panel does. `tune_material(material=...)` changes the nodes but not the property, and the copy operator reads the property, so after `tune_material` it copies `MATERIAL_RESET`. The object must be active, since the update acts on the active material. Eyes and transparent parts rarely suit the preset used for skin; set those slots separately.

**The defaults are often far too strong for a full character.** At full size, `MATERIAL_SKIN_BUMP` gave wrinkled skin and `MATERIAL_FABRIC_COTTON` a stained shirt. Values that worked, after `convert_to_principled`:

```python
m = mmd.materials(root)                      # {"制服シャツ": material, ...}; names differ per model
mmd.apply_preset(m["制服シャツ"], "MATERIAL_FABRIC_COTTON", Scale=60.0, Strength=0.1, Impurity=0.0, Fibers=0.0, Fuzziness=0.0)
mmd.apply_preset(m["スカート"], "MATERIAL_FABRIC_WAVE", Strength=0.08)
mmd.apply_preset(m["靴"], "MATERIAL_FABRIC_LEATHER", Strength=0.05)
mmd.apply_preset(m["髪"], "MATERIAL_HAIR_MATTE")
```

- Plain converted skin looked better than the skin preset. `MATERIAL_SKIN_BUMP` sets subsurface weight 1 with a scale of 5 cm. In Cycles, colours from behind the thin face shell leaked through as green skin and blue stains around the mouth. If you use it, lower `Subsurface Scale` on the `principled_bsdf` node a lot, and look at the face.
- `MATERIAL_FABRIC_KNIT` replaces the texture's look with visible stitches.
- `MATERIAL_TOON_SHADER` treats the texture as the *shadow* colour and lightens lit areas by about 1.3, so skin and white cloth burn out whatever the light energy. Shadows appear only where the light is below 0.1, and a normal world alone exceeds that, so there are none. `mmd.apply_toon(root)` darkens the input to compensate; combine it with `setup_preview(ambient=0.05)`, or use `setup_look(root, "toon")`.

| Part | Presets |
|---|---|
| Eyes | `MATERIAL_EYE_WHITE`, `MATERIAL_EYE_IRIS`, `MATERIAL_EYE_HIGHLIGHT`, `MATERIAL_EYE_LASH` |
| Skin, mouth | `MATERIAL_SKIN_BUMP`, `MATERIAL_SKIN_MUCOSA` |
| Hair | `MATERIAL_HAIR_MATTE` |
| Fabric | `MATERIAL_FABRIC_COTTON`, `_SILK`, `_BUMP`, `_WAVE`, `_KNIT`, `_LEATHER` |
| Hard surfaces | `MATERIAL_PLASTIC_GLOSS`, `_MATTE`, `_EMISSION`, `_BUMP`, `MATERIAL_METAL_NOBLE`, `MATERIAL_METAL_BASE`, `MATERIAL_STONE_GEM` |
| Style | `MATERIAL_FIGURE`, `MATERIAL_TOON_SHADER`, `MATERIAL_ARTISTIC_WATERCOLOR` |
| Other | `MATERIAL_LIQUID_WATER`, `MATERIAL_LIQUID_CLOUDY`, `MATERIAL_TRANSPARENT`, `MATERIAL_RESET` |

Presets take over the output socket and keep the original nodes, so `MATERIAL_RESET` restores the previous look.

**Adjusters** (`Wet Adjuster`, `Glitter Adjuster`, `Emission Adjuster`) attach to a Principled BSDF and raise `AttributeError` on a material that still uses the MMD shader. Run `convert_materials` or a Principled-based preset first. The wet adjuster reads a vertex colour: a red channel of 1 is dry, 0 is wet.

**Geometry presets**: `tune_geometry_nodes(geometry_nodes="GEOMETRY_SEQUINS" | "GEOMETRY_DROPLETS")`. The object needs an *active* Geometry Nodes modifier with a node group first.

## Converting to Principled

```python
hidden = mmd.convert_to_principled(root)     # returns the materials that are invisible now
```

This wraps `convert_materials(use_principled=True, clean_nodes=True)` and repairs two things:

- **Hidden parts reappear with the bare operator.** Where the texture has an alpha channel, the operator links it over the material's own alpha. Alternative ears, tails, shoes and blush with alpha 0 all become visible. The wrapper multiplies the two, using the material morphs' current state.
- The operator leaves IOR at 1.0, which means no specular reflection. The wrapper sets 1.45.

Set costume morphs *before* converting: conversion removes toon and sphere maps and ends material morphs. `clean_nodes=False` keeps the old nodes unconnected, so you can go back. `convert_bsdf_materials` restores an MMD shader from the base texture, but not the removed toon and sphere nodes. Reassign them, or reload the file.

## Transparency and hidden face parts

Many models stack invisible meshes on the face (blush, tears, anger marks) with alpha 0 until a morph shows them. Overlapping coplanar faces cause dark or dirty faces, above all in Cycles.

1. Convert with `mmd.convert_to_principled`, and check that nothing in its returned list is visible.
2. Assign them to a separate object on a copy, and hide it from render. If `assemble_all` was used, remove the `hide_render` driver first.
3. For EEVEE flicker on hair tips and lashes, set the material's `surface_render_method` to `BLENDED` instead of dithered, one material at a time. Fix the slot order if parts vanish.
4. In Cycles, raise `scene.cycles.transparent_max_bounces` when stacked alpha hair turns black.

## Engines

| | Samples | Notes |
|---|---|---|
| Workbench | n/a | `setup_render_engine_for_workbench`. It sets colour to texture, so **untextured materials are white**. Use `scene.display.shading.color_type = "MATERIAL"` for those models. It ignores nodes, so material morphs do nothing: copy `mmd.material_alpha(root)` into each `diffuse_color[3]`, as `setup_look` does |
| EEVEE toon | 8-16 | Ray tracing off |
| EEVEE realistic | 32-64 | Ray tracing for contact shadows and reflections |
| Cycles | 64-256 with denoising | `mmd.use_cycles(samples)`. With `--factory-startup` no GPU is configured and Cycles silently uses the CPU; the helper selects one |

The first EEVEE frame compiles every material: 10 s with imported materials, one to two minutes with Append presets on 46 materials, and again after each node change. Later frames take about a second. For a few stills with Principled materials, Cycles on a GPU was faster overall (about 3 s per image at 500x750). Time the second frame when estimating an animation.

`check_eevee_rendering_performance` reports costly settings. Community benchmarks single out high sample counts and Cryptomatte passes, which more than doubled render time.

## Before a long render

- Physics and cloth baked, with the cache covering the full range.
- `fps = 30`. For 60 fps output use `render.fps = 60` with time remapping `frame_map_old = 100`, `frame_map_new = 200`, and test physics: remapping has broken simulations, so bake to keys first.
- Camera from the VMD set as `scene.camera`; clip end beyond the stage.
- Enable `render.use_lock_interface`; dependency updates during a render can crash or freeze animated drivers.
- Render a PNG sequence, then encode. Test a few frames across the whole song first, including fast spins.
