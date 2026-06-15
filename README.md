# Grass Painter

A Blender add-on for painting grass (or any repeated mesh) across a surface. Click to place NxN groups of instances, with per-instance randomization of position, rotation, and scale. Supports multiple source models and optional per-instance ground detection via raycasting.

## Requirements

- Blender 2.90 or later

## Installation

1. Download `grasspainter.py`.
2. In Blender, go to **Edit > Preferences > Add-ons > Install**.
3. Select the file and enable the add-on.
4. The panel appears in the 3D Viewport sidebar under the **Grass Painter** tab.

## Usage

1. Select a mesh object you want to use as a grass model and click **+** in the panel to add it to the list. You can add multiple models — the painter picks one at random per instance.
2. Adjust brush settings: radius, density (NxN grid per click), spacing, and position randomness.
3. Set rotation and scale variation percentages as needed.
4. Enable **Detect ground per instance** if your terrain is uneven — this raycasts downward for each instance to snap it to the surface.
5. Click **Paint Grass** and left-click in the viewport to paint. Use **Shift+Scroll** to adjust the brush radius on the fly. Press **Esc** or right-click to stop.

## License

MIT
