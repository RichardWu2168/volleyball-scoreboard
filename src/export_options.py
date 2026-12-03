from PySide6.QtWidgets import QComboBox


QUALITY_PRESETS = (
    ("Highest Quality", 15),
    ("High Quality", 18),
    ("Balanced", 23),
    ("Smaller File", 28),
)


def create_export_selectors():
    encoder = QComboBox()
    encoder.setAccessibleName("Export Encoder")
    encoder.addItem("CPU", None)
    encoder.addItem("NVIDIA GPU (H.264)", "h264")
    encoder.addItem("NVIDIA GPU (H.265)", "hevc")
    encoder.setCurrentIndex(encoder.findData("hevc"))
    encoder.setToolTip("NVIDIA GPU requires a compatible driver and FFmpeg build.")

    quality = QComboBox()
    quality.setAccessibleName("Video Quality")
    for name, value in QUALITY_PRESETS:
        quality.addItem(name, value)
    quality.setCurrentIndex(quality.findData(18))

    def update_labels():
        mode = "CQ" if encoder.currentData() else "CRF"
        for index, (name, value) in enumerate(QUALITY_PRESETS):
            quality.setItemText(index, f"{name} ({mode} {value})")

    encoder.currentIndexChanged.connect(update_labels)
    update_labels()
    return encoder, quality
