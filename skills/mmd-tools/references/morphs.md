# Creating and editing morphs

| Type | Collection on `root.mmd_root` | Data lives in | Works in Blender when |
|---|---|---|---|
| Vertex | `vertex_morphs` | Mesh shape key with the same name | Always |
| Group | `group_morphs` | `.data`: `name`, `morph_type`, `factor` | Bound |
| Bone | `bone_morphs` | `.data`: `bone`, `location`, `rotation` | Bound |
| Material | `material_morphs` | `.data`: `material`, `offset_type`, colours | Bound, and the MMD shader is present |
| UV | `uv_morphs` | Vertex groups `UV_<name><+X/-X/+Y/...>` | Bound |

## Binding

`morph_slider_setup(type="BIND")` creates `.placeholder`, a mesh whose shape keys are the sliders. Mesh shape keys, bone constraints and shader nodes are then driven from it.

- Unbind before editing shape keys, separating, joining or converting materials. `separate_by_materials` unbinds by itself.
- Bind again after adding or renaming a morph.
- `type="CREATE"` makes the sliders without the drivers.
- Material morphs add nodes to every affected material and slow down shader compilation. If they are not needed, clear `root.mmd_root.material_morphs` before binding.

## Vertex morphs

```python
key = mesh.shape_key_add(name="にやり", from_mix=False)
for i, co in new_positions.items():
    key.data[i].co = co
m = root.mmd_root.vertex_morphs.add()
m.name, m.name_e, m.category = "にやり", "smirk", "MOUTH"
```

The mesh needs a `Basis` key first. Export ignores offsets under 0.001 MMD units. `category` is the MMD panel: `EYEBROW`, `EYE`, `MOUTH`, `OTHER`, or `SYSTEM` (hidden).

## Group morphs

```python
g = root.mmd_root.group_morphs.add(); g.name = "笑顔"; g.category = "OTHER"
for name, factor in (("笑い", 1.0), ("にこり", 0.6)):
    d = g.data.add(); d.name, d.morph_type, d.factor = name, "vertex_morphs", factor
```

`factor` defaults to 0, which makes the morph do nothing. Do not list the same morph twice, and do not nest group morphs; MMD ignores nested ones.

## Bone morphs

Pose the armature, make the morph active, then store the pose. This records every moved bone.

```python
r = root.mmd_root
m = r.bone_morphs.add(); m.name = "手を握る"
r.active_morph_type = "bone_morphs"; r.active_morph = len(r.bone_morphs) - 1
bpy.ops.mmd_tools.apply_bone_morph()        # pose -> morph
bpy.ops.mmd_tools.clear_bone_morph_view()   # resets the whole pose
```

`view_bone_morph` shows a stored morph. `convert_bone_morph_to_vertex_morph` turns the active one into a shape key and renames the original with a `B` suffix. There are batch versions for bone and group morphs.

## Material morphs

```python
m = root.mmd_root.material_morphs.add(); m.name = "照れ"
d = m.data.add()
d.related_mesh = mesh.data.name; d.material = "頬"      # an empty material means all materials
d.offset_type = "ADD"; d.diffuse_color = (0, 0, 0, 1)   # alpha +1
```

- `MULT` offsets are neutral at 1, `ADD` offsets at 0. The RNA defaults are mixed (alpha 1), so call `material_morph_offset_init(target_value=0 or 1)` on the active offset or set every field.
- Showing a hidden material: set its `mmd_material.alpha = 0` and add alpha 1.
- `create_work_material`, edit the `_temp` copy, `apply_material_morph_offset`, `clear_temp_materials` is the visual route.
- Material morphs stop working after `convert_materials`. For a Principled setup, drive the alpha or mix factor from the slider yourself:

```python
drv = node.inputs["Factor"].driver_add("default_value").driver
drv.type = "SCRIPTED"; drv.expression = "v"
v = drv.variables.new(); v.name = "v"; v.targets[0].id = mmd.placeholder(root)
v.targets[0].data_path = 'data.shape_keys.key_blocks["照れ"].value'
```

## UV morphs

Make the morph active, then `view_uv_morph` (creates a temporary `__uv.*` layer), edit that layer, select the vertices to store, `apply_uv_morph`, and `clear_uv_morph_view`. Only selected vertices are saved.

## Make them visible in MMD

```python
bpy.ops.mmd_tools.display_item_quick_setup(type="FACIAL")   # list all morphs in 表情
```

A morph missing from the `表情` frame exists in the file but not in MMD's sliders. The order in that frame is the order in the PMX.

## Clean up

- `clean_shape_keys` removes keys identical to their base, on selected meshes.
- `mmd_tools_append.remove_unused_shape_keys(distance_threshold=...)` does the same with a tolerance. Do not run either on a model whose `mmd_sdef_*` keys must survive without checking they are still there.
- `clean_duplicated_material_morphs` drops repeated offsets after joining models.
