# roblox-3d-export

A Blender script that checks a model against Roblox mesh limits and exports it as GLB, ready for the Roblox Studio 3D Importer.

It stops before exporting if a mesh:

- has more than 20,000 triangles (modifiers included)
- has no UV map
- has no faces

## Usage

Needs only Blender. On macOS, `blender` is `/Applications/Blender.app/Contents/MacOS/Blender`.

```bash
blender -b --python-exit-code 1 model.blend -P roblox_export.py -- model.glb
```

Then in Roblox Studio, open the **3D Importer** and pick `model.glb`. Check the size in the preview before importing.

## Test

```bash
blender -b --python-exit-code 1 --factory-startup -P roblox_export.py -- --test
```

## Limits

Made for static models: props, weapons, buildings. Rigs and animations are not checked.

## Türkçe

Blender modelini Roblox sınırlarına göre kontrol eder (mesh başına 20.000 üçgen, UV haritası), sorun yoksa GLB olarak dışa aktarır. Sorun varsa dosya yazmaz ve nedenini söyler.
