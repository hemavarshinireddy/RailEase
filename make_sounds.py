"""Generates the original train sounds in static/sound (no third-party audio)."""
import wave, numpy as np
R = 22050
rng = np.random.default_rng(1)
def save(name, x):
    with wave.open(f"static/sound/{name}.wav", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(R)
        w.writeframes((x / np.abs(x).max() * 20000).astype("<i2").tobytes())
t = np.arange(R * 8) / R
low = np.convolve(rng.standard_normal(len(t)), np.ones(90) / 90, "same")
loop = low * 2 + .12 * np.sin(2*np.pi*48*t) + .08 * np.sin(2*np.pi*96*t)
for start in np.arange(0, 8, 1.0):
    for off in (0, .13, .42, .55):               # wheels over rail joints
        i = int((start + off) * R); n = int(.09 * R)
        k = np.arange(n) / R
        loop[i:i+n] += (rng.standard_normal(n)*.35 + np.sin(2*np.pi*170*k)) * np.exp(-k*55) * .9
save("train", loop)
h = np.arange(int(R*2.2)) / R
horn = sum(np.sin(2*np.pi*f*h) + .4*np.sin(4*np.pi*f*h) for f in (277, 330, 415))
save("horn", horn * np.minimum(1, h*8) * np.minimum(1, (2.2-h)*3))
