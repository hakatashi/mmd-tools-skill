# Setup, API rules and data model

## Versions

| Blender | MMD Tools | MMD Tools Append |
|---|---|---|
| 4.2 LTS to 5.2 | 4.x (`main`) | 4.x, manifest limits it to below 6.0 |
| 3.6 LTS | 2.10.x (`blender-v3`), unmaintained | 1.x / `blender-v3`, unmaintained |

Install both from Preferences > Get Extensions, or:

```bash
blender --command extension install mmd_tools --sync --enable
blender --command extension install mmd_tools_append --sync --enable
```

Installing changes the user's Blender setup, so ask first. Append needs MMD Tools and looks for it only in the `blender_org`, `user_default` and `vscode_development` repositories. Rigify ships with Blender but must be enabled. Remove the **Cats** add-on if it is present: it bundles an old MMD Tools and causes errors such as a missing `mmd_tools_local_rigid_parent`.

On enabling, Append refreshes its asset list from GitHub in the background. Turn off `asset_json_update_on_startup_enabled` in its preferences when that is unwanted. After many headless runs GitHub answers 403 (rate limit); that traceback in the log is harmless.

## Module names

The add-ons are extensions, so `import mmd_tools` fails. Use the full name, which depends on where it was installed:

```python
from bl_ext.blender_org.mmd_tools.core.model import FnModel, Model
```

`mmdlib.addon_module()` finds it, and `mmdlib.core("core.pmx")` imports a submodule. Prefer operators and property groups; use the internals for lookups (`FnModel.find_root_object`), the file parsers (`core.pmx.load(path)`, `core.vmd.File`, `core.vpd.File`), and `Model(root).morph_slider`. Internal names change between releases.

## Operators from Python

- **Selection is input.** Whole-model operators find the root by walking up from the active object. `export_pmx` additionally needs the active object to be *selected*, and exports every selected model.
- **Hidden objects cannot be selected.** Rigid bodies and joints are hidden after import. Set `root.mmd_root.show_rigid_bodies = True` first, or the next operator fails its `poll()`.
- **Errors**: a wrong context raises `RuntimeError: ...poll() failed`. A Python error inside import/export is reported as an ERROR and also raises `RuntimeError`, with the traceback in the message. Everything else, such as unknown bones, missing morphs and missing textures, only goes to the log.
- **`FINISHED` is not success.** Check the result: a new root exists, the action has F-curves, the file exists and parses.
- **Log level**: import/export operators set the *root* logger's level. Pass `log_level="WARNING"` to see dropped bones and morphs without thousands of INFO lines. On a Japanese Windows console set `sys.stdout.reconfigure(encoding="utf-8")` or names print as mojibake or crash.
- **Presets from preferences** are applied only when an operator is invoked from the UI. Script calls always use the defaults in the operator reference.

## Headless runs

- `blender -b --factory-startup scene.blend --python x.py` loads the file before the script can enable the add-ons. Drivers that read `mmd_root` properties are marked invalid and stay dead. `mmd.ensure_addons()` repairs them. In your own code, enable the add-on and then open the file with `wm.open_mainfile`.
- Works in background mode, all verified: import, export, morph binding, physics build and bake, cloth bake, Rigify generation, EEVEE and Workbench rendering.
- Pass `--python-exit-code 1` or a failing script still exits 0.
- Parallel Blender processes that share a profile race on the extension cache, and some report that MMD Tools is not installed. Give each process its own copy through the `BLENDER_USER_RESOURCES` environment variable.
- Rigify generation took about 15 s in background mode; the MMD Tools steps took 1-2 s for a 15k-vertex model.
- SDEF uses a scripted driver that calls a registered function. When you open a saved .blend that relies on it, start Blender with `--enable-autoexec`, or those parts fall back to an undeformed state. The add-on must be enabled too.

## Data model

| What | Where |
|---|---|
| Object role | `obj.mmd_type`: `ROOT`, `RIGID_BODY`, `JOINT`, `CAMERA`, `LIGHT`, `PLACEHOLDER`, `NONE`, ... Never set it by hand |
| Model name, comments, morph lists, display frames, visibility, IK factor | `root.mmd_root` |
| Japanese and English bone names, ID, append (inherit) transform, fixed and local axes, deform order | `pose_bone.mmd_bone` |
| IK on/off, keyable | `pose_bone.mmd_ik_toggle` on the IK control bone |
| Helper bones to ignore | `pose_bone.is_mmd_shadow_bone`, named `_dummy_*` and `_shadow_*` |
| Diffuse, ambient, specular, alpha, toon, sphere, edge | `material.mmd_material` |
| Shape, size, type, bone, collision | `obj.mmd_rigid`; mass, friction and damping stay in `obj.rigid_body` |
| Joint springs | `obj.mmd_joint`; limits stay in `obj.rigid_body_constraint` |

Reserved names that must survive editing: vertex groups `mmd_edge_scale` and `mmd_vertex_order`, shape keys `mmd_sdef_c`, `mmd_sdef_r0`, `mmd_sdef_r1`, and the armature modifier `mmd_armature`, which SDEF looks up by name.

Bone cross-references (append parent, display target, bone morphs) use `mmd_bone.bone_id`, not names. After adding or deleting bones run `fix_bone_order`. It assigns IDs, repairs parent-after-child ordering, and clears dangling references.

## Assembly states

| State | Turn on | Turn off | Effect |
|---|---|---|---|
| Append transforms | `apply_additional_transform` (import does it) | `clean_additional_transform` | Eyes, twist, D-bones follow their source |
| Morph sliders | `morph_slider_setup(type="BIND")` | `type="UNBIND"` | Group, bone, UV and material morphs work |
| Physics | `build_rig` | `clean_rig` | Rigid bodies drive bones |
| SDEF | `sdef_bind` | `sdef_unbind` | MMD-style smooth joints; slow |
| Property drivers | `root.mmd_root.use_property_driver = True` | `False` | Keyed IK toggles and mesh visibility take effect |
| All of it | `assemble_all` | `disassemble_all` | |

`assemble_all` also adds a driver on mesh `hide_viewport`/`hide_render`, so hiding a mesh by hand stops working until the driver is removed. Group, separate and join operators expect a **disassembled** model.

## Blender 5.x

From the source and issues, not tested here:

- The engine ID is `BLENDER_EEVEE` again (4.2-4.5: `BLENDER_EEVEE_NEXT`).
- `Action.fcurves` is gone. MMD Tools patches it back using only the first slot's channel bag, so scripts that ran with the add-on enabled may break without it. For your own code use the slot's channel bag.
- Bone selection and hiding moved to `PoseBone`. MMD Tools adds `PoseBone.select` on 4.x so one spelling works everywhere while it is enabled.
- `material.use_nodes` is always on, and a default Principled node exists.
- Black toon shading with NVIDIA drivers on the Vulkan backend is a Blender bug; switch Preferences > System > Display Graphics to OpenGL.
