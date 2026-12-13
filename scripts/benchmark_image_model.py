"""IMG-04: benchmark SD-Turbo (diffusers) on this machine.

Measures load time, time per image and peak VRAM for every combination of image size and number of steps, and saves
the images so the quality can be judged by eye. Run it once per offload mode and compare:

    python benchmark_image_model.py --offload sequential
    python benchmark_image_model.py --offload model
    python benchmark_image_model.py --offload none

Results go to benchmark_out/results_<offload>.json and are printed as a table.
"""

import argparse
import gc
import json
import time
from pathlib import Path

import torch
from diffusers import AutoPipelineForText2Image

MODEL_ID = "stabilityai/sd-turbo"

# Prompts shaped like the ones IMG-03 will produce: a scene, a style, no text, no real people.
PROMPTS = [
    "Flat vector illustration of a solar farm at sunrise, clean modern style, no text",
    "A bright modern hospital corridor, soft lighting, photorealistic, no text",
    "Abstract blue network of connected nodes representing data flow, minimal style",
    "City skyline with wind turbines, pastel colors, flat illustration, no text",
    "A laptop and books on a desk in a quiet library, warm light, illustration",
    "A green plant growing out of a pile of coins, symbolizing investment, minimal",
    "A cargo ship at sea at dusk, wide shot, cinematic lighting",
    "An empty meeting room with a large screen on the wall, minimal illustration",
]


def sync() -> None:
    if torch.cuda.is_available():
        torch.cuda.synchronize()


def load_pipeline(offload: str, slicing: bool):
    start = time.perf_counter()
    pipe = AutoPipelineForText2Image.from_pretrained(
        MODEL_ID,
        torch_dtype=torch.float16,
        variant="fp16",
        low_cpu_mem_usage=True,
        disable_mmap=True,
    )
    if offload == "sequential":
        pipe.enable_sequential_cpu_offload()  # lowest VRAM, slowest
    elif offload == "model":
        pipe.enable_model_cpu_offload()  # a middle ground
    else:
        pipe.to("cuda")  # everything on the GPU, fastest, needs the most VRAM
    if slicing:
        pipe.enable_attention_slicing()
    pipe.set_progress_bar_config(disable=True)
    return pipe, time.perf_counter() - start


def run_config(pipe, size: int, steps: int, seed: int, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    torch.cuda.reset_peak_memory_stats()
    times = []
    for index, prompt in enumerate(PROMPTS):
        generator = torch.Generator("cpu").manual_seed(seed)
        sync()
        start = time.perf_counter()
        image = pipe(
            prompt=prompt, num_inference_steps=steps, guidance_scale=0.0,
            height=size, width=size, generator=generator,
        ).images[0]
        sync()
        times.append(time.perf_counter() - start)
        image.save(out_dir / f"{index + 1}.png")
    warmup, rest = times[0], times[1:]  # the first image also pays one-off start-up costs
    return {
        "size": size,
        "steps": steps,
        "first_image_s": round(warmup, 2),
        "avg_s": round(sum(rest) / len(rest), 2),
        "min_s": round(min(rest), 2),
        "max_s": round(max(rest), 2),
        "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 1024**3, 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offload", choices=["sequential", "model", "none"], default="sequential")
    parser.add_argument("--sizes", type=int, nargs="+", default=[384, 512])
    parser.add_argument("--steps", type=int, nargs="+", default=[1, 2, 4])
    parser.add_argument("--no-slicing", action="store_true", help="do not call enable_attention_slicing()")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--out", default="benchmark_out")
    args = parser.parse_args()

    if not torch.cuda.is_available():
        raise SystemExit("No CUDA GPU found: float16 SD-Turbo needs one. Benchmark on the machine that will run it.")

    gpu = torch.cuda.get_device_properties(0)
    print(f"GPU: {gpu.name}, {gpu.total_memory / 1024**3:.1f} GB | offload={args.offload}")
    pipe, load_s = load_pipeline(args.offload, slicing=not args.no_slicing)
    print(f"Model loaded in {load_s:.1f}s")

    root = Path(args.out)
    rows = []
    for size in args.sizes:
        for steps in args.steps:
            row = run_config(pipe, size, steps, args.seed, root / f"{args.offload}_{size}_s{steps}")
            rows.append(row)
            print(row)
            gc.collect()
            torch.cuda.empty_cache()

    result = {
        "gpu": gpu.name,
        "vram_total_gb": round(gpu.total_memory / 1024**3, 1),
        "offload": args.offload,
        "attention_slicing": not args.no_slicing,
        "load_s": round(load_s, 1),
        "rows": rows,
    }
    root.mkdir(parents=True, exist_ok=True)
    (root / f"results_{args.offload}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")

    print("\nsize steps  first_s  avg_s  min_s  max_s  peak_vram_gb")
    for r in rows:
        print(f"{r['size']:>4} {r['steps']:>5} {r['first_image_s']:>8} {r['avg_s']:>6} {r['min_s']:>6} {r['max_s']:>6} {r['peak_vram_gb']:>12}")


if __name__ == "__main__":
    main()
