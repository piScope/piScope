import numpy as np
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


def set_scheme_tree(window: wx.Window, cscheme: str = "all") -> None:
    """
    Apply the selected background schemes to a widget tree.
    """
    colours = {}
    if cscheme in ("form", "all"):
        colours["form"] = _get_background_colour()
    if cscheme in ("tree", "all"):
        colours["tree"] = _get_tree_colour()
    _apply_schemes(window, colours, cscheme == "all")


def bitmap_for_dark_background(bitmap: wx.Bitmap) -> wx.Bitmap:
    """
    Adapt an icon bitmap for a dark background while preserving its transparency.
    """
    image = bitmap.ConvertToImage()
    if image.HasMask():
        if not image.HasAlpha():
            image.InitAlpha()
        image.SetMask(False)

    shape = (image.GetHeight(), image.GetWidth())
    rgb = np.frombuffer(image.GetData(), dtype=np.uint8).reshape(*shape, 3)
    rgb = rgb.astype(float)
    brightness = rgb @ (0.2126, 0.7152, 0.0722)
    light_fill = brightness >= 185
    alpha = None
    if image.HasAlpha():
        alpha = np.frombuffer(bytes(image.GetAlpha()), dtype=np.uint8)
        light_fill &= alpha.reshape(shape) >= 192

    # Preserve dark details inside a light fill, such as the marks on a document.
    neighbours = np.pad(light_fill.astype(np.uint8), 1)
    light_neighbours = (neighbours[:-2, 1:-1] + neighbours[2:, 1:-1]
                        + neighbours[1:-1, :-2] + neighbours[1:-1, 2:])
    lift = 0.72 * np.clip(1 - brightness / 170, 0, 1)
    lift[light_neighbours >= 2] = 0
    rgb += (255 - rgb) * lift[..., None]

    # Soften the brightest fills while keeping each pixel's hue and alpha.
    shade = 1 - 0.12 * np.clip((brightness - 210) / 45, 0, 1)
    rgb *= shade[..., None]
    image.SetData(np.rint(rgb).astype(np.uint8).tobytes())
    if alpha is not None:
        image.SetAlpha(alpha.tobytes())
    return image.ConvertToBitmap()
