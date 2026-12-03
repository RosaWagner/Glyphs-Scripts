# MenuTitle: Populate Background With Path
# -*- coding: utf-8 -*-
__doc__ = """
Copies the decomposed outlines of selected glyphs into their backgrounds, in every master.
"""

from GlyphsApp import Glyphs

VERSION = "1.0.0"  # major.minor.patch — bump with every change: patch = fix, minor = new option / behaviour

font = Glyphs.font

# Get selected layers
selectedLayers = font.selectedLayers

if not selectedLayers:
    Glyphs.showMacroWindow()
    print("No glyphs selected.")
    raise SystemExit

# Get unique glyphs from selected layers
selectedGlyphs = list({layer.parent for layer in selectedLayers})

# Disable UI updates for performance
font.disableUpdateInterface()

try:
    for glyph in selectedGlyphs:
        for master in font.masters:
            layer = glyph.layers[master.id]
            if not layer:
                continue

            # Capture the original state of the foreground
            # (layer.paths/.components are read-only filtered views of layer.shapes,
            # so copies must be re-appended to .shapes, not to .paths/.components)
            original_shapes = [s.copy() for s in layer.shapes]
            original_anchors = [a.copy() for a in layer.anchors]

            # Clear any existing background content (shapes and anchors)
            for i in range(len(layer.background.shapes) - 1, -1, -1):
                layer.background.shapes.pop(i)
            for anchor_name in [a.name for a in layer.background.anchors]:
                del layer.background.anchors[anchor_name]

            # Decompose all components in the foreground layer
            layer.decomposeComponents()

            # Capture decomposed geometry and anchors for the background
            decomposed_shapes = [s.copy() for s in layer.shapes]
            decomposed_anchors = [a.copy() for a in layer.anchors]

            # Restore the foreground to its original shapes and anchors
            for i in range(len(layer.shapes) - 1, -1, -1):
                layer.shapes.pop(i)
            for anchor_name in [a.name for a in layer.anchors]:
                del layer.anchors[anchor_name]

            for shape in original_shapes:
                layer.shapes.append(shape)
            for anchor in original_anchors:
                layer.anchors.append(anchor)

            # Move decomposed content (paths + anchors) to the background
            for shape in decomposed_shapes:
                layer.background.shapes.append(shape)
            for anchor in decomposed_anchors:
                layer.background.anchors.append(anchor)

    print("Done.")

finally:
    # Re-enable UI updates
    font.enableUpdateInterface()
