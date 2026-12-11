"""blender -b --python-exit-code 1 --python previs.py -- plan.json new-output-dir"""
import json
from pathlib import Path
import sys
import subprocess

import bpy
from mathutils import Vector


def render(plan_path, destination):
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    folder = Path(destination).resolve()
    folder.mkdir(parents=True, exist_ok=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    bpy.ops.mesh.primitive_cube_add(size=1.5, location=(0, 0, 0.75))
    for index, block in enumerate(plan["blocks"]):
        bpy.ops.object.camera_add()
        camera = bpy.context.object
        camera.name = block["shot_id"]
        if index == 0:
            scene.camera = camera
        marker = scene.timeline_markers.new(block["shot_id"], frame=block["first"])
        marker.camera = camera
        for frame, point in ((block["first"], block["camera_start"]), (block["last"], block["camera_end"])):
            camera.location = point
            camera.rotation_euler = (Vector((0, 0, 0.75)) - camera.location).to_track_quat("-Z", "Y").to_euler()
            camera.keyframe_insert(data_path="location", frame=frame)
            camera.keyframe_insert(data_path="rotation_euler", frame=frame)
    scene.frame_end = plan["blocks"][-1]["last"]
    scene.render.fps = plan["fps"]
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x, scene.render.resolution_y = 320, 180
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(folder / "frame-")
    bpy.ops.wm.save_as_mainfile(filepath=str(folder / "blockout.blend"))
    bpy.ops.render.render(animation=True)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-framerate", str(plan["fps"]),
                    "-start_number", "1", "-i", str(folder / "frame-%04d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(folder / "animatic.mp4")],
                   check=True)


if __name__ == "__main__":
    render(*sys.argv[sys.argv.index("--") + 1:])
