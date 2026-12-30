# Workshop paper draft

First draft for the Agents in the Wild workshop at ICLR 2027, in the ICLR 2027 template
(`iclr2027_conference.sty`, from the official ICLR Master-Template repository). The workshop
says it will publish its own modified template; swap the style file when it does.

Build:

```bash
latexmk -pdf main.tex
```

Notes in red are for the authors. Set `\showdraftnotesfalse` in `main.tex` to hide them.

The results table is generated from `docs/align-results-small.md` on the experiment branch.
Counts are on development families and support no ranking of targets.
