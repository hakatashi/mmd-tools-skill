# Building and converting models

## Convert a character (VRM, FBX, game rig) to PMX

Work on a copy. Order matters: names before IK, pose before physics.

1. **Prepare.** Real-world scale (about 1.6 m), feet at Z = 0, facing -Y, transforms applied, no object-level animation. Remove control rigs; `rigify_derigger` strips Rigify and many other rigs down to deform bones.
2. **Name and convert the skeleton** with Append's humanoid tools:

```python
mmd.select(armature)
bpy.ops.mmd_tools_append.humanoid_initialize()
bpy.ops.mmd_tools_append.humanoid_detect()                 # guesses from position and names; needs facing -Y
s = armature.mmd_tools_append_humanoid_settings            # check and correct the guesses
for frame in s.frames:
    for item in frame.items:
        print(frame.name, item.name, [slot.bone_name for slot in item.slots])
bpy.ops.mmd_tools_append.humanoid_rename(convert_armature=True, use_leg_ik=True, add_eye=True)
```

   This renames bones, adds センター and 全ての親, adds leg IK, moves T-pose arms toward an A-pose, and runs `convert_to_mmd_model`. Detection starts from the hands: a rig **without finger bones** returns `FINISHED` with every slot empty, so fill `slot.bone_name` yourself. If only some slots are empty, raise `threshold` or set `finger_count`. Extra spine bones that match no slot keep their old names.

3. **Check the arms.** Aim for 30-45 degrees down (`left_arm_drop_degrees`). Adjust with `mmd.rotate` and `mmd.apply_pose_as_rest`.
4. **Fill `name_j`.** Conversion leaves it empty on extra bones. Export falls back to the Blender name, but MMD Tools' own `validate_bones` then reports a duplicate `''`:

```python
for pb in arm.pose.bones:
    if not pb.is_mmd_shadow_bone and not pb.mmd_bone.name_j:
        pb.mmd_bone.name_j = pb.name
```

5. **Materials**: each needs its texture and sensible `mmd_material` values. See "Materials for MMD" below.
6. **Expressions**: rename or build the standard morphs (あいうえお, まばたき, 笑い, brows). VRM `A I U E O Blink` map directly.
7. **Weights**: at most 4 bones per vertex, normalised. **Display frames**, **bone order**, **physics**: below.
8. `mmd.validate(root)`, `mmd.export_model(...)`, then test with a stock dance VMD, looking at feet, shoulders and elbows.

`convert_to_mmd_model` alone does not rename bones or add IK. It creates the root, converts materials, and registers shape keys as morphs.

### Start from nothing

`mmd_tools_append.add_mmd_humanoid_rig(name_j=..., use_leg_ik=True, add_arm_twist=True, add_eye=True)` builds a named 1.5 m humanoid with IK. Move its bones to fit the mesh in edit mode, parent the mesh with automatic weights, then attach it. `create_mmd_model_root_object` makes only a root and 全ての親, suitable for props and stages.

### Attaching meshes

**`attach_meshes` takes every visible mesh in the scene**, including floors, and even re-parents *other MMD models* under this one. Hide everything else first, or attach by hand:

```python
mesh.parent = arm
m = mesh.modifiers.new("mmd_armature", "ARMATURE"); m.object = arm
```

## Leg IK by hand

MMD needs 左足ＩＫ at the ankle and 左つま先ＩＫ at the toe, both outside the leg chain. 左足ＩＫ controls ひざ and 足 (chain length 2); 左つま先ＩＫ, a child of 左足ＩＫ, controls 足首 (length 1). Limit the knee to bend one way with a `LIMIT_ROTATION` named `mmd_ik_limit_override` in local space. The easiest way to get this right is to generate the Append humanoid and copy its setup.

## Bones for MMD

- **Order**: a parent must come before its child, and an append parent before its follower, within the same `transform_order`. `fix_bone_order` handles both.
- **Append (inherit) transforms**: set `mmd_bone.additional_transform_bone`, `has_additional_rotation`, `additional_transform_influence`, then `apply_additional_transform`.
- **D-bones** (足D, ひざD, 足首D): copies of the leg that inherit its rotation, with `transform_order` 1. Weight the mesh to them, and FK leg edits work on top of IK.
- **Twist bones** (腕捩, 手捩): `enabled_fixed_axis` along the arm. Spread the weight in steps between 腕 and ひじ.
- **Hidden or locked** bones export as hidden, and as not movable or rotatable. Lock location on everything except センター, グルーブ, 全ての親 and IK bones.
- `recalculate_bone_roll` sets MMD-style arm and finger axes. It breaks existing animation.

## Weights

- MMD supports BDEF1, BDEF2, BDEF4 and SDEF, so at most 4 influences.
- `mmd_edge_scale` and `mmd_vertex_order` are vertex groups too, and Limit Total and Normalize All count them. Use the deform-only filter:

```python
bpy.ops.object.vertex_group_limit_total(group_select_mode="BONE_DEFORM", limit=4)
bpy.ops.object.vertex_group_normalize_all(group_select_mode="BONE_DEFORM", lock_active=False)
```

- SDEF centres are stored in shape keys and are not updated when you move bones or reshape the joint. After such edits, delete the `mmd_sdef_*` keys, so those vertices export as BDEF2, and redo SDEF in PMX Editor.
- `mmd_tools_append.dissolve_weight_bone` merges selected bones into their parents together with the weights, for trimming accessory bones. `remove_unused_vertex_groups` cleans the rest.

## Materials for MMD

Set `mat.mmd_material`; nodes are not exported.

| Property | Typical |
|---|---|
| `diffuse_color`, `ambient_color` | Textured: diffuse 1.0, ambient 0.5. Conversion sets ambient to half of diffuse |
| `specular_color`, `shininess` | Black specular for skin and cloth. Shininess 5 (matte) to 100 |
| `is_double_sided` | On for hair, skirts, sleeves |
| `enabled_toon_edge`, `edge_color`, `edge_weight` | Off for eyes, face details, transparent parts |
| `is_shared_toon_texture`, `shared_toon_texture` | Shared toon index 0-9 is toon01-toon10 |
| `alpha` | 0 hides it until a material morph shows it |

Images: `material_open_texture(filepath=...)` and `material_open_sphere_texture(filepath=...)` on the active material. MMD reads png, bmp, jpg, tga and dds; convert webp and tiff. Sphere mode is `sphere_texture_type`: 1 multiply, 2 add, 3 sub-texture.

**Order**: MMD draws materials in slot order, and transparent ones must come after what is seen through them: body, face, eyes, hair, then lashes, glasses and other alpha parts. Use `move_material_up`, `move_material_down` or `sort_materials`.

Draw calls matter in MMD. `merge_materials` combines slots that share one texture, but needs `convert_materials` first.

## Display frames

MMD shows only bones and morphs that are in a frame. `Root` and `表情` are mandatory.

```python
# one bone collection per frame, then:
bpy.ops.mmd_tools.display_item_quick_setup(type="GROUP_LOAD")   # collections -> frames
bpy.ops.mmd_tools.display_item_quick_setup(type="FACIAL")       # all morphs -> 表情
```

`GROUP_LOAD` deletes frames that have no matching collection. `GROUP_APPLY` goes the other way.

## Names

`translate_mmd_model(dictionary="INTERNAL", modes={"MMD"}, allow_fails=True)` fills English names. Keep Japanese names on bones and morphs, because motions depend on them.

To give English-named bones Japanese names in bulk, set `mmd_bone.name_j` from your own mapping. The Global Translation popup does the same through CSV, but its operators need the popup's data and are awkward from scripts. Use full-width digits for fingers (左人指１) and `ＩＫ`.

`validate_model/bones/morphs/textures` write to `scene.mmd_validation_results`; the matching `fix_*_issues` operators rename automatically. Fixing shortens names to 15 bytes, which breaks existing motions for those bones.

## Model surgery

Both operators need **pose mode** and a disassembled model. Move models only by their root.

```python
mmd.pose_mode(root_a, ["頭"])
bpy.ops.mmd_tools.model_separate_by_bones(separate_armature=True, include_descendant_bones=True)   # head becomes its own model
```

To join, select both armatures, enter pose mode, select the bones to attach, make the *receiving* bone active, then `model_join_by_bones(join_type="OFFSET")`. Tested on the sample model: separating the head and joining it back restored the bone count and parenting. Expect a seam: match neck vertices and skin tone by hand, and run `clean_duplicated_material_morphs` afterwards.

`separate_by_materials` and `join_meshes` are reversible in PMX terms but split shared edges. Use them for hiding parts or per-part modifiers, on a copy.

## Final checks in PMX Editor

The File > PMX state verification lists what MMD chokes on: duplicate or missing names, faceless materials, invalid normals, bone order, items missing from frames, bodies or joints that reference nothing. `mmd.validate()` covers most of the same ground but not normals or unused vertices.
