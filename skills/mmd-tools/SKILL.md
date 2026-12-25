---
name: mmd-tools
license: Apache-2.0
description: Work with MikuMikuDance content in Blender through the MMD Tools and MMD Tools Append add-ons, using Python (headless or a live Blender bridge). Use for any task involving .pmx, .pmd, .vmd or .vpd files or an MMD model already in a .blend - importing and exporting, posing, facial morphs, dance motions and cameras, hair and skirt physics, cloth conversion, Rigify control rigs, turning VRM/FBX/game characters into PMX, materials, toon shading and rendering, and diagnosing broken physics, black faces, purple textures, floating feet or missing expressions.
---

# MMD Tools for Blender

MMD Tools (`bpy.ops.mmd_tools.*`) imports, edits and exports MikuMikuDance data. MMD Tools Append (`bpy.ops.mmd_tools_append.*`) adds Rigify integration, cloth physics, material and lighting presets, and a humanoid bone renamer. Both are GUI-first: many operators depend on selection, report `FINISHED` after doing nothing, or behave differently depending on what was "assembled" earlier. This skill tells you what each step needs and how to confirm it worked.

Behaviour described here was checked against MMD Tools 4.5.14 and Append 4.5.14 on Blender 4.4.3. Notes about Blender 5.x come from the source code and issue tracker and are marked as such.

## Start here

1. Find out what you have. Run `scripts/mmd_inspect.py` on the PMX or .blend. It reports bones, morphs, physics, missing textures, whether the arms are in A-pose, and problems that would hurt an export.
2. Use `scripts/mmdlib.py` for the work. It wraps the operators below with the selection, ordering and checks they need, and raises when an operator silently did nothing. Read it before writing raw `bpy.ops` calls.
3. Open the reference for the task from the table below.
4. Verify with evidence: `mmd.head_position()` for poses, `mmd.pmx_summary()` for exports, a rendered frame for anything visual. Look at the image.

```python
import sys; sys.path.insert(0, r"<this skill>/scripts")
import mmdlib as mmd

mmd.ensure_addons(append=True)
root = mmd.import_model(r"C:/models/miku/miku.pmx")
mmd.rotate("左腕", "Y", 35); mmd.rotate("右腕", "Y", -35)   # both arms down
mmd.set_morph("笑い", 1.0)
mmd.setup_preview(root, framing="bust")
mmd.render_still(r"C:/out/pose.png")
```

Command-line tools, for when no Blender session is running:

```bash
blender -b --factory-startup --python scripts/mmd_inspect.py -- model.pmx
blender -b --factory-startup --python scripts/mmd_render.py -- model.pmx --out shots --motion dance.vmd --physics --frames 1,300,900 --look mmd
blender -b scene.blend --python scripts/mmd_export.py -- --out build/model.pmx
```

`--factory-startup` keeps the user's preferences out of the run and still finds installed extensions. A .blend given on the command line is then loaded *before* the add-on is enabled, which kills its group, bone and material morphs; `mmd.ensure_addons()` repairs them, so call it first in every script. When driving a live session through a bridge such as blender-mcp, `exec` the same calls there, save before destructive steps, and do not clear the user's scene.

## Which reference to read

| Task | Read |
|---|---|
| Install, enable, headless runs, data model, API rules, Blender 5.x | [setup-and-data-model.md](references/setup-and-data-model.md) |
| PMX/PMD/VMD/VPD import and export options, round trips | [import-export.md](references/import-export.md) |
| Posing, bone names and axes, IK, motions, T-pose vs A-pose, camera, expressions | [posing-and-motion.md](references/posing-and-motion.md) |
| Creating or editing group, bone, material and UV morphs | [morphs.md](references/morphs.md) |
| Rigid bodies, baking, hair/skirt chains, cloth, breast pyramid | [physics.md](references/physics.md) |
| Making a PMX from another character, weights, display frames, swapping heads | [modeling-and-conversion.md](references/modeling-and-conversion.md) |
| Materials, toon, outlines, lighting, EEVEE/Cycles, presets | [rendering.md](references/rendering.md) |
| Rigify and Auto-Rig Pro | [rigify.md](references/rigify.md) |
| Something looks wrong | [troubleshooting.md](references/troubleshooting.md) |
| Exact operator arguments | [operators-mmd-tools.md](references/operators-mmd-tools.md), [operators-append.md](references/operators-append.md) |
| Exact property names | [properties.md](references/properties.md) |

The last three files are generated. If the installed add-on version differs, regenerate them with `scripts/dump_api.py`.

## The model in one minute

```
Miku                 EMPTY, mmd_type ROOT      <- select this for whole-model operators
├─ Miku_arm          ARMATURE                  bones named 腕.L, with mmd_bone.name_j = 左腕
│  └─ Miku_mesh      MESH                      one mesh, one slot per PMX material
├─ rigidbodies       EMPTY (hidden)            mmd_type RIGID_BODY children
├─ joints            EMPTY (hidden)            mmd_type JOINT children
├─ temporary         EMPTY                     exists only while physics is built
└─ .placeholder      MESH                      exists only after morphs are bound; holds the sliders
```

- The add-on's own properties are the truth for export: `root.mmd_root`, `pose_bone.mmd_bone`, `material.mmd_material`, `object.mmd_rigid`, `object.mmd_joint`. They update Blender's values, never the reverse. Changing a Principled BSDF colour does not change the PMX.
- The model faces -Y. Its left side is +X. Scale 0.08 on import and 12.5 on export are metric; use the same scale for model, motion and pose.
- Import creates raw data. "Assembly" makes it live: `morph_slider_setup(type="BIND")`, `build_rig()`, `sdef_bind()`, or `assemble_all()` for everything.

## Rules that prevent most failures

1. **Address bones and morphs by Japanese name.** Blender names vary (`腕.L`, `腕_L`, `arm_L`); `mmd_bone.name_j` does not. Digits and `ＩＫ` are usually full-width. `mmd.bone()` accepts either width.
2. **Never pose with guessed local axes.** Bone rolls differ between models. `mmd.rotate(name, axis, degrees)` takes model-space axes.
3. **Feet follow `左足ＩＫ` / `右足ＩＫ`, not leg rotation.** Move the IK bones and `センター`. Rotating `左足` does nothing visible until `set_ik("左足ＩＫ", False)`.
4. **Bind morphs before importing a VMD** if the model has group, bone, material or UV morphs. Otherwise those keys are dropped with only a log warning.
5. **After binding, set morphs on `.placeholder`.** The mesh shape keys are driven and ignore writes. `mmd.set_morph()` picks the right one.
6. **Give `import_vpd` `files` and `directory`.** With only `filepath` it returns `FINISHED` and changes nothing.
7. **`import_vmd` appends to the current action** unless `create_new_action=True`, and places frame 0 at the current frame.
8. **Physics is history.** Build at the first frame, set the cache range, bake, then render. Never jump to an unbaked frame. Turn physics off (`clean_rig`) while posing.
9. **Do not judge a model by the imported shading.** Its toon ramp follows the camera, not the light. `mmd.setup_look(root, "mmd")` renders it as MMD would; `"flat"`, `"toon"` and `"realistic"` are the other tested looks. Use the Standard view transform** for MMD colours. AgX and Filmic darken and desaturate them.
10. **Light the face from the front.** With a high sun the fringe shadows the whole face, which looks like a material bug.
11. **Convert materials last.** Conversion replaces the MMD shader and drops toon and sphere maps and material morphs. The bare `convert_materials` operator also makes hidden parts visible; use `mmd.convert_to_principled(root)`. Append's material adjusters, however, need it first.
12. **Avoid `remove_doubles` on import and `separate_by_materials` without a backup.** The maintainers recommend against both; they damage UVs, normals and topology.

## When Blender is the wrong tool

Say so rather than fight it. Blender's IK solver and Bullet version differ from MMD's, so motion and physics never match exactly. For an exact match, bake in MMD with [MMDBridge](https://github.com/rintrint/mmdbridge) and import the result with Blender's rigid-body world disabled. For a PMX meant for release, final physics tuning and state verification belong in PMX Editor.

## Respect the source material

MMD models, motions and stages normally ship with a readme that restricts redistribution, modification, commercial use or certain content. Read it when it is next to the file, and tell the user if the request appears to conflict with it. Do not upload or republish the assets.
