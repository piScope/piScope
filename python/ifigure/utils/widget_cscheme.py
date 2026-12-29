#
#
#
import wx

bgcolor = wx.SystemSettings.GetColour(wx.SYS_COLOUR_BTNFACE)
if wx.Platform == "__WXMAC__" and not wx.SystemSettings.GetAppearance().IsDark():
    # Cocoa reports white for SYS_COLOUR_BTNFACE in light appearance.
    bgcolor = wx.Colour(235, 235, 235)


def set_bgcolor_tree(window: wx.Window,
                     cscheme: str,
                     *,
                     colour: wx.Colour | None = bgcolor):
    """
    Apply a background colour to selected windows in a widget tree.
    """
    should_recolor = window.CScheme == cscheme if hasattr(window, 'CScheme') else False

    if should_recolor:
        if window.SetBackgroundColour(colour):
            window.Refresh()

    for child in window.GetChildren():
        set_bgcolor_tree(child, cscheme, colour=colour)
