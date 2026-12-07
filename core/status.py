"""One colour scheme for every displayed state.

Green: on / joined / available. Red: off / left / unavailable.
Orange: unknown, not read yet or an in-between state.

Tables: Tk 9 colours only the state cell. Tk 8.6 (e.g. the system Python on
Debian 13) cannot colour a single cell, so the whole row's text takes the
colour of its main state instead.
"""
from core.theme import ACCENT_GREEN, ACCENT_RED, ACCENT_ORANGE

ON, OFF, UNKNOWN = 'on', 'off', 'unknown'
COLORS = {ON: ACCENT_GREEN, OFF: ACCENT_RED, UNKNOWN: ACCENT_ORANGE}
_TAGS = tuple(f'status-{kind}' for kind in COLORS)

# ACD states from core.call_center.STATES.
ACD = {'Available': ON, 'Sign-In': UNKNOWN, 'Wrap-Up': UNKNOWN,
       'Unavailable': OFF, 'Sign-Out': OFF}


def kind(value):
    """True/False/None (or an ACD state code) → ON/OFF/UNKNOWN."""
    if value is True:
        return ON
    if value is False:
        return OFF
    return ACD.get(value, UNKNOWN)


def color(value):
    return COLORS[kind(value)]


_cell_support = {}


def cells_supported(tree):
    """Whether this Tk can colour a single Treeview cell (Tk 8.7+/9)."""
    interp = str(tree.tk)
    if interp not in _cell_support:
        try:
            tree.tk.call(tree, 'tag', 'cell', 'has', _TAGS[0])
            _cell_support[interp] = True
        except Exception:
            _cell_support[interp] = False
    return _cell_support[interp]


def setup(tree):
    for kind_, colour in COLORS.items():
        tree.tag_configure(f'status-{kind_}', foreground=colour)


def paint(tree, item, cells, row=None):
    """Colour state cells of ``item``.

    ``cells`` maps column id → state value. ``row`` is the state that colours
    the whole row when single cells cannot be coloured (defaults to the first
    entry of ``cells``).
    """
    if cells_supported(tree):
        for column, value in cells.items():
            for tag in _TAGS:
                tree.tk.call(tree, 'tag', 'cell', 'remove', tag, (item, column))
            tree.tk.call(tree, 'tag', 'cell', 'add', f'status-{kind(value)}', (item, column))
        return
    if row is None and cells:
        row = next(iter(cells.values()))
    tags = [t for t in tree.item(item, 'tags') if t not in _TAGS]
    tree.item(item, tags=tags + [f'status-{kind(row)}'])
