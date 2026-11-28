# Convert a colour image to black & white using numpy
import numpy as np
from PIL import Image   # PIL is only used to open/save the file

# --- 1) load the image as a numpy array ---
img = np.array(Image.open("images (4).jpeg").convert("RGB"))
print("colour shape:", img.shape)      # (height, width, 3) -> R, G, B

# --- 2) grayscale: weighted average of R, G, B ---
# human eyes are most sensitive to green, least to blue
gray = img[:, :, 0] * 0.299 + img[:, :, 1] * 0.587 + img[:, :, 2] * 0.114
gray = gray.astype(np.uint8)
print("gray shape  :", gray.shape)     # (height, width) -> one value per pixel
Image.fromarray(gray).save("gray.png")

# --- 3) pure black & white: every pixel becomes 0 (black) or 255 (white) ---
bw = np.where(gray > 128, 255, 0).astype(np.uint8)
Image.fromarray(bw).save("black_white.png")

print("saved: gray.png, black_white.png")
