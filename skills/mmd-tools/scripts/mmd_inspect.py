"""Report what an MMD model contains and what is wrong with it.

    blender -b --factory-startup --python mmd_inspect.py -- model.pmx [--json out.json]
    blender -b scene.blend --python mmd_inspect.py -- [--json out.json]

Prints JSON between BEGIN/END markers so the add-on log can be skipped.
"""

import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import mmdlib as mmd

# Bones a stock VMD dance motion expects, and semi-standard ones that improve it.
STANDARD = (
    "センター 上半身 下半身 首 頭 左肩 左腕 左ひじ 左手首 右肩 右腕 右ひじ 右手首 "
    "左足 左ひざ 左足首 右足 右ひざ 右足首 左足ＩＫ 左つま先ＩＫ 右足ＩＫ 右つま先ＩＫ 両目 左目 右目"
).split()
SEMI_STANDARD = (
    "全ての親 グルーブ 腰 上半身2 左肩P 右肩P 左腕捩 右腕捩 左手捩 右手捩 左親指０ 右親指０ "
    "左足IK親 右足IK親 左足D 右足D 左足先EX 右足先EX"
).split()


def describe(root):
    arm = mmd.armature(root)
    bones = mmd.bone_map(root)
    names = {mmd._norm(n) for n in bones}
    bodies = mmd.rigid_bodies(root)
    materials = [s.material for m in mmd.meshes(root) for s in m.material_slots if s.material]
    placeholder = mmd.placeholder(root)
    action = arm.animation_data.action if arm.animation_data else None
    info = {
        "root": root.name,
        "name": root.mmd_root.name,
        "armature": arm.name,
        "meshes": {m.name: len(m.data.vertices) for m in mmd.meshes(root)},
        "bones": len(bones),
        "missing_standard_bones": [b for b in STANDARD if mmd._norm(b) not in names],
        "semi_standard_bones": [b for b in SEMI_STANDARD if mmd._norm(b) in names],
        "morphs": mmd.morph_names(root),
        "display_frames": [f.name for f in root.mmd_root.display_item_frames],
        "rigid_bodies": {
            "bone_driven": sum(r.mmd_rigid.type == "0" for r in bodies),
            "physics": sum(r.mmd_rigid.type == "1" for r in bodies),
            "physics_and_bone": sum(r.mmd_rigid.type == "2" for r in bodies),
        },
        "joints": len(mmd.joints(root)),
        "materials": [m.name for m in dict.fromkeys(materials)],
        "has_sdef": any(m.data.shape_keys and "mmd_sdef_c" in m.data.shape_keys.key_blocks for m in mmd.meshes(root)),
        "physics_built": root.mmd_root.is_built,
        "morphs_bound": bool(placeholder and not placeholder.data.shape_keys.key_blocks[0].mute),
        "action": action.name if action else None,
        "problems": mmd.validate(root),
    }
    if "左腕" in bones:
        # About 35-45 is MMD's A-pose; near 0 is a T-pose that stock motions will not fit.
        direction = bones["左腕"].bone.matrix_local.to_3x3().col[1]  # Bone.vector is parent-relative
        info["left_arm_drop_degrees"] = round(math.degrees(math.asin(-direction.z)), 1)
    return info


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(prog="mmd_inspect.py")
    parser.add_argument("model", nargs="?")
    parser.add_argument("--json")
    args = parser.parse_args(argv)

    versions = mmd.ensure_addons()
    if args.model:
        mmd.import_model(args.model)
    report = {
        "blender": bpy.app.version_string,
        "addons": versions,
        "models": [describe(r) for r in mmd.models()],
    }
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            f.write(text)
    sys.stdout.reconfigure(encoding="utf-8")
    print("===BEGIN MMD REPORT===\n" + text + "\n===END MMD REPORT===")


if __name__ == "__main__":
    main()
