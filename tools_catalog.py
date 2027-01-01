"""Read-only catalog for the 26 observed English TINA9 Tools commands."""
from collections import Counter, defaultdict

import winui as ui

# Store paths, not the command numbers of a specific TINA build.
_ENTRIES = (
    ('diagram_window', 'Diagram Window', 'open', 'Open the diagram window.'),
    ('equation_editor', 'Equation Editor', 'open', 'Open the equation editor.'),
    ('interpreter', 'Interpreter', 'open', 'Open the interpreter.'),
    ('netlist_editor', 'Netlist Editor', 'open', 'Open the netlist editor.'),
    ('logic_design', 'Logic Design...', 'open', 'Open logic design.'),
    ('filter_design', 'Filter Design...', 'open', 'Open filter design.'),
    ('flowchart_editor', 'Flowchart Editor', 'open', 'Open the flowchart editor.'),
    ('component_explorer', 'Component Explorer...', 'open', 'Open the component explorer.'),
    ('component_bar_editor', 'Component Bar Editor...', 'open', 'Open the component bar editor.'),
    ('find_component', 'Find Component...', 'open', 'Open component search.'),
    ('reread_symbol_database', 'Re-read symbol database', 'library', 'Reload the symbol database.'),
    ('recompile_library', 'Re-compile Library', 'library', 'Recompile the component library.'),
    ('rebuild_library', 'Re-build Library', 'library', 'Rebuild the component library.'),
    ('new_macro_wizard', 'New Macro Wizard...', 'open', 'Open the new macro wizard.'),
    ('edit_macro_properties', 'Edit Macro Properties...', 'open', 'Open the macro property editor.'),
    ('export_macro', 'Export Macro...', 'open', 'Open macro export.'),
    ('design_tool', 'Design Tool', 'open', 'Open the design tool.'),
    ('pcb_component_wizard', 'PCB Component Wizard...', 'open', 'Open the PCB component wizard.'),
    ('footprint_name_editor', 'Footprint Name Editor...', 'open', 'Open the footprint name editor.'),
    ('renumber_components', 'Renumber Components', 'document', 'Renumber schematic components.'),
    ('pcb_design', 'PCB Design...', 'open', 'Open PCB design.'),
    ('backannotate', 'Backannotate...', 'document', 'Backannotate PCB changes to the schematic.'),
    ('lock_schematic_editor', 'Lock Schematic Editor', 'toggle', 'Toggle the schematic editor lock.'),
    ('dock_netlist_editor', 'Dock Netlist Editor', 'toggle', 'Toggle netlist editor docking.'),
    ('protect_circuit', 'Protect Circuit...', 'protection', 'Open circuit protection.'),
    ('unprotect_circuit', 'Unprotect Circuit...', 'protection', 'Open circuit unprotection.'),
)

ROUTES = {'tina_tools_' + suffix: dict(path='Tools/' + label, kind=kind, description=desc)
          for suffix, label, kind, desc in _ENTRIES}

MF_BYCOMMAND = 0
MF_DISABLED_OR_GRAYED = 3
MF_CHECKED = 8


def _validate(w):
    ui.require(w and w == getattr(ui, 'editor', None) and ui.pid(w) > 0
               and ui.pid(w) == getattr(ui, 'process', None)
               and ui.caption(w, 1) == 'TSchematicEditor', 'Expected the selected TINA editor')


def catalog(w):
    """Resolve each path and ID globally. Foreground is reported separately."""
    _validate(w)
    u = ui.u
    menu = u.GetMenu(w)
    by_path = defaultdict(list)
    ids = Counter()
    for item in ui.actions(w):
        by_path[item[0]].append(item)
        ids[item[1]] += 1
    ready = bool(ui.visible(w) and u.IsWindowEnabled(w) and not u.IsIconic(w))
    foreground = u.GetForegroundWindow() == w
    result = []
    for name, route in ROUTES.items():
        matches = by_path.get(route['path'], [])
        ident = checked = None
        enabled = supported = False
        if len(matches) != 1:
            reason = 'ambiguous_path' if matches else 'missing'
        else:
            _, ident, _, active, permitted = matches[0]
            supported = bool(permitted and 0 < ident < 65536)
            unique = ids[ident] == 1
            flags = u.GetMenuState(menu, ident, MF_BYCOMMAND) if menu and unique and supported else -1
            if flags not in (-1, 0xffffffff):
                checked = bool(flags & MF_CHECKED)
                enabled = bool(active and not flags & MF_DISABLED_OR_GRAYED)
            reason = ('ambiguous_id' if not unique else 'unsupported' if not supported else
                      'unknown_state' if checked is None else 'disabled' if not enabled else
                      'window_blocked' if not ready else '')
        result.append(dict(name=name, **route, id=ident, enabled=enabled, supported=supported,
                           checked=checked, available=not reason, foreground=foreground,
                           blocked_by=reason))
    _validate(w)
    ui.require(u.GetMenu(w) == menu, 'Menu changed. Read the catalog again.')
    return result
