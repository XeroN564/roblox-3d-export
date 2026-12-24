"""Check a .blend against Roblox mesh limits, then export it as GLB.

Usage: blender -b --python-exit-code 1 model.blend -P roblox_export.py -- model.glb
Test:  blender -b --python-exit-code 1 --factory-startup -P roblox_export.py -- --test
"""
import os
import sys
import tempfile

import bpy

MAX_TRIANGLES = 20_000  # per mesh, Roblox general mesh specification


def problems(scene):
    """Return the reasons Roblox would reject or misrender this scene."""
    found = []
    meshes = [o for o in scene.objects if o.type == "MESH"]
    if not meshes:
        return ["scene has no mesh objects"]
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in meshes:
        # Evaluated, so modifiers such as Subdivision and Mirror are counted.
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        mesh.calc_loop_triangles()
        triangles = len(mesh.loop_triangles)
        if triangles == 0:
            found.append(f"{obj.name}: mesh has no faces")
        elif triangles > MAX_TRIANGLES:
            found.append(f"{obj.name}: {triangles} triangles, limit is {MAX_TRIANGLES}")
        if not mesh.uv_layers:
            found.append(f"{obj.name}: no UV map, textures will not work")
        print(f"{obj.name}: {triangles} triangles")
        evaluated.to_mesh_clear()
    return found


def export(path):
    found = problems(bpy.context.scene)
    if found:
        sys.exit("NOT EXPORTED\n" + "\n".join(f"- {p}" for p in found))
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", export_apply=True, use_active_scene=True
    )
    print(f"Exported {path}")


def test():
    scene = bpy.context.scene
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj)
    assert problems(scene) == ["scene has no mesh objects"]

    bpy.ops.mesh.primitive_cube_add()
    cube = bpy.context.object
    assert problems(scene) == []
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "cube.glb")
        export(path)
        with open(path, "rb") as file:
            assert file.read(4) == b"glTF"

    modifier = cube.modifiers.new("Subdivision", "SUBSURF")
    modifier.levels = 6  # 6 faces * 4^6 * 2 = 49152 triangles
    bpy.context.view_layer.update()
    assert "49152 triangles" in problems(scene)[0]

    cube.modifiers.clear()
    cube.data.uv_layers.remove(cube.data.uv_layers[0])
    bpy.context.view_layer.update()
    assert "no UV map" in problems(scene)[0]
    print("All tests passed")


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if args == ["--test"]:
        test()
    elif len(args) == 1 and args[0].endswith(".glb"):
        export(os.path.abspath(args[0]))
    else:
        sys.exit(__doc__)
