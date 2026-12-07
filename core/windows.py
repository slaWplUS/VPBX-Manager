"""Keep secondary windows above and next to the window that opened them."""
import re
from tkinter import TclError


def place_over(window, owner):
    """Centre ``window`` over ``owner`` (upper third), kept on screen."""
    window.update_idletasks()
    match = re.match(r'(\d+)x(\d+)', window.wm_geometry())
    width, height = (int(match.group(1)), int(match.group(2))) if match else (window.winfo_reqwidth(), window.winfo_reqheight())
    x = owner.winfo_rootx() + (owner.winfo_width() - width) // 2
    y = owner.winfo_rooty() + (owner.winfo_height() - height) // 3
    x = max(0, min(x, window.winfo_screenwidth() - width))
    y = max(0, min(y, window.winfo_screenheight() - height))
    # Raw Tk call: CTk's geometry() rescales sizes, positions are unscaled.
    window.wm_geometry(f'+{x}+{y}')


def bring_forward(window):
    """Show, raise and focus a window; safe if it was destroyed meanwhile."""
    try:
        if not window.winfo_exists():
            return
        window.deiconify()
        window.lift()
        window.focus_force()
    except TclError:
        pass
