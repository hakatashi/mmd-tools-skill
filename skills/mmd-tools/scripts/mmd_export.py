"""Export a model from the open .blend to PMX, then verify the written file.

    blender -b scene.blend --python-exit-code 1 --python mmd_export.py --
        --out build/model.pmx [--root ROOT_OBJECT_NAME] [--strict]

Exits with status 1 when the file lost bones, morphs or physics or points at
missing textures. --strict also fails on any problem found by validate().
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import mmdlib as mmd


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(prog="mmd_export.py")
    p.add_argument("--out", required=True)
    p.add_argument("--root")
    p.add_argument("--strict", action="store_true")
    a = p.parse_args(argv)

    mmd.ensure_addons()
    root = bpy.data.objects[a.root] if a.root else mmd.root_of()
    if root.mmd_root.is_built:
        mmd.clean_physics(root)  # otherwise the current pose is baked in; the .blend is not saved
    problems = mmd.validate(root)
    expected = {
        "bones": len(mmd.bone_map(root)),
        "morphs": sum(len(v) for v in mmd.morph_names(root).values()),
        "rigid_bodies": len(mmd.rigid_bodies(root)),
        "joints": len(mmd.joints(root)),
    }
    summary = mmd.export_model(a.out, root)
    written = {
        "bones": len(summary["bones"]),
        "morphs": len(summary["morphs"]),
        "rigid_bodies": summary["rigid_bodies"],
        "joints": summary["joints"],
    }
    lost = {k: {"scene": expected[k], "file": written[k]} for k in expected if written[k] < expected[k]}
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({"file": a.out, "summary": summary, "lost": lost, "problems": problems}, ensure_ascii=False, indent=2))
    if lost or summary["missing_textures"] or (a.strict and problems):
        sys.exit(1)


if __name__ == "__main__":
    main()
