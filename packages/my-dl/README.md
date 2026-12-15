# MY-DL

MY-DL is the extraction engine for unsupported and experimental sources. The
runtime itself lives outside this repository, so this package only contains the
integration boundary: an executable resolver and a command line engine that
executes the documented contract:

```text
my-dl --version
my-dl download <url> --output <absolute path>
```

The engine reports `available=False` whenever the executable cannot be resolved,
and the registry then selects another engine. Shipping a working MY-DL runtime,
including its download semantics, is an explicit open item recorded in
`docs/open-points.md`.
