import wx

def _get_background_colour():
    if wx.Platform == "__WXMAC__":
        if wx.SystemSettings.GetAppearance().IsDark():
            return wx.Colour(37, 37, 37)
        return wx.Colour(245, 245, 245)

    return wx.SystemSettings.GetColour(wx.SYS_COLOUR_BTNFACE)


def _get_tree_colour():
    if wx.SystemSettings.GetAppearance().IsDark():
        return wx.BLACK
    return wx.WHITE


def _apply_schemes(window, colours, include_custom):
    scheme = getattr(window, "CScheme", None)

    if scheme in colours and window.SetBackgroundColour(colours[scheme]):
        window.Refresh()
    if include_custom and scheme == "custom":
        window.custom_recolor()

    for child in window.GetChildren():
        if not child.IsTopLevel():
            _apply_schemes(child, colours, include_custom)


def set_scheme_tree(window: wx.Window, cscheme: str = "all"):
    """
    Apply the selected background schemes to a widget tree.
    """
    colours = {}
    if cscheme in ("form", "all"):
        colours["form"] = _get_background_colour()
    if cscheme in ("tree", "all"):
        colours["tree"] = _get_tree_colour()
    _apply_schemes(window, colours, cscheme == "all")
