# Import and export

Formats: import PMX, PMD, VMD, VPD. Export PMX, VMD, VPD. PMD export, PMM projects, `.x` accessories and `.fx` effects are not supported.

## Models

```python
root = mmd.import_model(path, scale=0.08)          # wrapper
bpy.ops.mmd_tools.import_model(filepath=path, scale=0.08, types={"MESH","ARMATURE","PHYSICS","DISPLAY","MORPHS"})
```

| Option | Guidance |
|---|---|
| `scale` 0.08 | 1 MMD unit = 8 cm, so a 158 cm character is about 1.6 m. Cloth, depth of field and physics presets assume this |
| `types` | Drop `PHYSICS` for stills or when animating with Rigify. `MORPHS` implies mesh and armature |
| `clean_model` True | Removes unused vertices and duplicate or degenerate faces. Set False if vertex indices must match the file |
| `remove_doubles` False | Keep False. It merges across materials and breaks UVs, normals and borders |
| `rename_bones` True | `左腕` becomes `腕.L`, which Blender's mirror tools need. The Japanese name stays in `mmd_bone.name_j` |
| `dictionary` | `"INTERNAL"` renames Blender bones to English. Leave it off if you will match bones by their Blender name later |
| `fix_ik_links`, `apply_bone_fixed_axis` | Off by default. Try `fix_ik_links` only for a model whose IK chain visibly breaks |
| `ik_loop_factor` 5 | Multiplies IK iterations in Blender only. Raise it with `change_mmd_ik_loop_factor` if knees lag |
| `import_adduv2_as_vertex_colors` | For models that store vertex colours in additional UV2 |

Import at the physics start frame. Rigid bodies created on another frame can jump to the world origin.

Missing textures are only warned about. A 1x1 placeholder image keeps the original path, so the material is pink or black. Many archives are extracted with mojibake folder names, which breaks the paths. Re-extract with cp932 (Shift-JIS) names rather than renaming textures.

### PMX export

```python
summary = mmd.export_model("build/model.pmx", root)   # exports, re-reads, returns counts
```

| Option | Guidance |
|---|---|
| `scale` 12.5 | Inverse of the import scale |
| `copy_textures_mode` | `SKIP_EXISTING` (default), `OVERWRITE`, `NONE`. Packed images are written out too |
| `auto_texture_rel_path_depth` 1 | How many parent folders to keep for new textures. Applies only while `mmd_material.texture_rel_path` is empty |
| `normal_handling` | `PRESERVE_ALL_NORMALS` keeps the look and splits vertices at hard edges. `SMOOTH_ALL_NORMALS` gives the lowest vertex count and loses sharp edges. Compare vertex counts after export |
| `sort_materials` False | Heuristic. Setting material order yourself is more reliable for transparency |
| `sort_vertices` `"NONE"` | Use `"CUSTOM"` to restore the imported order, for MME effects that depend on it |
| `ik_angle_limits` | `EXPORT_ALL`; `OVERRIDE_CONTROLLED` lets `mmd_ik_limit_override` constraints decide per bone; `IGNORE_ALL` |
| `visible_meshes_only` | Exports only what is visible. Meshes excluded from the view layer are always skipped |
| `disable_specular` | Turns sphere maps off in the file; some MME shaders need it |

What export does to the scene model:

- **Modifiers are baked in.** The evaluated mesh is written, with quads triangulated. A modifier that changes the vertex count, such as Subdivision, breaks morph export with only a "vertex count mismatch" warning.
- **Pose**: if physics is not built, export uses the rest pose and the Basis shape. If it is built, the *current pose and expression* become the base mesh. `mmd.export_model` refuses that; clean the physics first.
- **Root transform is applied.** A moved or rotated root moves the exported model.
- Vertices keep at most 4 bone weights, normalised. A vertex with none is attached to bone 0.
- Newly added shape keys are exported as "Other" vertex morphs even when missing from the morph list, but they appear in MMD only if listed in a display frame.
- Bone order is fixed by default (`fix_bone_order`).

A round trip of the sample models (import, export, re-parse) preserved vertices, faces, bones and their order, morphs, bodies and joints exactly, including after separating by material.

## Motions (VMD)

```python
mmd.import_motion("dance.vmd", root, start=1, margin=30)
bpy.ops.mmd_tools.import_vmd(filepath=path, scale=0.08, margin=30, create_new_action=True)
```

The target decides what is imported:

| Selected | Receives |
|---|---|
| Root | Bones and morphs, IK toggles, visibility |
| Armature | Bones only |
| Mesh or `.placeholder` | Morphs only |
| Camera | Camera animation; the camera is converted to an MMD camera |
| Light | Light animation |

- **Start frame**: frame 0 lands on the current frame. `margin` inserts lead-in frames, but is ignored unless the current frame is 0 or 1.
- **Existing animation**: with the default `create_new_action=False`, keys merge into the current action. That is how to layer a separate lip-sync VMD over a dance. For a clean start pass `True`, which also resets the pose.
- `bone_mapper="PMX"` matches Japanese names and is right for MMD models. Use `"RENAMED_BONES"` or `"BLENDER"` for rigs without `name_j`.
- Bones and morphs that the model lacks are skipped. Look for `not found bone` and `not found shape key` at log level WARNING. "model has this morph but needs assembly" means bind the morphs and import again.
- `use_pose_mode=True` treats the current pose as the rest pose, to fit an A-pose motion on a T-pose model or the reverse.
- `update_scene_settings=True` sets 30 fps and extends the frame range over every action in use.
- Rotation curves differ slightly between keys because Blender interpolates quaternions linearly and MMD uses slerp.

### VMD export

- The *active* object decides the content, as in the table above. For cameras make the camera or its MMD root active and selected.
- Only F-curves on the active action are read. Constraints, drivers, NLA strips, live physics and Rigify controls are not. Bake them first (see `physics_to_keyframes` and [rigify.md](rigify.md)).
- `use_frame_range=True` trims to the scene range and makes its first frame VMD frame 0.
- One interpolation curve is stored per rotation, so different handles on W/X/Y/Z are lost. `preserve_curves=True` adds keys to keep the shape.
- VMD stores bone and morph names in 15 cp932 bytes (about 7 kanji) and truncates longer ones. `mmd.validate()` flags them.

## Poses (VPD)

```python
mmd.import_pose("pose.vpd", root)
bpy.ops.mmd_tools.import_vpd(files=[{"name": "pose.vpd"}], directory="C:/poses")   # filepath alone does nothing
bpy.ops.mmd_tools.export_vpd(filepath=out, pose_type="CURRENT")
```

Import keys only the bones in the file at the current frame and adds a pose marker named after the file. Earlier rotations on other bones stay, so call `mmd.reset_pose()` first when switching poses. `pose_type="ALL"` writes one VPD per pose marker of the action, using the marker names as file names. `CURRENT` includes bones and non-zero morphs.

## To other formats

- **FBX, glTF, USD**: run `convert_materials()` first, or textures are lost, because exporters do not understand the MMD shader group. Bake physics and IK to keys. Export shape keys without applying modifiers. For targets that reject non-ASCII names, translate the names (see [modeling-and-conversion.md](modeling-and-conversion.md)).
- **Alembic** keeps the exact deformation, including cloth.
