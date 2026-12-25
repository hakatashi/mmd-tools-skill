# Rigify and Auto-Rig Pro (Append)

Use Rigify when a person will animate by hand: arm IK, finger controls, readable bone shapes. To play a VMD unchanged, the plain MMD armature is more accurate.

## MMD model to Rigify

```python
mmd.ensure_addons(append=True, rigify=True)
root = mmd.import_model(path); arm = mmd.armature(root)

mmd.select(arm)
bpy.ops.mmd_tools_append.mmd_armature_add_metarig(is_clean_armature=True)
metarig = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o.name.startswith("metarig"))
mmd.select(metarig)
bpy.ops.pose.rigify_generate()
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE" and "rig_id" in o.data)

mmd.select(arm, rig)
bpy.ops.mmd_tools_append.mmd_rigify_mmd_focused_integrate(is_join_armatures=True)
```

This ran unattended in background mode on the sample model, and a VMD import and a PMX export both worked afterwards. The rig is merged into the model's armature, so `mmd.armature(root)` now has both bone sets. The leftover metarig can be deleted.

| Choice | Meaning |
|---|---|
| `mmd_rigify_mmd_focused_integrate` | Controls behave like MMD bones. Choose it to load and edit VMD motions |
| `mmd_rigify_rigify_focused_integrate` | Natural Rigify handling. VMD playback is wrong in places, notably the spine |
| `bind_leg_d` | Bind the D-bones too. Turn it on if feet shift on models with 足D. It can bend the legs when 足 and 足D have different parents, such as 腰キャンセル |
| `is_clean_armature` | Required for a working metarig. It removes 上半身3, because the rig expects 上半身, 上半身2 and 首 in line |
| `is_clean_koikatsu_armature` | For Koikatsu exports |

Requirements: standard Japanese bone names including leg and toe IK. `KeyError: '首'` or "does not have required MMD bone" names the missing one. Finger digits must be full-width. Check with `mmd_inspect.py`.

Build physics **after** integrating. If hair stays behind, run `rigid_body_world_update`, then clean and rebuild.

## Controls after integration

After an MMD-focused integration the Japanese names point at Rigify controls:

| MMD name | Control |
|---|---|
| センター | `center` |
| 上半身 / 下半身 | `spine_fk.002` / `spine_fk.001` |
| 左腕, 左ひじ | `upper_arm_fk.L`, `forearm_fk.L` |
| 左足ＩＫ | `foot_ik.L` |
| 頭 | `head` |

Switches are custom properties on the pose bone `torso`, shown in Sidebar > Item > MMD Append Rigify:

| Property | 0 | 1 |
|---|---|---|
| `mmd_append_bind_mmd_rigify` | MMD bones are free | MMD bones follow the rig |
| `mmd_append_eye_mmd_rigify` | MMD eyes | Rigify eyes |
| `mmd_append_leg_l_mmd_rigify`, `..._r_...` | MMD legs | Rigify legs |
| `mmd_append_toe_l_mmd_rigify`, `..._r_...` | MMD toes | Rigify toes |

IK/FK switches are the usual `IK_FK` properties on `upper_arm_parent.L`, `thigh_parent.L` and the right side: 0 is IK, 1 is FK. Set arms to FK to see VMD arm motion. If `thigh_ik` moves by itself, set the leg property to 1.

## Exporting motion from the rig

VMD export reads F-curves on bones that have `name_j`. After an MMD-focused integration, keys on the controls in the table export directly. For anything else, such as arm IK, pole targets or tweak bones, bake to the FK controls first. Compare the result on the original PMX before delivering, because Rigify has degrees of freedom that VMD does not.

## Rigify character to MMD

- `rigify_to_mmd_compatible` on a generated rig adds MMD bones and names, so it can receive VMD motions. Then `rigify_apply_mmd_rest_pose` poses the arms into an A-pose. `upper_body2_bind_bone` and `lower_body_bind_bone` choose the spine mapping.
- To produce a PMX instead: `rigify_derigger` leaves only the deform bones and warns about name collisions, `rigify_translator` gives metarig-style names their MMD names, then continue with [modeling-and-conversion.md](modeling-and-conversion.md).

Auto-Rig Pro has experimental equivalents: `autorig_to_mmd_compatible`, `autorig_apply_mmd_rest_pose`.

## Known problems

- **Foot controls swapped or floating**: `use_local_location` is off on `foot_ik.L/R`. Turn it on. Current Append does this.
- **Toes bend oddly on models with 足先EX**: the rig snaps the toe to that bone. Lower the toe property.
- **Rig layers UI missing after appending to another file**: append the text `rig_ui.py` as well, run it, and set `rig["rig_ui_script"]` to it.
- **Old .blend files**: Append property names were once `mmd_uuunyaa_*`. Regenerate the rig instead of patching it.
