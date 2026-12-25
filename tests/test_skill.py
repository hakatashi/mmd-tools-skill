"""Check the claims this skill makes against a real Blender.

    blender -b --factory-startup --python-exit-code 1 --python tests/test_skill.py -- SAMPLES [test ...]

SAMPLES is the `samples` folder of https://github.com/MMD-Blender/blender_mmd_tools
(it holds pmx/, vmd/ and vpd/). Without test names, every test runs. Tests are
independent, so separate Blender processes can run them in parallel, but give each
process its own BLENDER_USER_RESOURCES: they race on the extension cache otherwise.
"""

import glob
import math
import os
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(HERE, "..", "skills", "mmd-tools", "scripts"))
import bpy
import mmdlib as mmd
from mathutils import Quaternion, Vector

ARGS = sys.argv[sys.argv.index("--") + 1 :]
SAMPLES = os.path.abspath(ARGS[0])
VMD = os.path.join(SAMPLES, "vmd", "test.vmd")
OUT = tempfile.mkdtemp(prefix="mmd_skill_")


def fresh(name="ミク", append=False, rigify=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mmd.ensure_addons(append=append, rigify=rigify)
    if name is None:
        return None
    return mmd.import_model(next(f for f in glob.glob(os.path.join(SAMPLES, "pmx", "*.pmx")) if name in f))


def shape(ob):
    bpy.context.view_layer.update()
    evaluated = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    points = [ob.matrix_world @ v.co for v in mesh.vertices]
    evaluated.to_mesh_clear()
    return points


def distance(a, b):
    return max((x - y).length for x, y in zip(a, b))


def raises(kind, fn):
    try:
        fn()
    except kind:
        return True
    return False


def test_axes():
    """The rotation table in posing-and-motion.md."""
    fresh()
    left, right, head = (mmd.head_position(n).copy() for n in ("左手首", "右手首", "頭先"))

    def after(bone, axis, degrees, probe):
        mmd.reset_pose()
        mmd.rotate(bone, axis, degrees)
        return mmd.head_position(probe).copy()

    assert after("左腕", "Y", 35, "左手首").z < left.z < after("左腕", "Y", -40, "左手首").z
    assert after("右腕", "Y", -35, "右手首").z < right.z < after("右腕", "Y", 40, "右手首").z
    assert after("左腕", "Z", -40, "左手首").y < left.y - 0.05
    assert after("右腕", "Z", 40, "右手首").y < right.y - 0.05
    assert after("左ひじ", "Z", -60, "左中指１").y < left.y - 0.02
    assert after("頭", "X", 15, "頭先").y < head.y
    assert after("上半身", "X", 30, "頭").y < -0.1
    # The nose points to -Y; turning to the character's left moves it toward +X.
    mmd.reset_pose()
    pb = mmd.rotate("頭", "Z", 25)
    rest = pb.bone.matrix_local.to_3x3()
    turned = rest @ pb.rotation_quaternion.to_matrix() @ rest.inverted()
    assert (turned @ Vector((0, -1, 0))).x > 0.3


def test_ik_toggle():
    """Leg FK needs IK off; keyed toggles need the property driver."""
    root = fresh()
    ankle = mmd.head_position("左足首").copy()
    mmd.rotate("左足", "X", -40)
    assert (mmd.head_position("左足首") - ankle).length < 0.01
    mmd.set_ik("左足ＩＫ", False)
    assert (mmd.head_position("左足首") - ankle).length > 0.2
    ik = mmd.bone("左足ＩＫ")
    mmd.key_pose(1)
    for frame, on in ((1, True), (10, False)):
        ik.mmd_ik_toggle = on
        ik.keyframe_insert("mmd_ik_toggle", frame=frame)
    scene = bpy.context.scene

    def influence(frame):
        scene.frame_set(frame)
        arm = mmd.armature(root).evaluated_get(bpy.context.evaluated_depsgraph_get())
        return next(c.influence for b in arm.pose.bones for c in b.constraints if c.type == "IK" and c.subtarget == ik.name)

    before = influence(1), influence(10)
    root.mmd_root.use_property_driver = True
    assert (influence(1), influence(10)) == (1.0, 0.0), (before, influence(1), influence(10))
    assert before[0] == before[1], before


def test_pose_roundtrip():
    root = fresh()
    mmd.rotate("左腕", "Y", 35)
    mmd.move("左足ＩＫ", (0, -0.1, 0.1))
    q = mmd.bone("左腕").rotation_quaternion.copy()
    path = os.path.join(OUT, "p.vpd")
    mmd.export_pose(path, root)
    mmd.reset_pose()
    mmd.select(root)
    assert bpy.ops.mmd_tools.import_vpd(filepath=path) == {"FINISHED"}
    assert mmd.bone("左腕").rotation_quaternion == Quaternion(), "filepath-only VPD import now works; update the docs"
    mmd.import_pose(path, root)
    assert q.rotation_difference(mmd.bone("左腕").rotation_quaternion).angle < 1e-3


def test_motion_merge_and_margin():
    root = fresh()
    mmd.import_motion(VMD, root, start=1, margin=30)
    action = mmd.armature(root).animation_data.action
    first = action.frame_range[1]
    mmd.import_motion(VMD, root, start=200, new_action=False)
    assert mmd.armature(root).animation_data.action == action
    assert action.frame_range[1] > first + 100
    assert raises(mmd.MMDError, lambda: mmd.import_motion(VMD, root, start=10, margin=30))


def test_morphs():
    root = fresh()
    r = root.mmd_root
    mesh = mmd.meshes(root)[0]
    for collection in (r.group_morphs, r.bone_morphs, r.material_morphs, r.uv_morphs):
        collection.clear()
    g = r.group_morphs.add()
    g.name = "笑顔"
    for name, factor in (("笑い", 1.0), ("にこり", 0.6)):
        d = g.data.add()
        d.name, d.morph_type, d.factor = name, "vertex_morphs", factor
    # bone morph from pose
    m = r.bone_morphs.add()
    m.name = "手を握る"
    r.active_morph_type = "bone_morphs"
    r.active_morph = len(r.bone_morphs) - 1
    mmd.rotate("左中指１", "Y", 60)
    mmd.select(root)
    bpy.ops.mmd_tools.apply_bone_morph()
    assert len(m.data) == 1
    bpy.ops.mmd_tools.clear_bone_morph_view()
    # material morph on alpha
    material = mesh.data.materials[0]
    material.mmd_material.alpha = 0
    mm = r.material_morphs.add()
    mm.name = "照れ"
    d = mm.data.add()
    d.related_mesh, d.material, d.offset_type = mesh.data.name, material.name, "ADD"
    d.diffuse_color = (0, 0, 0, 1)
    d.edge_color = (0, 0, 0, 0)

    ph = mmd.bind_morphs(root)
    rest = shape(mesh)
    for name in ("笑顔", "手を握る"):
        mmd.set_morph(name, 1, root)
        assert distance(rest, shape(mesh)) > 0.001, name
        mmd.set_morph(name, 0, root)
    key = mesh.data.shape_keys.key_blocks["あ"]
    key.value = 1
    bpy.context.view_layer.update()
    assert key.value == 0, "driven key accepted a write"
    assert any(n.name.startswith("mmd_bind") for n in material.node_tree.nodes)

    # driver snippet from morphs.md
    node = material.node_tree.nodes.new("ShaderNodeMixShader")
    drv = node.inputs[0].driver_add("default_value").driver
    drv.type, drv.expression = "SCRIPTED", "v"
    v = drv.variables.new()
    v.name = "v"
    v.targets[0].id = ph
    v.targets[0].data_path = 'data.shape_keys.key_blocks["照れ"].value'
    mmd.set_morph("照れ", 0.5, root)
    bpy.context.view_layer.update()
    tree = material.evaluated_get(bpy.context.evaluated_depsgraph_get()).node_tree
    assert abs(tree.nodes[node.name].inputs[0].default_value - 0.5) < 1e-4

    mmd.unbind_morphs(root)
    bpy.ops.mmd_tools.display_item_quick_setup(type="FACIAL")
    summary = mmd.export_model(os.path.join(OUT, "morph.pmx"), root)
    assert {"笑顔", "手を握る", "照れ"} <= set(summary["morphs"])


def test_export_behaviour():
    root = fresh()
    mesh = mmd.meshes(root)[0]
    mesh.shape_key_add(name="新規", from_mix=False).data[0].co.x += 0.1
    path = os.path.join(OUT, "a.pmx")
    summary = mmd.export_model(path, root)
    assert "新規" in summary["morphs"]
    parse = mmd.core("core.pmx").load
    frames = parse(path).display
    names = {summary["morphs"][i] for d in frames for kind, i in d.data if kind == 1}
    assert "新規" not in names

    wrist = next(b for b in parse(path).bones if b.name == "左手首").location
    mmd.rotate("左腕", "Y", 40)
    mmd.export_model(path, root)
    same = next(b for b in parse(path).bones if b.name == "左手首").location
    assert max(abs(a - b) for a, b in zip(wrist, same)) < 1e-3, "unbuilt model must export in rest pose"
    mmd.build_physics(root, 1, 2, bake=False)
    assert raises(mmd.MMDError, lambda: mmd.export_model(path, root))
    mesh.data.shape_keys.key_blocks["新規"].value = 1
    mmd.export_model(path, root, allow_built=True)
    moved = next(b for b in parse(path).bones if b.name == "左手首").location
    assert max(abs(a - b) for a, b in zip(wrist, moved)) > 0.5, "built model exports the pose"
    mmd.clean_physics(root)


def test_physics_to_keyframes():
    root = fresh()
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, 20
    for frame, angle in ((1, 0), (10, 30), (20, 0)):
        mmd.rotate("頭", "Z", angle)
        mmd.key_pose(frame, only_moved=False)
    mmd.build_physics(root)
    names = mmd.physics_bones(root)

    def tails():
        scene.frame_set(10)
        arm = mmd.armature(root).evaluated_get(bpy.context.evaluated_depsgraph_get())
        return [arm.pose.bones[n].tail.copy() for n in names]

    simulated = tails()
    mmd.physics_to_keyframes(root)
    assert distance(simulated, tails()) < 1e-4
    motion = mmd.export_motion(os.path.join(OUT, "phys.vmd"), root)
    assert motion["bones"]["左髪６"] == 20


def test_rest_pose():
    root = fresh()
    mesh = mmd.meshes(root)[0]
    for side, sign in (("左腕", 1), ("右腕", -1)):
        mmd.rotate(side, "Y", 15 * sign)
    mesh.data.shape_keys.key_blocks["笑い"].value = 1
    before = shape(mesh)
    keys = len(mesh.data.shape_keys.key_blocks)
    mmd.apply_pose_as_rest(root)
    assert distance(before, shape(mesh)) < 1e-3
    assert len(mesh.data.shape_keys.key_blocks) == keys
    assert mmd.bone("左腕").rotation_quaternion == Quaternion()


def test_attach_meshes_swallows_scene():
    """The wiki says other models are safe. They are not."""
    a = fresh()
    b = mmd.import_model(next(f for f in glob.glob(os.path.join(SAMPLES, "pmx", "*.pmx")) if "ルカ" in f))
    mmd.select(a)
    bpy.ops.mmd_tools.attach_meshes()
    assert b.parent == mmd.armature(a), "attach_meshes no longer re-parents other models; update the docs"


def test_weights_and_validate():
    root = fresh()
    mesh = mmd.meshes(root)[0]
    for name in ("頭", "首", "上半身", "下半身", "センター"):
        mesh.vertex_groups[name].add([0], 0.2, "ADD")
    assert any("more than 4" in p for p in mmd.validate(root))
    mmd.select(mesh)
    bpy.ops.object.vertex_group_limit_total(group_select_mode="BONE_DEFORM", limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="BONE_DEFORM", lock_active=False)
    assert not any("more than 4" in p for p in mmd.validate(root))
    assert "mmd_edge_scale" in mesh.vertex_groups


def test_materials():
    root = fresh(append=True)
    mesh = mmd.meshes(root)[0]
    mmd.select(mesh)
    material = mesh.active_material
    attach = lambda: bpy.ops.mmd_tools_append.attach_material_adjuster(adjuster_name="Wet Adjuster")
    assert raises(RuntimeError, attach), "adjusters now accept the MMD shader; update the docs"
    last = mesh.data.materials[-1]
    # The copy operator reads the preset *property*, which tune_material() does not set.
    bpy.ops.mmd_tools_append.tune_material(material="MATERIAL_TOON_SHADER")
    bpy.ops.mmd_tools_append.copy_tune_material_settings(to_active=True)
    assert last.mmd_tools_append_material.thumbnails == "MATERIAL_RESET"
    material.mmd_tools_append_material.thumbnails = "MATERIAL_TOON_SHADER"
    bpy.ops.mmd_tools_append.copy_tune_material_settings(to_active=True)
    assert last.mmd_tools_append_material.thumbnails == "MATERIAL_TOON_SHADER"
    output = next(n for n in last.node_tree.nodes if n.type == "OUTPUT_MATERIAL")
    assert output.inputs[0].links[0].from_node.name != "mmd_shader"
    for i in range(len(mesh.data.materials)):
        mesh.active_material_index = i
        bpy.ops.mmd_tools_append.tune_material(material="MATERIAL_RESET")
    mesh.mmd_tools_append_global_toon_sphere.toon_fac = 0.25
    assert abs(material.node_tree.nodes["mmd_shader"].inputs["Toon Tex Fac"].default_value - 0.25) < 1e-5

    mmd.select(root)
    bpy.ops.mmd_tools.edge_preview_setup(action="CREATE")
    assert "mmd_edge_preview" in mesh.modifiers
    bpy.ops.mmd_tools.edge_preview_setup(action="CLEAN")

    material.surface_render_method = "BLENDED"
    mmd.select(mesh)
    bpy.ops.mmd_tools.convert_materials()
    nodes = material.node_tree.nodes
    assert "mmd_toon_tex" not in nodes
    principled = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    assert principled.inputs["IOR"].default_value == 1.0
    mesh.active_material_index = 0
    assert attach() == {"FINISHED"}
    bpy.ops.mmd_tools.convert_bsdf_materials()
    assert "mmd_shader" in nodes and "mmd_toon_tex" not in nodes

    light = bpy.data.objects.new("L", bpy.data.lights.new("L", "SUN"))
    light.data.use_shadow = False
    mesh.visible_shadow = False


def test_cloth_ribbon_trap():
    """Loose skirt bodies in SURFACE_DEFORM mode lose weights and gain no modifier."""
    root = fresh(append=True)
    mesh = mmd.meshes(root)[0]
    root.mmd_root.show_rigid_bodies = True
    bodies = [b for b in mmd.rigid_bodies(root) if "ｽｶｰﾄ" in b.mmd_rigid.bone]
    bone_name = bodies[0].mmd_rigid.bone
    assert bone_name in mesh.vertex_groups
    mmd.select(mesh, *bodies)
    bpy.ops.mmd_tools_append.convert_rigid_body_to_cloth(physics_mode="SURFACE_DEFORM")
    assert not [m for m in mesh.modifiers if m.type == "SURFACE_DEFORM"]
    assert bone_name not in mesh.vertex_groups


def test_pyramid():
    root = fresh("ルカ", append=True)
    mesh, arm = mmd.meshes(root)[0], mmd.armature(root)
    mmd.select(arm, mesh)
    bpy.ops.object.mode_set(mode="EDIT")
    for b in arm.data.edit_bones:
        b.select = b.select_head = b.select_tail = b.name in {"胸.L", "胸.R"}
    bpy.ops.mmd_tools_append.add_pyramid_mesh_by_breast_bone()
    bpy.ops.object.mode_set(mode="OBJECT")
    pyramids = [o for o in bpy.data.objects if o.name.startswith("physics_pyramid_cloth")]
    assert len(pyramids) == 2, pyramids
    mmd.select(arm, mesh, *pyramids)
    bpy.ops.mmd_tools_append.convert_pyramid_mesh_to_cloth()
    s = pyramids[0].mmd_tools_append_pyramid_cloth_settings
    got = [round(v, 2) for v in (s.string_pin_weight, s.apex_pin_weight, s.base_pin_weight, s.time_scale)]
    assert got == [0.8, 0.4, 1.0, 0.5], got


def test_convert_foreign_rig():
    """A renamed, English, non-MMD skeleton becomes a model that plays a stock VMD."""
    fresh(None, append=True, rigify=True)
    bpy.ops.object.armature_basic_human_metarig_add()
    arm = bpy.context.object
    bpy.ops.mesh.primitive_cube_add(size=0.3, location=(0, 0, 1))
    body = bpy.context.object
    group = body.vertex_groups.new(name="spine")
    group.add(range(8), 1, "REPLACE")
    body.modifiers.new("Armature", "ARMATURE").object = arm
    body.parent = arm
    mmd.select(arm)
    bpy.ops.mmd_tools_append.humanoid_initialize()
    bpy.ops.mmd_tools_append.humanoid_detect(finger_count=5)
    settings = arm.mmd_tools_append_humanoid_settings
    slots = {item.name: [s.bone_name for s in item.slots] for f in settings.frames for item in f.items}
    assert not any(any(v) for v in slots.values()), "detection now works without fingers; update the docs"
    by_name = {"Hips": ["spine"], "Spine": ["spine.001"], "Chest": ["spine.002"], "Neck": ["spine.004"], "Head": ["spine.006"]}
    pairs = {"Shoulder": "shoulder", "UpperArm": "upper_arm", "LowerArm": "forearm", "Hand": "hand", "UpperLeg": "thigh", "LowerLeg": "shin", "Foot": "foot", "Toe": "toe"}
    by_name.update({k: [v + ".L", v + ".R"] for k, v in pairs.items()})
    for f in settings.frames:
        for item in f.items:
            for slot, bone_name in zip(item.slots, by_name.get(item.name, [])):
                slot.bone_name = bone_name
    bpy.ops.mmd_tools_append.humanoid_rename(convert_armature=True, use_leg_ik=True, add_eye=False)
    root = mmd.root_of(arm)
    names = set(mmd.bone_map(root))
    print("BONES", sorted(names)[:80])
    for wanted in ("上半身", "下半身", "左腕", "右ひじ", "左足", "左足ＩＫ"):
        assert mmd.bone(wanted, root)
    for pb in mmd.armature(root).pose.bones:
        if not pb.is_mmd_shadow_bone and not pb.mmd_bone.name_j:
            pb.mmd_bone.name_j = pb.name
    root.mmd_root.name = "Converted"
    summary = mmd.export_model(os.path.join(OUT, "converted.pmx"), root)
    assert "左足ＩＫ" in summary["bones"], summary["bones"]
    mmd.import_motion(VMD, root, start=1)
    assert len(mmd.armature(root).animation_data.action.fcurves) > 100


def test_detect_with_fingers():
    """The detector starts from the hands, so it needs finger bones."""
    fresh(None, append=True, rigify=True)
    bpy.ops.object.armature_human_metarig_add()
    arm = bpy.context.object
    bpy.ops.mmd_tools_append.humanoid_initialize()
    bpy.ops.mmd_tools_append.humanoid_detect(finger_count=5)
    slots = {i.name: [s.bone_name for s in i.slots] for f in arm.mmd_tools_append_humanoid_settings.frames for i in f.items}
    print("DETECTED", slots)
    assert slots["UpperArm"] == ["upper_arm.L", "upper_arm.R"], slots
    assert slots["UpperLeg"] == ["thigh.L", "thigh.R"], slots


def test_rigify():
    root = fresh(append=True, rigify=True)
    arm = mmd.armature(root)
    mmd.select(arm)
    bpy.ops.mmd_tools_append.mmd_armature_add_metarig(is_clean_armature=True)
    metarig = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o.name.startswith("metarig"))
    mmd.select(metarig)
    bpy.ops.pose.rigify_generate()
    rig = next(o for o in bpy.data.objects if o.type == "ARMATURE" and "rig_id" in o.data)
    mmd.select(arm, rig)
    bpy.ops.mmd_tools_append.mmd_rigify_mmd_focused_integrate(is_join_armatures=True)
    bones = mmd.armature(root).pose.bones
    torso = bones["torso"]
    for name in ("bind_mmd", "eye_mmd", "leg_l_mmd", "leg_r_mmd", "toe_l_mmd", "toe_r_mmd"):
        assert f"mmd_append_{name}_rigify" in torso, list(torso.keys())
    assert "IK_FK" in bones["upper_arm_parent.L"] and "IK_FK" in bones["thigh_parent.L"]
    expected = {"センター": "center", "上半身": "spine_fk.002", "下半身": "spine_fk.001", "左腕": "upper_arm_fk.L", "左足ＩＫ": "foot_ik.L", "頭": "head"}
    for japanese, control in expected.items():
        assert mmd.bone(japanese, root).name == control
    mmd.import_motion(VMD, root, start=1)
    motion = mmd.export_motion(os.path.join(OUT, "rig.vmd"), root)
    assert motion["bones"]["左足ＩＫ"] > 1


def test_surgery():
    root = fresh()
    total = len(mmd.bone_map(root))
    arm = mmd.pose_mode(root, ["頭"])
    bpy.ops.mmd_tools.model_separate_by_bones(separate_armature=True, include_descendant_bones=True)
    head = next(r for r in mmd.models() if r != root)
    head_arm = mmd.armature(head)
    mmd.select(arm, head_arm)
    bpy.ops.object.mode_set(mode="POSE")
    for a, wanted in ((arm, "首"), (head_arm, "頭")):
        for pb in a.pose.bones:
            mmd._set_bone_select(pb, pb.name == wanted)
    arm.data.bones.active = arm.data.bones["首"]
    bpy.ops.mmd_tools.model_join_by_bones(join_type="OFFSET")
    assert len(mmd.models()) == 1 and len(mmd.bone_map(root)) == total
    assert arm.data.bones["頭"].parent.name == "首"


def test_camera():
    fresh(None)
    scene = bpy.context.scene
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.rotation_euler = (1.5, 0, 0)
    for frame, x in ((1, 0), (20, 2)):
        cam.location = (x, -5, 1)
        cam.keyframe_insert("location", frame=frame)
    scene.frame_start, scene.frame_end = 1, 20
    mmd.select(cam)
    bpy.ops.mmd_tools.convert_to_mmd_camera(bake_animation="ALL", scale=0.08)
    path = os.path.join(OUT, "cam.vmd")
    assert mmd.export_motion(path, bpy.context.object.parent)["camera"] == 20
    new = bpy.data.objects.new("New", bpy.data.cameras.new("New"))
    scene.collection.objects.link(new)
    mmd.import_motion(path, new, start=1)
    assert scene.camera == cam, "import now sets the scene camera; update the docs"
    scene.frame_set(20)
    assert (new.matrix_world.translation - cam.matrix_world.translation).length < 0.01


def test_preview_render():
    root = fresh()
    mmd.rotate("左腕", "Y", 20)
    for framing in ("full", "face"):
        mmd.setup_preview(root, (240, 320), framing, samples=4)
        path = mmd.render_still(os.path.join(OUT, framing + ".png"))
        image = bpy.data.images.load(path)
        pixels = image.pixels[:]
        corner, count = pixels[:3], 0
        for i in range(0, len(pixels), 4):
            count += max(abs(pixels[i + k] - corner[k]) for k in range(3)) > 0.03
        share = count / (240 * 320)
        print("COVERAGE", framing, round(share, 3))
        assert 0.1 < share, f"{framing}: model fills {share:.0%} of the frame"
        print("IMAGE", path)


def material_with(alpha):
    """The first textured material of the current model, with this MMD alpha."""
    material = next(m for m in mmd.materials().values() if m.node_tree.nodes["mmd_shader"].inputs["Base Alpha"].is_linked)
    material.mmd_material.alpha = alpha
    return material


def test_hidden_parts_stay_hidden():
    def principled_alpha(material):
        socket = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Alpha"]
        node = socket.links[0].from_node if socket.is_linked else None
        return node.inputs[1].default_value if node and node.type == "MATH" else None if node else socket.default_value

    fresh()
    hidden = material_with(0.0)
    mmd.select(*mmd.meshes())
    bpy.ops.mmd_tools.convert_materials(use_principled=True, clean_nodes=True)
    assert principled_alpha(hidden) is None, "the operator keeps material alpha now; simplify convert_to_principled"

    root = fresh()
    hidden = material_with(0.0)
    assert mmd.convert_to_principled(root) == [hidden]
    assert principled_alpha(hidden) == 0

    # A material morph that shows the part is baked into the conversion.
    root = fresh()
    shown = material_with(0.0)
    morph = root.mmd_root.material_morphs.add()
    morph.name = "ON"
    offset = morph.data.add()
    offset.related_mesh = mmd.meshes(root)[0].data.name
    offset.material = shown.name
    offset.offset_type = "ADD"
    offset.diffuse_color = (0, 0, 0, 1)
    mmd.bind_morphs(root)
    assert mmd.material_alpha(root)[shown] == 0
    mmd.set_morph("ON", 1.0, root)
    assert mmd.material_alpha(root)[shown] == 1
    assert mmd.convert_to_principled(root) == []


def test_mmd_shading_is_reversible():
    fresh()

    def links():
        return {(tree.name, l.from_node.name, l.from_socket.name, l.to_node.name, l.to_socket.identifier) for tree in (bpy.data.node_groups["MMDTexUV"], bpy.data.node_groups["MMDShaderDev"]) for l in tree.links}

    before = links()
    mmd.set_mmd_shading()
    mmd.set_mmd_shading(unlit=False)
    mmd.set_mmd_shading()
    assert links() != before
    mmd.reset_mmd_shading()
    assert links() == before


def test_drivers_after_late_enable():
    """A .blend loaded before the add-on is enabled, as `blender --factory-startup x.blend` does."""
    import subprocess

    root = fresh()
    morph = root.mmd_root.group_morphs.add()
    morph.name = "G"
    item = morph.data.add()
    item.morph_type, item.name, item.factor = "vertex_morphs", "まばたき", 1.0
    mmd.bind_morphs(root)
    path = os.path.join(OUT, "late.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    code = f"""
import sys; sys.dont_write_bytecode = True; sys.path.insert(0, {os.path.dirname(mmd.__file__)!r})
import bpy, mmdlib as mmd
def dead(): return sum(not c.driver.is_valid for k in bpy.data.shape_keys if k.animation_data for c in k.animation_data.drivers)
found = dead(); mmd.ensure_addons(); mmd.set_morph("G", 1.0); bpy.context.view_layer.update()
print("LATE", found, dead(), round(mmd.meshes()[0].evaluated_get(bpy.context.evaluated_depsgraph_get()).data.shape_keys.key_blocks["まばたき"].value, 3))
"""
    script = os.path.join(OUT, "late.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(code)
    result = subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", path, "--python", script], capture_output=True, text=True, encoding="utf-8", errors="replace")
    line = next((x for x in result.stdout.splitlines() if x.startswith("LATE")), result.stdout[-800:] + result.stderr[-800:])
    print(line)
    _, found, left, value = line.split()
    assert int(found) > 0, "drivers survive a late enable now; repair_drivers may be unnecessary"
    assert int(left) == 0 and float(value) == 1.0


def test_looks():
    for look in mmd.LOOKS:
        root = fresh(append=look in ("flat", "toon"))
        mmd.setup_look(root, look, resolution=(160, 240), samples=4)
        image = bpy.data.images.load(mmd.render_still(os.path.join(OUT, look + ".png")))
        pixels = image.pixels[:]
        values = [sum(pixels[i : i + 3]) / 3 for i in range(0, len(pixels), 4)]
        burnt = sum(v > 0.99 for v in values) / len(values)
        spread = max(values) - min(values)
        print("LOOK", look, bpy.context.scene.render.engine, "burnt", round(burnt, 3), "spread", round(spread, 2))
        assert spread > 0.3 and burnt < 0.1


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    tests = {k[5:]: v for k, v in globals().items() if k.startswith("test_")}
    failed = []
    for name in ARGS[1:] or tests:
        try:
            tests[name]()
            print(f"PASS {name}")
        except Exception:
            failed.append(name)
            print(f"FAIL {name}\n{traceback.format_exc()}")
    print(f"RESULT {len(failed)} failed: {failed}" if failed else "RESULT all passed")
    if failed:
        raise SystemExit(1)


main()
