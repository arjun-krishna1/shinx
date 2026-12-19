# SHINX documentation

From the repository root, install the project and Sphinx dependencies in
your virtual environment and build the HTML reference.

```console
python -m pip install -e . -r docs/requirements-docs.txt
make -C docs/source doc
```

Open `docs/source/html/index.html`. Run `make -C docs/source cliref` to
refresh the scanner help after changing CLI options.
