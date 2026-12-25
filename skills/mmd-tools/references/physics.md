# Physics

## Choose a method

| Goal | Use |
|---|---|
| Quick hair and skirt motion, or a model that must stay PMX-compatible | Rigid bodies (`build_physics`) |
| Good-looking skirt or cape in a Blender-only render | Rigid Body to Cloth |
| Breast motion | Pyramid Cloth; MMD's soft joints behave badly in Blender |
| Exactly MMD's result | Bake in MMD with MMDBridge, import the VMD or Alembic, no Blender physics |
| Rendering many shots, or Rigify, or VMD export | Bake, then `physics_to_keyframes` |

## Rigid bodies: the reliable sequence

```python
mmd.import_motion("dance.vmd", root, start=1, margin=30)
mmd.build_physics(root, start=1, end=900)     # goes to frame 1, builds, updates the world, bakes
mmd.render_still("out/f300.png", 300)
```

What it takes care of, if you do it by hand:

1. Free any old bake. `clean_rig` leaves the cache flagged as baked, and a stale cache replays the old result.
2. Set `scene.rigidbody_world.point_cache.frame_start/frame_end`. The default end is 250, and everything after it freezes. VMD import updates it; other animation does not.
3. Go to the start frame, then `build_rig()`.
4. `rigid_body_world_update()`. It repairs collections and sets substeps 6 and iterations 10.
5. Bake with `ptcache_rigid_body_bake()`, or `ptcache.bake(bake=True)` with a `point_cache` override. Both work in background mode.

Settings:

- **Motion margin 30.** Without a lead-in the bodies are hit by the jump from rest pose to the first pose.
- **Substeps and iterations**: start at 6 and 10. Raise both (10/20, then 20/30) when joints stretch or bodies fly off. Older guides recommend substeps 1; that predates the current default, but it can still calm a model that shakes at 6.
- **`non_collision_distance_scale` 1.5**: raise to 5-10 when bodies that should ignore each other collide, such as skirt against legs. It creates more helper constraints, so building and playback get slower. On a character with 209 bodies, 1,231 frames baked in about 80 s at the defaults; 5 took up to three times as long and stopped a hand on the hip from tearing through the skirt.
- **`collision_margin`**: keep the default.

Keep the scale at 0.08. Gravity, mass and joint springs are not rescaled for other import scales.

### Physics to keyframes

`mmd.physics_to_keyframes(root)` bakes simulated bones to keys and removes the rig. A plain `nla.bake` followed by `clean_rig` is wrong: cleaning reconnects the bones and re-enables hair IK, and both override the keys. In testing that moved the tips of long hair by 7.6 cm; with the wrapper the difference was below 0.01 mm.

### Why it differs from MMD

MMD uses Bullet 2.75 with soft constraints. Blender uses a newer Bullet with hard ones, and has no collision masks, so MMD Tools adds an invisible constraint for every ignored pair. Stiffness, damping and drift will not match. The add-on's authors advise against relying on it for accuracy.

## Rigid bodies on a new model

Types: `"0"` follows the bone (body, head, limbs), `"1"` physics drives the bone (hair, skirt), `"2"` physics rotation with the bone's position.

```python
strand = ["髪１", "髪２", "髪３"]
mmd.add_physics_chains([strand], anchor="頭", group=3, no_collide=[3])
columns = [[f"スカート{i}_{r}" for r in range(3)] for i in range(8)]
mmd.add_physics_chains(columns, anchor="下半身", ring=True, group=4, no_collide=[4])
```

Rules that make chains stable:

- Add bone-driven capsules for the body parts the chain should hit: head, chest, arms, thighs.
- Same group for the whole garment, and that group in its own mask, or neighbours push each other apart.
- `collision_group_mask[i] = True` means *does not collide* with group i. MMD's UI calls this the non-collision group.
- Every dynamic body needs a joint path to a bone-driven body, or it falls.
- Joints belong at the bone head, between their two bodies. Linear limits 0; angular limits ±10-30 degrees.
- Mass decreases toward the tip. Damping 0.5-0.9 for hair and cloth.
- Skirts need horizontal joints (`ring=True`), or legs slip between the columns.
- Add bodies on the first frame. On other frames they appear at the world origin. (`rigid_body_add` jumps there by itself.)

Operators for manual work: `rigid_body_add` on selected pose bones, with `size` as a multiple of bone length and capsule size `(radius, height, 0)`; `joint_add` on selected bodies, which joins every parent-child pair, or exactly two unrelated bodies. After changing `mmd_rigid` or joint values, clean and rebuild.

For release models, tune in PMX Editor against MMD itself.

## Rigid Body to Cloth (Append)

Turns a grid of bodies into a cloth mesh that deforms the character mesh.

```python
root.mmd_root.show_rigid_bodies = True                # hidden bodies cannot be selected
bodies = [b for b in mmd.rigid_bodies(root) if "スカート" in b.name and b.mmd_rigid.type != "0"]
mmd.select(mesh, *bodies)
bpy.ops.mmd_tools_append.convert_rigid_body_to_cloth(physics_mode="AUTO")
```

Requirements: physics **not** built, object mode, one model, only meshes selected, and every body linked to a bone. The first selected character mesh is the one converted. The bodies and their joints are deleted, so save first.

**Check the result.** Surface deformation needs a grid with joints both down and across. Bodies without cross joints count as ribbons, which use bone constraints instead:

```python
[(m.name, m.is_bound) for m in mesh.modifiers if m.type == "SURFACE_DEFORM"]   # expect physics_cloth_deform, True
```

- `physics_mode="SURFACE_DEFORM"` on loose strips still merges and deletes their bone weights but adds no modifier. The skirt then stops moving. Undo, and use `AUTO`.
- Old models often have a few unconnected skirt bodies. Rebuild the bones and use `add_physics_chains(..., ring=True)` first.
- **Subdivision**: the panel's "Subdivision Levels" does nothing on Blender 4.x; its setter fails internally. Use `mmd.set_cloth_subdivision(cloth, 1)`.
- Presets: `cloth.mmd_tools_append_cloth_settings.presets` = `PHYSICS_CLOTH_COTTON` or `PHYSICS_CLOTH_SILK`.
- Pin weights are in the vertex group `physics_cloth_pin`.

Cloth needs a collider, normally a simplified body mesh:

```python
mmd.select(body); bpy.ops.object.modifier_add(type="COLLISION")
body.mmd_tools_append_collision_settings.presets = "PHYSICS_COLLISION_THIN_SMOOTH"   # outer 0.001
```

A large outer thickness makes cloth float. Set the frame range on the *cloth's own* cache (`cloth.modifiers["physics_cloth"].point_cache`) and bake it with `mmd.bake_point_cache(cache, cloth)`. The rigid-body cache is separate.

`stretch_bone_to_vertex` does the reverse: in pose mode, with bones and a cloth mesh selected, it makes each bone's tail follow the nearest vertex. Use it to drive bones from any cloth simulation.

## Pyramid cloth for breasts (Append)

1. Remove the breast rigid bodies, or do not build physics on them.
2. In armature **edit mode**, select the breast bones with the body mesh also selected, then `add_pyramid_mesh_by_breast_bone()`.
3. In object mode, select the pyramids, the mesh and the armature, then `convert_pyramid_mesh_to_cloth()`.
4. Tune `mmd_tools_append_pyramid_cloth_settings`: string, apex and base pin weights and time scale. Higher apex weight means less motion. Defaults are 0.8, 0.4, 1.0 and 0.5.
5. Bake the cloth cache.

It needs bones that point outward through the surface, with weighted mesh along the bone's direction. Otherwise it reports "Target bones not found" or finds no intersection.

## Several models and existing scenes

- All models share one rigid-body world. Give each its own collision collection: `obj.rigid_body.collision_collections`. Otherwise two characters push each other when they start at the same place.
- After appending a model from another .blend, run `rigid_body_world_update`, then clean and rebuild.
- Linked libraries with physics are not supported reliably. Bake to keys first.
