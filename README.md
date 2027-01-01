# PawCraft Quality Toolkit

A small, local-first command-line toolkit for repeatable quality checks in creative production: static websites, STL print assets, and aligned image pairs. It grew out of quality-control problems in the PawCraft workshop. This is an initial public release, not a finished production suite.

## Quick start

Python 3.10+; site and mesh checks use only the standard library. Image checks require Pillow.

```sh
python -m pip install -r requirements.txt
python quality.py site /path/to/website
python quality.py mesh /path/to/model.stl
python quality.py frames reference.png candidate.png --crop 10 20 100 120 --threshold 0.1
python -m unittest discover -s tests -v
```

All commands emit JSON; exit 0 = checks passed, 1 = findings/threshold failure, 2 = invalid input or read error. Nothing is uploaded or modified. Run against files you control.

| Command | Checks |
| --- | --- |
| site | Missing local link/image/script targets, missing image alt attributes, references outside the project root |
| mesh | ASCII/binary STL parsing, zero-area faces, boundary and non-manifold edges, inconsistent edge winding and vertices below Z=0 |
| frames | Normalized mean absolute RGB difference for two equal-sized, aligned images; optional region of interest |

### Important limits

- Website audit is static; it does not execute JavaScript, check remote URLs, fragment targets, CSS URLs or responsive layout. An empty alt attribute is allowed because decorative images may be correctly marked.
- STL checks use quantized coordinates (default tolerance 1e-6 in STL units). STL is unitless. They do not prove printability, self-intersection freedom, solid volume, support needs, strength, contact area or tail clearance. Confirm in a slicer.
- Image comparison is only a pixel-change signal, not face recognition, character identity or anatomical validation. Pose, lighting, crop, camera and background changes can affect the result. Align comparable frames and examine failures manually. The default 0.1 threshold is illustrative, not calibrated for any particular character.
- Tests use synthetic fixtures; there are no external users or production benchmarks established in this release.

## Contributing

Issues and pull requests with minimal reproducible examples are welcome. Use synthetic assets or files you are authorized to distribute. Do not submit customer images, credentials, or proprietary production assets. Run the tests before proposing a change.

## License

MIT for the code in this repository only. PawCraft branding, characters, artwork, commercial models and unrelated site assets are not included or licensed here.
