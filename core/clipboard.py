"""Paste replaces the selected text in every text field.

Tk on Linux (X11) keeps the selection when pasting with Ctrl+V and inserts the
clipboard next to it; on Windows and macOS the selection is replaced. ttk
fields already replace it. These class bindings give tk Entry and Text fields
(including those inside CustomTkinter widgets) the same behaviour everywhere.
Middle-click paste of the PRIMARY selection is not affected.
"""

# Same as Tk's own bindings, with the selection removed first. Fields that are
# read-only or disabled ignore both commands, so they stay unchanged.
_ENTRY_PASTE = """
    catch {
        set clip [::tk::GetSelection %W CLIPBOARD]
        catch {%W delete sel.first sel.last}
        %W insert insert $clip
        tk::EntrySeeInsert %W
    }
"""

_TEXT_PASTE = """
    if {![catch {::tk::GetSelection %W CLIPBOARD} clip]} {
        set auto [%W cget -autoseparators]
        if {$auto} {
            %W configure -autoseparators 0
            %W edit separator
        }
        catch {%W delete sel.first sel.last}
        %W insert insert $clip
        %W see insert
        if {$auto} {
            %W edit separator
            %W configure -autoseparators 1
        }
    }
"""


def install(root):
    root.tk.call('bind', 'Entry', '<<Paste>>', _ENTRY_PASTE)
    root.tk.call('bind', 'Text', '<<Paste>>', _TEXT_PASTE)
