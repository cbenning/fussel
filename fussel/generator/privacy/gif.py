"""GIF: keep the frames, timing and the animation and colour profile extensions. Comments and XMP are left out."""

# Application extensions needed to show a GIF: animation looping and the colour profile
_GIF_APPLICATIONS = (b"NETSCAPE2.0", b"ANIMEXTS1.0", b"ICCRGBG1012")


def _gif_blocks_end(data, position):
    """Return the position after a run of GIF data sub-blocks."""
    while data[position]:
        position += 1 + data[position]
    return position + 1


def _gif_table_size(flags):
    return 3 * 2 ** ((flags & 0x07) + 1) if flags & 0x80 else 0


def clean(data):
    position = 13 + _gif_table_size(data[10])
    out = [data[:position]]
    while True:
        introducer = data[position]
        if introducer == 0x3B:
            return b"".join(out) + b"\x3b"
        if introducer == 0x2C:
            end = _gif_blocks_end(data, position + 10 + _gif_table_size(data[position + 9]) + 1)
            out.append(data[position:end])
        elif introducer == 0x21:
            label = data[position + 1]
            end = _gif_blocks_end(data, position + 2)
            # Comments, plain text and other applications (XMP among them) are left out
            if label == 0xF9 or (label == 0xFF and data[position + 3 : position + 14] in _GIF_APPLICATIONS):
                out.append(data[position:end])
        else:
            raise ValueError("unknown GIF block")
        position = end
