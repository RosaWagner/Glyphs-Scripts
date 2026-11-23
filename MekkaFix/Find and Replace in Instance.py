#MenuTitle: Find and Replace in Instance Name
# -*- coding: utf-8 -*-
import vanilla
from GlyphsApp import Message

__doc__ = """
Replaces a substring in the style names of all instances in the current font,
and also updates the style linking (linkStyle) if it includes the same string.
"""

class FindReplaceUI(object):
    def __init__(self):
        self.w = vanilla.Window((360, 120), "Find and Replace in Instance Name")

        self.w.searchText = vanilla.EditText((15, 15, -15, 22), "", placeholder="String to find")
        self.w.replaceText = vanilla.EditText((15, 45, -15, 22), "", placeholder="Replace with")
        self.w.runButton = vanilla.Button((15, 80, -15, 30), "Replace", callback=self.replaceAction)

        self.w.open()

    def replaceAction(self, sender):
        searchFor = self.w.searchText.get().strip()
        replaceWith = self.w.replaceText.get()

        if not searchFor:
            Message("Input Error", "Please enter a string to find.")
            return

        font = Glyphs.font
        if not font:
            Message("No Font Open", "Please open a font to run this script.")
            return

        changedInstances = 0
        for instance in font.instances:
            originalName = instance.name or instance.styleName()
            newName = originalName
            newLinkStyle = instance.linkStyle

            # Rename the instance name
            if searchFor in originalName:
                newName = originalName.replace(searchFor, replaceWith)
                instance.setName_(newName)
                print(f"✅ Name: '{originalName}' → '{newName}'")
                changedInstances += 1
            else:
                print(f"⏩ Name unchanged: '{originalName}'")

            # Rename the linked style name, if set
            if newLinkStyle and searchFor in newLinkStyle:
                newLinked = newLinkStyle.replace(searchFor, replaceWith)
                instance.linkStyle = newLinked
                print(f"🔗 LinkStyle: '{newLinkStyle}' → '{newLinked}'")

        Message("Done", f"{changedInstances} instance name(s) updated (including linkStyle if applicable).")

FindReplaceUI()
