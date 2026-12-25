"""Render stills of an MMD model, optionally with a motion, pose, camera and physics.

    blender -b --factory-startup --python mmd_render.py -- model.pmx --out shots
        [--motion dance.vmd] [--pose pose.vpd] [--camera camera.vmd] [--physics]
        [--frames 1,60,120] [--framing full|bust|face] [--azimuth 30]
        [--look mmd|flat|toon|realistic] [--size 720x1280] [--samples 16]
        [--morph NAME=VALUE ...] [--save scene.blend]

Without --look the imported materials are rendered as they are. The camera follows the
model on every frame unless --camera is given. Frames are Blender frames. With --physics the motion gets a 30-frame lead-in so
hair and skirts settle, and the simulation is baked before rendering.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import mmdlib as mmd


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(prog="mmd_render.py")
    p.add_argument("model")
    p.add_argument("--out", required=True)
    p.add_argument("--motion")
    p.add_argument("--pose")
    p.add_argument("--camera")
    p.add_argument("--physics", action="store_true")
    p.add_argument("--frames", default="1")
    p.add_argument("--framing", default="full", choices=["full", "bust", "face"])
    p.add_argument("--azimuth", type=float, default=0)
    p.add_argument("--size", default="720x1280")
    p.add_argument("--samples", type=int, default=16)
    p.add_argument("--look", choices=mmd.LOOKS)
    p.add_argument("--morph", action="append", default=[], metavar="NAME=VALUE")
    p.add_argument("--save")
    a = p.parse_args(argv)
    if bpy.data.filepath:
        p.error("run this without a .blend; it clears the default scene")

    mmd.ensure_addons(append=a.look in ("flat", "toon"))
    scene = bpy.context.scene
    for o in list(scene.objects):
        bpy.data.objects.remove(o)  # factory cube, light and camera
    root = mmd.import_model(a.model)
    frames = [int(f) for f in a.frames.split(",")]
    margin = 30 if a.physics else 0

    # A VMD reaches group, bone, UV and material morphs only through bound sliders.
    if (a.motion or a.morph) and any(names for kind, names in mmd.morph_names(root).items() if kind != "vertex_morphs"):
        mmd.bind_morphs(root)
    if a.motion:
        mmd.import_motion(a.motion, root, start=1, margin=margin)
    if a.pose:
        scene.frame_set(frames[0])
        mmd.import_pose(a.pose, root)
    for item in a.morph:  # after the motion; a morph the motion animates keeps its keys
        name, _, value = item.rpartition("=")
        mmd.set_morph(name, float(value), root)
    if not a.motion:
        scene.frame_end = max(frames)
    scene.frame_start = min(1, *frames)
    scene.frame_end = max(scene.frame_end, *frames)
    if a.physics and mmd.rigid_bodies(root):
        mmd.build_physics(root, end=max(frames))

    width, height = a.size.lower().split("x")
    scene.frame_set(frames[0])
    preview = dict(resolution=(int(width), int(height)), framing=a.framing, samples=a.samples, azimuth=a.azimuth)
    if a.look:
        mmd.setup_look(root, a.look, **preview)
    else:
        mmd.setup_preview(root, **preview)
    if a.camera:
        camera = bpy.data.objects.new("MMD Motion Camera", bpy.data.cameras.new("MMD Motion Camera"))
        scene.collection.objects.link(camera)
        mmd.import_motion(a.camera, camera, start=1, margin=margin, update_scene_settings=False)
        scene.camera = camera  # the importer does not make it the scene camera

    for frame in frames:
        scene.frame_set(frame)
        if not a.camera:
            mmd.frame_camera(root, a.framing, a.azimuth)
        path = os.path.join(a.out, f"frame_{frame:04d}.png")
        print("RENDERED", mmd.render_still(path))
    if a.save:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.save))


if __name__ == "__main__":
    main()
