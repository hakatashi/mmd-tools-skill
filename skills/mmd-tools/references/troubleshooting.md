# Troubleshooting

Find the symptom, check the cause, apply the fix. Reproduce the check after fixing.

## Operators

| Symptom | Cause and fix |
|---|---|
| `poll() failed, context is incorrect` | Nothing, or the wrong thing, is selected, or the mode is wrong. `mmd.select(root)`. Rigid bodies must be shown before they can be selected |
| `import_vpd` returns `FINISHED`, no pose | Only `filepath` was given. Use `files` and `directory`, or `mmd.import_pose` |
| Import raises with a traceback about signatures or versions | Not a PMX/PMD, a renamed or truncated file, or a motion opened as a model |
| `No module named 'mmd_tools'` | Extensions live under `bl_ext.<repo>.mmd_tools`. Use `mmdlib.addon_module()` |
| Append says MMD Tools is not installed | MMD Tools is in a repository Append does not look in, or failed to load. Enable MMD Tools first and read its error |
| `select_rigid_body_mesh` raises `AttributeError` | Bug in Append 4.5.14. Use `mmd_tools.rigid_body_select(properties={"collision_group_number", "shape"})` |
| "Subdivision Levels" of a cloth has no effect | Append calls a pre-4.0 API. Use `mmd.set_cloth_subdivision` |
| `mmd_tools_local_rigid_parent` errors, duplicate panels | The Cats add-on or a second MMD Tools is installed. Remove it and restart Blender |
| Group, bone and material morphs dead after opening a .blend with `--factory-startup` | The file was loaded before MMD Tools was enabled, so drivers on its properties were marked invalid. `mmd.ensure_addons()` repairs them; by hand, `mmd.repair_drivers()` |
| `FileNotFoundError ... assets.json`, or `ContentCache.__del__ ... 'path'` in the log | Harmless noise from Append's asset search in background runs |
| "Not installed" only in some of several parallel runs | Processes race on the shared extension cache. Use a separate `BLENDER_USER_RESOURCES` per process |
| Humanoid detection finds nothing | The rig has no finger bones, or does not face -Y. Fill the slots by hand |
| `copy_tune_material_settings` resets materials | The preset was applied with `tune_material`. Set `mmd_tools_append_material.thumbnails` instead |
| `opencc` import error when enabling | Blender did not unpack the bundled wheel. Reinstall the extension through Get Extensions rather than by copying files |

## Motion

| Symptom | Cause and fix |
|---|---|
| Nothing moves | The mesh was selected instead of the root, or no bone name matched. Import with `log_level="WARNING"` and read `not found bone` |
| Face does not move | Morphs not bound before import, or the model's morphs have other names. Bind, then import again on the root |
| Arms too high, too low, or through the body | Rest pose mismatch. Compare `left_arm_drop_degrees`; use `use_pose_mode` |
| Two motions mixed together | `create_new_action=False` merged them |
| Starts late or in the middle | Import happens at the current frame. Pass `start=1` |
| Feet slide or float, knees shake | Scale mismatch between model and motion; `use_property_driver` off, so IK toggles are ignored; or solver differences. Try `change_mmd_ik_loop_factor(mmd_ik_loop_factor=10)`. For an exact result, bake in MMD with MMDBridge |
| Knees bend backwards | The knee has no angle limit or is perfectly straight at rest. Move it slightly forward, or add `mmd_ik_limit_override` |
| Character much too big or small a step | Import the motion with the model's scale |
| Eyes do not follow, twist does nothing | `apply_additional_transform` was cleaned. Run it again |
| Camera view did not change | Set `scene.camera` to the imported camera |
| Exported VMD is empty | Wrong active object, animation in the NLA, or the motion comes from constraints or physics. Bake to keys |

## Physics

| Symptom | Cause and fix |
|---|---|
| Hair and skirt stay still or stay behind | Physics not built, the world disabled, or a frame jump. Build, bake, and play from the start |
| Parts explode or stretch when jumping frames | No bake. Physics exists only for frames simulated in order |
| Explodes at the start | No lead-in. Import with `margin=30`, and build at the first frame |
| Fine until frame 250, then frozen | Cache end. Set `point_cache.frame_end` and bake again |
| Changes have no effect | Stale cache. Free the bake, clean, rebuild, bake |
| Hand or raised thigh pokes through the skirt | Hands resting on the skirt: rebuild with `non_collision_distance_scale=5`, which fixed it in a test where more substeps did not. A thigh raised sharply went through with either setting; fix it in the pose, or use [cloth](physics.md) |
| Skirt pushed outward or shaking | Bodies that should ignore each other collide. Raise `non_collision_distance_scale` to 5-10 |
| Joints drift apart | Raise substeps and iterations; place joints between their bodies |
| Everything falls to the floor | Joints lost, or no path to a bone-driven body. Check with `mmd.validate`; after appending from another file, run `rigid_body_world_update` |
| New bodies sit at the world origin | They were added away from the first frame |
| Two characters repel each other | Give each model its own collision collection |
| Limbs pass through the body | Expected. Bone-driven bodies follow the animation and never push it. Fix the pose |
| Cloth floats above the body | Collision outer thickness too large. Use 0.001 |
| Skirt stopped deforming after cloth conversion | Loose bodies converted in `SURFACE_DEFORM` mode. Undo and see [physics.md](physics.md) |
| Bones do not respond to posing | They are under physics. `clean_rig` while posing |
| Baked keys differ from the simulation | Hair IK and connected bones override them. Use `mmd.physics_to_keyframes` |
| Crash while playing | Rigid bodies are the most crash-prone part. Save before building, avoid undo across a build, reduce helper constraints, or bake in the background |

## Appearance

| Symptom | Cause and fix |
|---|---|
| Face is dark or half black | Fringe shadow. Move the light to the front. See [rendering.md](rendering.md) |
| Face is dirty or creepy in Cycles | Stacked hidden face meshes. Hide those materials' faces |
| Purple or pink | Missing texture. `validate_textures` lists them. Fix the paths, or `bpy.ops.file.find_missing_files(directory=...)` |
| Purple only in the shading, base texture fine | Missing toon image. Assign a shared toon, or `use_toon_texture = False` |
| All black in the viewport | Zero lights, or a GPU backend bug. Switch Vulkan to OpenGL in the preferences on Blender 4.5+ |
| Washed out or grey | AgX or Filmic. Use Standard |
| Everything white in Workbench | Texture colour mode on untextured materials |
| Seams, facets or stripes on limbs | Damaged custom normals, or a very old add-on version. Re-import with the current one and without `remove_doubles` |
| Elbows and shoulders pinch | SDEF not bound (`sdef_bind`), or the model relies on helper bones |
| Mesh collapsed or exploded on import in Blender 5.0 | SDEF helper keys were loaded at value 1 in older releases. Update MMD Tools, or set `mmd_sdef_*` values to 0 |
| Hidden parts reappear (cat ears, tail, shoes, blush) | `convert_materials` lost the material alpha. Use `mmd.convert_to_principled`. Or the visibility driver from `assemble_all` |
| Legs or arms change colour at the knee or elbow, wherever the light is | The imported toon ramp follows the camera. `mmd.set_mmd_shading()` |
| Toon preset burns out, or shows no shadows | Its base is the shadow colour, and ambient light must stay below 0.1. `mmd.setup_look(root, "toon")` |
| Skin wrinkled, cloth stained, face with blue or green patches | Append preset too strong for the model. See the values in [rendering.md](rendering.md) |
| Costume morph works in EEVEE but not in Workbench | Workbench ignores material nodes. See Engines in [rendering.md](rendering.md) |
| Glow (AutoLuminous) missing | MME effects are not imported. Such materials use shininess above 100; add emission and compositor glare |

## Export

| Symptom | Cause and fix |
|---|---|
| `[Skipped] The armature object ... can't be found` | The armature is not a direct child of the root |
| Model exported in a pose | Physics was built. Clean it and export again |
| Vertex count grew a lot | Split normals are preserved. Clear custom normals, or use `SMOOTH_ALL_NORMALS` |
| Morphs lost, "vertex count mismatch" | A modifier changes topology. Apply it before making shape keys |
| Morphs or bones not listed in MMD | Not in a display frame |
| Names garbled or motion does not fit in MMD | Not cp932, or over 15 bytes. `mmd.validate` |
| Parts vanish in MMD behind transparent ones | Material order. Put transparent materials last |
| Textures missing for other people | Absolute or cp932-incompatible paths. Check `pmx_summary()["missing_textures"]` in a fresh folder |
| Bone inherits from the wrong bone after deleting bones | Old release bug with stale IDs. `clean_invalid_bone_id_references`, `fix_bone_order` |

## Reporting upstream

If it still fails on current versions, reproduce it with a clean profile (`--factory-startup` plus only the two add-ons) and a freely available model. Issues: [MMD Tools](https://github.com/MMD-Blender/blender_mmd_tools/issues), [MMD Tools Append](https://github.com/MMD-Blender/blender_mmd_tools_append/issues). Let the user decide whether to post.
