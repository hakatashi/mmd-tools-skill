# Posing, motion and camera

## Bones

Standard bones, with the Blender name that import produces:

| Japanese | Blender | Role |
|---|---|---|
| 全ての親 | 全ての親 | Moves everything. Semi-standard |
| センター | センター | Body position. Crouch, jump, travel |
| グルーブ | グルーブ | Extra vertical offset for rhythm. Semi-standard |
| 腰 | 腰 | Waist, above both body halves. Semi-standard |
| 下半身 / 上半身 / 上半身2 | same | Pelvis / spine / chest. 下半身 and 上半身 are siblings, both children of センター |
| 首 / 頭 | same | Neck / head |
| 両目, 左目, 右目 | 両目, 目.L, 目.R | Use 両目 for gaze; each eye follows it |
| 左肩 左腕 左ひじ 左手首 | 肩.L 腕.L ひじ.L 手首.L | Shoulder, upper arm, elbow, wrist |
| 左腕捩 左手捩 | 腕捩.L 手捩.L | Twist only. Semi-standard |
| 左親指０-２, 左人指１-３, 左中指, 左薬指, 左小指 | 親指０.L ... | Fingers, full-width digits |
| 左足 左ひざ 左足首 | 足.L ひざ.L 足首.L | Leg, driven by IK |
| 左足ＩＫ 左つま先ＩＫ | 足ＩＫ.L つま先ＩＫ.L | Foot target, toe direction |
| 左足D 左ひざD 左足首D, 左足先EX | 足D.L ... | Legs that add FK on top of IK. The mesh is weighted to these when present |

`mmd.bone_map(root)` lists what a model has. Hidden bones, `*先` tips, `_dummy_*` and `_shadow_*` are not for posing.

## Axes

In model space: +X is the character's left, -Y is forward, +Z is up. Rotations follow the right-hand rule. Call `mmd.rotate(name, axis, degrees)`:

| Motion | Call |
|---|---|
| Left arm down / up | `rotate("左腕", "Y", 35)` / `rotate("左腕", "Y", -40)` |
| Right arm down / up | `rotate("右腕", "Y", -35)` / `rotate("右腕", "Y", 40)` |
| Left arm forward | `rotate("左腕", "Z", -40)` |
| Right arm forward | `rotate("右腕", "Z", 40)` |
| Nod down / look up | `rotate("頭", "X", 15)` / `rotate("頭", "X", -15)` |
| Turn to own left / right | `rotate("頭", "Z", 25)` / `rotate("頭", "Z", -25)` |
| Bow | `rotate("上半身", "X", 30)` |
| Combine two | second call with `add=True` |

The rotation is applied relative to the posed parent, using axes from the rest pose. When an arm already points forward, think about the elbow in rest-pose directions, or check with `mmd.head_position("左手首")`. Elbows bend around an axis perpendicular to the arm: in A-pose, `"Z"` brings the hand forward and `"Y"` lifts it.

Always confirm by number or render. Signs are the most common mistake.

## Building a pose

Work from the ground up, since each step moves everything after it. MMD animators use the same order.

1. `clean_rig` if physics is built. Bones under physics ignore posing.
2. Feet: `move("左足ＩＫ", (x, y, z))`, and rotate the IK bone to turn the foot.
3. `move("センター", ...)` for height and weight. Lower it whenever feet spread, or the legs stretch straight. Shift it over the supporting foot.
4. 下半身, then 上半身 and 上半身2. Counter-rotate hips and chest a little for a natural line.
5. 首 and 頭, then 両目. Split a head turn between them.
6. 肩, 腕, ひじ, 手首. Raising an arm above the shoulder needs about a third of the angle on 肩.
7. Fingers. Leaving them straight is what makes most poses look stiff; curl each a little, more toward the little finger.
8. Expression (below).
9. Physics last: build, run about 30 frames of settling, render the settled frame.

Centre-of-gravity check: `mmd_tools_append.add_center_of_gravity_object` in pose mode, with the body bones selected, adds an empty and its floor projection. A standing pose is balanced when the projection lies between the feet.

Mirror a pose with `mmd_tools.flip_pose()`. It works on *selected* pose bones and writes to the opposite side. Prefer it to Blender's Paste Flipped, which is unreliable on MMD arm rolls.

Hands that pass through sleeves, and skirts that pass through legs, are model limits. Adjust the pose, or hide them from the camera.

## IK

- Foot IK is on by default: rotating 左足 or 左ひざ has no visible effect.
- For FK legs, such as kicks, sitting on a chair or motion capture: `mmd.set_ik("左足ＩＫ", False)`, and the same for the toe IK.
- To animate the switch, key `mmd_ik_toggle` and set `root.mmd_root.use_property_driver = True`. Keys alone do not switch the constraint on playback.
- Imported VMDs carry IK on/off keys. Floating or locked feet often mean the property driver is off.

## Animating

- `mmd.key_pose(frame)` keys moved bones. Hold a pose by keying it twice.
- MMD is 30 fps. Set it before keying, and use whole frames if you will export VMD.
- Set `scene.frame_set(frame)` *before* changing bones; changing the frame re-evaluates the action and discards unkeyed changes.
- Overlap the joints: hips lead, then chest, then head and arms, by 2-4 frames each.

### Retargeting other motion

- **Mocap or Mixamo**: convert to matching bone names, use the FK legs (IK off), then export or keep in Blender. MikuMikuRig is the community tool for Mixamo to MMD. Remove root motion from the hips and put it on センター.
- **BVH**: import at 30 fps with quaternion rotation, and match the rest pose first.

### T-pose and A-pose

VMD rotations are relative to the rest pose. MMD models rest in an A-pose with the arms about 30-45 degrees down. `mmd_inspect.py` reports `left_arm_drop_degrees`.

- One motion on a mismatched model: pose the arms to match the motion's rest pose, then import with `use_pose_mode=True`.
- Permanently change a model: pose it, then `mmd.apply_pose_as_rest(root)`. This keeps shape keys, which Blender's own "apply modifier" cannot. Do it before adding arm physics.

## Expressions

| Region | Common morph names |
|---|---|
| Mouth | あ い う え お, にやり, ∧, □, ワ |
| Eyes | まばたき (blink), 笑い (smiling closed eyes), ウィンク, ウィンク２, ウィンク右, じと目, びっくり, 瞳小 |
| Brows | 真面目, 困る, にこり, 怒り, 上, 下 |
| Effects | 照れ (blush), 涙 |

Names vary, so read `mmd.morph_names(root)`. Combine one eye, one brow and one mouth morph, mostly at 0.3-0.8. Adding まばたき and 笑い together deforms the eyelids.

```python
mmd.set_morph("笑い", 0.8, frame=10)
```

After binding, `bpy.ops.mmd_tools.morph_register()` keys every slider at the current frame.

Lip sync: key あいうえお at 0.5-0.8 with 2-3 frame ramps, and return to 0 on ん and pauses. Blink: 0 to 1 in 2-3 frames, hold 1, open in 3-4, every 2-5 seconds.

## Camera

```python
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam")); scene.collection.objects.link(cam)
mmd.import_motion("camera.vmd", cam, start=1, margin=30)   # same margin as the dance
scene.camera = cam                                          # import does not do this
```

- An MMD camera is an empty (target position, rotation, `mmd_camera.angle`) with the real camera offset along local Y. `lens`, `type` and sensor fit are driven. Animate the empty.
- `detect_camera_changes=True` makes cuts one frame apart constant, which matters when rendering at 60 fps or with motion blur.
- To export a Blender camera, select it and run `convert_to_mmd_camera(bake_animation="ALL", scale=0.08)`, then export with the new camera's root active. A baked round trip reproduced the camera position exactly. Field of view is stored in whole degrees.
- Lights work the same with `convert_to_mmd_light`. VMD holds colour and direction only.
