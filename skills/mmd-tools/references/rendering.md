# Materials, lighting and rendering

## Pick a look first

| Look | Materials | Engine and view |
|---|---|---|
| Faithful MMD | Keep the imported MMD shader | EEVEE, Standard, front light |
| Flat preview, very fast | Keep | Workbench |
| Modern toon | Append `MATERIAL_TOON_SHADER`, or your own ramp shader | EEVEE, Standard |
| Semi-realistic, figure | `convert_materials`, then Append presets | EEVEE with ray tracing, or Cycles; AgX is acceptable |

`mmd.setup_preview(root, framing="full|bust|face")` gives a neutral starting point: 85 mm camera, low front sun, soft world, Standard.

## The imported material

Each material has a `mmd_shader` group fed by `mmd_base_tex`, `mmd_toon_tex` and `mmd_sphere_tex`. Edit `mat.mmd_material`, not the group inputs, so export stays in step. Toon and sphere maps can be switched per model with `root.mmd_root.use_toon_texture` and `use_sphere_texture`, or faded with `mesh.mmd_tools_append_global_toon_sphere.toon_fac` and `.sphere_fac`.

Mix with Blender shading without losing MMD features by plugging the group's **Color** output into your own shader, instead of converting. Morphs and export keep working.

## Colour

MMD textures are painted for plain sRGB. Set `scene.view_settings.view_transform = "Standard"`. AgX and Filmic make skin grey and hair dull. Append's `setup_render_engine_for_eevee` selects AgX High Contrast; `setup_render_engine_for_toon_eevee` selects Standard.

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

Set the property, as the panel does. `tune_material(material=...)` changes the nodes but not the property, and the copy operator reads the property, so after `tune_material` it copies `MATERIAL_RESET`. The object must be active, since the update acts on the active material. Eyes and transparent parts rarely suit the preset used for skin; set those slots separately.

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
mmd.select(*mmd.meshes(root)); bpy.ops.mmd_tools.convert_materials(use_principled=True, clean_nodes=True, subsurface=0.001)
```

- Keeps the base texture and alpha. Removes toon and sphere maps and disables material morphs.
- `clean_nodes=False` keeps the old nodes unconnected, so you can go back.
- `convert_bsdf_materials` restores an MMD shader from the base texture, but not the removed toon and sphere nodes. Reassign them, or reload the file.
- Converted materials have IOR 1.0, which means no specular reflection. Set IOR to about 1.45 where you want highlights.

## Transparency and hidden face parts

Many models stack invisible meshes on the face (blush, tears, anger marks) with alpha 0 until a morph shows them. Overlapping coplanar faces cause dark or dirty faces, above all in Cycles.

1. Check that the alpha 0 materials really are transparent after conversion.
2. Assign them to a separate object on a copy, and hide it from render. If `assemble_all` was used, remove the `hide_render` driver first.
3. For EEVEE flicker on hair tips and lashes, set the material's `surface_render_method` to `BLENDED` instead of dithered, one material at a time. Fix the slot order if parts vanish.
4. In Cycles, raise `scene.cycles.transparent_max_bounces` when stacked alpha hair turns black.

## Engines

| | Samples | Notes |
|---|---|---|
| Workbench | n/a | `setup_render_engine_for_workbench`. It sets colour to texture, so **untextured materials are white**. Use `scene.display.shading.color_type = "MATERIAL"` for those models |
| EEVEE toon | 8-16 | Ray tracing off |
| EEVEE realistic | 32-64 | Ray tracing for contact shadows and reflections |
| Cycles | 64-256 with denoising | Stills and short clips |

The first EEVEE frame compiles shaders and can take tens of seconds on a model with many materials; later frames are fast. Time the second frame when estimating.

`check_eevee_rendering_performance` reports costly settings. Community benchmarks single out high sample counts and Cryptomatte passes, which more than doubled render time.

## Before a long render

- Physics and cloth baked, with the cache covering the full range.
- `fps = 30`. For 60 fps output use `render.fps = 60` with time remapping `frame_map_old = 100`, `frame_map_new = 200`, and test physics: remapping has broken simulations, so bake to keys first.
- Camera from the VMD set as `scene.camera`; clip end beyond the stage.
- Enable `render.use_lock_interface`; dependency updates during a render can crash or freeze animated drivers.
- Render a PNG sequence, then encode. Test a few frames across the whole song first, including fast spins.
