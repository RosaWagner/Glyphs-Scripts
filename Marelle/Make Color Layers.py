#MenuTitle: Make Color Layers
from GlyphsApp import GSComponent, Glyphs
import traceback

TARGET_COLORS = {4, 7}


def is_eligible_for_color_layers(glyph):
	if not glyph.export:
		return False
	if glyph.name.startswith("_"):
		return False
	if glyph.color is None:
		return False
	return True


def has_color_palette_layer(glyph, master_id, palette_value):
	if glyph.layers is None:
		return False
	for layer in glyph.layers:
		if layer.layerId == master_id:
			continue
		if layer.associatedMasterId != master_id:
			continue
		attributes = layer.attributes or {}
		if attributes.get("colorPalette") == palette_value:
			return True
	return False


def set_fixed_width_on_smart_components(font, layer, width_value):
	updated_components = 0

	for component in layer.components:
		smart_values = component.smartComponentValues
		if smart_values is None:
			continue

		component_glyph = component.component
		if component_glyph is None:
			component_glyph = font.glyphs[component.componentName]
		if component_glyph is None:
			continue

		try:
			width_axis = component_glyph.smartComponentAxes["Width"]
		except Exception:
			continue

		smart_values[width_axis.id] = width_value
		updated_components += 1

	return updated_components


def _expand_stroke_with_offset_filter(layer):
	try:
		offset_filter = Glyphs.filters["GlyphsFilterOffsetCurve"]
	except Exception:
		return False

	if offset_filter is None:
		return False

	filter_objects = [offset_filter]
	if hasattr(offset_filter, "alloc") and hasattr(offset_filter, "init"):
		try:
			filter_objects.append(offset_filter.alloc().init())
		except Exception:
			pass

	for filter_obj in filter_objects:
		# Signature variant seen in Glyphs 3 builds.
		method_name = "offsetLayer_offsetX_offsetY_makeStroke_autoStroke_position_metrics_error_shadow_capStyle_keepCompatibleOutlines_"
		method = getattr(filter_obj, method_name, None)
		if callable(method):
			try:
				method(layer, 0.0, 0.0, True, True, 0.5, None, None, None, 0, True, None)
				return True
			except Exception:
				pass

		# Older/newer variants may expose different selector names.
		fallback_method = getattr(filter_obj, "runFilterWithLayer_error_", None)
		if callable(fallback_method):
			try:
				fallback_method(layer, None)
				return True
			except Exception:
				pass

	return False


def _flatten_outlines_remove_overlap(layer):
	method_name = "flattenOutlinesRemoveOverlap_origHints_secondaryPath_extraHandles_error_"
	method = getattr(layer, method_name, None)
	if not callable(method):
		return False

	try:
		method(False, None, None, None, None)
		return True
	except Exception:
		return False


def finalize_star_color_layer(layer, components_already_decomposed=False):
	# Convert stroked paths into filled outlines and normalize resulting geometry.
	if not components_already_decomposed:
		layer.decomposeComponents()
	if len(layer.paths) == 0:
		# Some glyphs/layers can be empty after decomposition (anchors only, etc.).
		return

	expanded = _flatten_outlines_remove_overlap(layer)
	if not expanded and hasattr(layer, "expandStroke"):
		try:
			layer.expandStroke()
			expanded = True
		except Exception:
			expanded = False
	if not expanded:
		expanded = _expand_stroke_with_offset_filter(layer)
	if not expanded:
		glyph_name = "<unknown>"
		if layer.parent is not None and hasattr(layer.parent, "name"):
			glyph_name = layer.parent.name
		layer_name = layer.name if layer.name is not None else "<unnamed>"
		print(
			f"WARNING: could not expand strokes on glyph '{glyph_name}' layer '{layer_name}'. "
			"Tried flattenOutlines..., GSLayer.expandStroke(), and GlyphsFilterOffsetCurve."
		)
	layer.removeOverlap()
	layer.correctPathDirection()


def main():
	font = Glyphs.font
	if font is None:
		raise RuntimeError("No open font. Open MarelleLIGNES in Glyphs first.")

	changed_glyphs = []
	decomposed_components = 0
	corrected_layers = 0
	recolored_glyphs = 0
	created_third_layers = 0
	created_first_layers = 0
	created_second_layers = 0
	created_combining_accent_layers = 0
	finalized_star_layers = 0
	added_master_baseline_components = 0
	added_master_lines_components = 0
	updated_width_components = 0

	try:
		font.disableUpdateInterface()
		Glyphs.showMacroWindow()
		Glyphs.clearLog()

		eligible_glyphs = [glyph for glyph in font.glyphs if is_eligible_for_color_layers(glyph)]
		eligible_names = [glyph.name for glyph in eligible_glyphs]

		print(
			f"Eligible glyphs for color layers ({len(eligible_names)}):"
		)
		for glyph_name in eligible_names:
			print(glyph_name)

		for glyph in font.glyphs:
			if glyph.color not in TARGET_COLORS:
				continue

			glyph_changed = False
			for master in font.masters:
				layer = glyph.layers[master.id]
				if layer is None:
					continue

				component_count = len(layer.components)
				if component_count == 0:
					continue

				layer.decomposeComponents()
				layer.correctPathDirection()
				decomposed_components += component_count
				corrected_layers += 1
				glyph_changed = True

			if glyph_changed:
				if glyph.color != 6:
					glyph.color = 6
					recolored_glyphs += 1
				changed_glyphs.append(glyph.name)

		if font.glyphs["_part.baseline"] is None:
			raise RuntimeError("Missing required glyph '_part.baseline'.")
		if font.glyphs["_part.lines"] is None:
			raise RuntimeError("Missing required glyph '_part.lines'.")

		for glyph in eligible_glyphs:
			for master in font.masters:
				master_layer = glyph.layers[master.id]
				if master_layer is None:
					continue

				if has_color_palette_layer(glyph, master.id, 0):
					continue

				new_layer = master_layer.copy()
				new_layer.layerId = None
				new_layer.associatedMasterId = master.id
				new_layer.attributes["colorPalette"] = 0

				# Keep metrics/guides but remove all outlines/components from this layer.
				new_layer.shapes = []

				baseline_component = GSComponent("_part.baseline")
				baseline_component.automaticAlignment = False
				new_layer.shapes.append(baseline_component)

				glyph.layers.append(new_layer)
				created_first_layers += 1

		for glyph in eligible_glyphs:
			for master in font.masters:
				master_layer = glyph.layers[master.id]
				if master_layer is None:
					continue

				if has_color_palette_layer(glyph, master.id, 1):
					continue

				new_layer = master_layer.copy()
				new_layer.layerId = None
				new_layer.associatedMasterId = master.id
				new_layer.attributes["colorPalette"] = 1

				# Keep metrics/guides but remove all outlines/components from this layer.
				new_layer.shapes = []

				lines_component = GSComponent("_part.lines")
				lines_component.automaticAlignment = False
				new_layer.shapes.append(lines_component)

				glyph.layers.append(new_layer)
				created_second_layers += 1

		for glyph in eligible_glyphs:
			for master in font.masters:
				master_layer = glyph.layers[master.id]
				if master_layer is None:
					continue

				if has_color_palette_layer(glyph, master.id, "*"):
					continue

				new_layer = master_layer.copy()
				new_layer.layerId = None
				new_layer.associatedMasterId = master.id
				new_layer.attributes["colorPalette"] = "*"
				glyph.layers.append(new_layer)
				new_layer.decomposeComponents()
				finalize_star_color_layer(new_layer, components_already_decomposed=True)
				created_third_layers += 1
				finalized_star_layers += 1

		# Add colorPalette="*" layer to all combining accents glyphs
		for glyph in font.glyphs:
			if "comb" not in glyph.name:
				continue

			for master in font.masters:
				master_layer = glyph.layers[master.id]
				if master_layer is None:
					continue

				if has_color_palette_layer(glyph, master.id, "*"):
					continue

				new_layer = master_layer.copy()
				new_layer.layerId = None
				new_layer.associatedMasterId = master.id
				new_layer.attributes["colorPalette"] = "*"
				glyph.layers.append(new_layer)
				new_layer.decomposeComponents()
				finalize_star_color_layer(new_layer, components_already_decomposed=True)
				created_combining_accent_layers += 1
				finalized_star_layers += 1

		for glyph in eligible_glyphs:
			for master in font.masters:
				master_layer = glyph.layers[master.id]
				if master_layer is None:
					continue

				existing_component_names = {comp.componentName for comp in master_layer.components}

				if "_part.baseline" not in existing_component_names:
					master_baseline_component = GSComponent("_part.baseline")
					master_baseline_component.automaticAlignment = False
					master_layer.shapes.append(master_baseline_component)
					added_master_baseline_components += 1

				if "_part.lines" not in existing_component_names:
					master_lines_component = GSComponent("_part.lines")
					master_lines_component.automaticAlignment = False
					master_layer.shapes.append(master_lines_component)
					added_master_lines_components += 1

		for glyph in font.glyphs:
			for layer in glyph.layers:
				updated_width_components += set_fixed_width_on_smart_components(
					font,
					layer,
					layer.width,
				)
	finally:
		font.enableUpdateInterface()

	Glyphs.redraw()

	print(
		f"OK: decomposed {decomposed_components} components in "
		f"{len(changed_glyphs)} glyphs (colors {sorted(TARGET_COLORS)}) "
		f"for master layers only in open font '{font.familyName}'. "
		f"Corrected path direction in {corrected_layers} layers. "
		f"Applied color label 6 to {recolored_glyphs} modified glyphs. "
		f"Created {created_third_layers} new third color layers (colorPalette='*') for eligible glyphs. "
		f"Created {created_combining_accent_layers} new colorPalette='*' layers for combining accents. "
		f"Expanded/merged/corrected {finalized_star_layers} newly created colorPalette='*' layers. "
		f"Created {created_first_layers} new first color layers (colorPalette=0). "
		f"Created {created_second_layers} new second color layers (colorPalette=1). "
		f"Added {added_master_baseline_components} '_part.baseline' and "
		f"{added_master_lines_components} '_part.lines' components to master layers. "
		f"Matched Width axis to layer width on {updated_width_components} smart components in all layers of the open font."
	)


if __name__ == "__main__":
	try:
		main()
	except Exception:
		print(traceback.format_exc())
		raise
