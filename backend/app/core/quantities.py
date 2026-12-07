"""Lossless decimal display shared by recipe, pantry and purchase calculations."""



def decimal_text(value):
    value = format(value, "f")
    return value.rstrip("0").rstrip(".") if "." in value else value
