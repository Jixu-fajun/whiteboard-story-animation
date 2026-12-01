# Contributing

Thanks for your interest in improving whiteboard-story-animation.

## Before you start

- Run `cd scripts && python doctor.py` — fonts, FFmpeg, hand asset and resources must all be green.
- Run `cd scripts && python selftest.py` — 9 regression checks must pass.

## Making a change

1. Fork the repository and create a feature branch.
2. Keep changes focused. For renderer changes, preserve the determinism contract:
   `frame_at(t)` must remain a pure function of time with no hidden state.
3. If you add an element type or story field, update `references/story-format.md`
   and `core/schema.py` together.
4. If you add a doodle stroke, add it to `assets/图库.md` with its base dimensions.

## Checks before opening a PR

```bash
cd scripts
python doctor.py
python selftest.py
python render.py <your_story.json> --check
python audit.py <your_story.json> --strict
python verify.py --file <your_output.mp4>
```

## Things to avoid

- Do not remove or rename `assets/drawing-hand.png` — the pen mark is the author's
  personal identifier and is part of the default visual style.
- Do not commit `.venv/`, `__pycache__/`, generated audio, or rendered videos.
- Do not modify the bundled MiSans font files.

## License

By contributing you agree that your contribution is licensed under the MIT License.
