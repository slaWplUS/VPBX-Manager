"""Shared colours and widget defaults for the VPBX desktop console."""
BG_APP = "#F3F6F8"
BG_NAV = "#172B3A"
BG_FRAME = "#FFFFFF"
BG_INPUT = "#FFFFFF"
BG_HEADER_BAR = "#FFFFFF"
ROW_A = "#FFFFFF"
ROW_B = "#F3F7F9"
SEP_COLOR = "#DCE4E9"
TEXT_PRIMARY = "#20313F"
TEXT_SECONDARY = "#526575"
TEXT_MUTED = "#607282"
NAV_TEXT = "#C5D4DF"
NAV_ACTIVE = "#264958"
ACCENT_BLUE = "#007F86"
ACCENT_GREEN = "#16704A"
ACCENT_RED = "#B83240"
ACCENT_ORANGE = "#936015"
BTN_PRIMARY = "#007F86"
BTN_PRIMARY_H = "#006970"
BTN_DANGER = "#B83240"
BTN_DANGER_H = "#952736"
BTN_NEUTRAL = "#E7EEF2"
BTN_NEUTRAL_H = "#D5E2E8"
BTN_SUCCESS = "#16704A"
BTN_SUCCESS_H = "#105B3B"


def configure_theme():
    """Configure CTk defaults before constructing the window and its children."""
    import customtkinter as ctk
    ctk.set_appearance_mode("Light")
    ctk.set_default_color_theme("blue")
    theme = ctk.ThemeManager.theme
    for name, values in theme.items():
        if name == 'CTkFont':
            values.update(family='DejaVu Sans', size=13)
            continue
        for key in ('text_color',):
            if key in values and name != 'CTkButton':
                values[key] = TEXT_PRIMARY
        if 'text_color_disabled' in values:
            values['text_color_disabled'] = TEXT_MUTED
        if 'border_color' in values:
            values['border_color'] = SEP_COLOR
        if 'corner_radius' in values and name in ('CTkFrame', 'CTkButton', 'CTkEntry', 'CTkComboBox', 'CTkTextbox'):
            values['corner_radius'] = 8
    theme['CTk']['fg_color'] = BG_APP
    theme['CTkToplevel']['fg_color'] = BG_APP
    theme['CTkFrame'].update(fg_color=BG_FRAME, top_fg_color=BG_FRAME)
    theme['CTkButton'].update(fg_color=BTN_PRIMARY, hover_color=BTN_PRIMARY_H, text_color='#FFFFFF', text_color_disabled='#BCD5D8')
    for name in ('CTkEntry', 'CTkComboBox', 'CTkTextbox'):
        theme[name].update(fg_color=BG_INPUT, border_width=1)
    theme['CTkEntry']['placeholder_text_color'] = TEXT_MUTED
    theme['CTkComboBox'].update(button_color=BTN_NEUTRAL, button_hover_color=BTN_NEUTRAL_H)
    theme['CTkOptionMenu'].update(fg_color=BTN_NEUTRAL, button_color=BTN_NEUTRAL, button_hover_color=BTN_NEUTRAL_H)
    for name in ('CTkCheckBox', 'CTkRadioButton'):
        theme[name].update(fg_color=BTN_PRIMARY, hover_color=BTN_PRIMARY_H, border_color=TEXT_MUTED)
    theme['CTkSwitch'].update(progress_color=BTN_PRIMARY, button_color='#FFFFFF', button_hover_color='#EDF4F5')
    theme['CTkScrollbar'].update(button_color='#B4C5CF', button_hover_color='#8AA4B3')
    theme['CTkSegmentedButton'].update(fg_color=BTN_NEUTRAL, selected_color="#B9DFE1",
        selected_hover_color="#A4D2D5", unselected_color=BTN_NEUTRAL,
        unselected_hover_color=BTN_NEUTRAL_H, text_color=TEXT_PRIMARY)
    theme['DropdownMenu'].update(fg_color=BG_FRAME, hover_color=BTN_NEUTRAL, text_color=TEXT_PRIMARY)


def configure_tables(master):
    from tkinter import ttk
    style = ttk.Style(master)
    style.theme_use('clam')
    style.configure('DateEntry', fieldbackground=BG_INPUT, background=BTN_NEUTRAL,
                    foreground=TEXT_PRIMARY, arrowcolor=TEXT_PRIMARY, bordercolor=SEP_COLOR,
                    lightcolor=SEP_COLOR, darkcolor=SEP_COLOR, padding=4)
    for name in ('VPBX.Treeview', 'CallCenter.Treeview'):
        style.configure(name, background=BG_FRAME, fieldbackground=BG_FRAME,
                        foreground=TEXT_PRIMARY, borderwidth=0, rowheight=34,
                        font=('DejaVu Sans', 10))
        style.configure(name + '.Heading', background=BTN_NEUTRAL, foreground=TEXT_SECONDARY,
                        relief='flat', padding=(8, 10), font=('DejaVu Sans', 10, 'bold'))
        style.map(name, background=[('selected', '#D5EFF0')], foreground=[('selected', '#14565C')])
        style.map(name + '.Heading', background=[('active', BTN_NEUTRAL_H)])
