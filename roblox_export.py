"""Check a .blend against Roblox mesh limits, then export it as GLB.

Usage: blender -b --python-exit-code 1 model.blend -P roblox_export.py -- model.glb [--grok]
Test:  blender -b --python-exit-code 1 --factory-startup -P roblox_export.py -- --test

--grok sends the problem list to the xAI API (paid, needs XAI_API_KEY) and prints
Grok's suggested fixes.
"""
import http.server
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request

import bpy

MAX_TRIANGLES = 20_000  # per mesh, Roblox general mesh specification
GROK_URL = "https://api.grok.com/v1/responses"
GROK_MODEL = "grok-4.7"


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


def ask_grok(found, key):
    """Return Grok's suggested Blender fixes for the problems found."""
    body = {
        "model": GROK_MODEL,
        "store": False,
        "instructions": "You help Roblox creators fix models in Blender. For each "
        "problem, give one short, concrete fix using Blender's own tools. Plain text.",
        "input": "\n".join(found),
    }
    request = urllib.request.Request(
        GROK_URL,
        json.dumps(body).encode(),
        {"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        output = json.load(response)["output"]
    return "".join(
        part["text"]
        for item in output
        if item["type"] == "message"
        for part in item["content"]
        if part["type"] == "output_text"
    )


def export(path, grok=False):
    found = problems(bpy.context.scene)
    if found:
        print("NOT EXPORTED\n" + "\n".join(f"- {p}" for p in found))
        if grok:
            key = os.environ.get("XAI_API_KEY")
            if not key:
                sys.exit("--grok needs the XAI_API_KEY environment variable")
            try:
                print("\nGrok suggests:\n" + ask_grok(found, key))
            except urllib.error.HTTPError as error:
                detail = error.read().decode(errors="replace")
                print(f"\nGrok request failed: {error}\n{detail}")
            except (OSError, ValueError, KeyError) as error:
                print(f"\nGrok request failed: {error}")
        sys.exit(1)
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", export_apply=True, use_active_scene=True
    )
    print(f"Exported {path}")


def test_grok():
    global GROK_URL
    seen = {}

    class FakeGrok(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            seen["key"] = self.headers["Authorization"]
            length = int(self.headers["Content-Length"])
            seen["body"] = json.loads(self.rfile.read(length))
            text = {"type": "output_text", "text": "Use Decimate"}
            output = [{"type": "reasoning"}, {"type": "message", "content": [text]}]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"output": output}).encode())

    server = http.server.HTTPServer(("127.0.0.1", 0), FakeGrok)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    real_url, GROK_URL = GROK_URL, f"http://127.0.0.1:{server.server_port}"
    try:
        assert ask_grok(["Cube: no UV map"], "test-key") == "Use Decimate"
    finally:
        GROK_URL = real_url
        server.shutdown()
    assert seen["key"] == "Bearer test-key"
    assert seen["body"]["input"] == "Cube: no UV map"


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

    test_grok()
    print("All tests passed")


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    grok = "--grok" in args
    args = [a for a in args if a != "--grok"]
    if args == ["--test"]:
        test()
    elif len(args) == 1 and args[0].endswith(".glb"):
        export(os.path.abspath(args[0]), grok)
    else:
        sys.exit(__doc__)
