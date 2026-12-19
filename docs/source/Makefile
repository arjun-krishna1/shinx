outdir := html
SPHINXOPTS ?=

doc:
	@echo "Building docs to '`pwd`/$(outdir)'"
	python -m sphinx -T -E -b html -d _build/doctrees -D language=en $(SPHINXOPTS) ./ $(outdir)

clean:
	@echo "Clearing docs output"
	rm -rf $(outdir) generated _build

cliref:
	@echo "Building CLI reference"
	@echo "CLI reference for shinx" > cliref.rst
	@echo "=======================" >> cliref.rst
	@echo >> cliref.rst
	@echo "::" >> cliref.rst
	@echo >> cliref.rst
	@cd ../.. ; python3 -m shinx --help | sed -e '1s/ at [0-9].*$$//' -e '/./s/^/  /' >> docs/source/cliref.rst

all: clean cliref doc
