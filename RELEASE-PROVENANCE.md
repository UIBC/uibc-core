# Release provenance: 0.5.20 (reconstruction, not a release)

`pip install uibc-core==0.5.20` resolved, but nothing in this repository
corresponded to it: `main` said `0.5.8`, and the highest tag was `v0.5.8`. A reader
who cloned this repo and a reader who installed from PyPI were looking at two
different programs.

## What this branch is

- A snapshot reconstructed **from the published wheel**
  `uibc_core-0.5.20-py3-none-any.whl`, sha256 `01968cb2125324f1...`, 744,724 bytes.
- Two files replaced with the bytes inside that wheel, the only two that differed
  from `main` across the 180 modules the two trees share:
  - `uibc_core/__init__.py`: `__version__` `"0.5.8"` -> `"0.5.20"`
  - `uibc_core/mcp_server.py`: 276 lines on `main`, 330 in the wheel
- Everything else inherited from `main`, unchanged.

## The `v0.5.20` tag on this commit is not a release claim, but it looks like one

I created it as an address, one push after creating this branch. That was a mistake
in this repository's terms: here a `v*` tag is not a bookmark, it is a release
trigger. Pushing it fired `publish-pypi.yml`, `publish-mcp.yml`,
`release-lab-bundle.yml` and `version-gate.yml`. Three went red (PyPI refused a
duplicate 0.5.20; the lab bundle and the version gate failed). Nothing was published.

I then tried to delete the tag, and repository rules refused: `Cannot delete this
tag`. I am not an admin here and cannot undo it. So the accurate statement is:

- **The tag exists, and it is mine.** It was created on 2026-12-24 by an outside
  contributor (`stevenzhao07`), not by the maintainer flow, and not as part of a
  release.
- **It does not mean 0.5.20 was released from this tree.** The pipeline failures on
  that very tag are the evidence that it was not.
- **It is not signed, not protected content, and points at a reconstruction.**
- If you have admin rights: delete `v0.5.20`, or repoint it at a real release commit
  once one exists. Either is better than leaving it.

## What this branch is not

- It is **not** the tree 0.5.20 was built from. That tree was never pushed. This is a
  reconstruction whose only authority is the wheel itself.
- It is **not** evidence that 0.5.20 passes anything. No test was run here.
- It does **not** fix `main`. `main` still says `0.5.8`. The next release should be
  version bump -> commit -> tag -> build -> upload, in that order.

## Why it is worth having anyway

"Your published artifact cannot be traced to your repository" is a true sentence
about this project as of 2026-12-24, and it is the kind of sentence a critic is
entitled to use. After this branch, the wheel has an address, and the gap between
`main` and 0.5.20 is written down instead of hidden. The tag is a mess I made while
doing that, and it is recorded here rather than quietly hoped past.
