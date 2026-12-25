#!/usr/bin/env python3
"""Метрика резкости для кадров кружка: медиана дисперсии лапласиана по кадрам.

Зачем: пользователю не надо сравнивать ролики глазом. Он присылает два файла — на 3× со старым
поведением и на 3× с подъёмом, — а скрипт отвечает числом. Метрика классическая (focus measure):
дисперсия отклика 3×3-ядра Лапласа на канале яркости. Она плохо переносит шум и зависит от
освещения, поэтому сравниваем только два ролика, снятые подряд в одном месте, — ровно тот
эксперимент, который просит 4.0.

    python3 tools/sharpness.py до.mp4 после.mp4
    python3 tools/sharpness.py --frames 20 --scale 480 clip.mp4

Нужны пакеты: numpy, pillow, imageio, imageio-ffmpeg.
"""
import argparse
import sys

import numpy as np
import imageio.v3 as iio
from PIL import Image


def grab(path, count, width):
    """Равномерно взятые кадры: grayscale, приведённые к одной ширине."""
    total = 0
    try:
        for _ in iio.imiter(path, plugin="FFMPEG"):
            total += 1
            if total >= 6000:
                break
    except Exception as e:
        print(f"{path}: не читается ({e})", file=sys.stderr)
        return []
    stride = max(1, total // max(1, count))
    out = []
    try:
        for idx, frame in enumerate(iio.imiter(path, plugin="FFMPEG")):
            if idx % stride:
                continue
            arr = frame[:, :, :3] if frame.ndim == 3 else np.stack([frame] * 3, axis=-1)
            img = Image.fromarray(arr.astype("uint8")).convert("L")
            h = max(1, round(img.height * width / max(1, img.width)))
            out.append(np.asarray(img.resize((width, h), Image.BILINEAR), dtype=np.float64))
            if len(out) >= count:
                break
    except Exception as e:
        print(f"{path}: обрыв чтения ({e})", file=sys.stderr)
    return out


def laplacian_var(img):
    """Дисперсия лапласиана: на гладком кадре она близка к нулю, на детально — большая."""
    k = np.array([[0.0, 1.0, 0.0], [1.0, -4.0, 1.0], [0.0, 1.0, 0.0]])
    h, w = img.shape
    pad = np.pad(img, 1, mode="reflect")
    acc = np.zeros((h, w))
    for i in range(3):
        for j in range(3):
            if k[i, j]:
                acc += k[i, j] * pad[i:i + h, j:j + w]
    return float(acc.var())


def analyse(path, count, width, verbose=False):
    frames = grab(path, count, width)
    if not frames:
        return None
    values = [laplacian_var(f) for f in frames]
    arr = np.array(values)
    return {
        "path": path, "frames": len(values), "median": float(np.median(arr)),
        "p10": float(np.percentile(arr, 10)), "p90": float(np.percentile(arr, 90)),
        "spread": float(np.std(arr)), "values": values, "verbose": verbose,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="focus measure for round videos")
    ap.add_argument("videos", nargs="+")
    ap.add_argument("--frames", type=int, default=12, help="сколько кадров взять")
    ap.add_argument("--scale", type=int, default=640, help="к какой ширине привести кадр")
    ap.add_argument("--csv", action="store_true", help="печатать значение по каждому кадру")
    args = ap.parse_args(argv)

    results = [r for r in (analyse(p, args.frames, args.scale, args.csv) for p in args.videos) if r]
    if not results:
        print("ни один файл не прочитан", file=sys.stderr)
        return 2
    for r in results:
        print(f"{r['path']}: резкость {r['median']:.1f} (кадров {r['frames']}, "
              f"разброс {r['p10']:.1f}…{r['p90']:.1f}, дрожание {r['spread']:.1f})")
        if r["verbose"]:
            print("   " + " ".join(f"{v:.1f}" for v in r["values"]))
    if len(results) == 2:
        a, b = results
        ratio = b["median"] / a["median"] if a["median"] else float("inf")
        verdict = ("детальнее" if ratio > 1.15
                   else "грубее" if ratio < 0.87 else "на том же уровне")
        print(f"сравнение: второй файл {verdict} ({ratio:.2f}×)")
        print("если в журнале крат стал 3,33x, а детальность не выросла — телефон не перешёл "
              "на перископ: виноват порог HAL, а не плагин")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
