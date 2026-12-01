"""Theme tokens shared by the controls and custom-painted widgets."""
import re

LIGHT_COLORS = {
    "#080f1c": "#f4f7fc", "#e9f0fb": "#17243a", "#8e9db5": "#5c6e86",
    "#7195cb": "#526e98", "#192535": "#e7edf7", "#b7c8e0": "#50627e",
    "#101b2c": "#ffffff", "#22314a": "#d8e2f0", "#1b2b43": "#edf2fb",
    "#2a405e": "#cedaeb", "#16263e": "#dce8f8", "#53647d": "#97a5b9",
    "#142034": "#edf1f7", "#21304a": "#e0e6f0", "#758da9": "#9baec5",
    "#163964": "#dae7fb", "#244a78": "#c5d5ef", "#ffabb7": "#b92c4b",
    "#302234": "#fff0f3", "#563144": "#efcbd5", "#68aaff": "#0059cf",
    "#0c1525": "#f6f9fe", "#30445e": "#ccd8e9", "#5783bb": "#5682bc",
    "#152238": "#ffffff", "#155fc5": "#dceaff", "#a5b4ca": "#5c6d85",
    "#0a1322": "#f7faff", "#24354d": "#d9e3f0", "#afc0d8": "#425a7a",
    "#0d1728": "#eef3fa", "#30425c": "#c5d1e4", "#142239": "#ffffff",
    "#20508a": "#e1edff", "#12352f": "#e2f6ec", "#6be0b5": "#147654",
    "#3a3020": "#fff2d6", "#f0c77e": "#8e5d09",
    "#ff727f": "#c52a45",
}


def stylesheet(base, light=False):
    if not light:
        return base
    return re.sub(r"#[0-9a-fA-F]{6}", lambda match: LIGHT_COLORS.get(match[0].lower(), match[0]), base)
