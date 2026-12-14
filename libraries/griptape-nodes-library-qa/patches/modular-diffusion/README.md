# Modular Diffusion: Load EXR Sequence

Adds a **Load EXR Sequence** node (`ModularDiffusion/IO`) to the Modular Diffusion library
(`griptape-nodes-library-diffusers`), so Save EXR Sequence can be tested without decoding a latent.

- Input `exr_path`: a frame (loads its whole sequence), a pattern (`shot.####.exr`, `shot.%04d.exr`,
  `shot.@@@@.exr`, `shot.1001-1050#.exr`), an unnumbered `.exr`, or a folder holding one sequence.
- Output `media`: `FloatMediaArtifact`, base R/G/B values unchanged (half → float16, float → float32).

## Why it lives in Modular Diffusion, not this library

Modular Diffusion declares `pip_dependencies_exec`, so the engine always runs its nodes in that
library's own worker process. `FloatMediaArtifact` is in-process-only (it refuses to pickle and has
no plain-data form), and Save EXR Sequence checks `isinstance` against Modular Diffusion's own class.
A node in this library would run in a different process and could not hand the media over.

## Files

- `load-exr-sequence-node.patch`: additive only (448+/0-): node, library JSON entry, tests, docs
  page, changelog entry. Built against upstream `d038976` (18 Nov 2026).
- `load_exr_node.py`: the node source on its own, for reading.

## Apply / re-apply after pulling upstream

```bash
cd ~/Documents/GriptapeNodes/libraries/griptape-nodes-library-diffusers
git apply --3way "$HOME/Documents/GriptapeNodes/Nuke Testing Project/libraries/griptape-nodes-library-qa/patches/modular-diffusion/load-exr-sequence-node.patch"
```

Then reload libraries in Griptape Nodes. `git apply --check` first if upstream has moved on.
